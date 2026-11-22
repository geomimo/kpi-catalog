"""Validate ML-suggested tags (UC9, W15, PRD §4.3, §6, §9 F13): /curate/tags, needs tag.manage.

Scope: definitions in the divisions where the user holds tag.manage (Curator: own division; Admin: all). Pending
rows (at least one tag still "auto": suggested by ML, or added by a user without tag.manage in the editor) come
first: user-added ones, then the lowest ML confidence. ✓ accepts all of a definition's auto
tags; the side panel (?id=) sets the final official tags: kept ML tags → accepted, removed tags → rejected
(hidden on the KPI pages, kept in the database), new tags → curator tags (accepted). Only official tags created
from the vocabulary can be chosen; there is no free text and no hard-coded list.
"""

from flask import abort, flash, redirect, render_template, request, url_for

from kpi_catalog.auth import current_user, divisions_with, forbid, has_permission, require
from kpi_catalog.db import get_db, index_definition
from kpi_catalog.web.editor import _now
from kpi_catalog.web.kpis import DEF_COLUMNS, DEF_JOINS, FACET_LABELS, STATUS_LABELS

TABS = [("pending", "Pending validation"), ("validated", "Validated"), ("all", "All")]


def ml_tags(con, definition_ids: list[str]) -> dict[str, list[dict]]:
    """Every official tag row on these definitions (ML and curator, any status), by definition_id."""
    out: dict[str, list[dict]] = {i: [] for i in definition_ids}
    if not definition_ids:
        return out
    rows = con.execute(
        f"""SELECT dt.definition_id, dt.tag_id, dt.source, dt.status, dt.confidence, t.label, t.facet
              FROM definition_tags dt JOIN tags t ON t.tag_id = dt.tag_id
             WHERE t.kind = 'official' AND dt.definition_id IN ({", ".join("?" * len(definition_ids))})
             ORDER BY t.facet = 'business_line', dt.confidence DESC, t.label""",
        definition_ids,
    )
    for r in rows:
        out[r["definition_id"]].append(dict(r))
    return out


def rows_in_scope(con, user) -> list[dict]:
    """Definitions in the user's tag.manage divisions that carry ML or user-added tags, with their tags and
    validation state."""
    divisions = divisions_with(user, "tag.manage")
    if not divisions:
        return []
    defs = [dict(r) for r in con.execute(
        f"""SELECT {DEF_COLUMNS} FROM definitions d {DEF_JOINS}
             WHERE d.division_id IN ({", ".join("?" * len(divisions))})
               AND EXISTS (SELECT 1 FROM definition_tags dt JOIN tags t ON t.tag_id = dt.tag_id
                            WHERE dt.definition_id = d.definition_id AND t.kind = 'official'
                              AND dt.source IN ('ml', 'user'))""",
        divisions,
    )]
    tags = ml_tags(con, [d["definition_id"] for d in defs])
    for d in defs:
        d["tags"] = tags[d["definition_id"]]
        auto = [t for t in d["tags"] if t["status"] == "auto"]
        d["pending"] = bool(auto)
        # A user-added tag has no confidence: it sorts before every ML one.
        d["min_confidence"] = min((t["confidence"] if t["confidence"] is not None else -1.0 for t in auto),
                                  default=None)
    # Pending first, lowest ML confidence first (PRD §6); then by KPI.
    defs.sort(key=lambda d: (not d["pending"], d["min_confidence"] if d["pending"] else 0, d["kpi_name"],
                             d["division_name"], d["definition_id"]))
    return defs


def official_options(con) -> dict[str, list[dict]]:
    """Every official tag (one per Category and Business line concept), grouped by facet label."""
    groups: dict[str, list[dict]] = {}
    for r in con.execute("SELECT tag_id, label, facet FROM tags WHERE kind = 'official' ORDER BY facet = 'business_line', label"):
        groups.setdefault(FACET_LABELS.get(r["facet"], r["facet"]), []).append(dict(r))
    return groups


@require("tag.manage")
def tag_queue():
    con = get_db()
    user = current_user()
    rows = rows_in_scope(con, user)
    counts = {"pending": sum(r["pending"] for r in rows), "validated": sum(not r["pending"] for r in rows),
              "all": len(rows)}
    tab = request.args.get("tab", "pending")
    tab = tab if tab in dict(TABS) else "pending"
    shown = [r for r in rows if tab == "all" or (r["pending"] == (tab == "pending"))]
    selected = next((r for r in rows if r["definition_id"] == request.args.get("id")), None)
    if selected:
        selected["chosen"] = {t["tag_id"] for t in selected["tags"] if t["status"] != "rejected"}
    return render_template(
        "curate_tags.html", title="Validate ML-Suggested Tags", rows=shown, tab=tab, tabs=TABS, counts=counts,
        selected=selected, options=official_options(con) if selected else {}, status_labels=STATUS_LABELS,
    )


def _definition_for(user, definition_id: str):
    row = get_db().execute("SELECT definition_id, division_id, display_name FROM definitions WHERE definition_id = ?",
                           (definition_id,)).fetchone()
    if row is None:
        abort(404)
    if not has_permission(user, "tag.manage", row["division_id"]):
        forbid("tag.manage", row["division_id"])
    return row


def _back(definition_id: str | None = None):
    tab = request.form.get("tab", "pending")
    return redirect(url_for("curate_tags", tab=tab if tab in dict(TABS) else "pending", id=definition_id))


@require("tag.manage")
def accept_all():
    """POST /curate/tags/accept: accept every auto ML tag of one definition (the ✓ button)."""
    con = get_db()
    row = _definition_for(current_user(), request.form.get("definition_id", ""))
    with con:
        n = con.execute("UPDATE definition_tags SET status = 'accepted' WHERE definition_id = ? AND status = 'auto'",
                        (row["definition_id"],)).rowcount
        index_definition(con, row["definition_id"])
    flash(f"Accepted {n} tag{'' if n == 1 else 's'} on {row['display_name']}.")
    return _back()


@require("tag.manage")
def save_tags():
    """POST /curate/tags/save: the panel's final official tags for one definition."""
    con = get_db()
    user = current_user()
    row = _definition_for(user, request.form.get("definition_id", ""))
    definition_id = row["definition_id"]
    official = {r[0] for r in con.execute("SELECT tag_id FROM tags WHERE kind = 'official'")}
    chosen = set(request.form.getlist("tag_id"))
    if not chosen <= official:
        abort(400, description="Only official vocabulary tags can be chosen.")
    existing = {t["tag_id"]: t for t in ml_tags(con, [definition_id])[definition_id]}
    now = _now()
    with con:
        for tag_id, t in existing.items():
            status = "accepted" if tag_id in chosen else "rejected"
            if t["status"] != status:
                con.execute("UPDATE definition_tags SET status = ? WHERE definition_id = ? AND tag_id = ?",
                            (status, definition_id, tag_id))
        for tag_id in sorted(chosen - set(existing)):
            con.execute(
                "INSERT INTO definition_tags (definition_id, tag_id, source, confidence, status, tagged_by, tagged_at)"
                " VALUES (?, ?, 'curator', NULL, 'accepted', ?, ?)",
                (definition_id, tag_id, user["user_id"], now),
            )
        index_definition(con, definition_id)
    flash(f"Saved the tags of {row['display_name']}: {len(chosen)} official tag{'' if len(chosen) == 1 else 's'}.")
    return _back()
