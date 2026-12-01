"""Checks on the ML evaluation helpers (task M5, PRD §6)."""

import pytest
from test_tagger import fake_encode

from kpi_catalog.ml import evaluate, gold, similarity
from kpi_catalog.vocab import skos
from kpigen.inputs import read_csv
from kpigen.paths import SEED
from kpigen.validate import load_seed


@pytest.fixture(scope="module")
def rules():
    return evaluate.keyword_rules(skos.themes(skos.load_vocab()))


def test_keyword_rules_use_vocabulary_labels(rules):
    assert evaluate.keyword_predict("Total sales in the period.", rules, "Cost") == "Revenue"  # altLabel "Sales"
    assert evaluate.keyword_predict("Number of widgets.", rules, "Cost") == "Cost"  # no hit: the fallback
    assert evaluate.keyword_predict("Salesforce licences.", rules, "Cost") == "Cost"  # whole words only


def test_keyword_ties_go_to_the_earliest_hit(rules):
    assert evaluate.keyword_predict("Tax on sales.", rules, "Cost") == "Tax"


def test_accuracy_and_macro_f1():
    acc, f1 = evaluate.accuracy_f1(["a", "a", "b", "b"], ["a", "a", "a", "b"])
    assert acc == 0.75
    assert f1 == pytest.approx((0.8 + 2 / 3) / 2)


def test_set_scores():
    s = evaluate.set_scores([{"a"}, {"a", "b"}], [{"a", "c"}, {"a"}])
    assert (s["precision"], s["recall"], s["exact"], s["second"]) == (2 / 3, 2 / 3, 0.0, 1)


# ---- Similarity flags (M9) ---------------------------------------------------------------------------------------

REAL_A, REAL_B, DRAFTED = "DEF-0006", "DEF-0080", "DEF-0301"


@pytest.fixture(scope="module")
def definitions():
    con = load_seed(SEED)
    yield gold.seed_definitions(con)
    con.close()


def flag(a, b, type="possible_synonym"):
    return {"type": type, "a": a, "b": b, "score": 0.8, "low_similarity": False}


def test_flag_sheet_is_blank_and_leaves_out_scores_and_drafted_text(definitions):
    rows = gold.flag_rows([flag(REAL_A, REAL_B), flag(DRAFTED, REAL_A)], definitions)
    assert [r["flag_id"] for r in rows] == [similarity.flag_id("possible_synonym", REAL_A, REAL_B)]
    assert set(rows[0]) == set(gold.FLAG_FIELDS) and "score" not in rows[0]
    assert rows[0]["verdict"] == rows[0]["note"] == ""


def test_committed_flag_sheet_fits_the_seed(definitions):
    """Texts as in the seed, and real source text only."""
    rows = read_csv(gold.GOLD / gold.FLAG_SHEET)
    assert len(rows) == 16 == len({r["flag_id"] for r in rows})
    for r in rows:
        a, b = (f"DEF-{p}" for p in r["flag_id"].split("DEF-")[1:])
        for side, i in (("a", a.rstrip("-")), ("b", b)):
            assert definitions[i]["origin"] in gold.SCORED_ORIGINS
            assert r[f"definition_text_{side}"] == definitions[i]["definition_text"]
    gold.flag_verdicts()  # raises on an unknown verdict


def test_flag_verdicts(tmp_path, definitions):
    assert gold.flag_verdicts(tmp_path) == {}
    rows = gold.flag_rows([flag(REAL_A, REAL_B), flag("DEF-0041", "DEF-0050", "definitions_diverge")], definitions)
    rows[0]["verdict"] = " Same "
    gold.write_csv(tmp_path / gold.FLAG_SHEET, gold.FLAG_FIELDS, rows)
    assert gold.flag_verdicts(tmp_path) == {rows[0]["flag_id"]: "same"}  # blank rows aren't judged
    rows[1]["verdict"] = "same"  # an answer for the other flag type
    gold.write_csv(tmp_path / gold.FLAG_SHEET, gold.FLAG_FIELDS, rows)
    with pytest.raises(ValueError, match="conflict, wording"):
        gold.flag_verdicts(tmp_path)


def test_flag_sheet_is_never_overwritten(tmp_path):
    (tmp_path / gold.FLAG_SHEET).write_text("mine", encoding="utf-8")
    gold.prepare_flags(fake_encode, tmp_path)
    assert (tmp_path / gold.FLAG_SHEET).read_text(encoding="utf-8") == "mine"


def test_precision_counts_verdicts():
    flags = [{"type": "possible_synonym", "id": i} for i in "abc"]
    p = evaluate.precision(flags, {"a": "same", "b": "related", "zzz": "same"})["possible_synonym"]
    assert (p["flags"], p["judged"], p["counts"]) == (3, 2, {"same": 1, "related": 1, "unrelated": 0})


def test_string_baselines(definitions):
    a, b = definitions[REAL_A], definitions[REAL_B]
    assert evaluate.name_match(a, a) == evaluate.word_match(a, a) == 1.0
    assert 0 < evaluate.word_match(a, b) < 1 and evaluate.word_match(a, b) == evaluate.word_match(b, a)


def test_rank():
    scores = {frozenset("ab"): 0.9, frozenset("cd"): 0.5, frozenset("ef"): 0.7}
    assert [evaluate.rank(scores, p) for p in ("ab", "fe", "cd")] == [1, 2, 3]


def test_whole_report_renders():
    """With the fake encoder: every section is there, and unjudged flags aren't given a precision."""
    r = evaluate.evaluate(fake_encode)
    r["sim"]["precision"] = {t: {"flags": 2, "judged": 1, "counts": dict.fromkeys(v, 0)} for t, v in gold.VERDICTS.items()}
    text = evaluate.render(r)
    for heading in ("## T1 theme", "## Similarity flags", "### String matching", "### Precision of the flags", "## Settings"):
        assert heading in text
    assert text.count("**not judged yet** (1 of 2)") == 2
    r["sim"]["precision"]["possible_synonym"] = {"flags": 4, "judged": 4,
                                                 "counts": {"same": 1, "related": 2, "unrelated": 1}}
    text = evaluate.render(r)
    assert "1 of 4 are same (25.0%); 3 of 4 (75.0%) are at least related" in text
