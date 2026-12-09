"""W14 community tags (PRD §9 F14) and W16 promotion and merging (F15).

Expected values come from the seed CSVs. Every test works on its own copy of the database.
"""

import csv
import re
import shutil

import pytest

from kpi_catalog import db
from kpi_catalog.vocab import export, glossary, skos
from kpi_catalog.web import create_app
from kpigen.paths import SEED

EMMA, ANNA, KATERINA, NOAH = "USR-005", "USR-009", "USR-007", "USR-053"


def rows(table):
    with (SEED / f"{table}.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


DEFS = {d["definition_id"]: d for d in rows("definitions")}
KPIS = {k["kpi_id"]: k for k in rows("kpis")}
TAGS = {t["label"]: t["tag_id"] for t in rows("tags") if t["kind"] == "community"}


def tagged_with(tag_id):
    return {r["definition_id"] for r in rows("definition_tags") if r["tag_id"] == tag_id}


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

    def all(self, sql, *args):
        con = db.connect(self.path)
        try:
            return [tuple(r) for r in con.execute(sql, args)]
        finally:
            con.close()

    def one(self, sql, *args):
        found = self.all(sql, *args)
        return found[0] if found else None


@pytest.fixture
def site(seed_db, tmp_path):
    return Site(seed_db, tmp_path)


# ---- Adding tags (W14) ----------------------------------------------------------------------------------------

def test_anonymous_cannot_add(site):
    assert "Add Tag" not in site.get("/definitions/DEF-0301")
    assert "Add Tag" not in site.get("/kpis/turnover")
    assert site.post("/definitions/DEF-0301/tags", {"label": "sneaky"}).status_code == 403
    assert site.one("SELECT count(*) FROM tags WHERE label = 'sneaky'") == (0,)


def test_any_logged_in_user_adds_a_tag(site):
    site.login(EMMA)  # an Observer: tag.add_community only
    assert "Add Tag" in site.get("/definitions/DEF-0301")
    response = site.post("/definitions/DEF-0301/tags", {"label": "  #monthly close "})
    assert response.status_code == 302 and response.headers["Location"].endswith("/definitions/DEF-0301")
    tag = site.one("SELECT tag_id, created_by FROM tags WHERE kind = 'community' AND label = 'monthly close'")
    assert tag and tag[1] == EMMA and re.fullmatch(r"TAG-\d{3}", tag[0])
    assert site.one("SELECT source, status, tagged_by FROM definition_tags WHERE definition_id = 'DEF-0301' AND tag_id = ?",
                    tag[0]) == ("user", None, EMMA)
    assert "#monthly close" in site.get("/definitions/DEF-0301")
    assert "#monthly close" in site.get("/kpis/turnover")
    assert site.one("SELECT count(*) FROM definitions_fts WHERE tag_labels MATCH '\"monthly close\"'") == (1,)


def test_existing_label_is_reused_and_duplicates_refused(site):
    label = "board-pack"
    already = tagged_with(TAGS[label])
    target = next(i for i, d in sorted(DEFS.items()) if d["status"] == "approved" and i not in already)
    site.login(ANNA)
    site.post(f"/definitions/{target}/tags", {"label": label})
    assert site.one("SELECT count(*) FROM tags WHERE kind = 'community' AND label = ?", label) == (1,)
    assert site.one("SELECT tag_id FROM definition_tags WHERE definition_id = ? AND tag_id = ?", target, TAGS[label])
    before = site.one("SELECT count(*) FROM definition_tags")
    response = site.post(f"/definitions/{target}/tags", {"label": label})
    assert "already has the tag" in site.get(response.headers["Location"])
    assert site.one("SELECT count(*) FROM definition_tags") == before


def test_cannot_tag_what_you_cannot_see_or_with_a_bad_label(site):
    draft = next(i for i, d in DEFS.items() if d["status"] == "draft" and d["division_id"] != "DIV-001")
    site.login(EMMA)
    before = site.one("SELECT count(*) FROM tags")
    assert site.post(f"/definitions/{draft}/tags", {"label": "peek"}).status_code == 404
    for bad in ("", "x" * 41, "<script>"):
        site.post("/definitions/DEF-0301/tags", {"label": bad})
    assert site.one("SELECT count(*) FROM tags") == before


def test_kpi_page_form_picks_the_definition(site):
    site.login(KATERINA)
    page = site.get("/kpis/turnover")
    assert re.search(r'<form class="add-tag-menu" method="post" action="/tags/add">', page)
    site.post("/tags/add", {"definition_id": "DEF-0302", "label": "weekly-ops", "next": "/kpis/turnover"})
    assert site.one("SELECT count(*) FROM definition_tags dt JOIN tags t USING (tag_id)"
                    " WHERE t.label = 'weekly-ops' AND dt.definition_id = 'DEF-0302'") == (1,)


def test_browse_has_no_tag_cloud_but_keeps_the_filter(site):
    """The tag cloud went (5 Dec): curators have the Community Tags page; browse keeps the community-tag filter."""
    page = site.get("/kpis")
    assert "tag-cloud" not in page
    assert '<option value="board-pack"' in page and "#board-pack" in page


# ---- Merging and promoting (W16) --------------------------------------------------------------------------------

def test_only_managers_see_and_use_the_controls(site):
    tag = TAGS["northstar"]
    slug = next(KPIS[DEFS[i]["kpi_id"]]["slug"] for i in sorted(tagged_with(tag)) if DEFS[i]["status"] == "approved")
    for user in (None, EMMA, ANNA):
        site.login(user)
        assert 'class="chip-action"' not in site.get(f"/kpis/{slug}")
        assert site.post(f"/tags/{tag}/merge", {"into": TAGS["north-star"]}).status_code == 403
        assert site.post(f"/tags/{tag}/promote", {"target": "concept", "concept": "Revenue"}).status_code == 403
    site.login(NOAH)
    assert f"manage_tag={tag}" in site.get(f"/kpis/{slug}")
    assert "Manage #northstar" in site.get(f"/kpis/{slug}?manage_tag={tag}")


def test_curator_manages_tags_used_in_their_division(site):
    """Katerina (Curator, Commercial) merges and promotes tags used in Commercial, even when other divisions use
    them too; a tag used only outside Commercial stays out of her reach."""
    divisions = {}
    for r in rows("definition_tags"):
        if r["tag_id"] in TAGS.values():
            divisions.setdefault(r["tag_id"], set()).add(DEFS[r["definition_id"]]["division_id"])
    shared = sorted(t for t, ds in divisions.items() if "DIV-002" in ds and len(ds) > 1)
    outside = [t for t, ds in divisions.items() if "DIV-002" not in ds]
    assert len(shared) >= 2 and outside
    site.login(KATERINA)
    assert site.post(f"/tags/{outside[0]}/merge", {"into": shared[0]}).status_code == 403
    slug = next(KPIS[DEFS[i]["kpi_id"]]["slug"] for i in sorted(tagged_with(shared[0]))
                if DEFS[i]["status"] == "approved" and DEFS[i]["division_id"] == "DIV-002")
    assert f"manage_tag={shared[0]}" in site.get(f"/kpis/{slug}")
    assert site.post(f"/tags/{shared[0]}/merge", {"into": shared[1]}).status_code == 302
    assert site.one("SELECT count(*) FROM tags WHERE tag_id = ?", shared[0])[0] == 0
    assert site.post(f"/tags/{shared[1]}/promote", {"target": "concept", "concept": "Revenue"}).status_code == 302
    assert site.one("SELECT count(*) FROM tags WHERE tag_id = ?", shared[1])[0] == 0


def test_noah_merges_the_north_star_variants_and_promotes_it(site):
    """W16's "Done when": merge `northstar` and `North Star` into `north-star`, promote it, and the export has it."""
    star, variants = TAGS["north-star"], [TAGS["northstar"], TAGS["North Star"]]
    expected = tagged_with(star) | tagged_with(variants[0]) | tagged_with(variants[1])
    site.login(NOAH)
    for v in variants:
        site.post(f"/tags/{v}/merge", {"into": star, "next": "/kpis"})
    assert {r[0] for r in site.all("SELECT definition_id FROM definition_tags WHERE tag_id = ?", star)} == expected
    assert site.one("SELECT count(*) FROM tags WHERE tag_id IN (?, ?)", *variants) == (0,)

    response = site.post(f"/tags/{star}/promote", {"target": "concept", "concept": "Engagement", "next": "/kpis"})
    assert response.status_code == 302 and "Promoted #north-star" in site.get(response.headers["Location"])
    assert site.one("SELECT kind, action, value, edited_by FROM vocab_label_edits WHERE concept_uri = ?",
                    str(skos.KV.Engagement)) == ("alt_label", "add", "north-star", NOAH)
    assert site.one("SELECT count(*) FROM tags WHERE tag_id = ?", star) == (0,)
    moved = {r[0] for r in site.all("SELECT definition_id FROM definition_tags WHERE tag_id = 'TAG-Engagement'"
                                    " AND status = 'accepted'")}
    assert expected <= moved
    assert "north-star" in site.get("/vocabulary/Engagement")
    con = db.connect(site.path)
    assert '"north-star"@en' in export.turtle(con)
    con.close()


def test_promote_as_a_kpi_synonym(site):
    tag = TAGS["board-pack"]
    defs = tagged_with(tag)
    slug = KPIS[DEFS[sorted(defs)[0]]["kpi_id"]]["slug"]
    site.login(NOAH)
    site.post(f"/tags/{tag}/promote", {"target": "kpi", "kpi_slug": slug, "next": f"/kpis/{slug}"})
    con = db.connect(site.path)
    index = glossary.label_index(glossary.combined(con))
    con.close()
    assert any(m.uri == str(glossary.kpi_concept(slug)) and m.alt for m in index["board-pack"])
    assert site.one("SELECT count(*) FROM definition_tags WHERE tag_id = ?", tag) == (0,)  # no official tag for a KPI


def test_promote_to_a_new_concept(site):
    tag = TAGS["profitability"]
    defs = tagged_with(tag)
    site.login(NOAH)
    refused = site.post(f"/tags/{tag}/promote", {"target": "new", "facet": "category", "pref_label": "Profitability",
                                                 "broader": "FinancialPerspective", "definition": "", "next": "/kpis"})
    assert "Not promoted" in site.get(refused.headers["Location"])
    assert site.one("SELECT count(*) FROM vocab_concepts") == (0,)
    site.post(f"/tags/{tag}/promote", {"target": "new", "facet": "category", "pref_label": "Profitability",
                                       "broader": "FinancialPerspective", "next": "/kpis",
                                       "definition": "Measures of profit and margin left after costs."})
    assert site.one("SELECT pref_label, broader_uri FROM vocab_concepts") == ("Profitability",
                                                                              str(skos.KV.FinancialPerspective))
    official = site.one("SELECT tag_id FROM tags WHERE kind = 'official' AND label = 'Profitability'")[0]
    assert {r[0] for r in site.all("SELECT definition_id FROM definition_tags WHERE tag_id = ?", official)} == defs
    assert "Profitability" in site.get("/vocabulary/FinancialPerspective")


def test_manage_panel_links_the_export(site):
    tag = TAGS["north-star"]
    slug = KPIS[DEFS[sorted(tagged_with(tag))[0]]["kpi_id"]]["slug"]
    site.login(NOAH)
    panel = site.get(f"/kpis/{slug}?manage_tag={tag}")
    with site.client.application.test_request_context():
        from flask import url_for
        assert f'href="{url_for("download_vocabulary")}"' in panel


def test_merge_targets_are_alphabetical(site):
    tag = TAGS["north-star"]
    slug = KPIS[DEFS[sorted(tagged_with(tag))[0]]["kpi_id"]]["slug"]
    site.login(NOAH)
    panel = site.get(f"/kpis/{slug}?manage_tag={tag}")
    select = re.search(r'<select name="into".*?</select>', panel, re.S).group(0)
    labels = re.findall(r'<option value="[^"]+">#(.*?) \(\d+\)</option>', select)
    assert sorted(labels, key=str.casefold) == labels == sorted(set(TAGS) - {"north-star"}, key=str.casefold)


def test_community_tags_page(site):
    """UC7: the Curator lists the tags she may manage, most used first, spots spelling variants and opens the
    Merge or promote panel. Logged-in users without tag.manage get a read-only list; anonymous visitors get 403."""
    site.login(None)
    assert site.client.get("/curate/community-tags").status_code == 403
    for user in (EMMA, ANNA):
        site.login(user)
        page = site.get("/curate/community-tags")
        assert 'href="/kpis?tag=board-pack"' in page
        for curator_only in ("Validate ML Tags", "Spelled alike", "likely merges", "Merge or promote", "manage_tag="):
            assert curator_only not in page, (user, curator_only)
    site.login(KATERINA)
    page = site.get("/curate/community-tags")
    labels = re.findall(r'<td><a class="chip chip-outline" href="[^"]*">#([^<]+)</a></td>', page)
    assert labels and "Merge or promote" in page and "Validate ML Tags" in page
    counts = [int(c) for c in re.findall(r"</a></td>\s*<td>(\d+)</td>", page)]
    assert counts == sorted(counts, reverse=True)
    if "northstar" in labels and "north-star" in labels:
        assert "likely merges" in page
    href = re.search(r'href="(/kpis/[^"]+manage_tag=[^"#]+)', page).group(1).replace("&amp;", "&")
    assert "Manage #" in site.get(href)
    site.login(NOAH)
    assert len(re.findall("Merge or promote", site.get("/curate/community-tags"))) >= len(labels)

