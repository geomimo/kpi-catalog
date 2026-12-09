"""Community tags (W14, PRD §4.3, §9 F14) and their promotion into the vocabulary (W16, F15).

- Adding: any logged-in user (`tag.add_community`) tags a definition they may see with free text. An existing
  community tag with the same label is reused; otherwise a new one is created (`TAG-<number>`, like the seed's).
- Managing: a user with `tag.manage` in a division where the tag is used (a Curator there; the Admin always) can, from the KPI
  page, merge a tag into another (its taggings move over and it disappears) or promote it:
  * as a synonym of a Category or Business line concept: the label becomes an altLabel (a `vocab_label_edits`
    row, so the TTL is never touched) and the taggings move to that concept's official tag (curator, accepted);
  * as a synonym of the KPI itself: an altLabel on its KPI Glossary concept (`kpi:<slug>`, applied by
    `glossary.combined`); KPI concepts have no official tags, so the community taggings are removed;
  * as a new Category or Business line concept (`vocab_concepts`), whose new official tag gets the taggings.
  The vocabulary export (`/downloads`, `vocab/export.turtle`) then carries the label.
- Listing (`/curate/community-tags`, any logged-in user): the tags most used first, each with the KPIs that carry it
  and a link that filters `/kpis` by it. A user with `tag.manage` sees only the tags they may manage, each with a
  link to its "Manage #tag" panel and the other tags spelled alike (`northstar` / `north-star`), the likely merges;
  everyone else gets a read-only list of every tag on the definitions they may see.
"""

import re

from flask import abort, flash, redirect, render_template, request, url_for
from rdflib import URIRef
from rdflib.namespace import SKOS

from kpi_catalog.auth import current_user, forbid, has_permission, require, visible
from kpi_catalog.db import get_db, index_definition
from kpi_catalog.vocab import browse, glossary, skos
from kpi_catalog.web.editor import _now
from kpi_catalog.web.vocab_manage import manageable_schemes, record, resync_tags, scheme_concepts, validate_concept
from kpi_catalog.web.vocabulary import effective

MAX_LABEL = 40
LABEL_RE = re.compile(r"^[\w][\w &+./%-]*$")  # letters, digits, spaces and a few separators


# ---- Reading -------------------------------------------------------------------------------------------------

def community_tag(con, tag_id: str):
    row = con.execute("SELECT tag_id, label FROM tags WHERE tag_id = ? AND kind = 'community'", (tag_id,)).fetchone()
    if row is None:
        abort(404)
    return dict(row)


def usage(con, tag_id: str) -> list[dict]:
    """Every definition carrying the tag: {definition_id, division_id, kpi_slug}."""
    return [dict(r) for r in con.execute(
        """SELECT dt.definition_id, d.division_id, k.slug AS kpi_slug FROM definition_tags dt
             JOIN definitions d ON d.definition_id = dt.definition_id JOIN kpis k ON k.kpi_id = d.kpi_id
            WHERE dt.tag_id = ?""", (tag_id,))]


def can_manage(user, con, tag_id: str) -> bool:
    """tag.manage in at least one division where the tag is used. Community tags are shared by all divisions and
    almost every one spans several, so requiring every division would leave them to the Admin alone."""
    if user is None:
        return False
    divisions = {u["division_id"] for u in usage(con, tag_id)}
    return any(has_permission(user, "tag.manage", d) for d in divisions)


def merge_targets(con, tag_id: str) -> list[dict]:
    """The other community tags, alphabetically (case ignored): {tag_id, label, count}."""
    return [dict(r) for r in con.execute(
        """SELECT t.tag_id, t.label, count(dt.definition_id) AS count FROM tags t
             LEFT JOIN definition_tags dt ON dt.tag_id = t.tag_id
            WHERE t.kind = 'community' AND t.tag_id <> ?
            GROUP BY t.tag_id ORDER BY t.label COLLATE NOCASE, t.tag_id""", (tag_id,))]


def manage_panel(con, user, tag_id: str, kpi: dict) -> dict | None:
    """What the KPI page's "Manage #tag" panel needs, or None if the user may not manage the tag."""
    tag = con.execute("SELECT tag_id, label FROM tags WHERE tag_id = ? AND kind = 'community'", (tag_id,)).fetchone()
    if tag is None or not can_manage(user, con, tag_id):
        return None
    g = effective()
    schemes = manageable_schemes(g)
    for s in schemes:
        s["concepts"] = scheme_concepts(g, URIRef(s["uri"]))
    uses = usage(con, tag_id)
    return {**dict(tag), "uses": len(uses), "kpis": len({u["kpi_slug"] for u in uses}),
            "merge_targets": merge_targets(con, tag_id), "schemes": schemes, "kpi": kpi}

# ---- Listing (UC7) -------------------------------------------------------------------------------------------

def spelling_key(label: str) -> str:
    """Labels that differ only in case, spaces or punctuation share a key: `northstar`, `North-Star`."""
    return re.sub(r"[^0-9a-z]", "", label.casefold())


def community_tag_rows(con, user) -> list[dict]:
    """Community tags, most used first: {tag_id, label, count, kpis, manage_href, alike}. A curator gets the tags they
    may manage (with manage_href and alike); anyone else every tag on the definitions they may see (read-only)."""
    cond, params = visible("d")
    tagged = con.execute(
        f"""SELECT t.tag_id, t.label, k.slug, k.name, d.division_id FROM tags t
              JOIN definition_tags dt ON dt.tag_id = t.tag_id
              JOIN definitions d ON d.definition_id = dt.definition_id JOIN kpis k ON k.kpi_id = d.kpi_id
             WHERE t.kind = 'community' AND d.status <> 'deprecated' AND {cond}
             ORDER BY k.name COLLATE NOCASE""", params).fetchall()
    tags: dict[str, dict] = {}
    for r in tagged:
        t = tags.setdefault(r["tag_id"], {"tag_id": r["tag_id"], "label": r["label"], "count": 0, "kpis": {},
                                          "own_slug": None})
        t["count"] += 1
        t["kpis"].setdefault(r["slug"], r["name"])
        if t["own_slug"] is None and has_permission(user, "tag.manage", r["division_id"]):
            t["own_slug"] = r["slug"]  # open the panel on a KPI of the user's own division
    curator = has_permission(user, "tag.manage")
    rows = [t for t in tags.values() if not curator or can_manage(user, con, t["tag_id"])]
    by_key: dict[str, list[dict]] = {}
    for t in rows:
        by_key.setdefault(spelling_key(t["label"]), []).append(t)
    for t in rows:
        slug = t.pop("own_slug") or next(iter(t["kpis"]))
        t["manage_href"] = url_for("kpi", slug=slug, manage_tag=t["tag_id"]) + "#manage-tag" if curator else None
        t["kpis"] = [{"slug": s, "name": n} for s, n in t["kpis"].items()]
        t["alike"] = [o["label"] for o in by_key[spelling_key(t["label"])] if o is not t] if curator else []
    return sorted(rows, key=lambda t: (-t["count"], t["label"].casefold()))


@require("tag.add_community")
def community_tags_page():
    user = current_user()
    rows = community_tag_rows(get_db(), user)
    return render_template("community_tags.html", title="Community Tags", rows=rows,
                           curator=has_permission(user, "tag.manage"), alike=sum(1 for r in rows if r["alike"]))


# ---- Adding (W14) --------------------------------------------------------------------------------------------

def _back(default: str) -> str:
    target = request.form.get("next") or ""
    return target if target.startswith("/") and not target.startswith("//") else default


def _next_tag_id(con) -> str:
    n = con.execute("SELECT max(CAST(substr(tag_id, 5) AS INTEGER)) FROM tags WHERE tag_id GLOB 'TAG-[0-9]*'"
                    ).fetchone()[0] or 0
    return f"TAG-{n + 1:03d}"


def clean_label(raw: str) -> tuple[str, str | None]:
    """The label as stored, and an error message if it can't be used."""
    label = re.sub(r"\s+", " ", (raw or "").strip().lstrip("#"))
    if not label:
        return label, "Type a tag."
    if len(label) > MAX_LABEL:
        return label, f"Keep tags under {MAX_LABEL} characters."
    if not LABEL_RE.match(label):
        return label, "Use letters, digits, spaces and - _ & + . / % only."
    return label, None


def add_tag(definition_id: str | None = None):
    """POST /definitions/<id>/tags (or /tags/add with definition_id in the form): label (and next).
    Needs tag.add_community; the definition must be one the user may see."""
    definition_id = definition_id or request.form.get("definition_id", "")
    con = get_db()
    user = current_user()
    if not has_permission(user, "tag.add_community"):
        forbid("tag.add_community")
    cond, params = visible("d")
    d = con.execute(f"SELECT d.definition_id, d.display_name FROM definitions d WHERE d.definition_id = ? AND {cond}",
                    [definition_id, *params]).fetchone()
    if d is None:
        abort(404)
    back = _back(url_for("definition", definition_id=definition_id))
    label, error = clean_label(request.form.get("label", ""))
    if error:
        flash(error, "error")
        return redirect(back)
    now = _now()
    with con:
        tag = con.execute("SELECT tag_id FROM tags WHERE kind = 'community' AND label = ?", (label,)).fetchone()
        if tag is None:
            tag_id = _next_tag_id(con)
            con.execute("INSERT INTO tags (tag_id, kind, label, facet, concept_uri, created_by, created_at)"
                        " VALUES (?, 'community', ?, NULL, NULL, ?, ?)", (tag_id, label, user["user_id"], now))
        else:
            tag_id = tag["tag_id"]
        if con.execute("SELECT 1 FROM definition_tags WHERE definition_id = ? AND tag_id = ?",
                       (definition_id, tag_id)).fetchone():
            flash(f"{d['display_name']} already has the tag #{label}.", "error")
            return redirect(back)
        con.execute("INSERT INTO definition_tags (definition_id, tag_id, source, confidence, status, tagged_by,"
                    " tagged_at) VALUES (?, ?, 'user', NULL, NULL, ?, ?)", (definition_id, tag_id, user["user_id"], now))
        index_definition(con, definition_id)
    flash(f"Tagged {d['display_name']} with #{label}.")
    return redirect(back)


# ---- Managing (W16) ------------------------------------------------------------------------------------------

def _guard(tag_id: str):
    con = get_db()
    user = current_user()
    tag = community_tag(con, tag_id)
    if not can_manage(user, con, tag_id):
        forbid("tag.manage")
    return con, user, tag


def _reindex(con, definition_ids) -> None:
    for i in definition_ids:
        index_definition(con, i)


def merge_tag(tag_id: str):
    """POST /tags/<id>/merge: into (another community tag). The tag's taggings move to it, then it is deleted."""
    con, user, tag = _guard(tag_id)
    back = _back(url_for("home"))
    target = con.execute("SELECT tag_id, label FROM tags WHERE tag_id = ? AND kind = 'community'",
                         (request.form.get("into", ""),)).fetchone()
    if target is None or target["tag_id"] == tag_id:
        flash("Choose another community tag to merge into.", "error")
        return redirect(back)
    affected = [u["definition_id"] for u in usage(con, tag_id)]
    with con:
        con.execute("""INSERT OR IGNORE INTO definition_tags (definition_id, tag_id, source, confidence, status,
                           tagged_by, tagged_at)
                       SELECT definition_id, ?, source, NULL, NULL, tagged_by, tagged_at
                         FROM definition_tags WHERE tag_id = ?""", (target["tag_id"], tag_id))
        con.execute("DELETE FROM definition_tags WHERE tag_id = ?", (tag_id,))
        con.execute("DELETE FROM tags WHERE tag_id = ?", (tag_id,))
        _reindex(con, affected)
    flash(f"Merged #{tag['label']} into #{target['label']} ({len(affected)} tagging{'' if len(affected) == 1 else 's'}).")
    return redirect(back)


def promote_tag(tag_id: str):
    """POST /tags/<id>/promote: target = concept (concept id), kpi (kpi_slug) or new (facet, pref_label, broader,
    definition)."""
    con, user, tag = _guard(tag_id)
    back = _back(url_for("home"))
    g = effective()
    target = request.form.get("target", "")
    label = tag["label"]
    now = _now()

    if target == "concept":
        uri = browse.resolve(g, request.form.get("concept", ""))
        if uri is None or browse.scheme_of(g, uri) not in skos.FACETS.values():
            flash("Choose a Category or Business line concept.", "error")
            return redirect(back)
        new_concept = None
    elif target == "kpi":
        slug = request.form.get("kpi_slug", "")
        if con.execute("SELECT 1 FROM kpis WHERE slug = ?", (slug,)).fetchone() is None:
            abort(400, description="Unknown KPI.")
        uri = glossary.kpi_concept(slug)
        new_concept = None
    elif target == "new":
        facet = request.form.get("facet", "")
        if facet not in skos.FACETS:
            flash("Choose the Category or Business line scheme for the new concept.", "error")
            return redirect(back)
        form = {"pref_label": request.form.get("pref_label") or label, "definition": request.form.get("definition", ""),
                "broader": request.form.get("broader", "")}
        new_concept, errors = validate_concept(g, form, None, skos.FACETS[facet])
        if errors:
            flash("Not promoted: " + " ".join(errors.values()), "error")
            return redirect(back)
        uri = skos.new_concept_uri(g, new_concept["pref_label"])
    else:
        abort(400, description="Choose how to promote the tag.")

    affected = [u["definition_id"] for u in usage(con, tag_id)]
    with con:
        if new_concept is not None:
            con.execute("INSERT INTO vocab_concepts (concept_uri, scheme_uri, broader_uri, pref_label, definition,"
                        " created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (str(uri), str(skos.FACETS[facet]),
                         str(new_concept["broader"]) if new_concept["broader"] is not None else None,
                         new_concept["pref_label"], new_concept["definition"], user["user_id"], now))
        names = {str(x).casefold() for p in (SKOS.prefLabel, SKOS.altLabel) for x in g.objects(uri, p)}
        if new_concept is not None:
            names.add(new_concept["pref_label"].casefold())
        if label.casefold() not in names:  # the label becomes a synonym (altLabel) of the concept
            record(con, user, str(uri), "alt_label", "add", label, now)
        if target != "kpi":
            resync_tags(con, now)  # a new concept gets its official tag
            official = con.execute("SELECT tag_id FROM tags WHERE kind = 'official' AND concept_uri = ?",
                                   (str(uri),)).fetchone()["tag_id"]
            for definition_id in affected:
                existing = con.execute("SELECT status FROM definition_tags WHERE definition_id = ? AND tag_id = ?",
                                       (definition_id, official)).fetchone()
                if existing is None:
                    con.execute("INSERT INTO definition_tags (definition_id, tag_id, source, confidence, status,"
                                " tagged_by, tagged_at) VALUES (?, ?, 'curator', NULL, 'accepted', ?, ?)",
                                (definition_id, official, user["user_id"], now))
                elif existing["status"] != "accepted":
                    con.execute("UPDATE definition_tags SET status = 'accepted' WHERE definition_id = ? AND tag_id = ?",
                                (definition_id, official))
        con.execute("DELETE FROM definition_tags WHERE tag_id = ?", (tag_id,))
        con.execute("DELETE FROM tags WHERE tag_id = ?", (tag_id,))
        _reindex(con, affected)
    where = browse.label(glossary.combined(con), uri)
    moved = f"{len(affected)} tagging{'' if len(affected) == 1 else 's'}"
    if new_concept is not None:
        flash(f"Promoted #{label} to the new concept {where}; its {moved} use the new official tag. "
              "The vocabulary download includes it.")
    elif target == "kpi":
        flash(f"Promoted #{label}: it is now a synonym of the KPI {where}. The vocabulary download includes it.")
    else:
        flash(f"Promoted #{label}: it is now a synonym of {where}, and its {moved} use that official tag. "
              "The vocabulary download includes it.")
    return redirect(back)
