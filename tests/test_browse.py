"""W4 browse with facets and W5 search (PRD §9 F2, F3): /kpis.

Expected values come from the seed CSVs. Tests that need official tags insert them into their own database copy.
"""

import csv
import re
import shutil
from collections import Counter

import pytest

from kpi_catalog import db
from kpi_catalog.auth import PUBLIC_STATUSES
from kpi_catalog.web import create_app
from kpigen.paths import SEED

KATERINA, EMMA = "USR-007", "USR-005"


def rows(table):
    with (SEED / f"{table}.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


DEFS = {d["definition_id"]: d for d in rows("definitions")}
KPIS = {k["kpi_id"]: k for k in rows("kpis")}
DIVISIONS = {v["division_id"]: v for v in rows("divisions")}
PUBLIC = {i for i, d in DEFS.items() if d["status"] in PUBLIC_STATUSES}


def result_ids(page):
    body = re.search(r"<tbody>.*?</tbody>", page, re.S)
    return re.findall(r'<a class="kpi-cell" href="/definitions/(DEF-\d+)"', body.group(0)) if body else []


def reason_cells(page):
    """Definition ID → the HTML of its "why it matched" cell."""
    out = {}
    for row in re.findall(r"<tr>.*?</tr>", re.search(r"<tbody>.*?</tbody>", page, re.S).group(0), re.S):
        def_id = re.search(r'href="/definitions/(DEF-\d+)"', row).group(1)
        out[def_id] = re.search(r'<ul class="match-list">(.*?)</ul>', row, re.S).group(1)
    return out


def reasons(page):
    """Definition ID → its reasons as the visitor reads them, one line each."""
    return {i: [" ".join(re.sub(r"<[^>]+>", " ", li).split()).replace("“ ", "“").replace(" ”", "”")
                for li in re.findall(r"<li>(.*?)</li>", cell, re.S)]
            for i, cell in reason_cells(page).items()}


def html(client, path):
    response = client.get(path)
    assert response.status_code == 200, path
    return response.get_data(as_text=True)


@pytest.fixture
def own(seed_db, tmp_path):
    path = tmp_path / "catalog.sqlite"
    shutil.copy(seed_db, path)
    return path, create_app({"DATABASE": str(path), "TESTING": True}).test_client()


def tag(path, definition_id, tag_id):
    con = db.connect(path)
    with con:
        con.execute("INSERT INTO definition_tags (definition_id, tag_id, source, confidence, status, tagged_at)"
                    " VALUES (?, ?, 'ml', 0.7, 'auto', '2026-11-22T00:00:00Z')", (definition_id, tag_id))
    con.close()


def reindex(path):
    con = db.connect(path)
    db.build_search_index(con)
    con.close()


# ---- Browse ------------------------------------------------------------------------------------------------------

def test_browse_lists_every_visible_definition(client):
    page = html(client, "/kpis")
    assert set(result_ids(page)) == PUBLIC
    kpis = {DEFS[i]["kpi_id"] for i in PUBLIC}
    assert f"{len(PUBLIC)} definitions of {len(kpis)} KPIs" in page


def test_unpublished_only_for_those_who_may_see_them(client, login_as):
    com_draft = next(i for i, d in DEFS.items() if d["division_id"] == "DIV-002" and d["status"] == "draft")
    assert com_draft not in result_ids(html(client, "/kpis"))
    login_as(EMMA)
    assert com_draft not in result_ids(html(client, "/kpis"))
    login_as(KATERINA)
    assert com_draft in result_ids(html(client, "/kpis?status=draft"))


def test_division_tile_filters(client):
    home = html(client, "/")
    assert 'href="/kpis?division=FIN"' in home
    page = html(client, "/kpis?division=FIN")
    expected = {i for i in PUBLIC if DIVISIONS[DEFS[i]["division_id"]]["code"] == "FIN"}
    assert set(result_ids(page)) == expected
    assert "Finance" in re.search(r'<div class="selection">.*?</div>', page, re.S).group(0)  # removable filter chip


def test_facet_counts_match_the_results(client):
    page = html(client, "/kpis")
    for grain, n in Counter(DEFS[i]["grain"] for i in PUBLIC).items():
        assert f">{grain.capitalize()} ({n})</option>" in page
        assert len(result_ids(html(client, f"/kpis?grain={grain}"))) == n
    # Counts follow the other filters: within Finance, the metric-type counts are Finance's.
    fin = html(client, "/kpis?division=FIN")
    fin_ids = {i for i in PUBLIC if DEFS[i]["division_id"] == "DIV-001"}
    for mt, n in Counter(DEFS[i]["metric_type"] for i in fin_ids).items():
        assert f">{mt.capitalize()} ({n})</option>" in fin


def test_measure_type_metric_type_and_letter(client):
    eur = {i for i in PUBLIC if DEFS[i]["unit"] in ("EUR", "USD")}
    assert set(result_ids(html(client, "/kpis?measure_type=MonetaryAmount"))) == eur
    ratio = {i for i in PUBLIC if DEFS[i]["metric_type"] == "ratio"}
    assert set(result_ids(html(client, "/kpis?metric_type=ratio"))) == ratio
    t_defs = {i for i in PUBLIC if KPIS[DEFS[i]["kpi_id"]]["name"].upper().startswith("T")}
    assert set(result_ids(html(client, "/kpis?letter=T"))) == t_defs


def test_community_tag_filter(client):
    labels = {t["tag_id"]: t["label"] for t in rows("tags") if t["kind"] == "community"}
    tagged = Counter()
    by_label = {}
    for r in rows("definition_tags"):
        if r["tag_id"] in labels and r["definition_id"] in PUBLIC:
            by_label.setdefault(labels[r["tag_id"]], set()).add(r["definition_id"])
    label, ids = max(by_label.items(), key=lambda kv: len(kv[1]))
    assert set(result_ids(html(client, f"/kpis?tag={label}"))) == ids


def test_two_level_category(own):
    path, client = own
    tag(path, "DEF-0301", "TAG-Revenue")  # a theme under Financial
    tag(path, "DEF-0007", "TAG-Cost")     # another theme under Financial
    assert set(result_ids(html(client, "/kpis?category=Revenue"))) == {"DEF-0301"}
    assert set(result_ids(html(client, "/kpis?category=FinancialPerspective"))) == {"DEF-0301", "DEF-0007"}
    assert re.search(r">\s*– Revenue \(1\)</option>", html(client, "/kpis"))  # indented under its perspective


# ---- Search ------------------------------------------------------------------------------------------------------

def test_search_turnover(client):
    page = html(client, "/kpis?q=turnover")
    ids = result_ids(page)
    turnover = {i for i in PUBLIC if KPIS[DEFS[i]["kpi_id"]]["slug"] == "turnover"}
    assert turnover <= set(ids)
    assert set(ids[:len(turnover)]) == turnover  # the KPI named exactly "Turnover" first (UC3)
    assert reasons(page)["DEF-0301"][0] == "Name"


def test_search_stock_turnover_via_synonym(client):
    """W5's "Done when": "stock turnover" finds Inventory Turnover, and the result says it matched a synonym."""
    page = html(client, "/kpis?q=stock+turnover")
    ids = set(result_ids(page))
    inventory = {i for i in PUBLIC if KPIS[DEFS[i]["kpi_id"]]["slug"] == "inventory-turnover"}
    assert inventory <= ids
    plain = next(i for i in inventory if "stock" not in DEFS[i]["display_name"].casefold()
                 and "stock" not in DEFS[i]["definition_text"].casefold())
    line = next(r for r in reasons(page)[plain] if r.startswith("Synonym of Inventory Turnover"))
    assert "“" in line


def test_synonyms_of_one_kpi_are_grouped(client):
    """Several synonyms of the same KPI make one reason that lists them all, with the query marked."""
    page = html(client, "/kpis?q=stock+turnover")
    inventory = [i for i in result_ids(page) if KPIS[DEFS[i]["kpi_id"]]["slug"] == "inventory-turnover"]
    synonym_lines = [r for r in reasons(page)[inventory[0]] if r.startswith("Synonym of")]
    assert len(synonym_lines) == 1
    assert synonym_lines[0].count("“") >= 2  # e.g. "Stock Turnover Rate" and "Inventory Stock Turnover"
    assert "<mark>Stock Turnover</mark>" in reason_cells(page)[inventory[0]]


def test_search_through_a_category_synonym(own):
    path, client = own
    no_sales = next(i for i in sorted(PUBLIC) if "sales" not in (DEFS[i]["definition_text"] + DEFS[i]["display_name"]).casefold()
                    and "sales" not in KPIS[DEFS[i]["kpi_id"]]["name"].casefold())
    tag(path, no_sales, "TAG-Revenue")  # Revenue has the synonym "Sales" in the vocabulary
    page = html(client, "/kpis?q=sales")
    assert no_sales in result_ids(page)
    assert "Tag Revenue via synonym “Sales”" in reasons(page)[no_sales]


def test_rejected_tags_are_not_searched(own):
    """A tag a curator rejected is hidden everywhere, so search must not find the definition through it."""
    path, client = own
    target = next(i for i in sorted(PUBLIC) if "propert" not in (DEFS[i]["definition_text"] + DEFS[i]["display_name"]
                                                                   + KPIS[DEFS[i]["kpi_id"]]["name"]).casefold())
    tag(path, target, "TAG-Property")
    reindex(path)
    assert "Tag Property" in reasons(html(client, "/kpis?q=property"))[target]
    con = db.connect(path)
    with con:  # what the tag validation queue does on reject (W15)
        con.execute("UPDATE definition_tags SET status = 'rejected' WHERE definition_id = ? AND tag_id = 'TAG-Property'",
                    (target,))
        db.index_definition(con, target)
    con.close()
    assert target not in result_ids(html(client, "/kpis?q=property"))


def test_short_words_match_whole_words(client):
    """One- and two-letter words aren't prefixes: "m/m" finds the M/M growth rate, not every word starting with m."""
    assert result_ids(html(client, "/kpis?q=m/m")) == ["DEF-0213"]  # Revenue Growth % M/M


def test_reasons_follow_the_index(own):
    """Each reason says where the index matched: "budgeting" matches the name *Digital Marketing Budget* through
    stemming, and every matching tag is listed, not only the first."""
    path, client = own
    assert "Name" in reasons(html(client, "/kpis?q=budgeting"))["DEF-0078"]
    con = db.connect(path)
    with con:
        con.execute("INSERT INTO definition_tags (definition_id, tag_id, source, tagged_by, tagged_at)"
                    " VALUES ('DEF-0304', 'TAG-003', 'user', 'USR-005', '2026-11-22T00:00:00Z')")  # North Star
    con.close()
    reindex(path)
    lines = reasons(html(client, "/kpis?q=north+star"))["DEF-0304"]
    assert "Community tag #north-star" in lines and "Community tag #North Star" in lines


def test_search_with_filters_and_no_results(client):
    page = html(client, "/kpis?q=turnover&division=FIN")
    assert {DEFS[i]["division_id"] for i in result_ids(page)} == {"DIV-001"}
    empty = html(client, "/kpis?q=zzqqxx")
    assert "Nothing matches" in empty and result_ids(empty) == []


def test_home_search_box_goes_to_results(client):
    home = html(client, "/")
    assert 'action="/kpis"' in home and 'name="q"' in home
