"""Vocabulary Management (W21, PRD §5 Lifecycle, §9 F19): /vocabulary/manage, needs tag.manage in any division.

The vocabulary is company-wide, so editing isn't division-scoped. Nothing here writes to the TTL: concepts added
in the app go to `vocab_concepts`, every other change to `vocab_label_edits` (or, for an app-added concept, its
own row), and `skos.effective_vocab` applies them on top of the TTL for every reader. New and renamed Category and
Business line concepts are synced to the official tags straight away, so they can be used as tags at once.

Tabs: Categories (tree + concept form, "+ Add Category"), Relationships (skos:related), Synonyms (every altLabel,
homonym warnings), Details (read-only).
"""

from collections import defaultdict

from flask import abort, flash, redirect, render_template, request, url_for
from rdflib import URIRef
from rdflib.namespace import SKOS

from kpi_catalog.auth import current_user, require
from kpi_catalog.db import get_db, refresh_search_index
from kpi_catalog.vocab import browse, skos
from kpi_catalog.web.editor import _next_id, _now
from kpi_catalog.web.vocabulary import effective, graph, vocab_path

TABS = [("categories", "Categories"), ("relationships", "Relationships"), ("synonyms", "Synonyms"),
        ("details", "Details")]
MAX_LABEL = 200
MAX_DEFINITION = 2000


# ---- Reading -------------------------------------------------------------------------------------------------

def manageable_schemes(g) -> list[dict]:
    """The schemes whose concepts are tags: Category and Business line (from skos.FACETS, not a list here)."""
    return [{**browse.ref(g, scheme), "facet": facet} for facet, scheme in skos.FACETS.items()]


def tag_counts(con) -> dict[str, int]:
    """Concept URI → number of definitions tagged with it (official tags that aren't rejected)."""
    rows = con.execute("""SELECT t.concept_uri, count(DISTINCT dt.definition_id) FROM definition_tags dt
                            JOIN tags t ON t.tag_id = dt.tag_id
                           WHERE t.kind = 'official' AND dt.status <> 'rejected' GROUP BY t.concept_uri""")
    return {r[0]: r[1] for r in rows}


def app_concepts(con) -> set[str]:
    return {r[0] for r in con.execute("SELECT concept_uri FROM vocab_concepts")}


def descendants(g, uri) -> set:
    """Every narrower concept, all the way down (a broader term may not be one of them: no cycles)."""
    out, todo = set(), [uri]
    while todo:
        current = todo.pop()
        for n in set(g.objects(current, SKOS.narrower)) | set(g.subjects(SKOS.broader, current)):
            if n not in out:
                out.add(n)
                todo.append(n)
    return out


def ancestors(g, uri) -> set:
    out, todo = set(), [uri]
    while todo:
        current = todo.pop()
        for b in set(g.objects(current, SKOS.broader)) | set(g.subjects(SKOS.narrower, current)):
            if b not in out:
                out.add(b)
                todo.append(b)
    return out


def scheme_concepts(g, scheme) -> list[dict]:
    return sorted((browse.ref(g, c) for c in g.subjects(SKOS.inScheme, scheme)), key=lambda r: r["label"].casefold())


def manageable_concept(g, concept_id: str):
    """The concept's URI if it is a Category or Business line concept, else 404."""
    uri = browse.resolve(g, concept_id)
    if uri is None or browse.scheme_of(g, uri) not in skos.FACETS.values():
        abort(404)
    return uri


def delete_block(con, g, uri, counts) -> str | None:
    """Why the concept can't be deleted, or None if it can."""
    if str(uri) not in app_concepts(con):
        return "Defined in the seed vocabulary"
    used = con.execute("SELECT count(DISTINCT dt.definition_id) FROM definition_tags dt JOIN tags t USING (tag_id)"
                       " WHERE t.concept_uri = ?", (str(uri),)).fetchone()[0]
    if used:
        return f"Used by {used} definition{'' if used == 1 else 's'}"
    if descendants(g, uri):
        return "Has narrower terms"
    return None


def synonym_rows(con, g) -> list[dict]:
    """Every altLabel of the hand-authored (and app-added) concepts, with who added it."""
    added_by = {}
    for r in con.execute("""SELECT e.concept_uri, e.value, u.full_name FROM vocab_label_edits e
                              JOIN users u ON u.user_id = e.edited_by
                             WHERE e.kind = 'alt_label' AND e.action = 'add' ORDER BY e.edit_id"""):
        added_by[(r[0], r[1].casefold())] = r[2]
    rows = []
    for c, alt in g.subject_objects(SKOS.altLabel):
        scheme = browse.scheme_of(g, c)
        rows.append({"synonym": str(alt), "concept": browse.ref(g, c),
                     "scheme": browse.label(g, scheme) if scheme is not None else "",
                     "added_by": added_by.get((str(c), str(alt).casefold()), "Seed vocabulary")})
    return sorted(rows, key=lambda r: (r["synonym"].casefold(), r["concept"]["label"].casefold()))


def homonyms(rows) -> list[dict]:
    """Synonyms that appear on more than one concept."""
    by_label = defaultdict(list)
    for r in rows:
        by_label[r["synonym"].casefold()].append(r)
    return [{"synonym": rs[0]["synonym"], "concepts": [r["concept"] for r in rs]}
            for rs in by_label.values() if len({r["concept"]["uri"] for r in rs}) > 1]


def related_pairs(g) -> list[tuple[dict, dict]]:
    seen, pairs = set(), []
    for a, b in g.subject_objects(SKOS.related):
        key = frozenset((str(a), str(b)))
        if key not in seen and local_ok(a) and local_ok(b):
            seen.add(key)
            pairs.append(tuple(sorted((browse.ref(g, a), browse.ref(g, b)), key=lambda r: r["label"].casefold())))
    return sorted(pairs, key=lambda p: (p[0]["label"].casefold(), p[1]["label"].casefold()))


def local_ok(uri) -> bool:
    return str(uri).startswith(str(skos.KV))


# ---- Writing -------------------------------------------------------------------------------------------------

def record(con, user, concept: str, kind: str, action: str, value: str, now: str) -> None:
    con.execute("INSERT INTO vocab_label_edits (edit_id, concept_uri, kind, action, value, edited_by, edited_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (_next_id(con, "vocab_label_edits", "edit_id", "VED-"), concept, kind, action, value,
                 user["user_id"], now))


def resync_tags(con, now: str) -> None:
    """Official tags follow the effective vocabulary (new concepts get one, renamed ones get the new label), and so
    does search: the index holds the tag labels (W5)."""
    skos.sync_official_tags(con, skos.effective_vocab(con, vocab_path()), now)
    refresh_search_index(con)


def validate_concept(g, form: dict, uri=None, scheme=None) -> tuple[dict, dict]:
    """Preferred label (required, unique in the scheme), broader (same scheme, no cycle), synonyms (not the
    concept's own preferred label), definition (required)."""
    errors = {}
    label = (form.get("pref_label") or "").strip()
    definition = (form.get("definition") or "").strip()
    broader_id = (form.get("broader") or "").strip()
    scheme = scheme if scheme is not None else browse.scheme_of(g, uri)
    if not label:
        errors["pref_label"] = "A preferred label is required."
    elif len(label) > MAX_LABEL:
        errors["pref_label"] = f"Keep it under {MAX_LABEL} characters."
    elif any(browse.label(g, c).casefold() == label.casefold() and c != uri for c in g.subjects(SKOS.inScheme, scheme)):
        errors["pref_label"] = f"“{label}” is already a concept in this scheme."
    if not definition:
        errors["definition"] = "Write a definition: what the concept covers."
    elif len(definition) > MAX_DEFINITION:
        errors["definition"] = f"Keep it under {MAX_DEFINITION} characters."
    broader = None
    if broader_id:
        broader = browse.resolve(g, broader_id)
        if broader is None or browse.scheme_of(g, broader) != scheme:
            errors["broader"] = "Choose a broader term from the same scheme."
        elif uri is not None and (broader == uri or broader in descendants(g, uri)):
            errors["broader"] = "That would make the concept narrower than itself (a cycle)."
    synonyms, seen = [], set()
    for s in [*request.form.getlist("keep_alt"), *(form.get("new_alt") or "").split(";")]:
        s = s.strip()
        if not s or s.casefold() in seen:
            continue
        seen.add(s.casefold())
        if label and s.casefold() == label.casefold():
            errors["synonyms"] = f"“{s}” is the preferred label; a synonym must be a different name."
        elif len(s) > MAX_LABEL:
            errors["synonyms"] = f"Keep synonyms under {MAX_LABEL} characters."
        synonyms.append(s)
    return {"pref_label": label, "definition": definition, "broader": broader, "synonyms": synonyms}, errors


# ---- Views ---------------------------------------------------------------------------------------------------

def _render(form=None, errors=None, status=200, **extra):
    con = get_db()
    g = effective()
    tab = request.values.get("tab", "categories")
    tab = tab if tab in dict(TABS) else "categories"
    counts = tag_counts(con)
    ctx = {"tab": tab, "tabs": TABS, "errors": errors or {}, "form": form or {}, "counts": counts}
    if tab == "categories":
        schemes = manageable_schemes(g)
        for s in schemes:
            s["nodes"] = browse.tree(g, URIRef(s["uri"]))
            s["concepts"] = scheme_concepts(g, URIRef(s["uri"]))
        ctx["schemes"] = schemes
        concept_id = request.values.get("concept")
        if concept_id and not request.values.get("new"):
            uri = manageable_concept(g, concept_id)
            selected = browse.concept(g, uri)
            selected["scheme_uri"] = str(browse.scheme_of(g, uri))
            selected["blocked"] = {str(c) for c in descendants(g, uri)} | {str(uri)}
            selected["delete_block"] = delete_block(con, g, uri, counts)
            selected["count"] = counts.get(str(uri), 0)
            ctx["selected"] = selected
            ctx["open_ids"] = selected["ancestors"] | {selected["id"]}
        ctx["new"] = bool(request.values.get("new"))
    elif tab == "synonyms":
        rows = synonym_rows(con, g)
        f = (request.args.get("f") or "").strip()
        ctx.update(rows=[r for r in rows if not f or f.casefold() in r["synonym"].casefold()
                         or f.casefold() in r["concept"]["label"].casefold()],
                   homonyms=homonyms(rows), f=f)
    elif tab == "relationships":
        ctx["pairs"] = related_pairs(g)
        ctx["concepts"] = [c for s in manageable_schemes(g) for c in scheme_concepts(g, URIRef(s["uri"]))]
    else:
        ctx["all_schemes"] = browse.schemes(graph())
        ctx["vocab_file"] = vocab_path().name
        ctx["app_concepts"] = con.execute("SELECT count(*) FROM vocab_concepts").fetchone()[0]
        ctx["app_edits"] = con.execute("SELECT count(*) FROM vocab_label_edits").fetchone()[0]
    ctx.update(extra)
    return render_template("vocab_manage.html", title="Manage Controlled Vocabulary", **ctx), status


@require("tag.manage")
def manage():
    return _render()


@require("tag.manage")
def save_concept():
    """POST /vocabulary/manage/concept: the concept form (label, broader, synonyms, definition)."""
    con = get_db()
    user = current_user()
    g = effective()
    concept_id = request.form.get("concept", "")
    uri = manageable_concept(g, concept_id)
    data, errors = validate_concept(g, request.form, uri)
    if errors:
        flash("Nothing was saved: fix the fields marked below.", "error")
        return _render(form=request.form, errors=errors, status=422)
    now = _now()
    current = browse.concept(g, uri)
    old_broader = current["broader"][0]["uri"] if current["broader"] else ""
    new_broader = str(data["broader"]) if data["broader"] is not None else ""
    is_app = str(uri) in app_concepts(con)
    changed = 0
    with con:
        if is_app:
            con.execute("UPDATE vocab_concepts SET pref_label = ?, definition = ?, broader_uri = ? WHERE concept_uri = ?",
                        (data["pref_label"], data["definition"], new_broader or None, str(uri)))
            changed += (data["pref_label"] != current["label"]) + (data["definition"] != current["definition"]) \
                + (new_broader != old_broader)
        else:
            for kind, old, new in (("pref_label", current["label"], data["pref_label"]),
                                   ("definition", current["definition"], data["definition"]),
                                   ("broader", old_broader, new_broader)):
                if old != new:
                    record(con, user, str(uri), kind, "set", new, now)
                    changed += 1
        old_alts = {a.casefold(): a for a in current["alt_labels"]}
        new_alts = {a.casefold(): a for a in data["synonyms"]}
        for key in old_alts.keys() - new_alts.keys():
            record(con, user, str(uri), "alt_label", "remove", old_alts[key], now)
            changed += 1
        for key in new_alts.keys() - old_alts.keys():
            record(con, user, str(uri), "alt_label", "add", new_alts[key], now)
            changed += 1
        resync_tags(con, now)
    flash(f"Saved {data['pref_label']}." if changed else "No changes to save.")
    return redirect(url_for("vocab_manage", tab="categories", concept=browse.local_id(uri)))


@require("tag.manage")
def create_concept():
    """POST /vocabulary/manage/new: a new Category or Business line concept."""
    con = get_db()
    user = current_user()
    g = effective()
    facet = request.form.get("facet", "")
    if facet not in skos.FACETS:
        abort(400, description="Choose the Category or Business line scheme.")
    scheme = skos.FACETS[facet]
    data, errors = validate_concept(g, request.form, None, scheme)
    if errors:
        flash("Nothing was saved: fix the fields marked below.", "error")
        return _render(form=request.form, errors=errors, status=422, new=True)
    uri = skos.new_concept_uri(g, data["pref_label"])
    now = _now()
    with con:
        con.execute("INSERT INTO vocab_concepts (concept_uri, scheme_uri, broader_uri, pref_label, definition,"
                    " created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (str(uri), str(scheme), str(data["broader"]) if data["broader"] is not None else None,
                     data["pref_label"], data["definition"], user["user_id"], now))
        for s in data["synonyms"]:
            record(con, user, str(uri), "alt_label", "add", s, now)
        resync_tags(con, now)
    flash(f"Added {data['pref_label']} to {browse.label(g, scheme)}. It can be used as a tag now.")
    return redirect(url_for("vocab_manage", tab="categories", concept=browse.local_id(uri)))


@require("tag.manage")
def delete_concept():
    con = get_db()
    g = effective()
    uri = manageable_concept(g, request.form.get("concept", ""))
    reason = delete_block(con, g, uri, tag_counts(con))
    if reason:
        flash(f"Can't delete {browse.label(g, uri)}: {reason.lower()}.", "error")
        return redirect(url_for("vocab_manage", tab="categories", concept=browse.local_id(uri)))
    with con:
        con.execute("DELETE FROM tags WHERE kind = 'official' AND concept_uri = ?", (str(uri),))
        con.execute("DELETE FROM vocab_label_edits WHERE concept_uri = ? OR (kind = 'related' AND value = ?)",
                    (str(uri), str(uri)))
        con.execute("DELETE FROM vocab_concepts WHERE concept_uri = ?", (str(uri),))
    flash(f"Deleted {browse.label(g, uri)}.")
    return redirect(url_for("vocab_manage", tab="categories"))


@require("tag.manage")
def remove_synonym():
    """POST /vocabulary/manage/synonym/remove (Synonyms tab)."""
    con = get_db()
    g = effective()
    uri = browse.resolve(g, request.form.get("concept", ""))
    label = request.form.get("synonym", "")
    if uri is None or label.casefold() not in {str(a).casefold() for a in g.objects(uri, SKOS.altLabel)}:
        abort(404)
    with con:
        record(con, current_user(), str(uri), "alt_label", "remove", label, _now())
    flash(f"Removed the synonym “{label}” from {browse.label(g, uri)}.")
    return redirect(url_for("vocab_manage", tab="synonyms", f=request.form.get("f") or None))


@require("tag.manage")
def related():
    """POST /vocabulary/manage/related: add or remove a skos:related link between two concepts."""
    con = get_db()
    g = effective()
    action = request.form.get("action", "")
    a, b = browse.resolve(g, request.form.get("a", "")), browse.resolve(g, request.form.get("b", ""))
    if action not in ("add", "remove") or a is None or b is None:
        abort(400, description="Choose two concepts.")
    linked = (a, SKOS.related, b) in g
    error = None
    if action == "add":
        if a == b:
            error = "A concept can't be related to itself."
        elif linked:
            error = "These concepts are already related."
        elif b in ancestors(g, a) or a in ancestors(g, b):
            error = "One is a broader term of the other; SKOS keeps related and broader apart."
    elif not linked:
        error = "These concepts aren't related."
    if error:
        flash(error, "error")
        return redirect(url_for("vocab_manage", tab="relationships"))
    with con:
        record(con, current_user(), str(a), "related", action, str(b), _now())
    flash(f"{'Related' if action == 'add' else 'Unrelated'} {browse.label(g, a)} and {browse.label(g, b)}.")
    return redirect(url_for("vocab_manage", tab="relationships"))
