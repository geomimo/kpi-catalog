"""Suggestions in the definition editor (task M8, PRD §6), with the fake encoder instead of the model."""

import re
import shutil

import numpy as np
import pytest
from test_tagger import fake_encode

from kpi_catalog import cli, db
from kpi_catalog.ml import suggest, tagger
from kpi_catalog.web import create_app

KATERINA, NOAH, ANNA = "USR-007", "USR-053", "USR-009"
DRAFT = "DEF-0310"  # Katerina's Stock Turn Ratio
IN_REVIEW_COM = "DEF-0087"  # Commercial, in review


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    path = tmp_path_factory.mktemp("suggest") / "catalog.sqlite"
    cli.build(path, encode=fake_encode)
    return path


@pytest.fixture
def con(built):
    con = db.connect(built)
    yield con
    con.close()


def form_of(con, definition_id, **overrides):
    r = con.execute("SELECT display_name, definition_text, formula, unit FROM definitions WHERE definition_id = ?",
                    (definition_id,)).fetchone()
    return {**dict(r), **overrides}


def all_ids(con):
    return {r[0] for r in con.execute("SELECT definition_id FROM definitions")}


def run(con, built, form, allowed=None, encoder=lambda: fake_encode):
    return suggest.suggest(con, form, built.with_name("embeddings.npy"), all_ids(con) if allowed is None else allowed,
                           encoder)


def test_an_empty_form_encodes_nothing(con, built):
    def boom():
        raise AssertionError("the model must not be loaded")
    assert run(con, built, {}, encoder=boom) == {"tags": [], "similar": [], "measure_type": None, "unavailable": False}


def test_measure_type_comes_from_the_unit(con, built):
    assert run(con, built, {"unit": "EUR"})["measure_type"]["label"] == "Monetary Amount"
    assert run(con, built, {"unit": "nonsense"})["measure_type"] is None


def test_the_same_text_gets_the_batch_tags(con, built):
    """Like for like: a seed definition's text gets the tags the batch gave that definition."""
    batch = {r[0] for r in con.execute("SELECT tag_id FROM definition_tags WHERE source = 'ml' AND definition_id = ?",
                                       ("DEF-0301",))}
    assert {t["tag_id"] for t in run(con, built, form_of(con, "DEF-0301"))["tags"]} == batch


def test_the_same_text_finds_the_definition_unless_it_is_being_edited(con, built):
    form = form_of(con, "DEF-0301")
    top = run(con, built, form)["similar"][0]
    assert (top["definition_id"], top["kpi_slug"], top["score"]) == ("DEF-0301", "turnover", pytest.approx(1.0))
    assert "DEF-0301" not in {s["definition_id"] for s in run(con, built, {**form, "definition_id": "DEF-0301"})["similar"]}


def test_a_definition_the_user_may_not_see_is_never_suggested(con, built):
    form = form_of(con, IN_REVIEW_COM)
    assert run(con, built, form)["similar"][0]["definition_id"] == IN_REVIEW_COM
    hidden = run(con, built, form, allowed=all_ids(con) - {IN_REVIEW_COM})["similar"]
    assert IN_REVIEW_COM not in {s["definition_id"] for s in hidden}


def test_only_approved_and_in_review_definitions_are_listed(con):
    ids = sorted(all_ids(con))
    vectors = np.ones((len(ids), 1))
    status = dict(con.execute("SELECT definition_id, status FROM definitions").fetchall())
    order = [i for s in ("draft", "rejected", "deprecated", "in_review", "approved") for i in ids if status[i] == s]
    found = suggest.similar_definitions(con, order, vectors, np.ones(1), set(ids))
    assert len(found) == suggest.MAX_SIMILAR
    assert {status[s["definition_id"]] for s in found} <= set(suggest.LISTED)


def test_weak_matches_are_left_out(con):
    assert suggest.similar_definitions(con, ["DEF-0301"], np.array([[suggest.TAU_SIMILAR - 0.01]]), np.ones(1),
                                       {"DEF-0301"}) == []


def test_kpi_name_stands_in_for_an_empty_display_name(con, built):
    """The editor saves the KPI's name then, so it is also what gets encoded."""
    form = form_of(con, "DEF-0301")
    assert run(con, built, {**form, "display_name": "", "kpi_name": "Turnover"})["similar"][0]["score"] \
        == pytest.approx(1.0)


def test_without_embeddings_or_model_the_editor_still_works(con, built, tmp_path):
    form = {"definition_text": "Lost stock.", "unit": "%"}
    no_ml = suggest.suggest(con, form, tmp_path / "embeddings.npy", set())
    assert no_ml["unavailable"] and no_ml["tags"] == [] and no_ml["measure_type"]

    def offline():
        raise OSError("model not found")
    assert run(con, built, form, encoder=offline)["unavailable"]


# ---- In the editor ----------------------------------------------------------------------------------------------

@pytest.fixture
def site(built, tmp_path):
    for f in built.parent.iterdir():
        shutil.copy(f, tmp_path / f.name)
    path = tmp_path / "catalog.sqlite"
    client = create_app({"DATABASE": str(path), "TESTING": True}).test_client()

    def login(user_id):
        with client.session_transaction() as s:
            s["user_id"] = user_id
    return path, client, login


def panel(response):
    return response.get_data(as_text=True).split("Suggestions (ML)")[1]


def snapshot(path):
    con = db.connect(path)
    try:
        return [tuple(r) for t in ("definitions", "definition_tags", "kpis") for r in con.execute(f"SELECT * FROM {t}")]
    finally:
        con.close()


def test_check_suggestions_shows_them_and_saves_nothing(site, con):
    path, client, login = site
    login(KATERINA)
    before = snapshot(path)
    form = form_of(con, "DEF-0301", action="suggest")  # otherwise incomplete: no KPI, grain or metric type
    response = client.post("/definitions/new", data=form)
    assert response.status_code == 200 and snapshot(path) == before
    page = response.get_data(as_text=True)
    assert "Nothing was saved" not in page and form["definition_text"] in page
    assert "A similar KPI may already exist" in panel(response) and "/definitions/DEF-0301" in panel(response)
    assert "Monetary Amount" in panel(response)


def test_suggested_tags_can_be_ticked_once(site, con):
    _, client, login = site
    login(KATERINA)
    response = client.post("/definitions/new", data=form_of(con, "DEF-0301", action="suggest"))
    tag_id = re.search(r'name="tag_id" value="(TAG-\w+)"', panel(response)).group(1)
    assert response.get_data(as_text=True).count(f'value="{tag_id}"') == 1  # not in the Add Tag menu as well
    again = client.post("/definitions/new", data={**form_of(con, "DEF-0301", action="suggest"), "tag_id": tag_id})
    assert again.get_data(as_text=True).count(f'value="{tag_id}"') == 1 and "added" in panel(again)


def test_opening_a_draft_shows_suggestions_without_itself(site):
    _, client, login = site
    login(KATERINA)
    response = client.get(f"/definitions/{DRAFT}/edit")
    assert "Suggested tags" in panel(response) and f'href="/definitions/{DRAFT}"' not in panel(response).split("form-actions")[0]


def test_the_list_follows_the_visibility_rule(site, con):
    _, client, login = site
    form = form_of(con, IN_REVIEW_COM, action="suggest")
    link = f'href="/definitions/{IN_REVIEW_COM}"'
    login(KATERINA)
    assert link in panel(client.post("/definitions/new", data=form))
    outsider = con.execute(
        "SELECT ur.user_id FROM user_roles ur JOIN roles r USING (role_id) WHERE r.name IN ('Contributor', 'Curator')"
        " AND ur.user_id NOT IN (SELECT user_id FROM user_roles ur2 JOIN divisions v USING (division_id)"
        "                         WHERE v.name = 'Commercial')"
        " AND ur.user_id NOT IN (SELECT ur3.user_id FROM user_roles ur3 JOIN roles r3 USING (role_id)"
        "                         WHERE r3.name = 'Admin') ORDER BY 1").fetchone()[0]
    login(outsider)
    assert link not in panel(client.post("/definitions/new", data=form))


def test_the_model_text_is_the_batch_text(con, built, monkeypatch):
    seen = []

    def spy(texts):
        seen.extend(texts)
        return fake_encode(texts)
    run(con, built, form_of(con, "DEF-0301"), encoder=lambda: spy)
    d = con.execute("SELECT * FROM definitions WHERE definition_id = 'DEF-0301'").fetchone()
    assert seen[0] == tagger.definition_input(d)
