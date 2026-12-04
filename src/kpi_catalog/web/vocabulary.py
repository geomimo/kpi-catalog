"""Controlled vocabulary browser (W9, PRD §5, §9 F8): /vocabulary and /vocabulary/<concept_id>, open to everyone.

The hand-authored TTL is parsed once (per file); each request applies the changes made in Vocabulary Management
(`skos.effective_vocab`) and adds the Division and KPI Glossary schemes generated from the database
(`glossary.combined`). The tree,
the concept page and search all read the graph; no concept is listed in code. A Category or Business line concept page
lists the definitions tagged with it; a Measure Type, Metric Type or Division concept page the definitions whose
unit, metric type or division matches one of its notations, because those are fields, not tags.
"""

from pathlib import Path

from flask import abort, current_app, g, render_template, request
from rdflib import URIRef
from rdflib.namespace import SKOS

from kpi_catalog.auth import current_user, has_permission, visible
from kpi_catalog.db import get_db
from kpi_catalog.vocab import browse, glossary, skos
from kpi_catalog.web.kpis import DEF_COLUMNS, DEF_JOINS, STATUS_LABELS


def vocab_path() -> Path:
    """The hand-authored TTL (tests point VOCAB at another file)."""
    return Path(current_app.config.get("VOCAB") or skos.VOCAB)


def effective():
    """The effective hand-authored schemes for this request: the TTL (parsed once, cached) plus the app's edits."""
    if "vocab_effective" not in g:
        g.vocab_effective = skos.effective_vocab(get_db(), vocab_path())
    return g.vocab_effective


def graph():
    """The whole vocabulary for this request: the effective schemes plus the generated Division and KPI Glossary."""
    if "vocab" not in g:
        g.vocab = glossary.combined(get_db(), effective())
    return g.vocab


def tagged_definitions(concept_uri: str) -> list[dict]:
    """Definitions with a non-rejected official tag for this concept, that the visitor may see."""
    cond, params = visible("d")
    rows = get_db().execute(
        f"""SELECT {DEF_COLUMNS}, dt.status AS tag_status, dt.confidence
              FROM definition_tags dt JOIN tags t ON t.tag_id = dt.tag_id
              JOIN definitions d ON d.definition_id = dt.definition_id {DEF_JOINS}
             WHERE t.kind = 'official' AND t.concept_uri = ? AND dt.status IN ('auto', 'accepted') AND {cond}
             ORDER BY k.name, v.name, d.definition_id""",
        [concept_uri, *params],
    )
    return [dict(r) for r in rows]


# Schemes whose values are fields of the definition, not tags (PRD §4.2, §5): the concept's typed notation → the column.
VALUE_FIELDS = {
    skos.KV.UnitCode: ("d.unit", "measure type"),
    skos.KV.MetricTypeCode: ("d.metric_type", "metric type"),
    skos.KV.DivisionCode: ("v.code", "division"),
}


def definitions_with_value(concept_uri: URIRef) -> tuple[str | None, list[dict]]:
    """For a Measure Type, Metric Type or Division concept: what it is ("measure type", ...) and the definitions,
    visible to the visitor, whose field holds one of its notations. (None, []) for any other concept."""
    codes: dict[str, list[str]] = {}
    for n in graph().objects(concept_uri, SKOS.notation):
        if getattr(n, "datatype", None) in VALUE_FIELDS:
            codes.setdefault(n.datatype, []).append(str(n))
    if not codes:
        return None, []
    datatype, values = next(iter(codes.items()))
    column, kind = VALUE_FIELDS[datatype]
    cond, params = visible("d")
    rows = get_db().execute(
        f"""SELECT {DEF_COLUMNS} FROM definitions d {DEF_JOINS}
             WHERE {column} IN ({", ".join("?" * len(values))}) AND {cond}
             ORDER BY k.name, v.name, d.definition_id""",
        [*values, *params],
    )
    return kind, [dict(r) for r in rows]


def kpi_link(concept_uri: str) -> str | None:
    """For a KPI Glossary concept: the KPI's slug if the visitor may open its page."""
    if not concept_uri.startswith(str(glossary.KPI)):
        return None
    slug = concept_uri[len(str(glossary.KPI)):]
    cond, params = visible("d")
    row = get_db().execute(f"SELECT 1 FROM definitions d JOIN kpis k ON k.kpi_id = d.kpi_id WHERE k.slug = ? AND {cond}",
                           [slug, *params]).fetchone()
    return slug if row else None


def _page(selected=None, results=None, q=""):
    vg = graph()
    open_ids = set()
    if selected:
        open_ids = selected["ancestors"] | {selected["id"]}
    trees = [{**s, "nodes": browse.tree(vg, URIRef(s["uri"]))} for s in browse.schemes(vg)]
    open_scheme = None
    if selected:
        open_scheme = selected["scheme"]["id"] if selected["scheme"] else selected["id"]
    return render_template(
        "vocabulary.html", title=selected["label"] if selected else "Controlled Vocabulary",
        schemes=trees, selected=selected, open_ids=open_ids, open_scheme=open_scheme,
        results=results, q=q, status_labels=STATUS_LABELS,
        can_manage=has_permission(current_user(), "tag.manage"),
    )


def index():
    q = (request.args.get("q") or "").strip()
    return _page(results=browse.search(graph(), q) if q else None, q=q)


def concept_page(concept_id: str):
    vg = graph()
    uri = browse.resolve(vg, concept_id)
    if uri is None:
        abort(404)
    selected = browse.concept(vg, uri)
    if selected["is_scheme"]:
        selected["top"] = browse.tree(vg, uri)
        selected["description"] = next((s["description"] for s in browse.schemes(vg) if s["id"] == concept_id), "")
    else:
        selected["value_kind"], with_value = definitions_with_value(uri)
        selected["tagged"] = with_value if selected["value_kind"] else tagged_definitions(str(uri))
        selected["kpi_slug"] = kpi_link(str(uri))
    return _page(selected=selected)
