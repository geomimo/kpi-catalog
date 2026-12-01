"""Write the whole vocabulary to one Turtle file (task V6, PRD §5 Lifecycle, §9 F15).

The file holds everything `glossary.combined` returns: the hand-authored schemes with the changes made in the app,
and the Division and KPI Glossary schemes with promoted and merged labels. It contains no timestamp, so the same
database always gives the same file. Used by `kpi-catalog export`; the export button (W16) and the Downloads page
(D9) call `export()` / `turtle()` too.
"""

import sqlite3
from pathlib import Path

from rdflib import Graph

from kpi_catalog.vocab import glossary, skos
from kpigen.paths import ROOT

EXPORT = ROOT / "vocab" / "kpi-vocabulary.export.ttl"
HEADER = ("# Generated from the catalog database by `uv run kpi-catalog export`. Do not edit:\n"
          "# the hand-authored schemes are in vocab/kpi-vocabulary.ttl.\n\n")


def turtle(con: sqlite3.Connection, g: Graph | None = None) -> str:
    """The whole vocabulary as Turtle (`g`: the combined graph, if the caller already has it)."""
    return HEADER + (g if g is not None else glossary.combined(con)).serialize(format="turtle")


def export(con: sqlite3.Connection, path: Path = EXPORT) -> Path:
    """Write the vocabulary to `path` (replaced if it exists). Refuses the hand-authored TTL."""
    path = Path(path)
    if path.resolve() == skos.VOCAB.resolve():
        raise ValueError(f"{path} is the hand-authored vocabulary; export to another file.")
    text = turtle(con)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
