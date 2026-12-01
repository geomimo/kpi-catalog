"""Read the SKOS vocabulary (PRD §5): official tags and the unit → measure type lookup (task V3).

Official tags are the Category and Business line concepts as rows of `tags` (`kind = official`), so that
definitions can be tagged with them. Their IDs are `TAG-<concept local name>` (e.g. `TAG-Revenue`): stable, and
apart from the numbered community tags of the seed (`TAG-001`, ...).

A definition's measure type is not stored: `measure_types()` reads it from the Measure Type concepts' unit
notations (`kv:UnitCode`), and the facet, the unit check (T3) and the editor look the unit up in it.
"""

import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from rdflib import RDF, Graph, Literal, Namespace, URIRef
from rdflib.namespace import SKOS

from kpigen.paths import ROOT

VOCAB = ROOT / "vocab" / "kpi-vocabulary.ttl"
KV = Namespace("https://example.org/kpi-catalog/vocab/")
FACETS = {"category": KV.CategoryScheme, "business_line": KV.BusinessLineScheme}


@dataclass(frozen=True)
class Concept:
    name: str  # local name, the stable ID (e.g. "Revenue")
    uri: str
    label: str
    alt_labels: tuple[str, ...]
    definition: str
    broader: str | None  # local name of the broader concept, if any


def local(uri) -> str:
    return str(uri).removeprefix(str(KV))


def load_vocab(vocab: Path = VOCAB) -> Graph:
    g = Graph()
    g.parse(vocab, format="turtle")
    return g


def concepts(g: Graph, scheme: URIRef) -> list[Concept]:
    """Every concept of a scheme, sorted by local name."""
    out = []
    for c in g.subjects(SKOS.inScheme, scheme):
        broader = g.value(c, SKOS.broader)
        out.append(Concept(name=local(c), uri=str(c), label=str(g.value(c, SKOS.prefLabel)),
                           alt_labels=tuple(sorted(str(a) for a in g.objects(c, SKOS.altLabel))),
                           definition=str(g.value(c, SKOS.definition)),
                           broader=local(broader) if broader is not None else None))
    return sorted(out, key=lambda c: c.name)


def themes(g: Graph) -> list[Concept]:
    """The Category themes (the narrower concepts of the Balanced Scorecard perspectives), the T1 candidates."""
    return [c for c in concepts(g, KV.CategoryScheme) if c.broader is not None]


def business_lines(g: Graph) -> list[Concept]:
    return concepts(g, KV.BusinessLineScheme)


def measure_types(g: Graph) -> dict[str, Concept]:
    """Unit code (`definitions.unit`, e.g. "EUR") → its Measure Type concept, from the `kv:UnitCode` notations."""
    by_uri = {c.uri: c for c in concepts(g, KV.MeasureTypeScheme)}
    return {str(code): by_uri[str(c)]
            for c in g.subjects(SKOS.inScheme, KV.MeasureTypeScheme)
            for code in g.objects(c, SKOS.notation) if code.datatype == KV.UnitCode}


def official_tag_id(concept_name: str) -> str:
    return f"TAG-{concept_name}"


# ---- The effective vocabulary: the TTL plus the changes made in the app (PRD §5 Lifecycle, W21) ---------------

_SEED_CACHE: dict[tuple[str, int], Graph] = {}
SCHEME_FACETS = {str(scheme): facet for facet, scheme in FACETS.items()}


def seed_vocab(vocab: Path = VOCAB) -> Graph:
    """The parsed TTL, cached per file and modification time. The app never writes to it."""
    path = Path(vocab)
    key = (str(path.resolve()), path.stat().st_mtime_ns)
    if key not in _SEED_CACHE:
        _SEED_CACHE[key] = load_vocab(path)
    return _SEED_CACHE[key]


def _has_vocab_tables(con: sqlite3.Connection) -> bool:
    return con.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('vocab_concepts', 'vocab_label_edits')"
                       ).fetchone()[0] == 2


def _set_broader(g: Graph, c: URIRef, broader: URIRef | None) -> None:
    """Replace a concept's broader concept (both directions); with none, it becomes a top concept of its scheme."""
    scheme = g.value(c, SKOS.inScheme)
    for b in list(g.objects(c, SKOS.broader)):
        g.remove((c, SKOS.broader, b))
        g.remove((b, SKOS.narrower, c))
    for b in list(g.subjects(SKOS.narrower, c)):
        g.remove((b, SKOS.narrower, c))
    if broader is not None:
        g.add((c, SKOS.broader, broader))
        g.add((broader, SKOS.narrower, c))
        g.remove((c, SKOS.topConceptOf, None))
        if scheme is not None:
            g.remove((scheme, SKOS.hasTopConcept, c))
    elif scheme is not None:
        g.add((c, SKOS.topConceptOf, scheme))
        g.add((scheme, SKOS.hasTopConcept, c))


def apply_edit(g: Graph, kind: str, action: str, concept: URIRef, value: str) -> None:
    """One vocab_label_edits row on the graph."""
    if kind in ("pref_label", "definition"):
        prop = SKOS.prefLabel if kind == "pref_label" else SKOS.definition
        g.remove((concept, prop, None))
        g.add((concept, prop, Literal(value, lang="en")))
    elif kind == "broader":
        _set_broader(g, concept, URIRef(value) if value else None)
    elif kind == "alt_label":
        for a in list(g.objects(concept, SKOS.altLabel)):
            if str(a).casefold() == value.casefold():
                g.remove((concept, SKOS.altLabel, a))
        if action == "add":
            g.add((concept, SKOS.altLabel, Literal(value, lang="en")))
    elif kind == "related":
        other = URIRef(value)
        for s, o in ((concept, other), (other, concept)):
            (g.add if action == "add" else g.remove)((s, SKOS.related, o))


def effective_vocab(con: sqlite3.Connection, vocab: Path = VOCAB) -> Graph:
    """The vocabulary the app uses everywhere (browser, tag pickers, search expansion, official tags, ML batch):
    the hand-authored TTL, plus the concepts added in the app (vocab_concepts), plus every change
    (vocab_label_edits) applied in order. Edits on KPI Glossary concepts are left to `glossary.combined`, which
    generates those concepts. The TTL file itself is never changed; `vocab/export.py` writes the result (V6)."""
    g = Graph()
    g.bind("skos", SKOS)
    g.bind("kv", KV)
    g += seed_vocab(vocab)
    if not _has_vocab_tables(con):  # a database built before W21
        return g
    for c in con.execute("SELECT concept_uri, scheme_uri, broader_uri, pref_label, definition FROM vocab_concepts"
                         " ORDER BY created_at, concept_uri"):
        uri, scheme = URIRef(c[0]), URIRef(c[1])
        g.add((uri, RDF.type, SKOS.Concept))
        g.add((uri, SKOS.inScheme, scheme))
        g.add((uri, SKOS.prefLabel, Literal(c[3], lang="en")))
        g.add((uri, SKOS.definition, Literal(c[4], lang="en")))
        _set_broader(g, uri, URIRef(c[2]) if c[2] else None)
    for e in con.execute("SELECT concept_uri, kind, action, value FROM vocab_label_edits ORDER BY edit_id"):
        if (URIRef(e[0]), RDF.type, SKOS.Concept) in g:
            apply_edit(g, e[1], e[2], URIRef(e[0]), e[3])
    return g


def new_concept_uri(g: Graph, label: str) -> URIRef:
    """kv: plus the label in CamelCase, like the hand-authored local names; a number is added if it's taken."""
    base = "".join(w[0].upper() + w[1:] for w in re.findall(r"[A-Za-z0-9]+", label)) or "Concept"
    uri, n = KV[base], 2
    while (uri, None, None) in g or (None, None, uri) in g:
        uri, n = KV[f"{base}{n}"], n + 1
    return uri


def sync_official_tags(con: sqlite3.Connection, g: Graph, now: str | None = None) -> None:
    """Official tags follow the effective vocabulary: a tag for every Category and Business line concept, with the
    concept's current preferred label."""
    ensure_official_tags(con, g, now)
    for facet, scheme in FACETS.items():
        for c in concepts(g, scheme):
            con.execute("UPDATE tags SET label = ? WHERE kind = 'official' AND concept_uri = ? AND label <> ?",
                        (c.label, c.uri, c.label))


def ensure_official_tags(con: sqlite3.Connection, g: Graph, now: str | None = None) -> int:
    """Insert an official tag for every Category and Business line concept that has none yet. Returns the count."""
    now = now or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    before = con.total_changes
    for facet, scheme in FACETS.items():
        for c in concepts(g, scheme):
            con.execute("INSERT OR IGNORE INTO tags (tag_id, kind, label, facet, concept_uri, created_by, created_at)"
                        " VALUES (?, 'official', ?, ?, ?, NULL, ?)",
                        (official_tag_id(c.name), c.label, facet, c.uri, now))
    return con.total_changes - before
