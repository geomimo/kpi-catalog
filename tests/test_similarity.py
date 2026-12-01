"""Similarity flags (task M7, PRD §6), on hand-made vectors: no model is loaded."""

import numpy as np
import pytest

from kpi_catalog.ml import similarity
from kpigen.paths import SEED
from kpigen.validate import load_seed

HIGH, LOW = 0.74, 0.74
PRODUCT_REVENUE, TOTAL_SALES = "DEF-0006", "DEF-0080"  # the seeded synonym pair (quality log Q2)
TURNOVER_FIN, TURNOVER_COM = "DEF-0301", "DEF-0302"
CAPEX_COM, CAPEX_OPS = "DEF-0050", "DEF-0049"  # no formulas, different divisions
ATOPU_FIN = "DEF-0307"  # composed_of TURNOVER_FIN


@pytest.fixture
def con():
    return load_seed(SEED)


def pair(cos):
    """Two unit vectors with this cosine."""
    return np.array([[1.0, 0.0], [cos, np.sqrt(1 - cos**2)]])


def found(con, a, b, cos):
    return [(f["type"], f["a"], f["b"]) for f in similarity.find_flags(con, [a, b], pair(cos), HIGH, LOW)]


def stored(con):
    return con.execute("SELECT type, a_definition_id, b_definition_id, status FROM similarity_flags"
                       " ORDER BY flag_id").fetchall()


def test_synonym_needs_high_similarity(con):
    assert found(con, PRODUCT_REVENUE, TOTAL_SALES, 0.80) == [("possible_synonym", PRODUCT_REVENUE, TOTAL_SALES)]
    assert found(con, PRODUCT_REVENUE, TOTAL_SALES, 0.70) == []


def test_lineage_pairs_are_not_synonyms(con):
    assert found(con, TURNOVER_FIN, ATOPU_FIN, 0.95) == []


def test_related_pairs_can_be_synonyms(con):
    assert found(con, "DEF-0081", "DEF-0082", 0.80) == [("possible_synonym", "DEF-0081", "DEF-0082")]


def test_divergence_by_similarity(con):
    assert found(con, CAPEX_OPS, CAPEX_COM, 0.50) == [("definitions_diverge", CAPEX_OPS, CAPEX_COM)]
    assert found(con, CAPEX_OPS, CAPEX_COM, 0.80) == []


def test_divergence_by_formula(con):
    assert found(con, TURNOVER_FIN, TURNOVER_COM, 0.95) == [("definitions_diverge", TURNOVER_FIN, TURNOVER_COM)]
    con.execute("UPDATE definitions SET formula = 'sum(x)' WHERE definition_id IN (?, ?)", (TURNOVER_FIN, TURNOVER_COM))
    assert found(con, TURNOVER_FIN, TURNOVER_COM, 0.95) == []


def test_formulas_differ_ignores_case_spacing_and_missing():
    assert similarity.formulas_differ("a / b", "a / c")
    assert not similarity.formulas_differ("A / b", "a/B")
    assert not similarity.formulas_differ("a / b", None)
    assert not similarity.formulas_differ("", "a / b")


@pytest.mark.parametrize("status", ["draft", "in_review", "rejected"])
def test_only_approved_definitions_are_flagged(con, status):
    """A flag shows on the KPI page, so it must not reveal an unpublished definition (PRD §4.5)."""
    con.execute("UPDATE definitions SET status = ? WHERE definition_id IN (?, ?)", (status, TOTAL_SALES, TURNOVER_COM))
    assert found(con, PRODUCT_REVENUE, TOTAL_SALES, 0.95) == []
    assert found(con, TURNOVER_FIN, TURNOVER_COM, 0.10) == []


def test_same_division_never_diverges(con):
    con.execute("UPDATE definitions SET division_id = (SELECT division_id FROM definitions WHERE definition_id = ?)"
                " WHERE definition_id = ?", (CAPEX_OPS, CAPEX_COM))
    assert found(con, CAPEX_OPS, CAPEX_COM, 0.10) == []


def test_one_flag_per_kpi_pair_keeps_the_most_similar(con):
    ids = [PRODUCT_REVENUE, "DEF-0059", "DEF-0060"]  # 59 and 60 are both Sales Revenue, Commercial
    vectors = np.array([[1.0, 0.0], *pair(0.80)[1:], *pair(0.90)[1:]])
    flags = similarity.find_flags(con, ids, vectors, HIGH, LOW)
    assert [(f["a"], f["b"], f["score"]) for f in flags] == [(PRODUCT_REVENUE, "DEF-0060", 0.9)]


def test_rerun_replaces_open_flags(con):
    ids = [PRODUCT_REVENUE, TOTAL_SALES]
    assert len(similarity.flag_similar(con, ids, pair(0.9))) == 1
    assert len(similarity.flag_similar(con, ids, pair(0.9))) == 1
    assert len(stored(con)) == 1
    assert similarity.flag_similar(con, ids, pair(0.1)) == [] and stored(con) == []


def test_rerun_keeps_resolved_flags_and_does_not_raise_them_again(con):
    ids = [PRODUCT_REVENUE, "DEF-0059", "DEF-0060"]
    similarity.flag_similar(con, ids, np.array([[1.0, 0.0], *pair(0.90)[1:], *pair(0.80)[1:]]))
    con.execute("UPDATE similarity_flags SET status = 'related', resolved_by = 'USR-053',"
                " resolved_at = '2026-12-01T00:00:00Z'")
    # now the other Sales Revenue definition is closer: still the same pair of KPIs
    assert similarity.flag_similar(con, ids, np.array([[1.0, 0.0], *pair(0.80)[1:], *pair(0.90)[1:]])) == []
    assert stored(con) == [("possible_synonym", PRODUCT_REVENUE, "DEF-0059", "related")]


def test_unit_flags_are_left_alone(con):
    con.execute("INSERT INTO similarity_flags (flag_id, type, a_definition_id, score, status)"
                " VALUES ('FLAG-UNIT-DEF-0007', 'unit_mismatch', 'DEF-0007', 1.0, 'open')")
    similarity.flag_similar(con, [PRODUCT_REVENUE, TOTAL_SALES], pair(0.1))
    assert stored(con) == [("unit_mismatch", "DEF-0007", None, "open")]
