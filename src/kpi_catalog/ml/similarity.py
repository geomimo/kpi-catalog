"""Similarity flags (PRD §6, task M7): `possible_synonym` and `definitions_diverge` rows in `similarity_flags`.

Both compare the definition embeddings the tagger saved, and look at **approved** definitions only: a flag shows up
as a warning on the KPI page, so it must not reveal an unpublished definition (PRD §4.5), and new submissions get
their own "a similar KPI exists" check (M8).

- `possible_synonym`: definitions of different KPIs, similarity of at least `TAU_HIGH`. Pairs linked by lineage
  (composed_of, subset_of, cumulative_of) are known to be different measures and are skipped; `related_to` pairs
  aren't, because being related doesn't rule out being the same. One flag per pair of KPIs: the most similar pair.
- `definitions_diverge`: definitions of the same KPI in different divisions, similarity below `TAU_LOW` **or** two
  stated formulas that differ. Embeddings capture what a text is about, so definitions that differ in one decisive
  detail (ATOPU, Active Users) score as high as harmless rewordings; the formulas tell them apart. One flag per KPI
  and pair of divisions: the least similar pair that qualifies.

The score is always the cosine similarity. A rerun replaces the open flags and keeps the resolved ones, and doesn't
raise a KPI pair (or KPI and division pair) again once the Admin has resolved it.
"""

import sqlite3
from collections.abc import Sequence
from itertools import combinations

import numpy as np

TAU_HIGH = 0.74  # possible_synonym; chosen on the seeded cases (PRD §14 Q3)
TAU_LOW = 0.74  # definitions_diverge; chosen on the seeded cases (PRD §14 Q3)
PREFIX = {"possible_synonym": "FLAG-SYN", "definitions_diverge": "FLAG-DIV"}


def formulas_differ(a: str | None, b: str | None) -> bool:
    """True if both formulas are given and differ in more than case and spacing."""
    a, b = ("".join((f or "").lower().split()) for f in (a, b))
    return bool(a and b and a != b)


def flag_id(flag_type: str, a: str, b: str) -> str:
    return f"{PREFIX[flag_type]}-{a}-{b}"


def _group(flag_type: str, a, b) -> tuple:
    """What gets one flag: a pair of KPIs, or a KPI and a pair of divisions."""
    if flag_type == "possible_synonym":
        return flag_type, *sorted((a["kpi_id"], b["kpi_id"]))
    return flag_type, a["kpi_id"], *sorted((a["division_id"], b["division_id"]))


def find_flags(con: sqlite3.Connection, ids: Sequence[str], vectors: np.ndarray,
               tau_high: float = TAU_HIGH, tau_low: float = TAU_LOW) -> list[dict]:
    """The flags the approved definitions deserve, before looking at what is already in the database."""
    cur = con.cursor()
    cur.row_factory = sqlite3.Row  # on a cursor, so the caller's connection is left as it was
    defs = {r["definition_id"]: r for r in cur.execute(
        "SELECT definition_id, kpi_id, division_id, formula FROM definitions WHERE status = 'approved'")}
    lineage = {frozenset(r) for r in con.execute(
        "SELECT from_definition_id, to_definition_id FROM kpi_relationships WHERE relationship_type <> 'related_to'")}
    sims = vectors @ vectors.T
    best = {}
    for x, y in combinations(sorted((i for i in range(len(ids)) if ids[i] in defs), key=lambda i: ids[i]), 2):
        a, b, score = defs[ids[x]], defs[ids[y]], float(sims[x, y])
        if a["kpi_id"] != b["kpi_id"]:
            if score < tau_high or frozenset((ids[x], ids[y])) in lineage:
                continue
            flag_type, rank = "possible_synonym", -score
        elif a["division_id"] != b["division_id"]:
            if score >= tau_low and not formulas_differ(a["formula"], b["formula"]):
                continue
            flag_type, rank = "definitions_diverge", score
        else:
            continue
        key = _group(flag_type, a, b)
        if key not in best or rank < best[key][0]:
            best[key] = (rank, {"type": flag_type, "a": ids[x], "b": ids[y], "score": round(score, 4),
                                "low_similarity": score < tau_low})
    return sorted((f for _, f in best.values()), key=lambda f: (f["type"], f["a"], f["b"]))


def flag_similar(con: sqlite3.Connection, ids: Sequence[str], vectors: np.ndarray,
                 tau_high: float = TAU_HIGH, tau_low: float = TAU_LOW) -> list[dict]:
    """Replace the open synonym and divergence flags; returns the ones that are now open."""
    cur = con.cursor()
    cur.row_factory = sqlite3.Row
    defs = {r["definition_id"]: r for r in cur.execute("SELECT definition_id, kpi_id, division_id FROM definitions")}
    resolved = {_group(r["type"], defs[r["a_definition_id"]], defs[r["b_definition_id"]]) for r in cur.execute(
        "SELECT type, a_definition_id, b_definition_id FROM similarity_flags"
        " WHERE type <> 'unit_mismatch' AND status <> 'open'")}
    found = [f for f in find_flags(con, ids, vectors, tau_high, tau_low)
             if _group(f["type"], defs[f["a"]], defs[f["b"]]) not in resolved]
    con.execute("DELETE FROM similarity_flags WHERE type <> 'unit_mismatch' AND status = 'open'")
    con.executemany("INSERT INTO similarity_flags (flag_id, type, a_definition_id, b_definition_id, score, status,"
                    " resolved_by, resolved_at) VALUES (?, ?, ?, ?, ?, 'open', NULL, NULL)",
                    [(flag_id(f["type"], f["a"], f["b"]), f["type"], f["a"], f["b"], f["score"]) for f in found])
    con.commit()
    return found
