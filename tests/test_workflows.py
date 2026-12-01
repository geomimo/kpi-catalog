"""W13 review queue (UC7), W15 ML tag validation (UC7), W17 governance dashboard (UC8).

The database is built with `kpi-catalog build` and the tagger tests' fake encoder, so every live definition has
ML tags ("auto") and embeddings exist. The fake vectors are random, so the Operating Expenses unit flag that the
real model raises is inserted exactly as the build writes it. Each test works on its own copy.
"""

import csv
import re
import shutil

import pytest
from test_tagger import fake_encode

from kpi_catalog import cli, db
from kpi_catalog.ml import tagger
from kpi_catalog.web import create_app
from kpigen.paths import SEED

EMMA, ANNA, KATERINA, DIMITRIS, NOAH = "USR-005", "USR-009", "USR-007", "USR-008", "USR-053"
FIN, COM = "DIV-001", "DIV-002"
OPEX = "DEF-0007"  # Operating Expenses (Finance), recorded in "score": the seeded unit error


def rows(table):
    with (SEED / f"{table}.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


DEFS = {d["definition_id"]: d for d in rows("definitions")}
KPIS = {k["kpi_id"]: k for k in rows("kpis")}
IN_REVIEW = {i for i, d in DEFS.items() if d["status"] == "in_review"}


@pytest.fixture(scope="session")
def tagged_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("tagged") / "catalog.sqlite"
    cli.build(path, encode=fake_encode)
    con = db.connect(path)
    with con:
        # M7's flags depend on the (fake) encoder; the tests insert the ones they need
        con.execute("DELETE FROM similarity_flags WHERE type <> 'unit_mismatch'")
        con.execute("INSERT OR IGNORE INTO similarity_flags (flag_id, type, a_definition_id, b_definition_id, score,"
                    " status) VALUES (?, 'unit_mismatch', ?, NULL, 1.0, 'open')", (tagger.unit_flag_id(OPEX), OPEX))
    con.close()
    return path


class Site:
    """A private copy of the tagged database with a client and a way to set the session user."""

    def __init__(self, src, tmp_path):
        self.path = tmp_path / "catalog.sqlite"
        for f in src.parent.iterdir():
            shutil.copy(f, tmp_path / f.name)  # database + embeddings
        self.client = create_app({"DATABASE": str(self.path), "TESTING": True}).test_client()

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

    def all(self, sql, *args):
        con = db.connect(self.path)
        try:
            return [tuple(r) for r in con.execute(sql, args)]
        finally:
            con.close()

    def execute(self, sql, *args):
        con = db.connect(self.path)
        with con:
            con.execute(sql, args)
        con.close()


@pytest.fixture
def site(tagged_db, tmp_path):
    return Site(tagged_db, tmp_path)


def queue_ids(page):
    body = re.search(r"<tbody>.*?</tbody>", page, re.S)
    return set(re.findall(r'href="/review/(DEF-\d+)"', body.group(0))) if body else set()


# ---- Review queue (W13, UC7) ----------------------------------------------------------------------------------

def test_noah_sees_every_division(site):
    site.login(NOAH)
    assert queue_ids(site.get("/review")) == IN_REVIEW


@pytest.mark.parametrize("user_id", [KATERINA, EMMA, ANNA, None])
def test_review_forbidden_without_approve(site, user_id):
    site.login(user_id)
    site.get("/review", status=403)
    assert site.post("/review/decide", definition_id="DEF-0087", decision="approved").status_code == 403


def test_reviewer_sees_only_own_division(site):
    site.login(DIMITRIS)
    assert queue_ids(site.get("/review")) == {i for i in IN_REVIEW if DEFS[i]["division_id"] == COM}
    other = next(i for i in IN_REVIEW if DEFS[i]["division_id"] != COM)
    assert site.post("/review/decide", definition_id=other, decision="approved").status_code == 403
    assert site.one("SELECT status FROM definitions WHERE definition_id = ?", other)[0] == "in_review"


def test_nobody_decides_their_own_definition(site):
    # Give Dimitris (Reviewer, Commercial; holds a role there, so may own) a Commercial definition in review.
    site.execute("UPDATE definitions SET owner_user_id = ? WHERE definition_id = 'DEF-0090'", DIMITRIS)
    site.login(DIMITRIS)
    panel = site.get("/review/DEF-0090")
    assert 'value="changes_requested"' not in panel and "your own definition" in panel
    assert site.post("/review/decide", definition_id="DEF-0090", decision="approved").status_code == 403
    assert site.one("SELECT count(*) FROM reviews WHERE definition_id = 'DEF-0090' AND reviewer_user_id = ?",
                    DIMITRIS)[0] == 0


@pytest.mark.parametrize("decision", ["changes_requested", "rejected"])
def test_comment_required(site, decision):
    site.login(NOAH)
    before = site.one("SELECT count(*) FROM reviews")[0]
    response = site.post("/review/decide", definition_id="DEF-0087", decision=decision, comment="  ")
    assert response.status_code == 302
    assert "comment" in site.get(response.headers["Location"]).lower()
    assert site.one("SELECT count(*) FROM reviews")[0] == before
    assert site.one("SELECT status FROM definitions WHERE definition_id = 'DEF-0087'")[0] == "in_review"


def test_approve(site):
    site.login(EMMA)
    site.get("/definitions/DEF-0087", status=404)  # in review: Emma can't see it yet
    site.login(NOAH)
    response = site.post("/review/decide", definition_id="DEF-0087", decision="approved", comment="Clear and complete.")
    assert response.status_code == 302 and "Approved" in site.get(response.headers["Location"])
    assert site.one("SELECT status FROM definitions WHERE definition_id = 'DEF-0087'")[0] == "approved"
    assert site.one("SELECT reviewer_user_id, decision, comment FROM reviews WHERE definition_id = 'DEF-0087'"
                    " ORDER BY reviewed_at DESC, review_id DESC LIMIT 1") == (NOAH, "approved", "Clear and complete.")
    assert "Noah Garcia" in site.get("/definitions/DEF-0087?tab=history")
    site.login(EMMA)
    site.get("/definitions/DEF-0087")


def test_request_changes_goes_back_to_draft_with_the_comment(site):
    site.login(NOAH)
    site.post("/review/decide", definition_id="DEF-0087", decision="changes_requested",
              comment="Say whether returns are netted off.")
    assert site.one("SELECT status FROM definitions WHERE definition_id = 'DEF-0087'")[0] == "draft"
    site.login(ANNA)  # the owner
    mine = site.get("/my-definitions?tab=draft")
    assert "Say whether returns are netted off." in mine and "/definitions/DEF-0087/edit" in mine


def test_reject_and_bulk_approve(site):
    site.login(NOAH)
    site.post("/review/decide", definition_id="DEF-0090", decision="rejected", comment="Duplicate of Sales Revenue.")
    assert site.one("SELECT status FROM definitions WHERE definition_id = 'DEF-0090'")[0] == "rejected"
    # Bulk: approve two at once; a second decision on a decided definition changes nothing.
    response = site.client.post("/review/decide", data={"definition_id": ["DEF-0028", "DEF-0058"], "decision": "approved"})
    assert response.status_code == 302
    assert site.all("SELECT status FROM definitions WHERE definition_id IN ('DEF-0028', 'DEF-0058')") == [("approved",), ("approved",)]
    assert site.client.post("/review/decide", data={"definition_id": ["DEF-0028", "DEF-0033"],
                                                   "decision": "rejected", "comment": "x"}).status_code == 400
    before = site.one("SELECT count(*) FROM reviews")[0]
    site.post("/review/decide", definition_id="DEF-0090", decision="approved")
    assert site.one("SELECT count(*) FROM reviews")[0] == before
    assert "Rejected" in site.get("/review?status=rejected")


# ---- Tag validation (W15, UC7) ----------------------------------------------------------------------------------

def tag_rows(page):
    body = re.search(r"<tbody>.*?</tbody>", page, re.S)
    return re.findall(r'<td><a href="/definitions/(DEF-\d+)">', body.group(0)) if body else []


def auto_tags(site, definition_id):
    return site.all("SELECT tag_id FROM definition_tags WHERE definition_id = ? AND source = 'ml' AND status = 'auto'",
                    definition_id)


def test_curator_sees_only_own_division(site):
    site.login(KATERINA)
    page = site.get("/curate/tags?tab=all")
    ids = tag_rows(page)
    assert ids and {DEFS[i]["division_id"] for i in ids} == {COM}
    fin_def = next(i for i, d in DEFS.items() if d["division_id"] == FIN and d["status"] == "approved")
    assert site.post("/curate/tags/accept", definition_id=fin_def).status_code == 403
    assert site.post("/curate/tags/save", definition_id=fin_def, tag_id="TAG-Revenue").status_code == 403
    site.login(NOAH)
    assert {DEFS[i]["division_id"] for i in tag_rows(site.get("/curate/tags?tab=all"))} > {COM}


@pytest.mark.parametrize("user_id", [EMMA, ANNA, DIMITRIS, None])
def test_tag_queue_forbidden_without_tag_manage(site, user_id):
    site.login(user_id)
    site.get("/curate/tags", status=403)


def test_pending_lowest_confidence_first(site):
    site.login(NOAH)
    ids = tag_rows(site.get("/curate/tags"))
    lows = [site.one("SELECT min(confidence) FROM definition_tags WHERE definition_id = ? AND source = 'ml'"
                     " AND status = 'auto'", i)[0] for i in ids]
    assert lows == sorted(lows)


def test_accept_all(site):
    definition_id = next(i for i, d in DEFS.items() if d["division_id"] == COM and d["status"] == "approved")
    assert auto_tags(site, definition_id)
    site.login(KATERINA)
    site.post("/curate/tags/accept", definition_id=definition_id)
    assert auto_tags(site, definition_id) == []
    page = site.get(f"/definitions/{definition_id}")
    assert '<span class="auto">auto</span>' not in page


def test_save_panel_accepts_rejects_and_adds(site):
    definition_id = "DEF-0301"  # Turnover, Finance
    ml = [r[0] for r in site.all("SELECT tag_id FROM definition_tags WHERE definition_id = ? AND source = 'ml'",
                                 definition_id)]
    keep, drop = ml[0], ml[1:]
    official = {r[0] for r in site.all("SELECT tag_id FROM tags WHERE kind = 'official'")}
    new = sorted(official - set(ml))[0]
    site.login(NOAH)
    panel = site.get(f"/curate/tags?id={definition_id}")
    offered = set(re.findall(r'name="tag_id" value="([^"]+)"', panel))
    assert offered == official  # official vocabulary tags only, no community tags
    site.client.post("/curate/tags/save", data={"definition_id": definition_id, "tag_id": [keep, new]})
    got = dict((r[0], r[1:]) for r in site.all(
        "SELECT tag_id, source, status, tagged_by FROM definition_tags dt JOIN tags t USING (tag_id)"
        " WHERE definition_id = ? AND t.kind = 'official'", definition_id))
    assert got[keep] == ("ml", "accepted", None)
    assert all(got[t][1] == "rejected" for t in drop)
    assert got[new] == ("curator", "accepted", NOAH)
    # The KPI page shows kept and new tags, without "auto", and hides the rejected ones.
    labels = dict(site.all("SELECT tag_id, label FROM tags"))
    page = site.get("/kpis/turnover")
    categories = re.search(r'<div class="tag-group">\s*<h3>(Categories|Business line)</h3>.*?<div class="tag-group">\s*<h3>Synonyms',
                           page, re.S).group(0)
    shown = set(re.findall(r'<a class="chip" href="[^"]*"[^>]*>([^<]+?)(?: <span|</a>)', categories))
    turnover_others = site.all("SELECT DISTINCT t.label FROM definition_tags dt JOIN tags t USING (tag_id)"
                               " JOIN definitions d USING (definition_id) WHERE d.kpi_id = ? AND d.definition_id <> ?"
                               " AND t.kind = 'official' AND dt.status <> 'rejected'", DEFS[definition_id]["kpi_id"], definition_id)
    hidden = {labels[t] for t in drop} - {r[0] for r in turnover_others}
    assert labels[keep] in shown and labels[new] in shown
    assert not hidden & shown


def test_save_rejects_non_official_tags(site):
    community = site.one("SELECT tag_id FROM tags WHERE kind = 'community'")[0]
    site.login(NOAH)
    assert site.post("/curate/tags/save", definition_id="DEF-0301", tag_id=community).status_code == 400


# ---- Governance (W17, UC8) ------------------------------------------------------------------------------------

@pytest.mark.parametrize("user_id", [EMMA, KATERINA, DIMITRIS, ANNA, None])
def test_governance_only_for_admin(site, user_id):
    site.login(user_id)
    site.get("/governance/flags", status=403)
    assert site.post("/governance/flags/resolve", flag_id=tagger.unit_flag_id(OPEX), option="unit_ok").status_code == 403


def test_inconsistencies_list_operating_expenses(site):
    site.login(NOAH)
    page = site.get("/governance/flags?tab=inconsistencies")
    assert "Operating Expenses" in page and "Recorded <strong>score</strong>" in page
    assert "No open conflicts" in site.get("/governance/flags?tab=conflicts")
    panel = site.get(f"/governance/flags?tab=inconsistencies&flag={tagger.unit_flag_id(OPEX)}")
    assert "Resolve Inconsistency" in panel and 'value="fix_unit"' in panel


def test_fix_unit(site):
    site.login(NOAH)
    response = site.post("/governance/flags/resolve", flag_id=tagger.unit_flag_id(OPEX), option="fix_unit", unit="EUR",
                         comment="Operating expenses are money.")
    assert response.status_code == 302
    assert site.one("SELECT unit FROM definitions WHERE definition_id = ?", OPEX)[0] == "EUR"
    assert site.one("SELECT status, resolved_by, resolution_comment FROM similarity_flags WHERE flag_id = ?",
                    tagger.unit_flag_id(OPEX)) == ("fixed", NOAH, "Operating expenses are money.")
    assert site.one("SELECT resolved_at FROM similarity_flags WHERE flag_id = ?", tagger.unit_flag_id(OPEX))[0]
    resolved = site.get("/governance/flags?tab=inconsistencies&show=resolved")
    assert "Operating Expenses" in resolved and "Fixed" in resolved
    # A resolved flag can't be resolved again.
    site.post("/governance/flags/resolve", flag_id=tagger.unit_flag_id(OPEX), option="unit_ok")
    assert site.one("SELECT status FROM similarity_flags WHERE flag_id = ?", tagger.unit_flag_id(OPEX))[0] == "fixed"


def test_resolving_a_conflict_removes_the_banner(site):
    site.execute("INSERT INTO similarity_flags (flag_id, type, a_definition_id, b_definition_id, score, status)"
                 " VALUES ('FLAG-TEST-1', 'definitions_diverge', 'DEF-0301', 'DEF-0302', 0.41, 'open')")
    site.login(NOAH)
    assert "Divisions define this KPI differently" in site.get("/kpis/turnover")
    conflicts = site.get("/governance/flags?tab=conflicts")
    assert "Finance" in conflicts and "Commercial" in conflicts and "Conflicts (1)" in conflicts
    site.post("/governance/flags/resolve", flag_id="FLAG-TEST-1", option="keep_both")
    assert site.one("SELECT status FROM similarity_flags WHERE flag_id = 'FLAG-TEST-1'")[0] == "dismissed"
    assert "Divisions define this KPI differently" not in site.get("/kpis/turnover")


@pytest.mark.parametrize("option,status", [("merge", "merged"), ("related", "related"), ("not_duplicate", "dismissed")])
def test_duplicate_options(site, option, status):
    site.execute("INSERT INTO similarity_flags (flag_id, type, a_definition_id, b_definition_id, score, status)"
                 " VALUES ('FLAG-TEST-2', 'possible_synonym', 'DEF-0023', 'DEF-0024', 0.93, 'open')")
    site.login(NOAH)
    assert "Possible duplicate" in site.get("/governance/flags?tab=duplicates")
    site.post("/governance/flags/resolve", flag_id="FLAG-TEST-2", option=option)
    assert site.one("SELECT status FROM similarity_flags WHERE flag_id = 'FLAG-TEST-2'")[0] == status
    # An option that belongs to another flag type is refused.
    site.execute("UPDATE similarity_flags SET status = 'open', resolved_at = NULL, resolved_by = NULL WHERE flag_id = 'FLAG-TEST-2'")
    site.post("/governance/flags/resolve", flag_id="FLAG-TEST-2", option="fix_unit", unit="EUR")
    assert site.one("SELECT status FROM similarity_flags WHERE flag_id = 'FLAG-TEST-2'")[0] == "open"


def test_ml_tag_summary(site):
    site.login(NOAH)
    page = site.get("/governance/flags?tab=tags")
    assert "ML tags by division" in page and 'href="/curate/tags"' in page
