"""W22: the SPARQL query page (PRD §9 F20), /sparql. Expected values come from the vocabulary itself."""

import re
import shutil

import pytest
from rdflib.namespace import SKOS

from kpi_catalog import db
from kpi_catalog.vocab import skos
from kpi_catalog.web import create_app
from kpi_catalog.web.sparql import EXAMPLES

TAG_DEPENDENT = {"KPIs about Revenue"}  # needs official tags, which the untagged test database doesn't have


def page(client, query=None):
    response = client.get("/sparql", query_string={"query": query} if query is not None else None)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def results(html):
    head = re.search(r"<thead>(.*?)</thead>", html, re.S)
    body = re.search(r"<tbody>(.*?)</tbody>", html, re.S)
    columns = re.findall(r"<th>\?(\w+)</th>", head.group(1)) if head else []
    rows = [re.findall(r"<td>(.*?)</td>", r, re.S) for r in re.findall(r"<tr>(.*?)</tr>", body.group(1), re.S)] if body else []
    return columns, rows


def error(html):
    m = re.search(r"didn't run.</strong>(.*?)</div>", html, re.S)
    return m.group(1).strip() if m else None


def test_open_to_everyone_and_linked_from_browse(client):
    html = page(client)
    assert "Search the Controlled Vocabulary" in html and EXAMPLES[0][1].split("\n")[0] in html  # the first example is pre-filled
    browse = client.get("/kpis").get_data(as_text=True)
    link = browse.index('href="/sparql"')
    assert browse.index('<form class="search"') < link < browse.index('<form class="filters')  # between search and filters


@pytest.mark.parametrize("title,query", EXAMPLES, ids=[t for t, _ in EXAMPLES])
def test_every_example_runs(client, title, query):
    html = page(client, query)
    assert error(html) is None, error(html)
    columns, rows = results(html)
    assert (columns and rows) or (title in TAG_DEPENDENT and "No results." in html)


def test_kpis_about_a_category(seed_db, tmp_path):
    path = tmp_path / "catalog.sqlite"
    shutil.copy(seed_db, path)
    con = db.connect(path)
    with con:
        con.execute("INSERT INTO definition_tags (definition_id, tag_id, source, confidence, status, tagged_at)"
                    " VALUES ('DEF-0301', 'TAG-Revenue', 'ml', 0.7, 'auto', '2026-12-04T00:00:00Z')")
    con.close()
    client = create_app({"DATABASE": str(path), "TESTING": True}).test_client()
    query = dict(EXAMPLES)["KPIs about Revenue"]
    columns, rows = results(page(client, query))
    assert "Turnover" in " ".join(c for r in rows for c in r)


def test_select_matches_the_vocabulary(client):
    g = skos.load_vocab()
    expected = sorted(str(a) for a in g.objects(skos.KV.Revenue, SKOS.altLabel))
    columns, rows = results(page(client, "SELECT ?s WHERE { kv:Revenue skos:altLabel ?s } ORDER BY ?s"))
    assert columns == ["s"]
    assert [re.sub(r"<.*?>|\s*@en", "", r[0]).strip() for r in rows] == expected


def test_concept_uris_link_to_concept_pages(client):
    html = page(client, "SELECT ?c WHERE { ?c skos:prefLabel \"Revenue\"@en ; skos:inScheme kv:CategoryScheme }")
    assert 'href="/vocabulary/Revenue"' in html and "kv:Revenue" in html


def test_ask_and_construct(client):
    assert ">Yes" in page(client, 'ASK { kv:Revenue skos:altLabel "Sales"@en }').replace(" Yes", ">Yes")
    html = page(client, "CONSTRUCT { ?c skos:prefLabel ?l } WHERE { ?c skos:inScheme kv:DivisionScheme ; skos:prefLabel ?l }")
    assert "Result graph" in html and "Finance" in html


@pytest.mark.parametrize("query,message", [
    ('INSERT DATA { kv:X skos:prefLabel "x" }', "Only queries can run here"),
    ("DELETE WHERE { ?s ?p ?o }", "Only queries can run here"),
    ("SELECT * WHERE { SERVICE <http://example.org/sparql> { ?s ?p ?o } }", "SERVICE (federated queries) is turned off"),
    ("SELEC nonsense", "Expected"),
])
def test_refused_queries(client, query, message):
    assert message in (error(page(client, query)) or "")


def test_queries_change_nothing(client):
    page(client, 'INSERT DATA { kv:Hacked skos:prefLabel "x" }')
    assert 'href="/vocabulary/Hacked"' not in page(client, "SELECT ?c WHERE { ?c skos:prefLabel ?l }")
    assert client.get("/vocabulary/Hacked").status_code == 404


def test_rows_are_capped(client, monkeypatch):
    monkeypatch.setattr("kpi_catalog.web.sparql.MAX_ROWS", 3)
    html = page(client, "SELECT ?s ?p ?o WHERE { ?s ?p ?o }")
    assert "(first 3 shown)" in html and len(results(html)[1]) == 3
