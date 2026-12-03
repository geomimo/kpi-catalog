"""W11 Edit KPI Definition (restyle, tags, admin in-place edits with an audit trail) and W21 Vocabulary Management.

Expected values come from the seed CSVs and the TTL. Every test works on its own copy of the database.
"""

import csv
import hashlib
import json
import re
import shutil

import pytest

from kpi_catalog import db
from kpi_catalog.vocab import glossary, skos
from kpi_catalog.web import create_app
from kpigen.paths import SEED

EMMA, ANNA, KATERINA, DIMITRIS, NOAH = "USR-005", "USR-009", "USR-007", "USR-008", "USR-053"
FIN, COM = "DIV-001", "DIV-002"


def rows(table):
    with (SEED / f"{table}.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


DEFS = {d["definition_id"]: d for d in rows("definitions")}
KATERINA_DRAFT = next(i for i, d in DEFS.items() if d["owner_user_id"] == KATERINA and d["status"] == "draft")
KATERINA_IN_REVIEW = next(i for i, d in DEFS.items() if d["owner_user_id"] == KATERINA and d["status"] == "in_review")
ANNA_IN_REVIEW = next(i for i, d in DEFS.items() if d["owner_user_id"] == ANNA and d["status"] == "in_review")
FIN_APPROVED = "DEF-0301"
DEPRECATED = next(i for i, d in DEFS.items() if d["status"] == "deprecated")


class Site:
    def __init__(self, seed_db, tmp_path):
        self.path = tmp_path / "catalog.sqlite"
        shutil.copy(seed_db, self.path)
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

    def post(self, path, data):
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
def site(seed_db, tmp_path):
    return Site(seed_db, tmp_path)


def form_of(site, definition_id, **overrides):
    """The definition's current values as a form, as the edit page would post them."""
    d = DEFS[definition_id]
    kpi = next(k for k in rows("kpis") if k["kpi_id"] == d["kpi_id"])
    values = {"kpi_name": kpi["name"], "division_id": d["division_id"], "display_name": d["display_name"],
              "definition_text": d["definition_text"], "formula": d["formula"], "unit": d["unit"],
              "grain": d["grain"], "metric_type": d["metric_type"], "source_table": d["source_table"],
              "source_column": d["source_column"], "action": "draft"}
    values["tag_id"] = [r[0] for r in site.all(
        "SELECT dt.tag_id FROM definition_tags dt JOIN tags t USING (tag_id) WHERE dt.definition_id = ?"
        " AND t.kind = 'official' AND dt.status <> 'rejected'", definition_id)]
    values.update(overrides)
    return values


def tag_row(site, definition_id, tag_id):
    return site.one("SELECT source, status, tagged_by FROM definition_tags WHERE definition_id = ? AND tag_id = ?",
                    definition_id, tag_id)


# ---- Edit KPI Definition (W11) -------------------------------------------------------------------------------------

def test_katerina_edits_her_draft_and_adds_a_curator_tag(site):
    site.login(KATERINA)
    page = site.get(f"/definitions/{KATERINA_DRAFT}/edit")
    assert "Edit KPI Definition" in page and "Change Summary" in page
    assert f'href="/definitions/{KATERINA_DRAFT}"' in page  # back link and Cancel
    response = site.post(f"/definitions/{KATERINA_DRAFT}/edit",
                         form_of(site, KATERINA_DRAFT, definition_text="Revised by Katerina.", tag_id=["TAG-Revenue"]))
    assert response.status_code == 302
    assert site.one("SELECT definition_text, status FROM definitions WHERE definition_id = ?", KATERINA_DRAFT) == \
        ("Revised by Katerina.", "draft")
    assert tag_row(site, KATERINA_DRAFT, "TAG-Revenue") == ("curator", "accepted", KATERINA)


def test_non_curator_tag_waits_for_validation(site):
    site.login(ANNA)
    response = site.post("/definitions/new", {
        "kpi_name": "Turnover", "division_id": COM, "definition_text": "Net sales.", "formula": "sum(net)",
        "unit": "EUR", "grain": "monthly", "metric_type": "simple", "action": "draft", "tag_id": ["TAG-Revenue"]})
    new_id = response.headers["Location"].rsplit("/", 1)[-1]
    assert tag_row(site, new_id, "TAG-Revenue") == ("user", "auto", ANNA)
    site.login(KATERINA)
    queue = site.get("/curate/tags")
    assert f'href="/definitions/{new_id}"' in queue


def test_only_official_tags_can_be_chosen(site):
    site.login(KATERINA)
    page = site.get(f"/definitions/{KATERINA_DRAFT}/edit")
    picker = re.search(r'<div class="chips removable" id="tags">.*?</details>', page, re.S).group(0)
    offered = set(re.findall(r'name="tag_id" value="([^"]+)"', picker))
    official = {r[0] for r in site.all("SELECT tag_id FROM tags WHERE kind = 'official'")}
    assert offered == official
    labels = set(re.findall(r'name="tag_id" value="[^"]+"(?: checked)?> ([^<]+?)(?: <span|</label>)', picker))
    assert labels and not labels & {v["name"] for v in rows("divisions")}  # no division can be a tag
    community = site.one("SELECT tag_id FROM tags WHERE kind = 'community'")[0]
    response = site.post(f"/definitions/{KATERINA_DRAFT}/edit", form_of(site, KATERINA_DRAFT, tag_id=[community]))
    assert response.status_code == 422 and 'id="tags-error"' in response.get_data(as_text=True)
    response = site.post(f"/definitions/{KATERINA_DRAFT}/edit", form_of(site, KATERINA_DRAFT, tag_id=["TAG-CommercialDivision"]))
    assert response.status_code == 422


def test_removing_an_ml_tag_rejects_it(site):
    site.execute("INSERT INTO definition_tags (definition_id, tag_id, source, confidence, status, tagged_at)"
                 " VALUES (?, 'TAG-Cost', 'ml', 0.6, 'auto', '2026-11-22T00:00:00Z')", KATERINA_DRAFT)
    site.login(KATERINA)
    assert '<span class="auto">auto</span>' in site.get(f"/definitions/{KATERINA_DRAFT}/edit")
    site.post(f"/definitions/{KATERINA_DRAFT}/edit", form_of(site, KATERINA_DRAFT, tag_id=[]))
    assert tag_row(site, KATERINA_DRAFT, "TAG-Cost") == ("ml", "rejected", None)


def test_cancel_saves_nothing(site):
    before = site.one("SELECT * FROM definitions WHERE definition_id = ?", KATERINA_DRAFT)
    site.login(KATERINA)
    page = site.get(f"/definitions/{KATERINA_DRAFT}/edit")
    cancel = re.search(r'<a class="button" href="([^"]+)">Cancel</a>', page).group(1)
    assert cancel == f"/definitions/{KATERINA_DRAFT}"
    site.get(cancel)
    assert site.one("SELECT * FROM definitions WHERE definition_id = ?", KATERINA_DRAFT) == before


def test_sent_back_draft_shows_the_comment_and_locks_the_division(site):
    site.login(NOAH)
    site.post(f"/review/{ANNA_IN_REVIEW}", {"decision": "changes_requested", "comment": "Say how returns are dated."})
    site.login(ANNA)
    page = site.get(f"/definitions/{ANNA_IN_REVIEW}/edit")
    summary = re.search(r'<div class="sent-back">.*?</div>', page, re.S).group(0)
    assert "Say how returns are dated." in summary and "Noah Garcia" in summary
    assert 'id="division_id" value=' in page and "disabled" in page  # division fixed after submission
    site.post(f"/definitions/{ANNA_IN_REVIEW}/edit",
              form_of(site, ANNA_IN_REVIEW, division_id=FIN, definition_text="Now says it.", action="submit"))
    assert site.one("SELECT division_id, status FROM definitions WHERE definition_id = ?", ANNA_IN_REVIEW) == \
        (DEFS[ANNA_IN_REVIEW]["division_id"], "in_review")


def test_approved_edit_refused_for_curator(site):
    site.login(KATERINA)
    approved = next(i for i, d in DEFS.items() if d["division_id"] == COM and d["status"] == "approved")
    site.get(f"/definitions/{approved}/edit", status=403)


def test_my_definitions_edit_buttons(site):
    site.login(KATERINA)
    page = site.get("/my-definitions")
    assert f'href="/definitions/{KATERINA_DRAFT}/edit"' in page
    assert f'href="/definitions/{KATERINA_IN_REVIEW}/edit"' not in page
    assert "In review: can&#39;t be edited until a decision is made." in page
    site.get(f"/definitions/{KATERINA_IN_REVIEW}/edit", status=403)
    assert f'href="/definitions/{KATERINA_DRAFT}/edit"' in site.get(f"/definitions/{KATERINA_DRAFT}")


def test_noah_edits_an_approved_definition_in_place(site):
    site.login(NOAH)
    page = site.get(f"/definitions/{FIN_APPROVED}")
    assert f'href="/definitions/{FIN_APPROVED}/edit"' in page
    edit = site.get(f"/definitions/{FIN_APPROVED}/edit")
    assert "You are editing a published definition." in edit and 'value="save"' in edit and 'value="submit"' not in edit
    response = site.post(f"/definitions/{FIN_APPROVED}/edit", form_of(site, FIN_APPROVED, unit="USD", action="save"))
    assert response.status_code == 302
    d = DEFS[FIN_APPROVED]
    assert site.one("SELECT status, owner_user_id, version, unit FROM definitions WHERE definition_id = ?", FIN_APPROVED) == \
        ("approved", d["owner_user_id"], int(d["version"]), "USD")
    edited_by, changed = site.one("SELECT edited_by, changed_fields FROM definition_edits WHERE definition_id = ?", FIN_APPROVED)
    assert edited_by == NOAH and json.loads(changed) == [{"field": "unit", "old": d["unit"], "new": "USD"}]
    history = site.get(f"/definitions/{FIN_APPROVED}?tab=history")
    assert f"Edited by Noah Garcia: unit {d['unit']} → USD" in history


def test_saving_without_changes_writes_no_audit_row(site):
    site.login(NOAH)
    site.post(f"/definitions/{FIN_APPROVED}/edit", form_of(site, FIN_APPROVED, action="save"))
    assert site.one("SELECT count(*) FROM definition_edits")[0] == 0


def test_noah_edit_button_on_review_page_and_deprecated_is_read_only(site):
    site.login(NOAH)
    assert f'href="/definitions/{ANNA_IN_REVIEW}/edit"' in site.get(f"/review/{ANNA_IN_REVIEW}")
    site.get(f"/definitions/{DEPRECATED}/edit", status=403)
    assert f'href="/definitions/{DEPRECATED}/edit"' not in site.get(f"/definitions/{DEPRECATED}")


def test_emma_never_sees_edit(site):
    site.login(EMMA)
    for path in (f"/definitions/{FIN_APPROVED}", f"/kpis/turnover"):
        assert "/edit" not in site.get(path)
    site.get(f"/definitions/{FIN_APPROVED}/edit", status=403)


# ---- Vocabulary Management (W21) ----------------------------------------------------------------------------------

@pytest.fixture
def ttl_hash():
    return hashlib.sha256(skos.VOCAB.read_bytes()).hexdigest()


@pytest.mark.parametrize("user_id,status", [(EMMA, 403), (ANNA, 403), (DIMITRIS, 403), (None, 403),
                                            (KATERINA, 200), (NOAH, 200)])
def test_manage_access(site, user_id, status):
    site.login(user_id)
    site.get("/vocabulary/manage", status=status)
    assert ('href="/vocabulary/manage"' in site.get("/vocabulary")) == (status == 200)


def concept_form(site, concept_id, **overrides):
    con = db.connect(site.path)
    g = skos.effective_vocab(con)
    con.close()
    from rdflib.namespace import SKOS as S
    uri = skos.KV[concept_id]
    broader = g.value(uri, S.broader)
    values = {"concept": concept_id, "pref_label": str(g.value(uri, S.prefLabel)),
              "definition": str(g.value(uri, S.definition)),
              "broader": skos.local(broader) if broader is not None else "",
              "keep_alt": [str(a) for a in g.objects(uri, S.altLabel)], "new_alt": ""}
    values.update(overrides)
    return values


def test_add_a_synonym(site, ttl_hash):
    site.login(KATERINA)
    response = site.post("/vocabulary/manage/concept", concept_form(site, "Revenue", new_alt="Takings"))
    assert response.status_code == 302
    page = site.get("/vocabulary?q=takings")
    assert re.search(r'<a href="/vocabulary/Revenue">Revenue</a>.*?synonym “Takings”', page, re.S)
    con = db.connect(site.path)
    index = glossary.label_index(glossary.combined(con))  # search expansion (W5) reads the same vocabulary
    con.close()
    assert any(m.uri == str(skos.KV.Revenue) for m in index["takings"])
    assert hashlib.sha256(skos.VOCAB.read_bytes()).hexdigest() == ttl_hash


def test_rename_shows_on_concept_page_and_tag_chips(site, ttl_hash):
    site.execute("INSERT INTO definition_tags (definition_id, tag_id, source, status, tagged_by, tagged_at)"
                 " VALUES ('DEF-0301', 'TAG-Revenue', 'curator', 'accepted', ?, '2026-11-22T00:00:00Z')", KATERINA)
    site.login(NOAH)
    site.post("/vocabulary/manage/concept", concept_form(site, "Revenue", pref_label="Sales Revenue"))
    assert '<h2 class="concept-title">Sales Revenue</h2>' in site.get("/vocabulary/Revenue")
    assert site.one("SELECT label FROM tags WHERE tag_id = 'TAG-Revenue'")[0] == "Sales Revenue"
    assert ">Sales Revenue</a>" in site.get("/kpis/turnover")
    assert hashlib.sha256(skos.VOCAB.read_bytes()).hexdigest() == ttl_hash


def test_search_follows_a_renamed_tag(site):
    """Renaming a concept renames its tags, and search (W5) must forget the old label."""
    site.execute("INSERT INTO definition_tags (definition_id, tag_id, source, status, tagged_by, tagged_at)"
                 " VALUES ('DEF-0301', 'TAG-Property', 'curator', 'accepted', ?, '2026-11-22T00:00:00Z')", KATERINA)
    con = db.connect(site.path)
    db.build_search_index(con)
    con.close()
    assert 'href="/definitions/DEF-0301"' in site.get("/kpis?q=property")
    site.login(NOAH)
    response = site.post("/vocabulary/manage/concept", concept_form(site, "Property", pref_label="Estates"))
    assert response.status_code == 302
    assert 'href="/definitions/DEF-0301"' not in site.get("/kpis?q=property")
    assert 'href="/definitions/DEF-0301"' in site.get("/kpis?q=estates")


def test_new_category_concept(site, ttl_hash):
    site.login(KATERINA)
    response = site.post("/vocabulary/manage/new", {"facet": "category", "pref_label": "Shrinkage",
                                                    "broader": "FinancialPerspective",
                                                    "definition": "Stock lost to damage, theft or errors.",
                                                    "new_alt": "Stock Loss"})
    assert response.status_code == 302 and response.headers["Location"].endswith("concept=Shrinkage")
    assert site.one("SELECT label, facet, concept_uri FROM tags WHERE tag_id = 'TAG-Shrinkage'") == \
        ("Shrinkage", "category", str(skos.KV.Shrinkage))
    assert 'href="/vocabulary/manage?tab=categories&amp;concept=Shrinkage"' in site.get("/vocabulary/manage")
    assert 'href="/vocabulary/Shrinkage"' in site.get("/vocabulary/FinancialPerspective")
    assert "Stock Loss" in site.get("/vocabulary/Shrinkage")
    assert 'value="TAG-Shrinkage"' in site.get(f"/definitions/{KATERINA_DRAFT}/edit")
    # Duplicate label in the same scheme is refused.
    again = site.post("/vocabulary/manage/new", {"facet": "category", "pref_label": "shrinkage", "definition": "x"})
    assert again.status_code == 422 and 'id="pref_label-error"' in again.get_data(as_text=True)
    assert hashlib.sha256(skos.VOCAB.read_bytes()).hexdigest() == ttl_hash


def test_delete_rules(site):
    site.login(NOAH)
    page = site.get("/vocabulary/manage?concept=Revenue")
    assert "Defined in the seed vocabulary" in page
    site.post("/vocabulary/manage/delete", {"concept": "Revenue"})
    assert site.one("SELECT count(*) FROM tags WHERE tag_id = 'TAG-Revenue'")[0] == 1
    site.post("/vocabulary/manage/new", {"facet": "category", "pref_label": "Shrinkage", "broader": "FinancialPerspective",
                                         "definition": "Stock lost."})
    site.execute("INSERT INTO definition_tags (definition_id, tag_id, source, status, tagged_by, tagged_at)"
                 " VALUES ('DEF-0301', 'TAG-Shrinkage', 'curator', 'accepted', ?, '2026-11-22T00:00:00Z')", NOAH)
    assert "Used by 1 definition" in site.get("/vocabulary/manage?concept=Shrinkage")
    site.post("/vocabulary/manage/delete", {"concept": "Shrinkage"})
    assert site.one("SELECT count(*) FROM vocab_concepts")[0] == 1
    site.execute("DELETE FROM definition_tags WHERE tag_id = 'TAG-Shrinkage'")
    site.post("/vocabulary/manage/delete", {"concept": "Shrinkage"})
    assert site.one("SELECT count(*) FROM vocab_concepts")[0] == 0
    assert site.one("SELECT count(*) FROM tags WHERE tag_id = 'TAG-Shrinkage'")[0] == 0
    site.get("/vocabulary/Shrinkage", status=404)


def test_broader_cycle_refused(site):
    site.login(NOAH)
    before = site.one("SELECT count(*) FROM vocab_label_edits")[0]
    response = site.post("/vocabulary/manage/concept", concept_form(site, "FinancialPerspective", broader="Revenue"))
    assert response.status_code == 422 and "cycle" in response.get_data(as_text=True)
    assert site.one("SELECT count(*) FROM vocab_label_edits")[0] == before


def test_synonym_cant_be_the_preferred_label(site):
    site.login(NOAH)
    response = site.post("/vocabulary/manage/concept", concept_form(site, "Cost", new_alt="cost"))
    assert response.status_code == 422 and 'id="synonyms-error"' in response.get_data(as_text=True)


def test_synonyms_tab_homonyms_and_remove(site):
    site.login(KATERINA)
    site.post("/vocabulary/manage/concept", concept_form(site, "Cost", new_alt="Sales"))  # Revenue has "Sales" too
    page = site.get("/vocabulary/manage?tab=synonyms")
    assert "Homonyms" in page and "“Sales” is a synonym of" in page
    assert "Katerina Okafor" in page  # added by
    site.post("/vocabulary/manage/synonym/remove", {"concept": "Cost", "synonym": "Sales"})
    assert "Homonyms" not in site.get("/vocabulary/manage?tab=synonyms")


def test_relationships(site, ttl_hash):
    site.login(NOAH)
    site.post("/vocabulary/manage/related", {"action": "add", "a": "Cost", "b": "SupplyChain"})
    assert 'href="/vocabulary/SupplyChain"' in site.get("/vocabulary/Cost")
    # Related and broader stay apart: Revenue is narrower than Financial.
    site.post("/vocabulary/manage/related", {"action": "add", "a": "Revenue", "b": "FinancialPerspective"})
    assert site.one("SELECT count(*) FROM vocab_label_edits WHERE kind = 'related'")[0] == 1
    site.post("/vocabulary/manage/related", {"action": "remove", "a": "Cost", "b": "SupplyChain"})
    rel = re.search(r"<dt>Related</dt>.*?</dd>", site.get("/vocabulary/Cost"), re.S)
    assert rel is None or "SupplyChain" not in rel.group(0)
    assert hashlib.sha256(skos.VOCAB.read_bytes()).hexdigest() == ttl_hash


def test_details_tab(site):
    site.login(KATERINA)
    page = site.get("/vocabulary/manage?tab=details")
    assert skos.VOCAB.name in page and "kpi-catalog build" in page and "kpi-catalog export" in page
