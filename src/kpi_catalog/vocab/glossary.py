"""Generate the Division and KPI Glossary schemes from the database, and look concepts up by label (task V4, PRD §5).

The hand-authored schemes (Category, Business line, Measure Type, Metric Type) live in vocab/kpi-vocabulary.ttl.
The other two come from the database, so they follow the data:

- **Division**: one concept per division, `skos:notation` = division code (`kv:DivisionCode`).
- **KPI Glossary**: one concept per KPI, `kpi:<slug>`. prefLabel = KPI name, altLabel = every other display name,
  `skos:definition` = the division-neutral KPI description, `dct:subject` = the official tags of its definitions
  (Category and Business line concepts; rejected tags left out), lineage as `kv:composedOf` / `kv:subsetOf` /
  `kv:cumulativeOf` (sub-properties of `skos:related`) and `related_to` as `skos:related`.

Only definitions in GLOSSARY_STATUSES count: every status except draft (decided 16 Nov). A label is a name in use,
not the definition's content, so in-review and rejected names are synonyms too; drafts stay private until
submitted. A KPI whose definitions are all drafts has no glossary concept yet.

Two kinds of change made in the app are applied to the generated concepts (V6): altLabels added through
`vocab_label_edits` (promoted community tags, W16) and the Admin's decisions on `possible_synonym` flags (W17).
A merged pair keeps both concepts: each gets the other's name as altLabel, and `skos:closeMatch` links them. A pair
marked as related gets `skos:related`. Each decision counts for its own pair only: `skos:closeMatch` isn't transitive, as
`skos:exactMatch` is, so merging A with B and B with C doesn't make A and C the same.

`combined(con)` is the whole vocabulary; `label_index(g)` maps every pref- and altLabel to its concepts, for search
expansion (W5) and the vocabulary browser (W9).
"""

import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass

from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, SKOS

from kpi_catalog.vocab.skos import KV, _has_vocab_tables, apply_edit, effective_vocab

KPI = Namespace("https://example.org/kpi-catalog/kpi/")
GLOSSARY_STATUSES = ("approved", "deprecated", "in_review", "rejected")
LINEAGE = {"composed_of": KV.composedOf, "subset_of": KV.subsetOf, "cumulative_of": KV.cumulativeOf}


@dataclass(frozen=True)
class LabelMatch:
    uri: str
    scheme: str  # local name of the concept's scheme, e.g. "KpiGlossary"
    label: str  # the concept's prefLabel
    matched: str  # the label that matched, as written in the vocabulary
    alt: bool  # True if `matched` is an altLabel


def division_concept(name: str) -> URIRef:
    """`Risk & Compliance` → kv:RiskComplianceDivision (like the Category's `...Perspective` suffix)."""
    return KV["".join(w[0].upper() + w[1:] for w in re.findall(r"[A-Za-z0-9]+", name)) + "Division"]


def kpi_concept(slug: str) -> URIRef:
    return KPI[slug]


def _new_graph() -> Graph:
    g = Graph()
    for prefix, ns in (("skos", SKOS), ("dct", DCTERMS), ("kv", KV), ("kpi", KPI)):
        g.bind(prefix, ns)
    return g


def _scheme(g: Graph, scheme: URIRef, title: str, description: str) -> None:
    g.add((scheme, RDF.type, SKOS.ConceptScheme))
    g.add((scheme, DCTERMS.title, Literal(title, lang="en")))
    g.add((scheme, RDFS.label, Literal(title, lang="en")))  # Skosify (V5) reads only this one
    g.add((scheme, DCTERMS.description, Literal(description, lang="en")))


def _concept(g: Graph, c: URIRef, scheme: URIRef, label: str, definition: str) -> None:
    """A concept of a flat scheme: every concept is a top concept, written in both directions."""
    g.add((c, RDF.type, SKOS.Concept))
    g.add((c, SKOS.inScheme, scheme))
    g.add((c, SKOS.topConceptOf, scheme))
    g.add((scheme, SKOS.hasTopConcept, c))
    g.add((c, SKOS.prefLabel, Literal(label, lang="en")))
    g.add((c, SKOS.definition, Literal(definition, lang="en")))


def divisions_graph(con: sqlite3.Connection) -> Graph:
    g = _new_graph()
    _scheme(g, KV.DivisionScheme, "Division",
            "Konfusio's divisions. Each division keeps its own definitions of a KPI.")
    for d in con.execute("SELECT code, name, description FROM divisions ORDER BY division_id"):
        c = division_concept(d["name"])
        _concept(g, c, KV.DivisionScheme, d["name"], d["description"])
        g.add((c, SKOS.notation, Literal(d["code"], datatype=KV.DivisionCode)))
    return g


def glossary_graph(con: sqlite3.Connection) -> Graph:
    g = _new_graph()
    _scheme(g, KV.KpiGlossary, "KPI Glossary",
            "One concept per KPI: its name, the names divisions use for it, its subjects and its lineage.")
    marks = ", ".join("?" * len(GLOSSARY_STATUSES))

    names = defaultdict(list)  # slug → display names, in definition order
    for r in con.execute(f"SELECT k.slug, d.display_name FROM definitions d JOIN kpis k USING (kpi_id)"
                         f" WHERE d.status IN ({marks}) ORDER BY d.definition_id", GLOSSARY_STATUSES):
        names[r["slug"]].append(r["display_name"])
    for k in con.execute("SELECT slug, name, description FROM kpis ORDER BY kpi_id"):
        if k["slug"] not in names:
            continue
        c = kpi_concept(k["slug"])
        _concept(g, c, KV.KpiGlossary, k["name"], k["description"])
        seen = {k["name"].casefold()}
        for name in names[k["slug"]]:
            if name.casefold() not in seen:  # SKOS: pref- and altLabels are disjoint, one altLabel per spelling
                seen.add(name.casefold())
                g.add((c, SKOS.altLabel, Literal(name, lang="en")))

    for r in con.execute(f"SELECT DISTINCT k.slug, t.concept_uri FROM definition_tags dt"
                         f" JOIN tags t USING (tag_id) JOIN definitions d USING (definition_id) JOIN kpis k USING (kpi_id)"
                         f" WHERE t.kind = 'official' AND dt.status <> 'rejected' AND d.status IN ({marks})",
                         GLOSSARY_STATUSES):
        g.add((kpi_concept(r["slug"]), DCTERMS.subject, URIRef(r["concept_uri"])))

    for r in con.execute(f"SELECT DISTINCT kf.slug AS a, kt.slug AS b, r.relationship_type AS type"
                         f" FROM kpi_relationships r"
                         f" JOIN definitions df ON df.definition_id = r.from_definition_id"
                         f" JOIN definitions dt ON dt.definition_id = r.to_definition_id"
                         f" JOIN kpis kf ON kf.kpi_id = df.kpi_id JOIN kpis kt ON kt.kpi_id = dt.kpi_id"
                         f" WHERE df.status IN ({marks}) AND dt.status IN ({marks}) AND kf.kpi_id <> kt.kpi_id",
                         GLOSSARY_STATUSES * 2):
        a, b = kpi_concept(r["a"]), kpi_concept(r["b"])
        if r["type"] == "related_to":  # symmetric: written both ways, like the hierarchies
            g.add((a, SKOS.related, b))
            g.add((b, SKOS.related, a))
        else:
            g.add((a, LINEAGE[r["type"]], b))
    return g


def _add_alt_label(g: Graph, c: URIRef, label: str) -> None:
    """Add an altLabel unless the concept already has the label, pref or alt, in any spelling of its case."""
    if label.casefold() not in {str(l).casefold() for p in (SKOS.prefLabel, SKOS.altLabel) for l in g.objects(c, p)}:
        g.add((c, SKOS.altLabel, Literal(label, lang="en")))


def apply_label_edits(con: sqlite3.Connection, g: Graph) -> None:
    """The altLabels added or removed in the app on KPI Glossary concepts, in order. A KPI without a concept (only
    drafts) is skipped. Names and definitions come from the database, so only altLabels can be edited."""
    if not _has_vocab_tables(con):  # a database built before W21
        return
    for e in con.execute("SELECT concept_uri, action, value FROM vocab_label_edits WHERE kind = 'alt_label'"
                         " ORDER BY edit_id"):
        c = URIRef(e["concept_uri"])
        if (c, SKOS.inScheme, KV.KpiGlossary) not in g:
            continue
        if e["action"] == "add":
            _add_alt_label(g, c, e["value"])
        else:
            apply_edit(g, "alt_label", "remove", c, e["value"])


def apply_synonym_decisions(con: sqlite3.Connection, g: Graph) -> None:
    """The resolved `possible_synonym` flags (merged, related) as links between the two KPIs' concepts. A merge wins
    over "related" on the same pair. `definitions_diverge` flags are within one KPI, so they add nothing."""
    pairs = {"merged": set(), "related": set()}
    for r in con.execute("SELECT f.status, ka.slug AS a, kb.slug AS b FROM similarity_flags f"
                         " JOIN definitions da ON da.definition_id = f.a_definition_id"
                         " JOIN definitions db ON db.definition_id = f.b_definition_id"
                         " JOIN kpis ka ON ka.kpi_id = da.kpi_id JOIN kpis kb ON kb.kpi_id = db.kpi_id"
                         " WHERE f.type = 'possible_synonym' AND f.status IN ('merged', 'related')"
                         "   AND ka.kpi_id <> kb.kpi_id"):
        a, b = sorted((kpi_concept(r["a"]), kpi_concept(r["b"])))
        if all((c, SKOS.inScheme, KV.KpiGlossary) in g for c in (a, b)):
            pairs[r["status"]].add((a, b))
    for a, b in pairs["merged"]:
        for c, other in ((a, b), (b, a)):
            _add_alt_label(g, c, str(g.value(other, SKOS.prefLabel)))
            g.add((c, SKOS.closeMatch, other))
    for a, b in pairs["related"] - pairs["merged"]:
        g.add((a, SKOS.related, b))
        g.add((b, SKOS.related, a))


def combined(con: sqlite3.Connection, seed: Graph | None = None) -> Graph:
    """The whole vocabulary: the effective hand-authored schemes (TTL + app edits, `skos.effective_vocab`) plus the
    Division and KPI Glossary schemes from `con`, with the app's changes to the glossary."""
    g = _new_graph()
    glossary = glossary_graph(con)
    apply_label_edits(con, glossary)
    apply_synonym_decisions(con, glossary)
    for part in (seed if seed is not None else effective_vocab(con), divisions_graph(con), glossary):
        g += part
    return g


def label_index(g: Graph) -> dict[str, list[LabelMatch]]:
    """Case-folded pref- or altLabel → the concepts that carry it (any scheme). `"stock turnover rate"` →
    `[LabelMatch(kpi:inventory-turnover, "KpiGlossary", "Inventory Turnover", "Stock Turnover Rate", alt=True)]`."""
    index = defaultdict(list)
    for c in g.subjects(RDF.type, SKOS.Concept):
        scheme = str(g.value(c, SKOS.inScheme)).removeprefix(str(KV))
        pref = str(g.value(c, SKOS.prefLabel))
        for prop, alt in ((SKOS.prefLabel, False), (SKOS.altLabel, True)):
            for label in g.objects(c, prop):
                index[str(label).casefold()].append(LabelMatch(str(c), scheme, pref, str(label), alt))
    return {k: sorted(v, key=lambda m: (m.alt, m.uri)) for k, v in index.items()}
