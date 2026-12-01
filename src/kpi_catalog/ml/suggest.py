"""Suggestions for the definition editor (PRD §6, F10, task M8).

The editor passes the form as it stands. The text encoded is the one the batch tagger encodes for seed definitions
(`tagger.definition_input`: display name, definition text, formula), so a new submission is compared with the
saved embeddings like for like. Only the new text is encoded at runtime; the concepts are encoded once per process
and the model is loaded on first use.

`similar` is a ranked list to check, not a verdict: the closest definition is almost always the right KPI when
there is one, but no similarity cutoff tells a duplicate from a neighbour (PRD §6).
"""

import logging
import sqlite3
from collections.abc import Callable, Collection, Mapping, Sequence
from functools import cache, lru_cache
from pathlib import Path

import numpy as np

from kpi_catalog.ml import tagger
from kpi_catalog.vocab import skos

TAU_SIMILAR = 0.50  # below this a definition isn't listed as similar (PRD §14 Q3)
MAX_SIMILAR = 5
LISTED = ("approved", "in_review")  # "already exists": not drafts, rejected or deprecated definitions

log = logging.getLogger(__name__)


@cache
def _model() -> tagger.Encoder:
    return tagger.sentence_encoder()


def get_encoder() -> tagger.Encoder:
    """The encoder for new texts (tests replace this function, so they never load the model)."""
    return _model()


@lru_cache(maxsize=8)
def _concept_vectors(encode: tagger.Encoder, texts: tuple[str, ...]) -> np.ndarray:
    return encode(texts)


def suggest_tags(con: sqlite3.Connection, g, encode: tagger.Encoder, vector: np.ndarray) -> list[dict]:
    """Theme (one, rarely two) and business line, chosen exactly as the batch tagger chooses them."""
    tags = {r[0]: (r[1], r[2]) for r in con.execute("SELECT concept_uri, tag_id, label FROM tags WHERE kind = 'official'")}
    out = []
    for facet, cands, k in (("category", skos.themes(g), tagger.MAX_THEMES), ("business_line", skos.business_lines(g), 1)):
        scores = _concept_vectors(encode, tuple(tagger.concept_input(c) for c in cands)) @ vector
        for i in tagger.pick(scores, k, tagger.TAU_MIN):
            if cands[i].uri in tags:
                tag_id, label = tags[cands[i].uri]
                out.append({"tag_id": tag_id, "label": label, "facet": facet, "concept_uri": cands[i].uri,
                            "confidence": round(float(scores[i]), 4)})
    return out


def similar_definitions(con: sqlite3.Connection, ids: Sequence[str], vectors: np.ndarray, vector: np.ndarray,
                        allowed: Collection[str], exclude: str | None = None) -> list[dict]:
    """The closest approved or in-review definitions among `allowed`, best first."""
    info = {r[0]: r for r in con.execute(
        "SELECT d.definition_id, d.display_name, k.slug, k.name, v.name FROM definitions d"
        " JOIN kpis k ON k.kpi_id = d.kpi_id JOIN divisions v ON v.division_id = d.division_id"
        f" WHERE d.status IN ({', '.join('?' * len(LISTED))})", LISTED)}
    scores = vectors @ vector
    out = []
    for i in np.argsort(-scores, kind="stable"):
        if scores[i] < TAU_SIMILAR or len(out) == MAX_SIMILAR:
            break
        if ids[i] in info and ids[i] in allowed and ids[i] != exclude:
            _, name, slug, kpi, division = info[ids[i]]
            out.append({"definition_id": ids[i], "display_name": name, "kpi_slug": slug, "kpi_name": kpi,
                        "division_name": division, "score": round(float(scores[i]), 4)})
    return out


def suggest(con: sqlite3.Connection, form: Mapping[str, str | None], embeddings: Path, allowed: Collection[str],
            encoder: Callable[[], tagger.Encoder] = get_encoder) -> dict:
    """The suggestions for `form` (see `suggest_for_definition`). `allowed`: the definitions the user may see."""
    g = skos.effective_vocab(con)
    measure = skos.measure_types(g).get(form.get("unit") or "")
    out = {"tags": [], "similar": [], "unavailable": False,
           "measure_type": {"label": measure.label, "concept_uri": measure.uri} if measure else None}
    text = (form.get("definition_text") or "").strip()
    if not text:
        return out
    if not embeddings.exists():  # built with init-db, so without ML
        return {**out, "unavailable": True}
    try:
        encode = encoder()
        name = (form.get("display_name") or "").strip() or (form.get("kpi_name") or "").strip()
        vector = encode([tagger.definition_input({"display_name": name, "definition_text": text,
                                                  "formula": (form.get("formula") or "").strip()})])[0]
        out["tags"] = suggest_tags(con, g, encode, vector)
    except (OSError, ImportError):  # e.g. the model was never downloaded: the editor must still work
        log.warning("The ML model could not be loaded; no suggestions.", exc_info=True)
        return {**out, "unavailable": True}
    out["similar"] = similar_definitions(con, *tagger.load_embeddings(embeddings), vector, allowed,
                                         exclude=form.get("definition_id"))
    return out


def suggest_for_definition(form: Mapping[str, str | None]) -> dict:
    """Suggestions for a definition being written, for the current user. `form` has at least display_name,
    definition_text, formula and unit (empty or missing while not filled in); `definition_id` if it exists already,
    so that it isn't listed as similar to itself. Needs a Flask request. Returns:

        {"tags": [{tag_id, label, facet, concept_uri, confidence}],   # theme and business line (T1/T2)
         "measure_type": {label, concept_uri} | None,                 # from the unit (vocab/skos.measure_types)
         "similar": [{definition_id, display_name, kpi_slug, kpi_name, division_name, score}],
         "unavailable": bool}                                         # no ML: no embeddings, or no model

    Without a definition text there is nothing to encode: tags and similar are empty.
    """
    from flask import current_app  # here, so that the ML code above doesn't need Flask

    from kpi_catalog.auth import visible
    from kpi_catalog.db import get_db
    con = get_db()
    cond, params = visible("d")
    allowed = {r[0] for r in con.execute(f"SELECT d.definition_id FROM definitions d WHERE {cond}", params)}
    embeddings = Path(current_app.config["DATABASE"]).with_name("embeddings.npy")
    return suggest(con, form, embeddings, allowed, get_encoder)
