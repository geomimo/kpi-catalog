"""Browse and search the catalog (W4, W5, PRD §9 F2, F3): /kpis, open to everyone.

One page for both: the homepage's search box sends ?q=, its category tiles send ?division=. Results are one row per
definition the visitor may see (`auth.visible`), in a table like the other pages, filtered by facets:

- Division, Category (two levels: a perspective includes its themes), Business line, Measure Type (looked up from
  the unit), Metric Type, Grain, Status (only statuses the visitor may see), Community tag, and an A–Z index.
- Facets use official tags only (auto or accepted), community tags have their own filter (PRD §4.3).
- Each facet's counts apply every other active filter, so a count is what you get by choosing that option.

Search (?q=) combines the FTS5 index (KPI name, display name, definition text, tag labels; Porter stemming) with
query expansion through the vocabulary (`glossary.label_index` over `glossary.combined`, i.e. the effective
vocabulary): a synonym of a KPI brings its definitions, a synonym of a Category or Business line concept brings the
definitions tagged with it, a division's name its definitions. Each result says why it matched.
"""

import re
from collections import Counter

from flask import render_template, request, url_for
from markupsafe import Markup, escape
from rdflib import URIRef
from rdflib.namespace import SKOS

from kpi_catalog.auth import PUBLIC_STATUSES, current_user, visible
from kpi_catalog.db import get_db
from kpi_catalog.fields import GRAINS, METRIC_TYPES, STATUSES
from kpi_catalog.vocab import browse as vocab_browse
from kpi_catalog.vocab import glossary, skos
from kpi_catalog.web.kpis import DEF_COLUMNS, DEF_JOINS, STATUS_LABELS
from kpi_catalog.web.vocabulary import effective

FILTERS = ("division", "category", "business_line", "measure_type", "metric_type", "grain", "status", "tag", "letter")
MIN_EXPANSION = 3  # characters before a query is matched inside vocabulary labels
MIN_PREFIX = 3  # a shorter word matches whole words only ("m" in "M/M"), not every word that starts with it
HIT = "\x01"  # highlight() puts this before every matched term
LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)] + ["#"]


# ---- Data ------------------------------------------------------------------------------------------------------

def definitions(con) -> list[dict]:
    """Every definition the visitor may see, with its official and community tags."""
    cond, params = visible("d")
    rows = {r["definition_id"]: {**dict(r), "official": [], "community": []} for r in con.execute(
        f"SELECT {DEF_COLUMNS} FROM definitions d {DEF_JOINS} WHERE {cond}"
        " ORDER BY k.name COLLATE NOCASE, v.name, d.display_name, d.definition_id", params)}
    if not rows:
        return []
    for t in con.execute(
            """SELECT dt.definition_id, t.kind, t.label, t.facet, t.concept_uri, dt.status, dt.confidence
                 FROM definition_tags dt JOIN tags t ON t.tag_id = dt.tag_id
                WHERE dt.status IS NULL OR dt.status <> 'rejected'
                ORDER BY t.facet = 'business_line', t.label"""):
        d = rows.get(t["definition_id"])
        if d is not None:
            (d["official"] if t["kind"] == "official" else d["community"]).append(dict(t))
    return list(rows.values())


def letter_of(name: str) -> str:
    first = name[:1].upper()
    return first if "A" <= first <= "Z" else "#"


# ---- Search ----------------------------------------------------------------------------------------------------

def _tokens(q: str) -> list[str]:
    return re.findall(r"\w+", q.casefold())


# How a result can match, in the order the "Why it matched" cell lists them.
REASON_KINDS = ("name", "text", "tag", "community", "synonym", "division", "measure")


def _highlight(label: str, needle: str) -> Markup:
    """`label` with every occurrence of `needle` (case ignored) in <mark>."""
    if len(label.casefold()) != len(label):  # casefold changed the length (e.g. "ß"): positions wouldn't line up
        return escape(label)
    folded, out, i = label.casefold(), Markup(), 0
    while (j := folded.find(needle, i)) >= 0:
        out += escape(label[i:j]) + Markup("<mark>") + escape(label[j:j + len(needle)]) + Markup("</mark>")
        i = j + len(needle)
    return out + escape(label[i:])


def search(con, q: str, rows: list[dict]) -> dict[str, list[dict]]:
    """Definition ID → why it matched, for the definitions in `rows` that match `q` (best matches first).

    Each reason is `{kind, label, direct, via}`, one per kind and label: a KPI's synonyms, or the synonyms through
    which a tag, division or measure type matched, are grouped under it in `via` (marked up, the query highlighted).
    `direct` is true if the label matched by itself; the template then leaves `via` out."""
    tokens = _tokens(q)
    if not tokens:
        return {}
    by_id = {d["definition_id"]: d for d in rows}
    found: dict[str, dict[tuple, dict]] = {}
    needle = " ".join(tokens)

    def add(definition_id, kind, label=None, via=None):
        if definition_id not in by_id:
            return
        r = found.setdefault(definition_id, {}).setdefault(
            (kind, label), {"kind": kind, "label": label, "direct": False, "via": []})
        if via is None:
            r["direct"] = True
        elif (marked := _highlight(via, needle)) not in r["via"]:
            r["via"].append(marked)

    # 1. Full text (FTS5): name, definition text, tags. highlight() marks the terms each column matched, so the
    #    reasons follow the index exactly, stemming ("budgeting" ~ "Budget") and prefixes included.
    fts_query = " AND ".join(f'"{t}"*' if len(t) >= MIN_PREFIX else f'"{t}"' for t in tokens)
    marked = ", ".join(f"highlight(definitions_fts, {col}, char(1), char(2))" for col in range(1, 5))
    for def_id, kpi_name, display_name, text, tag_labels in con.execute(
            f"SELECT definition_id, {marked} FROM definitions_fts WHERE definitions_fts MATCH ? ORDER BY rank",
            (fts_query,)):
        if def_id not in by_id:
            continue
        if HIT in kpi_name or HIT in display_name:
            add(def_id, "name")
        for label in (tag_labels or "").split(";"):
            if HIT in label:
                label = label.replace(HIT, "").replace("\x02", "").strip()
                community = any(t["label"] == label for t in by_id[def_id]["community"])
                add(def_id, "community" if community else "tag", label)
        if HIT in (text or "") or def_id not in found:
            add(def_id, "text")

    # 2. Query expansion through the vocabulary (pref- and altLabels of every scheme).
    if len(needle) >= MIN_EXPANSION:
        g = glossary.combined(con, effective())
        index = glossary.label_index(g)
        lookup = skos.measure_types(g)
        for label, matches in index.items():
            if needle not in label:
                continue
            for m in matches:
                via = m.matched if m.alt else None
                if m.scheme == "KpiGlossary":
                    slug = m.uri.removeprefix(str(glossary.KPI))
                    for d in rows:
                        if d["kpi_slug"] == slug and m.alt:
                            add(d["definition_id"], "synonym", m.label, via)
                elif m.scheme in ("CategoryScheme", "BusinessLineScheme"):
                    for d in rows:
                        if any(t["concept_uri"] == m.uri for t in d["official"]):
                            add(d["definition_id"], "tag", m.label, via)
                elif m.scheme == "DivisionScheme":
                    for d in rows:
                        if d["division_name"] == m.label:
                            add(d["definition_id"], "division", m.label, via)
                elif m.scheme == "MeasureTypeScheme":
                    units = {u for u, c in lookup.items() if c.uri == m.uri}
                    for d in rows:
                        if d["unit"] in units:
                            add(d["definition_id"], "measure", m.label, via)
    return {i: sorted(rs.values(), key=lambda r: REASON_KINDS.index(r["kind"])) for i, rs in found.items()}


# ---- Facets ----------------------------------------------------------------------------------------------------

def category_scope(g, concept_id: str) -> set[str]:
    """The concept and every narrower concept (a perspective includes its themes)."""
    uri = vocab_browse.resolve(g, concept_id)
    if uri is None:
        return set()
    out, todo = {str(uri)}, [uri]
    while todo:
        current = todo.pop()
        for n in set(g.objects(current, SKOS.narrower)) | set(g.subjects(SKOS.broader, current)):
            if str(n) not in out:
                out.add(str(n))
                todo.append(n)
    return out


def matcher(g, key: str, value: str):
    """A test for one active filter."""
    if key == "division":
        return lambda d: d["division_code"] == value
    if key in ("category", "business_line"):
        scope = category_scope(g, value)
        return lambda d: any(t["concept_uri"] in scope for t in d["official"])
    if key == "measure_type":
        uri = vocab_browse.resolve(g, value)
        units = {u for u, c in skos.measure_types(g).items() if uri is not None and c.uri == str(uri)}
        return lambda d: d["unit"] in units
    if key in ("metric_type", "grain", "status"):
        return lambda d: d[key] == value
    if key == "tag":
        return lambda d: any(t["label"] == value for t in d["community"])
    if key == "letter":
        return lambda d: letter_of(d["kpi_name"]) == value
    return lambda d: True


def option_values(g, key: str, d: dict) -> set[str]:
    """The values `d` has for a facet (the options it would be counted under)."""
    if key == "division":
        return {d["division_code"]}
    if key in ("category", "business_line"):
        facet = key
        values = set()
        for t in d["official"]:
            if t["facet"] != facet:
                continue
            uri = URIRef(t["concept_uri"])
            values.add(vocab_browse.local_id(uri))
            for b in set(g.objects(uri, SKOS.broader)) | set(g.subjects(SKOS.narrower, uri)):
                values.add(vocab_browse.local_id(b))  # counted under its perspective too
        return values
    if key == "measure_type":
        c = skos.measure_types(g).get(d["unit"])
        return {vocab_browse.local_id(URIRef(c.uri))} if c else set()
    if key in ("metric_type", "grain", "status"):
        return {d[key]}
    if key == "tag":
        return {t["label"] for t in d["community"]}
    return {letter_of(d["kpi_name"])}


def facets(g, con, rows: list[dict], active: dict[str, str]) -> dict[str, list[dict]]:
    """Options with counts for every facet; each count applies every other active filter."""
    tests = {k: matcher(g, k, v) for k, v in active.items()}
    out = {}
    for key in FILTERS:
        others = [t for k, t in tests.items() if k != key]
        counts = Counter(v for d in rows if all(t(d) for t in others) for v in option_values(g, key, d))
        out[key] = counts
    return out


def category_options(g, scheme) -> list[dict]:
    """Options for a two-level facet: perspectives (or business lines), with their themes indented."""
    opts = []
    for node in vocab_browse.tree(g, scheme):
        opts.append({"id": node["id"], "label": node["label"], "level": 0, "prefix": ""})
        for child in node["children"]:  # non-breaking spaces: browsers collapse ordinary ones in <option>
            opts.append({"id": child["id"], "label": child["label"], "level": 1, "prefix": "\u00a0\u00a0\u00a0\u2013 "})
    return opts


# ---- View ------------------------------------------------------------------------------------------------------

def browse_page():
    con = get_db()
    g = effective()
    user = current_user()
    q = (request.args.get("q") or "").strip()
    active = {k: request.args[k] for k in FILTERS if request.args.get(k)}
    rows = definitions(con)
    reasons = search(con, q, rows) if q else None
    if reasons is not None:
        order = {i: n for n, i in enumerate(reasons)}
        exact = q.casefold()  # a KPI named exactly like the query comes first ("Turnover" before Inventory Turnover)
        rows = sorted((d for d in rows if d["definition_id"] in reasons),
                      key=lambda d: (exact not in (d["kpi_name"].casefold(), d["display_name"].casefold()),
                                     order[d["definition_id"]]))
        for d in rows:
            d["reasons"] = reasons[d["definition_id"]]
    counts = facets(g, con, rows, active)
    tests = [matcher(g, k, v) for k, v in active.items()]
    shown = [d for d in rows if all(t(d) for t in tests)]

    divisions = [dict(r) for r in con.execute("SELECT code, name FROM divisions ORDER BY name")]
    statuses = [s for s in STATUSES if s in PUBLIC_STATUSES or user is not None]
    measure = [{"id": vocab_browse.local_id(URIRef(c.uri)), "label": c.label}
               for c in sorted({c.uri: c for c in skos.measure_types(g).values()}.values(), key=lambda c: c.label)]
    community = sorted({t["label"] for d in rows for t in d["community"]}, key=str.casefold)
    labels = {
        "division": {d["code"]: d["name"] for d in divisions},
        "category": {o["id"]: o["label"] for o in category_options(g, skos.KV.CategoryScheme)},
        "business_line": {o["id"]: o["label"] for o in category_options(g, skos.KV.BusinessLineScheme)},
        "measure_type": {m["id"]: m["label"] for m in measure},
        "status": STATUS_LABELS,
    }

    def link(**changes):
        params = {"q": q or None, **active, **changes}
        return url_for("browse", **{k: v for k, v in params.items() if v})

    chips = [{"key": k, "label": labels.get(k, {}).get(v, v), "remove": link(**{k: None})} for k, v in active.items()]
    kpi_count = len({d["kpi_id"] for d in shown})
    return render_template(
        "browse.html", title=f"Search: {q}" if q else "Browse KPIs",
        q=q, active=active, rows=shown, counts=counts, chips=chips, link=link, kpi_count=kpi_count,
        divisions=divisions, statuses=statuses, grains=GRAINS, metric_types=METRIC_TYPES, measure=measure,
        categories=category_options(g, skos.KV.CategoryScheme),
        business_lines=category_options(g, skos.KV.BusinessLineScheme),
        community=community, letters=LETTERS, status_labels=STATUS_LABELS,
    )
