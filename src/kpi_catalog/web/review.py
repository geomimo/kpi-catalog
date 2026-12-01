"""Review queue and Review Definition Detail (UC7, W13, PRD §4.5, §9 F12).

- /review (needs definition.approve): definitions waiting for review in the divisions where the user may approve
  (Admin: all), with filters; each row opens the detail page; checked rows can be approved at once.
- /review/<id> (needs definition.approve in that definition's division): the definition, its earlier reviews and
  Approve / Request Changes / Reject with a comment (required for the last two).
Both apply a decision through `apply_decision`: a reviews row, then the status as in PRD §4.5 (approved → approved,
changes_requested → draft, rejected → rejected). Only in_review definitions can be decided, and nobody decides
their own definition.
"""

from flask import abort, flash, redirect, render_template, request, url_for

from kpi_catalog.auth import can_edit_definition, current_user, divisions_with, forbid, has_permission, require
from kpi_catalog.db import get_db, index_definition
from kpi_catalog.web.editor import _next_id, _now
from kpi_catalog.web.kpis import DEF_COLUMNS, DEF_JOINS, STATUS_LABELS, official_tags, review_history

# Status filter: (label, SQL condition on d and its latest review r). Only "pending" can be decided.
FILTERS = {
    "pending": ("Pending review", "d.status = 'in_review'"),
    "changes": ("Changes requested", "d.status = 'draft' AND r.decision = 'changes_requested'"),
    "rejected": ("Rejected", "d.status = 'rejected'"),
}
DECISIONS = {"approved": "approved", "changes_requested": "draft", "rejected": "rejected"}
DECISION_LABELS = {"approved": "Approved", "changes_requested": "Changes requested", "rejected": "Rejected"}
NEEDS_COMMENT = ("changes_requested", "rejected")
MAX_COMMENT = 2000


class DecisionError(Exception):
    """A decision that can't be applied; `field` says where to show it (comment) or None for a page message."""

    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


def check_comment(decision: str, comment: str) -> None:
    if decision in NEEDS_COMMENT and not comment:
        raise DecisionError("Add a comment: the owner needs to know what to change." if decision == "changes_requested"
                            else "Add a comment explaining why the definition is rejected.", "comment")
    if len(comment) > MAX_COMMENT:
        raise DecisionError(f"Keep the comment under {MAX_COMMENT} characters.", "comment")


def apply_decision(con, user: dict, ids: list[str], decision: str, comment: str) -> list:
    """Decide every definition in `ids` at once, or none: checks permission (403), own definition (403), status
    and comment (DecisionError), then writes the reviews rows, the statuses and the search index. Returns the rows."""
    if decision not in DECISIONS or not ids:
        abort(400, description="Choose a decision and at least one definition.")
    check_comment(decision, comment)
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
            raise DecisionError(f"{row['display_name']} ({definition_id}) is no longer waiting for review; "
                                "nothing was changed.")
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
    return rows


def confirmation(decision: str, rows) -> str:
    verb = {"approved": "Approved", "changes_requested": "Changes requested for", "rejected": "Rejected"}[decision]
    names = ", ".join(r["display_name"] for r in rows)
    return f"{verb} {names}." if len(rows) == 1 else f"{verb} {len(rows)} definitions: {names}."


# ---- Queue ---------------------------------------------------------------------------------------------------

def queue(con, user, status: str, division: str | None, newest_first: bool) -> list[dict]:
    """The rows of the queue: definitions in the user's approve-divisions matching the status filter."""
    divisions = divisions_with(user, "definition.approve")
    if division:
        divisions = [d for d in divisions if d == division]
    if not divisions:
        return []
    rows = con.execute(
        f"""SELECT {DEF_COLUMNS}, r.decision AS review_decision, r.comment AS review_comment
              FROM definitions d {DEF_JOINS}
              LEFT JOIN reviews r ON r.review_id = (
                   SELECT r2.review_id FROM reviews r2 WHERE r2.definition_id = d.definition_id
                    ORDER BY r2.reviewed_at DESC, r2.review_id DESC LIMIT 1)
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
    scope = divisions_with(user, "definition.approve")
    divisions = [dict(r) for r in con.execute(
        f"SELECT division_id, name FROM divisions WHERE division_id IN ({', '.join('?' * len(scope))}) ORDER BY name",
        scope)]
    return render_template(
        "review.html", title="Review Queue", rows=queue(con, user, p["status"], p["division"], p["sort"] == "newest"),
        params=p, filters=FILTERS, divisions=divisions, status_labels=STATUS_LABELS,
        counts={key: len(queue(con, user, key, p["division"], True)) for key in FILTERS},
    )


@require("definition.approve")
def decide():
    """POST /review/decide: bulk Approve of the checked rows (one decision for several definitions)."""
    p = _params()
    back = url_for("review", status=p["status"], division=p["division"], sort=p["sort"])
    ids = list(dict.fromkeys(i for i in request.form.getlist("definition_id") if i))
    decision = request.form.get("decision", "")
    if len(ids) > 1 and decision != "approved":
        abort(400, description="Only Approve can be applied to several definitions at once.")
    try:
        rows = apply_decision(get_db(), current_user(), ids, decision, (request.form.get("comment") or "").strip())
    except DecisionError as e:
        flash(str(e), "error")
        return redirect(back)
    flash(confirmation(decision, rows))
    return redirect(back)


# ---- Review Definition Detail --------------------------------------------------------------------------------

def review_detail(definition_id: str):
    """GET/POST /review/<id>."""
    con = get_db()
    user = current_user()
    row = con.execute(f"SELECT {DEF_COLUMNS} FROM definitions d {DEF_JOINS} WHERE d.definition_id = ?",
                      (definition_id,)).fetchone()
    if row is None:
        abort(404)
    if not has_permission(user, "definition.approve", row["division_id"]):
        forbid("definition.approve", row["division_id"])
    d = dict(row)
    own = d["owner_user_id"] == user["user_id"]
    errors, comment = {}, ""
    if request.method == "POST":
        decision = request.form.get("decision", "")
        comment = (request.form.get("comment") or "").strip()
        try:
            rows = apply_decision(con, user, [definition_id], decision, comment)
        except DecisionError as e:
            if e.field is None:
                flash(str(e), "error")
                return redirect(url_for("review_detail", definition_id=definition_id))
            errors[e.field] = str(e)
        else:
            flash(confirmation(decision, rows))
            return redirect(url_for("review"))
    return render_template(
        "review_detail.html", title=f"Review Definition – {d['kpi_name']}", d=d,
        tags=official_tags(con, [definition_id]), reviews=review_history(con, definition_id),
        can_decide=d["status"] == "in_review" and not own, own=own, errors=errors, comment=comment,
        can_edit=can_edit_definition(user, d),
        status_labels=STATUS_LABELS, decision_labels=DECISION_LABELS,
    ), (422 if errors else 200)
