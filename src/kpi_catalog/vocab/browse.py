"""Read the vocabulary graph for the browser (W9, PRD §5, §9 F8): schemes, the concept tree, one concept, search.

Everything comes from the graph (the hand-authored TTL plus the generated Division and KPI Glossary schemes,
`glossary.combined`); no concept or scheme is listed in code. Concept IDs in URLs are the local names of their
URIs: `Revenue` for kv:Revenue, `turnover` for kpi:turnover. A scheme's ID is its local name too
(`CategoryScheme`).
"""

from rdflib import RDF, RDFS, Graph, URIRef
from rdflib.namespace import DCTERMS, SKOS

from kpi_catalog.vocab.glossary import KPI
from kpi_catalog.vocab.skos import KV

NAMESPACES = (str(KV), str(KPI))
# Mapping properties to external vocabularies, shown as links (e.g. NAICS pages).
MATCHES = {SKOS.exactMatch: "Exact match", SKOS.closeMatch: "Close match", SKOS.broadMatch: "Broader match",
           SKOS.narrowMatch: "Narrower match", SKOS.relatedMatch: "Related match"}


def local_id(uri) -> str | None:
    """The URL ID of a vocabulary resource, or None if it isn't ours."""
    s = str(uri)
    for ns in NAMESPACES:
        if s.startswith(ns):
            return s[len(ns):]
    return None


def resolve(g: Graph, concept_id: str) -> URIRef | None:
    """The concept or scheme with this ID (kv: first, then kpi:), or None."""
    for ns in NAMESPACES:
        uri = URIRef(ns + concept_id)
        if (uri, RDF.type, SKOS.Concept) in g or (uri, RDF.type, SKOS.ConceptScheme) in g:
            return uri
    return None


def label(g: Graph, uri) -> str:
    value = g.value(uri, SKOS.prefLabel) or g.value(uri, DCTERMS.title)
    return str(value) if value is not None else local_id(uri) or str(uri)


def ref(g: Graph, uri) -> dict:
    return {"id": local_id(uri), "label": label(g, uri), "uri": str(uri)}


def scheme_of(g: Graph, concept) -> URIRef | None:
    return g.value(concept, SKOS.inScheme)


def schemes(g: Graph) -> list[dict]:
    """Every concept scheme: {id, label, description, count, uri, generated}. Hand-authored schemes (they carry
    dct:created) come first, then the ones generated from the database (Division, KPI Glossary); each group by title."""
    out = []
    for s in g.subjects(RDF.type, SKOS.ConceptScheme):
        out.append({**ref(g, s), "description": str(g.value(s, DCTERMS.description) or ""),
                    "count": sum(1 for _ in g.subjects(SKOS.inScheme, s)),
                    "generated": g.value(s, DCTERMS.created) is None})
    return sorted(out, key=lambda s: (s["generated"], s["label"].casefold()))


def _children(g: Graph, uri, scheme) -> list:
    kids = set(g.objects(uri, SKOS.narrower)) | set(g.subjects(SKOS.broader, uri))
    return [k for k in kids if scheme_of(g, k) == scheme]


def tree(g: Graph, scheme) -> list[dict]:
    """The scheme's concepts as a tree: top concepts, then skos:narrower (or inverse broader), sorted by label.
    Each node: {id, label, children}."""
    tops = set(g.objects(scheme, SKOS.hasTopConcept)) | set(g.subjects(SKOS.topConceptOf, scheme))
    if not tops:  # a scheme without declared top concepts: those with no broader concept in the scheme
        members = set(g.subjects(SKOS.inScheme, scheme))
        tops = {c for c in members if not any(scheme_of(g, b) == scheme for b in g.objects(c, SKOS.broader))}

    def node(uri, seen):
        kids = [k for k in _children(g, uri, scheme) if k not in seen]
        return {**ref(g, uri), "children": sorted((node(k, seen | {k}) for k in kids),
                                                  key=lambda n: n["label"].casefold())}

    return sorted((node(t, {t}) for t in tops), key=lambda n: n["label"].casefold())


def ancestors(g: Graph, uri) -> set[str]:
    """IDs of the concept's broader concepts, all the way up (to open its branch in the tree)."""
    out, todo = set(), [uri]
    while todo:
        current = todo.pop()
        for b in set(g.objects(current, SKOS.broader)) | set(g.subjects(SKOS.narrower, current)):
            b_id = local_id(b)
            if b_id and b_id not in out:
                out.add(b_id)
                todo.append(b)
    return out


def _sorted_refs(g: Graph, uris) -> list[dict]:
    return sorted((ref(g, u) for u in set(uris)), key=lambda r: r["label"].casefold())


def concept(g: Graph, uri) -> dict:
    """Everything the concept page shows."""
    scheme = scheme_of(g, uri)
    related_props = {SKOS.related: "Related"}
    for p in g.subjects(RDFS.subPropertyOf, SKOS.related):  # e.g. kv:composedOf (KPI lineage)
        related_props[p] = str(g.value(p, RDFS.label) or g.value(p, SKOS.prefLabel) or local_id(p) or p)
    related = []
    for p, name in related_props.items():
        for o in g.objects(uri, p):
            related.append({**ref(g, o), "relation": name})
    return {
        **ref(g, uri),
        "scheme": ref(g, scheme) if scheme is not None else None,
        "definition": str(g.value(uri, SKOS.definition) or ""),
        "scope_note": str(g.value(uri, SKOS.scopeNote) or ""),
        "broader": _sorted_refs(g, set(g.objects(uri, SKOS.broader)) | set(g.subjects(SKOS.narrower, uri))),
        "narrower": _sorted_refs(g, set(g.objects(uri, SKOS.narrower)) | set(g.subjects(SKOS.broader, uri))),
        "alt_labels": sorted({str(a) for a in g.objects(uri, SKOS.altLabel)}, key=str.casefold),
        "notations": sorted((str(n), local_id(n.datatype) if getattr(n, "datatype", None) else None)
                            for n in g.objects(uri, SKOS.notation)),
        # our own concepts (merged synonyms) link to their page, external ones (NAICS) to their URI
        "matches": sorted(((name, ref(g, o) if (o, RDF.type, SKOS.Concept) in g
                            else {"id": None, "label": str(o), "uri": str(o)})
                           for p, name in MATCHES.items() for o in g.objects(uri, p)),
                          key=lambda m: (m[0], m[1]["label"].casefold())),
        "related": sorted(related, key=lambda r: (r["relation"], r["label"].casefold())),
        "subjects": _sorted_refs(g, g.objects(uri, DCTERMS.subject)),
        "ancestors": ancestors(g, uri),
        "is_scheme": (uri, RDF.type, SKOS.ConceptScheme) in g,
    }


def search(g: Graph, q: str) -> list[dict]:
    """Concepts whose prefLabel, altLabel or definition contains `q` (case-insensitive), best matches first:
    {id, label, scheme, matched (the altLabel that matched, if any), where ("label" / "synonym" / "definition")}."""
    needle = q.casefold().strip()
    if not needle:
        return []
    found = []
    for c in set(g.subjects(RDF.type, SKOS.Concept)):
        pref = label(g, c)
        alts = [str(a) for a in g.objects(c, SKOS.altLabel)]
        hit_alt = next((a for a in alts if needle in a.casefold()), None)
        if needle in pref.casefold():
            rank, where, matched = (0 if pref.casefold() == needle else 1), "label", None
        elif hit_alt:
            rank, where, matched = (2 if hit_alt.casefold() == needle else 3), "synonym", hit_alt
        elif needle in str(g.value(c, SKOS.definition) or "").casefold():
            rank, where, matched = 4, "definition", None
        else:
            continue
        scheme = scheme_of(g, c)
        found.append({**ref(g, c), "scheme": label(g, scheme) if scheme is not None else "", "where": where,
                      "matched": matched, "rank": rank})
    return sorted(found, key=lambda r: (r["rank"], r["label"].casefold(), r["scheme"]))
