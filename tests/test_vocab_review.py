"""W9 vocabulary browser, W12 My Definitions restyle (UC6), W13 Review Definition Detail.

Expected values come from the TTL and the seed CSVs, not from lists in this file.
"""

import csv
import re
import shutil

import pytest
from rdflib import RDF, Graph
from rdflib.namespace import DCTERMS, SKOS

from kpi_catalog import db
from kpi_catalog.vocab import skos
from kpi_catalog.web import create_app
from kpigen.paths import SEED

EMMA, ANNA, KATERINA, DIMITRIS, NOAH = "USR-005", "USR-009", "USR-007", "USR-008", "USR-053"
COM = "DIV-002"


def rows(table):
    with (SEED / f"{table}.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


DEFS = {d["definition_id"]: d for d in rows("definitions")}
IN_REVIEW = {i for i, d in DEFS.items() if d["status"] == "in_review"}


class Site:
    def __init__(self, seed_db, tmp_path, **config):
        self.path = tmp_path / "catalog.sqlite"
        shutil.copy(seed_db, self.path)
        self.client = create_app({"DATABASE": str(self.path), "TESTING": True, **config}).test_client()

    def login(self, user_id):
        with self.client.session_transaction() as s:
            s.clear()
            if user_id:
                s["user_id"] = user_id

    def get(self, path, status=200):
        response = self.client.get(path)
        assert response.status_code == status, (path, response.status_code)
        return response.get_data(as_text=True)

    def post(self, path, **data):
        return self.client.post(path, data=data)

    def one(self, sql, *args):
        con = db.connect(self.path)
        try:
            row = con.execute(sql, args).fetchone()
            return tuple(row) if row is not None else None
        finally:
            con.close()

    def execute(self, sql, *args):
        con = db.connect(self.path)
        with con:
            con.execute(sql, args)
        con.close()


@pytest.fixture
def site(seed_db, tmp_path):
    return Site(seed_db, tmp_path)


# ---- Vocabulary browser (W9) ------------------------------------------------------------------------------

def ttl():
    return skos.load_vocab()


def test_index_lists_every_scheme(site):
    page = site.get("/vocabulary")
    g = ttl()
    titles = {str(g.value(s, DCTERMS.title)) for s in g.subjects(RDF.type, SKOS.ConceptScheme)}
    assert titles and all(t in page for t in titles)
    assert "Division" in page and "KPI Glossary" in page  # generated from the database (V4)
    for s in g.subjects(RDF.type, SKOS.ConceptScheme):
        n = sum(1 for _ in g.subjects(SKOS.inScheme, s))
        assert f"{n} concepts" in page


def test_revenue_concept_page(site):
    g = ttl()
    page = site.get("/vocabulary/Revenue")
    broader = skos.local(g.value(skos.KV.Revenue, SKOS.broader))
    assert re.search(rf'<dt>Broader term</dt><dd class="chips"><a class="chip" href="/vocabulary/{broader}">Financial</a>', page)
    for alt in g.objects(skos.KV.Revenue, SKOS.altLabel):
        assert f">{alt}<" in page
    assert str(g.value(skos.KV.Revenue, SKOS.definition)) in page
    # The tree has the selected concept highlighted and its branch open.
    assert '<a href="/vocabulary/Revenue" aria-current="page">' in page or 'href="/vocabulary/Revenue" aria-current="page"' in page


def test_notation_and_match_links(site):
    g = ttl()
    page = site.get("/vocabulary/Stores")
    code = str(next(g.objects(skos.KV.Stores, SKOS.notation)))
    assert f"<code>{code}</code>" in page and "NAICS2022" in page
    assert str(next(g.objects(skos.KV.Stores, SKOS.closeMatch))).replace("&", "&amp;") in page


def test_search_finds_revenue_via_synonym(site):
    page = site.get("/vocabulary?q=sales")
    item = re.search(r'<li><a href="/vocabulary/Revenue">Revenue</a>.*?</li>', page, re.S).group(0)
    assert "synonym “Sales”" in item
    assert "No term" in site.get("/vocabulary?q=zzzqqq")


def test_tagged_kpis_respect_visibility(site):
    draft = next(i for i, d in DEFS.items() if d["status"] == "draft")
    site.execute("INSERT INTO definition_tags (definition_id, tag_id, source, confidence, status, tagged_at)"
                 " VALUES ('DEF-0301', 'TAG-Revenue', 'ml', 0.71, 'auto', '2026-11-22T00:00:00Z')")
    site.execute("INSERT INTO definition_tags (definition_id, tag_id, source, status, tagged_by, tagged_at)"
                 " VALUES (?, 'TAG-Revenue', 'curator', 'accepted', ?, '2026-11-22T00:00:00Z')", draft, NOAH)
    site.login(EMMA)
    page = site.get("/vocabulary/Revenue")
    tagged = re.search(r'<ul class="tagged-list">.*?</ul>', page, re.S).group(0)
    assert "/definitions/DEF-0301" in tagged and 'class="auto"' in tagged
    assert f"/definitions/{draft}" not in tagged
    site.login(NOAH)
    assert f"/definitions/{draft}" in site.get("/vocabulary/Revenue")
    # Tagged KPIs aren't narrower terms.
    narrower = re.search(r"<dt>Narrower terms</dt>.*?</dd>", page, re.S)
    assert narrower is None or "DEF-0301" not in narrower.group(0)
    # Category chips on the KPI page link to the concept page.
    assert 'href="/vocabulary/Revenue"' in site.get("/kpis/turnover")


def _concept_with_notation(g, scheme, datatype, value):
    return next(c for c in g.subjects(SKOS.inScheme, scheme)
                for n in g.objects(c, SKOS.notation) if n.datatype == datatype and str(n) == value)


@pytest.mark.parametrize("kind", ["measure type", "metric type", "division"])
def test_field_schemes_list_definitions_by_value(site, kind):
    """Measure Type, Metric Type and Division are fields, not tags: their concept pages list the definitions
    whose unit, metric type or division matches one of the concept's notations, visibility applied."""
    from kpi_catalog.vocab import glossary

    g = ttl()
    divisions = {d["division_id"]: d for d in rows("divisions")}
    if kind == "measure type":
        concept = _concept_with_notation(g, skos.KV.MeasureTypeScheme, skos.KV.UnitCode, "count")
        codes = {str(n) for n in g.objects(concept, SKOS.notation) if n.datatype == skos.KV.UnitCode}
        expected = {i for i, d in DEFS.items() if d["unit"] in codes}
    elif kind == "metric type":
        concept = _concept_with_notation(g, skos.KV.MetricTypeScheme, skos.KV.MetricTypeCode, "ratio")
        expected = {i for i, d in DEFS.items() if d["metric_type"] == "ratio"}
    else:
        division = divisions[COM]
        concept = glossary.division_concept(division["name"])
        expected = {i for i, d in DEFS.items() if d["division_id"] == COM}
    public = {i for i in expected if DEFS[i]["status"] in ("approved", "deprecated")}
    assert public and public != expected  # the seed has both, so visibility is tested

    site.login(None)
    page = site.get(f"/vocabulary/{skos.local(concept)}")
    assert f"KPIs with this {kind}" in page
    tagged = re.search(r'<ul class="tagged-list">.*?</ul>', page, re.S).group(0)
    assert set(re.findall(r"/definitions/(DEF-\d+)", tagged)) == public
    assert 'class="auto"' not in tagged

    site.login(NOAH)
    tagged = re.search(r'<ul class="tagged-list">.*?</ul>', site.get(f"/vocabulary/{skos.local(concept)}"), re.S).group(0)
    assert set(re.findall(r"/definitions/(DEF-\d+)", tagged)) == expected


def test_unknown_concept_is_404(site):
    site.get("/vocabulary/NoSuchConcept", status=404)


def test_tree_comes_from_the_ttl(seed_db, tmp_path):
    vocab = tmp_path / "vocab.ttl"
    vocab.write_text(skos.VOCAB.read_text(encoding="utf-8") + """
kv:ShrinkageTest a skos:Concept ;
    skos:inScheme kv:CategoryScheme ;
    skos:prefLabel "Shrinkage Test"@en ;
    skos:altLabel "Stock Loss"@en ;
    skos:definition "A concept that only exists in this test's vocabulary."@en ;
    skos:broader kv:FinancialPerspective .
""", encoding="utf-8")
    g = Graph().parse(vocab, format="turtle")
    assert (skos.KV.ShrinkageTest, SKOS.prefLabel, None) in g
    site = Site(seed_db, tmp_path, VOCAB=str(vocab))
    page = site.get("/vocabulary/ShrinkageTest")
    assert "Shrinkage Test" in page and "Stock Loss" in page
    # In the tree, under Financial (its broader concept), highlighted, with Financial's branch open.
    financial = re.search(r'<details open>\s*<summary><a href="/vocabulary/FinancialPerspective">Financial</a></summary>'
                          r'.*?</ul>', page, re.S).group(0)
    assert '<a class="leaf" href="/vocabulary/ShrinkageTest" aria-current="page">Shrinkage Test</a>' in financial
    assert "Shrinkage Test" in site.get("/vocabulary?q=stock loss")
    # An app on the real TTL doesn't know it.
    (tmp_path / "other").mkdir()
    Site(seed_db, tmp_path / "other").get("/vocabulary/ShrinkageTest", status=404)


# ---- My Definitions restyle (W12, UC6) --------------------------------------------------------------------------

def test_katerina_my_definitions(site):
    owned = [i for i, d in DEFS.items() if d["owner_user_id"] == KATERINA]
    site.login(KATERINA)
    page = site.get("/my-definitions")
    assert f"All ({len(owned)})" in page and '<span class="page-icon">' in page
    assert 'href="/definitions/new"' in page and "Create New KPI" in page
    for key, label in (("draft", "Draft"), ("in_review", "Pending Review"), ("approved", "Approved")):
        assert f"{label} ({sum(DEFS[i]['status'] == key for i in owned)})" in page
    rejected = sum(DEFS[i]["status"] == "rejected" for i in owned)
    assert (f"Rejected ({rejected})" in page) == (rejected > 0)
    pending = site.get("/my-definitions?tab=in_review")
    shown = set(re.findall(r'class="kpi-cell" href="/definitions/(DEF-\d+)"', pending))
    assert shown == {i for i in owned if DEFS[i]["status"] == "in_review"}
    assert '<span class="status status-in_review">Pending Review</span>' in pending
    assert '<span class="status status-in_review">In review</span>' not in pending


def test_create_button_not_for_emma(site):
    site.login(EMMA)
    page = site.get("/my-definitions", status=403)
    assert "Create New KPI" not in page


# ---- Review Definition Detail (W13) -----------------------------------------------------------------------------

def test_noah_opens_any_division(site):
    site.login(NOAH)
    for i in IN_REVIEW:
        page = site.get(f"/review/{i}")
        assert "Review Definition – " in page and 'value="approved"' in page
    assert all(f'href="/review/{i}"' in site.get("/review") for i in IN_REVIEW)


@pytest.mark.parametrize("user_id", [EMMA, KATERINA, None])
def test_detail_forbidden(site, user_id):
    site.login(user_id)
    site.get("/review/DEF-0087", status=403)
    assert site.post("/review/DEF-0087", decision="approved").status_code == 403


def test_reviewer_role_only_commercial(site):
    site.login(DIMITRIS)
    site.get("/review/DEF-0087")
    other = next(i for i in IN_REVIEW if DEFS[i]["division_id"] != COM)
    site.get(f"/review/{other}", status=403)


def test_request_changes_needs_a_comment(site):
    before = site.one("SELECT count(*) FROM reviews")[0]
    site.login(NOAH)
    response = site.post("/review/DEF-0087", decision="changes_requested", comment="")
    assert response.status_code == 422
    page = response.get_data(as_text=True)
    assert "Nothing was saved." in page and 'id="comment-error"' in page
    assert site.one("SELECT count(*) FROM reviews")[0] == before
    assert site.one("SELECT status FROM definitions WHERE definition_id = 'DEF-0087'")[0] == "in_review"


def test_approve_from_detail(site):
    site.login(NOAH)
    response = site.post("/review/DEF-0087", decision="approved", comment="")
    assert response.status_code == 302 and response.headers["Location"].endswith("/review")
    assert "Approved" in site.get("/review")
    assert site.one("SELECT status FROM definitions WHERE definition_id = 'DEF-0087'")[0] == "approved"
    assert site.one("SELECT reviewer_user_id, decision FROM reviews WHERE definition_id = 'DEF-0087'"
                    " ORDER BY reviewed_at DESC, review_id DESC LIMIT 1") == (NOAH, "approved")


def test_no_one_decides_their_own(site):
    site.execute("UPDATE definitions SET owner_user_id = ? WHERE definition_id = 'DEF-0090'", NOAH)
    site.login(NOAH)
    page = site.get("/review/DEF-0090")
    assert 'value="approved"' not in page and "your own definition" in page
    assert site.post("/review/DEF-0090", decision="approved").status_code == 403


def test_decided_definition_is_read_only(site):
    site.login(NOAH)
    page = site.get("/review/DEF-0301")  # approved
    assert 'value="approved"' not in page and "read-only" in page
    before = site.one("SELECT count(*) FROM reviews")[0]
    site.post("/review/DEF-0301", decision="approved")
    assert site.one("SELECT count(*) FROM reviews")[0] == before


def test_contribute_and_review_end_to_end(site):
    """Katerina drafts and submits; Noah opens it from the queue and requests changes; Katerina sees the comment
    and the definition back under Draft."""
    site.login(KATERINA)
    response = site.post("/definitions/new", kpi_name="Turnover", division_id=COM, display_name="Net Turnover",
                         definition_text="Net sales after returns, excluding tax.", formula="sum(net_sales) - sum(returns)",
                         unit="EUR", grain="monthly", metric_type="simple", action="submit")
    new_id = response.headers["Location"].rsplit("/", 1)[-1]
    assert new_id in site.get("/my-definitions?tab=in_review")
    site.login(NOAH)
    assert f'href="/review/{new_id}"' in site.get("/review")
    site.post(f"/review/{new_id}", decision="changes_requested", comment="Say how returns are dated.")
    site.login(KATERINA)
    drafts = site.get("/my-definitions?tab=draft")
    assert new_id in drafts and "Say how returns are dated." in drafts
    assert new_id not in site.get("/my-definitions?tab=in_review")


def test_reviewer_sees_all_the_metadata_and_every_decision(site):
    """Dimitris (Reviewer, Commercial) checks the formula and every metadata field, then approves, requests changes
    or rejects (PRD §8 Reviewer goals)."""
    d = next(r for r in rows("definitions") if r["division_id"] == "DIV-002" and r["status"] == "in_review"
             and r["owner_user_id"] != DIMITRIS)
    site.login(DIMITRIS)
    page = site.get(f"/review/{d['definition_id']}")
    for label in ("Definition", "Formula", "Metric Type", "Unit", "Grain", "Data Source", "Tags"):
        assert f"<th>{label}</th>" in page
    assert d["grain"].capitalize() in page and d["metric_type"].capitalize() in page
    for decision in ("approved", "changes_requested", "rejected"):
        assert f'value="{decision}"' in page


def test_decisions_ask_for_confirmation_and_history_is_labelled(site):
    """UC10: each decision button asks before it is sent; the earlier decisions sit under "Review History"."""
    site.login(DIMITRIS)
    page = site.get("/review/DEF-0087")
    for decision in ("approved", "changes_requested", "rejected"):
        assert re.search(rf'value="{decision}"[^>]*onclick="return confirm\(', page)
    site.post("/review/DEF-0087", decision="changes_requested", comment="State whether stock is at cost or retail.")
    page = site.get("/review/DEF-0087")
    assert "<h3>Review History</h3>" in page and "State whether stock is at cost or retail." in page
