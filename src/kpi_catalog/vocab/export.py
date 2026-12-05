"""Write the whole vocabulary to one Turtle file (task V6, PRD §5 Lifecycle, §9 F15).

The file holds everything `glossary.combined` returns: the hand-authored schemes with the changes made in the app,
and the Division and KPI Glossary schemes with promoted and merged labels. It contains no timestamp, so the same
database always gives the same file. It reads like the vocabulary browser: our datatypes and properties first, then
each scheme followed by its concepts, in the browser's order (`browse.schemes`, `browse.tree`: top concepts by label,
each followed by its narrower concepts), so the KPI Glossary is A–Z by preferred label. Used by
`kpi-catalog export`; the export button (W16) and the Downloads page (D9) call `export()` / `turtle()` too.
"""

import sqlite3
from io import BytesIO
from pathlib import Path

from rdflib import RDF, Graph, URIRef
from rdflib.namespace import SKOS
from rdflib.plugins.serializers.turtle import TurtleSerializer

from kpi_catalog.vocab import browse, glossary, skos
from kpigen.paths import ROOT

EXPORT = ROOT / "vocab" / "kpi-vocabulary.export.ttl"
HEADER = ("# Generated from the catalog database by `uv run kpi-catalog export`. Do not edit:\n"
          "# the hand-authored schemes are in vocab/kpi-vocabulary.ttl.\n\n")


class _ReadingOrder(TurtleSerializer):
    """rdflib's Turtle writer, with the subjects in reading order instead of by how often they are referenced."""

    def orderSubjects(self):
        g = self.store
        grouped = (SKOS.Concept, SKOS.ConceptScheme)
        order = sorted(s for s in self._subjects
                       if isinstance(s, URIRef) and not any((s, RDF.type, t) in g for t in grouped))

        def walk(nodes):
            for n in nodes:
                order.append(URIRef(n["uri"]))
                walk(n["children"])

        for scheme in browse.schemes(g):
            order.append(URIRef(scheme["uri"]))
            walk(browse.tree(g, URIRef(scheme["uri"])))
        out = list(dict.fromkeys(s for s in order if s in self._subjects))
        placed = set(out)
        out += [s for s in super().orderSubjects() if s not in placed]  # anything outside a tree, as rdflib orders it
        for s in out:
            self._topLevels[s] = True
        return out


def turtle(con: sqlite3.Connection, g: Graph | None = None) -> str:
    """The whole vocabulary as Turtle (`g`: the combined graph, if the caller already has it)."""
    buf = BytesIO()
    _ReadingOrder(g if g is not None else glossary.combined(con)).serialize(buf, encoding="utf-8")
    return HEADER + buf.getvalue().decode("utf-8")


def export(con: sqlite3.Connection, path: Path = EXPORT) -> Path:
    """Write the vocabulary to `path` (replaced if it exists). Refuses the hand-authored TTL."""
    path = Path(path)
    if path.resolve() == skos.VOCAB.resolve():
        raise ValueError(f"{path} is the hand-authored vocabulary; export to another file.")
    text = turtle(con)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
