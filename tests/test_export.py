"""The vocabulary export (task V6, PRD §5 Lifecycle): promoted and merged labels reach the file, rdflib parses it."""

import hashlib
import logging
import re
import shutil

import pytest
from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import SKOS
from skosify import skosify

from kpi_catalog import cli, db
from kpi_catalog.vocab import browse
from kpi_catalog.vocab import glossary as gl
from kpi_catalog.vocab import skos
from kpi_catalog.vocab.export import export, turtle
from kpi_catalog.vocab.skos import KV
from kpi_catalog.web import create_app

TOTAL, PRODUCT, SALES = (gl.kpi_concept(s) for s in ("total-revenue", "product-revenue", "sales-revenue"))
TOTAL_DEF, PRODUCT_DEF, SALES_DEF = "DEF-0005", "DEF-0006", "DEF-0059"
NOAH = "USR-053"
WHEN = "2026-12-01T10:00:00Z"


@pytest.fixture
def path(seed_db, tmp_path):
    return shutil.copy(seed_db, tmp_path / "catalog.sqlite")


@pytest.fixture
def con(path):
    c = db.connect(path)
    yield c
    c.close()


def flag(con, a, b, status, n=1, type="possible_synonym"):
    con.execute("INSERT INTO similarity_flags (flag_id, type, a_definition_id, b_definition_id, score, status,"
                " resolved_by, resolved_at) VALUES (?, ?, ?, ?, 0.8, ?, ?, ?)",
                (f"FLAG-TEST-{n}", type, a, b, status, *((None, None) if status == "open" else (NOAH, WHEN))))
    con.commit()


def edit(con, concept, value, n=1, kind="alt_label", action="add"):
    con.execute("INSERT INTO vocab_label_edits VALUES (?, ?, ?, ?, ?, ?, ?)",
                (f"VED-{n:03}", str(concept), kind, action, value, NOAH, WHEN))
    con.commit()


def parsed(con):
    return Graph().parse(data=turtle(con), format="turtle")


def alts(g, c):
    return {str(a) for a in g.objects(c, SKOS.altLabel)}


def test_export_has_six_schemes_and_is_repeatable(con):
    assert len(set(parsed(con).subjects(RDF.type, SKOS.ConceptScheme))) == 6
    assert set(parsed(con)) == set(gl.combined(con))
    assert turtle(con) == turtle(con)


def test_merge_gives_each_concept_the_others_name(con):
    before = parsed(con)
    flag(con, TOTAL_DEF, PRODUCT_DEF, "merged")
    g = parsed(con)
    assert "Product Revenue" in alts(g, TOTAL) and "Total Revenue" in alts(g, PRODUCT)
    assert set(g.subject_objects(SKOS.closeMatch)) >= {(TOTAL, PRODUCT), (PRODUCT, TOTAL)}
    assert set(before) < set(g) and len(g) == len(before) + 4  # nothing else changes
    assert {m.uri for m in gl.label_index(g)["total revenue"]} == {str(TOTAL), str(PRODUCT)}


def test_merges_apply_to_their_own_pair_only(con):
    flag(con, TOTAL_DEF, PRODUCT_DEF, "merged", 1)
    flag(con, PRODUCT_DEF, SALES_DEF, "merged", 2)
    g = parsed(con)
    assert (TOTAL, SKOS.closeMatch, SALES) not in g
    inferred = skosify(g, infer=True)  # nor for a SKOS reader: exactMatch would chain the two merges
    assert (TOTAL, SKOS.closeMatch, PRODUCT) in inferred and (TOTAL, SKOS.closeMatch, SALES) not in inferred
    assert (TOTAL, SKOS.exactMatch, None) not in inferred
    assert "Sales Revenue" not in alts(g, TOTAL)


def test_related_links_both_ways_without_a_synonym(con):
    flag(con, TOTAL_DEF, PRODUCT_DEF, "related")
    g = parsed(con)
    assert (TOTAL, SKOS.related, PRODUCT) in g and (PRODUCT, SKOS.related, TOTAL) in g
    assert "Product Revenue" not in alts(g, TOTAL)


def test_merge_wins_over_related(con):
    flag(con, TOTAL_DEF, PRODUCT_DEF, "related", 1)
    flag(con, PRODUCT_DEF, TOTAL_DEF, "merged", 2)
    g = parsed(con)
    assert (TOTAL, SKOS.closeMatch, PRODUCT) in g
    assert (TOTAL, SKOS.related, PRODUCT) not in g and (PRODUCT, SKOS.related, TOTAL) not in g


@pytest.mark.parametrize("status,type", [("open", "possible_synonym"), ("dismissed", "possible_synonym"),
                                         ("related", "definitions_diverge")])
def test_other_flags_change_nothing(con, status, type):
    before = set(parsed(con))
    flag(con, TOTAL_DEF, PRODUCT_DEF, status, type=type)
    assert set(parsed(con)) == before


def test_promoted_labels(con):
    """The rows W16 will write: an altLabel on a glossary concept and on a Category concept."""
    edit(con, TOTAL, "north-star", 1)
    edit(con, TOTAL, "North-Star", 2)  # another spelling of the same label
    edit(con, TOTAL, "total revenue", 3)  # the prefLabel: can't be an altLabel too (S13)
    edit(con, KV.Revenue, "takings", 4)
    g = parsed(con)
    assert {a for a in alts(g, TOTAL) if a.casefold() in ("north-star", "total revenue")} == {"north-star"}
    assert "takings" in alts(g, KV.Revenue)
    edit(con, TOTAL, "north-star", 5, action="remove")
    assert "north-star" not in alts(parsed(con), TOTAL)


def test_edit_on_a_kpi_without_a_concept_leaves_nothing_behind(con):
    """Revenue's only definition is a draft, so it has no glossary concept to carry the label."""
    edit(con, gl.kpi_concept("revenue"), "north-star")
    assert (gl.kpi_concept("revenue"), None, None) not in parsed(con)


def test_concepts_added_in_the_app_are_exported(con):
    con.execute("INSERT INTO vocab_concepts VALUES (?, ?, ?, 'Profitability', 'Profit and margin.', ?, ?)",
                (str(KV.Profitability), str(KV.CategoryScheme), str(KV.FinancialPerspective), NOAH, WHEN))
    con.commit()
    g = parsed(con)
    assert (KV.Profitability, SKOS.broader, KV.FinancialPerspective) in g
    assert (KV.Profitability, SKOS.prefLabel, Literal("Profitability", lang="en")) in g


def test_skosify_accepts_the_export_with_app_changes(con, caplog):
    flag(con, TOTAL_DEF, PRODUCT_DEF, "merged", 1)
    flag(con, PRODUCT_DEF, SALES_DEF, "merged", 2)
    flag(con, TOTAL_DEF, SALES_DEF, "related", 3)
    edit(con, TOTAL, "north-star")
    g = parsed(con)
    with caplog.at_level(logging.WARNING):
        out = skosify(g, infer=True)
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING
            and not r.getMessage().startswith("Multiple concept schemes found.")] == []
    assert set(g) - set(out) == set()


def test_command_writes_the_file_and_leaves_the_seed_alone(con, path, tmp_path, capsys):
    before = hashlib.sha256(skos.VOCAB.read_bytes()).hexdigest()
    flag(con, TOTAL_DEF, PRODUCT_DEF, "merged")
    out = tmp_path / "out" / "vocab.ttl"
    assert cli.main(["export", "--db", str(path), "--out", str(out)]) == 0
    assert set(Graph().parse(out, format="turtle")) == set(gl.combined(con))
    assert cli.main(["export", "--db", str(path), "--out", str(skos.VOCAB)]) == 1
    with pytest.raises(ValueError):
        export(con, skos.VOCAB)
    assert hashlib.sha256(skos.VOCAB.read_bytes()).hexdigest() == before


def test_command_without_a_database(tmp_path, capsys):
    missing = tmp_path / "none.sqlite"
    assert cli.main(["export", "--db", str(missing), "--out", str(tmp_path / "v.ttl")]) == 1
    assert "kpi-catalog build" in capsys.readouterr().err
    assert not missing.exists() and not (tmp_path / "v.ttl").exists()


def test_a_merge_in_the_app_shows_in_browser_and_search(con, path):
    """Noah's decision on the governance page is visible at once, and NAICS links stay external."""
    flag(con, TOTAL_DEF, PRODUCT_DEF, "open")
    client = create_app({"DATABASE": str(path), "TESTING": True}).test_client()
    with client.session_transaction() as s:
        s["user_id"] = NOAH
    client.post("/governance/flags/resolve", data={"flag_id": "FLAG-TEST-1", "option": "merge"})
    page = client.get("/vocabulary/total-revenue").get_data(as_text=True)
    assert '<dt>Close match</dt><dd><a href="/vocabulary/product-revenue">Product Revenue</a>' in page
    page = client.get("/kpis?q=total revenue").get_data(as_text=True)
    assert "Synonym of <strong>Product Revenue</strong>" in page and "“<mark>Total Revenue</mark>”" in page
    stores = client.get("/vocabulary/Stores").get_data(as_text=True)
    assert 'target="_blank">https://' in stores


def test_export_reads_scheme_by_scheme(con):
    """Each scheme comes right before its own concepts, in the browser's order; the KPI Glossary is A–Z."""
    text = turtle(con)
    g = Graph().parse(data=text, format="turtle")
    subjects = [g.namespace_manager.expand_curie(s) for s in re.findall(r"^(\S+:\S+) a ", text, re.M)]
    schemes = [s for s in subjects if (s, RDF.type, SKOS.ConceptScheme) in g]
    assert schemes == [URIRef(x["uri"]) for x in browse.schemes(g)]
    for scheme in schemes:
        start = subjects.index(scheme)
        members = set(g.subjects(SKOS.inScheme, scheme))
        assert set(subjects[start + 1:start + 1 + len(members)]) == members, scheme
    glossary = [c for c in subjects if (c, SKOS.inScheme, KV.KpiGlossary) in g]
    labels = [str(g.value(c, SKOS.prefLabel)).casefold() for c in glossary]
    assert labels == sorted(labels)
