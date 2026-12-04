"""ML tagging (PRD §6): T1 theme and T2 business line (task M2), no training.

Each definition (`display_name`, `definition_text`, `formula`) and each concept (prefLabel, altLabels,
skos:definition) is encoded with all-MiniLM-L6-v2. A definition gets its most similar theme, plus a second theme
if that one also scores at least `TAU_MIN`, and its most similar business line. The best concept is always kept,
however low its score, so every definition gets tagged; low scores come first in the curator's queue.

Rows go to `definition_tags` with `source = ml`, the cosine similarity as `confidence`, and `status = auto`.
Deprecated definitions are skipped (M10). A rerun replaces the `auto` rows and keeps every tag a curator has
accepted or rejected. The definition embeddings are saved as `.npy` next to the database, for the similarity
flags (M7) and the submit suggestions (M8).

`run` does all of it on a built database (tagging, the similarity flags of `ml/similarity.py`, then the
search index again, so search sees the new tags). `uv run kpi-catalog build` builds the database from the seed and calls it (M6); this module's command
re-tags an existing database, e.g. after definitions were added in the app:

    uv run python -m kpi_catalog.ml.tagger [--db instance/catalog.sqlite]
"""

import argparse
import sqlite3
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from kpi_catalog import db
from kpi_catalog.ml import similarity
from kpi_catalog.vocab import skos

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DB = db.DATABASE
MAX_THEMES = 2
TAU_MIN = 0.54  # a second theme needs at least this score; tuned on the T1 gold set by M5 (PRD §14 Q3)

Encoder = Callable[[Sequence[str]], np.ndarray]  # texts -> unit-length row vectors


def sentence_encoder(model: str = MODEL) -> Encoder:
    from sentence_transformers import SentenceTransformer  # slow import, only when really encoding
    st = SentenceTransformer(model)
    return lambda texts: st.encode(list(texts), normalize_embeddings=True, show_progress_bar=False)


def definition_input(d) -> str:
    """The tagger's view of a definition; annotators see exactly these fields (data/gold/README.md)."""
    parts = [d["display_name"], d["definition_text"]]
    if d["formula"]:
        parts.append(f"Formula: {d['formula']}")
    return ". ".join(p.strip().rstrip(".") for p in parts) + "."


def concept_input(c: skos.Concept) -> str:
    return "; ".join([c.label, *c.alt_labels]) + ". " + c.definition


def pick(scores: np.ndarray, k: int, tau_min: float) -> list[int]:
    """Indices of the best concept and of up to k-1 more that score at least tau_min, best first."""
    order = np.argsort(-scores, kind="stable")
    return [int(order[0])] + [int(i) for i in order[1:k] if scores[i] >= tau_min]


def tag(con: sqlite3.Connection, encode: Encoder, g=None, embeddings: Path | None = None,
        now: str | None = None, tau_min: float = TAU_MIN) -> dict[str, Counter]:
    """Write theme and business-line rows for every non-deprecated definition. Returns tag counts per facet."""
    g = g if g is not None else skos.effective_vocab(con)
    now = now or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    skos.ensure_official_tags(con, g, now)
    cur = con.cursor()
    cur.row_factory = sqlite3.Row  # on a cursor, so the caller's connection is left as it was
    defs = cur.execute("SELECT definition_id, display_name, definition_text, formula FROM definitions"
                       " WHERE status <> 'deprecated' ORDER BY definition_id").fetchall()
    vectors = encode([definition_input(d) for d in defs])
    if embeddings is not None:
        embeddings.parent.mkdir(parents=True, exist_ok=True)
        np.save(embeddings, vectors)
        embeddings.with_suffix(".ids.txt").write_text("".join(f"{d['definition_id']}\n" for d in defs))

    tasks = {"category": (skos.themes(g), MAX_THEMES), "business_line": (skos.business_lines(g), 1)}
    con.execute("DELETE FROM definition_tags WHERE source = 'ml' AND status = 'auto'")
    counts = {}
    for facet, (cands, k) in tasks.items():
        scores = vectors @ encode([concept_input(c) for c in cands]).T
        counts[facet] = Counter()
        for d, row in zip(defs, scores):
            for i in pick(row, k, tau_min):
                cur = con.execute("INSERT OR IGNORE INTO definition_tags"
                                  " (definition_id, tag_id, source, confidence, status, tagged_by, tagged_at)"
                                  " VALUES (?, ?, 'ml', ?, 'auto', NULL, ?)",
                                  (d["definition_id"], skos.official_tag_id(cands[i].name),
                                   round(float(row[i]), 4), now))
                if cur.rowcount:  # 0 when a curator already accepted or rejected this tag
                    counts[facet][cands[i].name] += 1
    con.commit()
    return counts


def load_embeddings(path: Path) -> tuple[list[str], np.ndarray]:
    """The definition IDs and vectors that `tag` saved."""
    return path.with_suffix(".ids.txt").read_text().split(), np.load(path)


def run(con: sqlite3.Connection, encode: Encoder, embeddings: Path,
        g=None) -> tuple[dict[str, Counter], list[dict]]:
    """The whole ML batch on a built database: T1/T2 tags, the similarity flags (M7), then the search index again
    (its tag labels now include the ML tags). The embeddings are saved to `embeddings` (+ `.ids.txt`). Returns the
    tag counts per facet and the open similarity flags."""
    g = g if g is not None else skos.effective_vocab(con)
    counts = tag(con, encode, g, embeddings=embeddings)
    ids, vectors = load_embeddings(embeddings)
    similar = similarity.flag_similar(con, ids, vectors)
    db.build_search_index(con)
    return counts, similar


def report(counts: dict[str, Counter], similar: list[dict]) -> None:
    for facet, c in counts.items():
        print(f"{facet}: {sum(c.values())} auto tags; {dict(c.most_common())}")
    for flag_type in similarity.PREFIX:
        found = [f for f in similar if f["type"] == flag_type]
        print(f"{flag_type}: {len(found)} open flag(s)")
        for f in sorted(found, key=lambda f: f["score"], reverse=flag_type == "possible_synonym"):
            why = "" if flag_type == "possible_synonym" or f["low_similarity"] else " (formulas differ)"
            print(f"  {f['a']} ~ {f['b']}: {f['score']:.3f}{why}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m kpi_catalog.ml.tagger", description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DB)
    args = parser.parse_args(argv)
    if not args.db.exists():
        print(f"{args.db} doesn't exist: build it with `uv run kpi-catalog build`")
        return 1
    con = db.connect(args.db)
    try:
        report(*run(con, sentence_encoder(), args.db.with_name("embeddings.npy")))
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
