"""Review queue (UC8, W13, PRD §4.5, §9 F12): /review, needs definition.approve.

Lists the definitions waiting for review in the divisions where the user may approve (Admin: all). A side panel
(?id=) shows one; Approve, Request changes and Reject write a reviews row and move the status as in PRD §4.5:
approved → approved, changes_requested → back to draft, rejected → rejected. Several checked rows can be approved
at once. Nobody decides their own definition, and only in_review definitions can be decided.
"""

from flask import abort, flash, redirect, render_template, request, url_for

from kpi_catalog.auth import current_user, divisions_with, forbid, has_permission, require
from kpi_catalog.db import get_db, index_definition
from kpi_catalog.web.editor import _next_id, _now
from kpi_catalog.web.kpis import DEF_COLUMNS, DEF_JOINS, STATUS_LABELS, official_tags

# Status filter: (key, label, SQL condition on d and the latest review r). Only "pending" can be decided.
FILTERS = {
    "pending": ("Pending review", "d.status = 'in_review'"),
    "changes": ("Changes requested", "d.status = 'draft' AND r.decision = 'changes_requested'"),
    "rejected": ("Rejected", "d.status = 'rejected'"),
}
DECISIONS = {"approved": "approved", "changes_requested": "draft", "rejected": "rejected"}
NEEDS_COMMENT = ("changes_requested", "rejected")
MAX_COMMENT = 2000


def _latest_review_join() -> str:
    return """LEFT JOIN reviews r ON r.review_id = (
                  SELECT r2.review_id FROM reviews r2 WHERE r2.definition_id = d.definition_id
                   ORDER BY r2.reviewed_at DESC, r2.review_id DESC LIMIT 1)"""


def queue(con, user, status: str, division: str | None, newest_first: bool) -> list[dict]:
    """The rows of the queue: definitions in the user's approve-divisions matching the status filter."""
    divisions = divisions_with(user, "definition.approve")
    if division:
        divisions = [d for d in divisions if d == division]
    if not divisions:
        return []
    rows = con.execute(
        f"""SELECT {DEF_COLUMNS}, r.decision AS review_decision, r.comment AS review_comment
              FROM definitions d {DEF_JOINS} {_latest_review_join()}
             WHERE d.division_id IN ({", ".join("?" * len(divisions))}) AND {FILTERS[status][1]}
             ORDER BY d.updated_at {"DESC" if newest_first else "ASC"}, d.definition_id""",
        divisions,
    )
    return [dict(r) for r in rows]


def _params() -> dict:
    """The current filters, normalised, to rebuild links and redirects."""
    status = request.values.get("status", "pending")
    return {
        "status": status if status in FILTERS else "pending",
        "division": request.values.get("division") or None,
        "sort": "oldest" if request.values.get("sort") == "oldest" else "newest",
    }


@require("definition.approve")
def review_queue():
    con = get_db()
    user = current_user()
    p = _params()
    rows = queue(con, user, p["status"], p["division"], p["sort"] == "newest")
    selected = None
    if request.args.get("id"):
        selected = next((r for r in rows if r["definition_id"] == request.args["id"]), None)
        if selected is None:  # not in this view: look it up within the user's scope
            row = con.execute(f"SELECT {DEF_COLUMNS} FROM definitions d {DEF_JOINS} WHERE d.definition_id = ?",
                              (request.args["id"],)).fetchone()
            if row and has_permission(user, "definition.approve", row["division_id"]):
                selected = dict(row)
        if selected:
            selected["tags"] = official_tags(con, [selected["definition_id"]])
            selected["can_decide"] = selected["status"] == "in_review" and selected["owner_user_id"] != user["user_id"]
    scope = divisions_with(user, "definition.approve")
    divisions = [dict(r) for r in con.execute(
        f"SELECT division_id, name FROM divisions WHERE division_id IN ({', '.join('?' * len(scope))}) ORDER BY name",
        scope)]
    return render_template(
        "review.html", title="Review Queue", rows=rows, selected=selected, params=p,
        filters=FILTERS, divisions=divisions, status_labels=STATUS_LABELS,
        counts={key: len(queue(con, user, key, p["division"], True)) for key in FILTERS},
    )


@require("definition.approve")
def decide():
    """POST /review/decide: definition_id (one or more, approve only for several), decision, comment."""
    con = get_db()
    user = current_user()
    p = _params()
    ids = list(dict.fromkeys(i for i in request.form.getlist("definition_id") if i))
    decision = request.form.get("decision", "")
    comment = (request.form.get("comment") or "").strip()
    back = url_for("review", status=p["status"], division=p["division"], sort=p["sort"])
    panel = url_for("review", status=p["status"], division=p["division"], sort=p["sort"], id=ids[0]) if len(ids) == 1 else back

    if decision not in DECISIONS or not ids:
        abort(400, description="Choose a decision and at least one definition.")
    if len(ids) > 1 and decision != "approved":
        abort(400, description="Only Approve can be applied to several definitions at once.")
    if decision in NEEDS_COMMENT and not comment:
        flash("Add a comment: the owner needs to know what to change." if decision == "changes_requested"
              else "Add a comment explaining why the definition is rejected.", "error")
        return redirect(panel)
    if len(comment) > MAX_COMMENT:
        flash(f"Keep the comment under {MAX_COMMENT} characters.", "error")
        return redirect(panel)

    rows = []
    for definition_id in ids:
        row = con.execute("SELECT definition_id, division_id, owner_user_id, status, display_name FROM definitions"
                          " WHERE definition_id = ?", (definition_id,)).fetchone()
        if row is None:
            abort(404)
        if not has_permission(user, "definition.approve", row["division_id"]):
            forbid("definition.approve", row["division_id"])
        if row["owner_user_id"] == user["user_id"]:
            abort(403, description="You can't review your own definition (separation of duties).")
        if row["status"] != "in_review":
            flash(f"{row['display_name']} ({definition_id}) is no longer waiting for review; nothing was changed.",
                  "error")
            return redirect(back)
        rows.append(row)

    now = _now()
    with con:
        for row in rows:
            con.execute(
                "INSERT INTO reviews (review_id, definition_id, reviewer_user_id, decision, comment, reviewed_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (_next_id(con, "reviews", "review_id", "REV-"), row["definition_id"], user["user_id"], decision,
                 comment, now),
            )
            con.execute("UPDATE definitions SET status = ?, updated_at = ? WHERE definition_id = ?",
                        (DECISIONS[decision], now, row["definition_id"]))
            index_definition(con, row["definition_id"])
    verb = {"approved": "Approved", "changes_requested": "Changes requested for", "rejected": "Rejected"}[decision]
    names = ", ".join(r["display_name"] for r in rows)
    flash(f"{verb} {names}." if len(rows) == 1 else f"{verb} {len(rows)} definitions: {names}.")
    return redirect(back)
