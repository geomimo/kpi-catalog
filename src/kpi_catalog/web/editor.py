"""Definition editor (W11, PRD §9 F10) and My Definitions (W12, F11).

- /definitions/new (needs definition.propose) and /definitions/<id>/edit. Who may edit (`can_edit`): a draft → its
  owner, users with definition.propose in its division, Admins; in_review and approved → Admins only, saved in
  place (status, owner and version unchanged) with an audit row in `definition_edits`; rejected and deprecated →
  nobody. Curators editing approved definitions is versioning (W20, PRD §14 Q7).
- "Save Draft" keeps a draft a draft, "Submit for Review" sets in_review; an Admin editing a published definition
  gets "Save changes". Validation happens on the server; errors are shown next to the fields and nothing is saved.
- Tags: official tags only (Category and Business line concepts from the tags table). A tag added by a user with
  tag.manage in the division is curator/accepted, anyone else's is user/auto and waits in /curate/tags. Removing a
  user or curator tag deletes it; removing an ML tag rejects it (ML tags are never deleted).
- /my-definitions: the user's own definitions by status, with the latest review comment and an Edit button.
- "Check suggestions" shows the form again with ML suggestions for what was typed (M8,
  ml.suggest.suggest_for_definition) and saves nothing; they also appear when a form that has text is opened.
"""

import json
import re
import sqlite3
from datetime import datetime, timezone

from flask import abort, flash, redirect, render_template, request, url_for

from kpi_catalog.auth import can_edit_definition, current_user, divisions_with, forbid, has_permission, require
from kpi_catalog.db import get_db, index_definition
from kpi_catalog.fields import GRAINS, METRIC_TYPES, UNITS
from kpi_catalog.ml.suggest import suggest_for_definition
from kpi_catalog.web.kpis import AUDIT_NAMES, DEF_COLUMNS, DEF_JOINS, FACET_LABELS, STATUS_LABELS

FORM_FIELDS = ("kpi_name", "new_kpi", "new_kpi_description", "division_id", "display_name", "definition_text",
               "formula", "unit", "grain", "metric_type", "source_table", "source_column", "owner_user_id")
MAX_SHORT = 200     # names, table and column names
MAX_LONG = 5000     # definition text, formula
AUDITED = AUDIT_NAMES  # fields an Admin's in-place edit can change (kpis.py names them for the History tab)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _next_id(con: sqlite3.Connection, table: str, column: str, prefix: str) -> str:
    """The next free ID, e.g. DEF-0311 (IDs are never reused or renumbered)."""
    n = con.execute(f"SELECT max(CAST(substr({column}, ?) AS INTEGER)) FROM {table} WHERE {column} LIKE ?",
                    (len(prefix) + 1, prefix + "%")).fetchone()[0] or 0
    return f"{prefix}{n + 1:04d}"


def _slug(con: sqlite3.Connection, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "kpi"
    slug, n = base, 2
    while con.execute("SELECT 1 FROM kpis WHERE slug = ?", (slug,)).fetchone():
        slug, n = f"{base}-{n}", n + 1
    return slug


def _members(con: sqlite3.Connection, division_ids: list[str]) -> dict[str, list[dict]]:
    """Users holding a role in each division (the possible owners there), by division_id."""
    if not division_ids:
        return {}
    rows = con.execute(
        f"""SELECT DISTINCT ur.division_id, u.user_id, u.full_name, u.job_title
              FROM user_roles ur JOIN users u ON u.user_id = ur.user_id
             WHERE ur.division_id IN ({", ".join("?" * len(division_ids))})
             ORDER BY u.full_name""",
        division_ids,
    )
    members: dict[str, list[dict]] = {d: [] for d in division_ids}
    for r in rows:
        members[r["division_id"]].append(dict(r))
    return members


def can_pick_owner(user: dict | None, division_id: str | None = None) -> bool:
    """Curators and admins may name another owner (they hold definition.edit there)."""
    return has_permission(user, "definition.edit", division_id)


can_edit = can_edit_definition  # the one rule, in auth.py


def has_reviews(con, definition_id: str) -> bool:
    return con.execute("SELECT 1 FROM reviews WHERE definition_id = ?", (definition_id,)).fetchone() is not None


# ---- Tags --------------------------------------------------------------------------------------------------------

def official_tag_options(con) -> dict[str, list[dict]]:
    """Every official tag (Category and Business line concepts), grouped by facet label, Categories first."""
    groups: dict[str, list[dict]] = {}
    for r in con.execute("SELECT tag_id, label, facet FROM tags WHERE kind = 'official'"
                         " ORDER BY facet = 'business_line', label"):
        groups.setdefault(FACET_LABELS.get(r["facet"], r["facet"]), []).append(dict(r))
    return groups


def current_tags(con, definition_id: str) -> list[dict]:
    """The definition's official tags that aren't rejected: {tag_id, label, source, status}."""
    return [dict(r) for r in con.execute(
        """SELECT dt.tag_id, t.label, dt.source, dt.status, dt.confidence FROM definition_tags dt
             JOIN tags t ON t.tag_id = dt.tag_id
            WHERE dt.definition_id = ? AND t.kind = 'official' AND dt.status <> 'rejected'
            ORDER BY t.facet = 'business_line', t.label""", (definition_id,))]


def sync_tags(con, user: dict, definition_id: str, division_id: str, chosen: set[str], now: str) -> None:
    """Make the definition's non-rejected official tags equal `chosen` (see the module docstring)."""
    existing = {r["tag_id"]: dict(r) for r in con.execute(
        "SELECT dt.tag_id, dt.source, dt.status FROM definition_tags dt JOIN tags t ON t.tag_id = dt.tag_id"
        " WHERE dt.definition_id = ? AND t.kind = 'official'", (definition_id,))}
    curator = has_permission(user, "tag.manage", division_id)
    for tag_id, t in existing.items():
        if tag_id in chosen:
            if t["status"] == "rejected":  # chosen again
                con.execute("UPDATE definition_tags SET status = ? WHERE definition_id = ? AND tag_id = ?",
                            ("accepted" if curator else "auto", definition_id, tag_id))
        elif t["status"] != "rejected":
            if t["source"] == "ml":
                con.execute("UPDATE definition_tags SET status = 'rejected' WHERE definition_id = ? AND tag_id = ?",
                            (definition_id, tag_id))
            else:
                con.execute("DELETE FROM definition_tags WHERE definition_id = ? AND tag_id = ?",
                            (definition_id, tag_id))
    for tag_id in sorted(chosen - set(existing)):
        con.execute(
            "INSERT INTO definition_tags (definition_id, tag_id, source, confidence, status, tagged_by, tagged_at)"
            " VALUES (?, ?, ?, NULL, ?, ?, ?)",
            (definition_id, tag_id, "curator" if curator else "user", "accepted" if curator else "auto",
             user["user_id"], now),
        )


# ---- Validation --------------------------------------------------------------------------------------------------

def validate(con: sqlite3.Connection, user: dict, form: dict, current: dict | None = None,
             tags: list[str] | None = None) -> tuple[dict, dict]:
    """Check the submitted form. Returns (clean values, {field: error message}).

    `current` is the definition being edited. What is locked comes from it, not from the form: the KPI concept,
    division and owner of a published definition; the division of a draft that was already submitted once (it has
    reviews). Users who may not pick an owner keep the current one."""
    v = {k: (form.get(k) or "").strip() for k in FORM_FIELDS}
    errors: dict[str, str] = {}
    published = current is not None and current["status"] != "draft"
    division_locked = current is not None and (published or has_reviews(con, current["definition_id"]))
    data: dict = {"new_kpi": v["new_kpi"] == "1" and not published}

    if published:
        data.update(kpi_id=current["kpi_id"], kpi_name=current["kpi_name"])
    else:
        kpi = con.execute("SELECT kpi_id, name FROM kpis WHERE name = ? COLLATE NOCASE", (v["kpi_name"],)).fetchone()
        if not v["kpi_name"]:
            errors["kpi_name"] = "Choose a KPI concept, or create a new one."
        elif len(v["kpi_name"]) > MAX_SHORT:
            errors["kpi_name"] = f"Keep the name under {MAX_SHORT} characters."
        elif data["new_kpi"]:
            if kpi:
                errors["kpi_name"] = f"“{kpi['name']}” already exists: pick it from the list instead of creating it again."
            if not v["new_kpi_description"]:
                errors["new_kpi_description"] = "Describe the new KPI concept in one neutral line (no division's view)."
            data.update(kpi_id=None, kpi_name=v["kpi_name"], kpi_description=v["new_kpi_description"])
        elif kpi is None:
            errors["kpi_name"] = "No KPI concept has this name. Pick one from the list, or tick “This is a new KPI concept”."
        else:
            data.update(kpi_id=kpi["kpi_id"], kpi_name=kpi["name"])

    if division_locked:
        data["division_id"] = current["division_id"]
    else:
        if v["division_id"] not in divisions_with(user, "definition.propose"):
            errors["division_id"] = "Choose one of the divisions where you may propose definitions."
        data["division_id"] = v["division_id"]

    data["display_name"] = v["display_name"] or data.get("kpi_name") or v["kpi_name"]
    if len(data["display_name"]) > MAX_SHORT:
        errors["display_name"] = f"Keep the name under {MAX_SHORT} characters."

    data["definition_text"] = v["definition_text"]
    if not v["definition_text"]:
        errors["definition_text"] = "Write the full definition: what is counted, how and when."
    elif len(v["definition_text"]) > MAX_LONG:
        errors["definition_text"] = f"Keep the definition under {MAX_LONG} characters."

    for field, options, label in (("unit", UNITS, "unit"), ("grain", GRAINS, "grain"),
                                  ("metric_type", METRIC_TYPES, "metric type")):
        if v[field] not in options:
            errors[field] = f"Choose a {label}."
        data[field] = v[field]

    data["formula"] = v["formula"] or None
    if not v["formula"] and v["metric_type"] != "base":
        errors["formula"] = "A formula is required unless the metric type is “base”."
    elif len(v["formula"]) > MAX_LONG:
        errors["formula"] = f"Keep the formula under {MAX_LONG} characters."

    for field in ("source_table", "source_column"):
        data[field] = v[field] or None
        if len(v[field]) > MAX_SHORT:
            errors[field] = f"Keep it under {MAX_SHORT} characters."

    official = {r[0] for r in con.execute("SELECT tag_id FROM tags WHERE kind = 'official'")}
    data["tags"] = set(tags or [])
    if not data["tags"] <= official:
        errors["tags"] = "Only official vocabulary tags (Category and Business line) can be chosen."

    # Owner: must hold a role in the definition's division (the seed's business rule, tests/test_seed_rules.py).
    if published:
        data["owner_user_id"] = current["owner_user_id"]
        return data, errors
    if can_pick_owner(user, data["division_id"]) and v["owner_user_id"]:
        owner = v["owner_user_id"]
    else:
        owner = (current or {}).get("owner_user_id") or user["user_id"]
    data["owner_user_id"] = owner
    if "division_id" not in errors and not con.execute(
            "SELECT 1 FROM user_roles WHERE user_id = ? AND division_id = ?", (owner, data["division_id"])).fetchone():
        division = con.execute("SELECT name FROM divisions WHERE division_id = ?", (data["division_id"],)).fetchone()
        errors["owner_user_id"] = (f"The owner must hold a role in {division['name']}. "
                                   "Pick someone from that division.")
    return data, errors


# ---- Saving ------------------------------------------------------------------------------------------------------

def save(con: sqlite3.Connection, user: dict, data: dict, status: str, definition_id: str | None = None) -> str:
    """Write a valid form as a new definition, or update `definition_id`; tags too. Returns the definition_id."""
    now = _now()
    with con:
        kpi_id = data["kpi_id"]
        if data["new_kpi"]:
            kpi_id = _next_id(con, "kpis", "kpi_id", "KPI-")
            con.execute("INSERT INTO kpis (kpi_id, slug, name, description, created_at) VALUES (?, ?, ?, ?, ?)",
                        (kpi_id, _slug(con, data["kpi_name"]), data["kpi_name"], data["kpi_description"], now))
        values = (kpi_id, data["division_id"], data["display_name"], data["definition_text"], data["metric_type"],
                  data["formula"], data["unit"], data["grain"], data["source_table"], data["source_column"],
                  data["owner_user_id"], status)
        if definition_id is None:
            definition_id = _next_id(con, "definitions", "definition_id", "DEF-")
            con.execute(
                """INSERT INTO definitions (kpi_id, division_id, display_name, definition_text, metric_type, formula,
                       unit, grain, source_table, source_column, owner_user_id, status, definition_id, version,
                       created_at, updated_at, origin, origin_ref)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'app', NULL)""",
                (*values, definition_id, now, now),
            )
        else:
            con.execute(
                """UPDATE definitions SET kpi_id = ?, division_id = ?, display_name = ?, definition_text = ?,
                       metric_type = ?, formula = ?, unit = ?, grain = ?, source_table = ?, source_column = ?,
                       owner_user_id = ?, status = ?, updated_at = ?
                   WHERE definition_id = ?""",
                (*values, now, definition_id),
            )
        sync_tags(con, user, definition_id, data["division_id"], data["tags"], now)
        index_definition(con, definition_id)
    return definition_id


def changes(con, current: dict, data: dict) -> list[dict]:
    """What an in-place edit changes: [{field, old, new}] (tags as sorted label lists)."""
    out = []
    for field in AUDITED:
        if field == "tags":
            old = sorted(t["label"] for t in current_tags(con, current["definition_id"]))
            labels = dict(con.execute("SELECT tag_id, label FROM tags"))
            new = sorted(labels[t] for t in data["tags"])
        else:
            old, new = current[field], data[field]
        if (old or None) != (new or None):
            out.append({"field": field, "old": old, "new": new})
    return out


def save_in_place(con, user: dict, current: dict, data: dict) -> bool:
    """An Admin's edit of a published definition: same status, owner and version; an audit row. Returns whether
    anything changed (nothing is written otherwise)."""
    diff = changes(con, current, data)
    if not diff:
        return False
    now = _now()
    with con:
        con.execute(
            """UPDATE definitions SET display_name = ?, definition_text = ?, metric_type = ?, formula = ?, unit = ?,
                   grain = ?, source_table = ?, source_column = ?, updated_at = ? WHERE definition_id = ?""",
            (data["display_name"], data["definition_text"], data["metric_type"], data["formula"], data["unit"],
             data["grain"], data["source_table"], data["source_column"], now, current["definition_id"]),
        )
        sync_tags(con, user, current["definition_id"], current["division_id"], data["tags"], now)
        con.execute("INSERT INTO definition_edits (edit_id, definition_id, edited_by, edited_at, changed_fields)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (_next_id(con, "definition_edits", "edit_id", "EDT-"), current["definition_id"], user["user_id"],
                     now, json.dumps(diff)))
        index_definition(con, current["definition_id"])
    return True


# ---- Views -------------------------------------------------------------------------------------------------------

def _latest_review(con, definition_id: str):
    return con.execute("""SELECT r.decision, r.comment, r.reviewed_at, u.full_name AS reviewer_name
                            FROM reviews r JOIN users u ON u.user_id = r.reviewer_user_id
                           WHERE r.definition_id = ? ORDER BY r.reviewed_at DESC, r.review_id DESC LIMIT 1""",
                       (definition_id,)).fetchone()


def _render(user: dict, form: dict, errors: dict, definition: dict | None = None, tags: list[str] | None = None,
            status: int = 200):
    con = get_db()
    division_ids = divisions_with(user, "definition.propose")
    divisions = [dict(r) for r in con.execute(
        f"SELECT division_id, name FROM divisions WHERE division_id IN ({', '.join('?' * len(division_ids))})"
        " ORDER BY name", division_ids)]
    pick_divisions = [d for d in divisions if can_pick_owner(user, d["division_id"])]
    members = _members(con, [d["division_id"] for d in pick_divisions])
    options = official_tag_options(con)
    labels = {t["tag_id"]: t for group in options.values() for t in group}
    if tags is None:
        tags = [t["tag_id"] for t in current_tags(con, definition["definition_id"])] if definition else []
    auto = {t["tag_id"] for t in current_tags(con, definition["definition_id"]) if t["status"] == "auto"} \
        if definition else set()
    published = bool(definition) and definition["status"] != "draft"
    sent_back = None
    if definition:
        latest = _latest_review(con, definition["definition_id"])
        if latest and latest["decision"] == "changes_requested" and definition["status"] == "draft":
            sent_back = dict(latest)
    return render_template(
        "editor.html",
        title="Edit KPI Definition" if definition else "Create New KPI Definition",
        definition=definition, form=form, errors=errors, published=published,
        division_locked=bool(definition) and (published or has_reviews(con, definition["definition_id"])),
        kpi_names=[r[0] for r in con.execute("SELECT name FROM kpis ORDER BY name")],
        divisions=divisions,
        owner_groups=[(d, members[d["division_id"]]) for d in pick_divisions],
        can_pick_owner=bool(pick_divisions) and not published,
        units=UNITS, grains=GRAINS, metric_types=METRIC_TYPES,
        tag_options=options, chosen_tags=[labels[t] for t in tags if t in labels], auto_tags=auto,
        sent_back=sent_back, status_labels=STATUS_LABELS,
        suggestions=suggest_for_definition(
            {**form, "definition_id": definition["definition_id"] if definition else None}),
    ), status


def _submit(user: dict, current: dict | None = None):
    con = get_db()
    form = request.form.to_dict()
    tags = request.form.getlist("tag_id")
    action = form.get("action")
    if action == "suggest":
        return _render(user, form, {}, current, tags)
    data, errors = validate(con, user, form, current, tags)
    published = current is not None and current["status"] != "draft"
    allowed = ("save",) if published else ("draft", "submit")
    if action not in allowed:
        errors["action"] = "Use “Save changes”." if published else "Use “Save Draft” or “Submit for Review”."
    if errors:
        return _render(user, form, errors, current, tags, status=422)
    if published:
        changed = save_in_place(con, user, current, data)
        flash("Changes saved and recorded in the definition's history." if changed else "No changes to save.")
        return redirect(url_for("definition", definition_id=current["definition_id"]))
    status = "in_review" if action == "submit" else "draft"
    definition_id = save(con, user, data, status, current["definition_id"] if current else None)
    flash("Submitted for review." if status == "in_review" else "Draft saved.")
    return redirect(url_for("definition", definition_id=definition_id))


@require("definition.propose")
def new_definition():
    user = current_user()
    if request.method == "POST":
        return _submit(user)
    divisions = divisions_with(user, "definition.propose")
    form = {
        "division_id": user["home_division_id"] if user["home_division_id"] in divisions else "",
        "owner_user_id": "" if user["admin"] else user["user_id"],
        "unit": "", "grain": "monthly", "metric_type": "",
        "kpi_name": request.args.get("kpi", ""),
    }
    return _render(user, form, {})


def edit_definition(definition_id: str):
    con = get_db()
    row = con.execute(f"SELECT {DEF_COLUMNS} FROM definitions d {DEF_JOINS} WHERE d.definition_id = ?",
                      (definition_id,)).fetchone()
    if row is None:
        abort(404)
    current = dict(row)
    user = current_user()
    if not can_edit(user, current):
        if current["status"] == "draft":
            forbid("definition.propose", current["division_id"])
        reason = {"deprecated": "Deprecated definitions are history and stay read-only; edit their successor.",
                  "rejected": "Rejected definitions can't be edited.",
                  }.get(current["status"], "Only Admins can edit a definition that is in review or approved; "
                                           "new versions of approved definitions come later (W20).")
        abort(403, description=reason)
    if request.method == "POST":
        return _submit(user, current)
    form = {k: current[k] or "" for k in ("division_id", "display_name", "definition_text", "formula", "unit", "grain",
                                          "metric_type", "source_table", "source_column", "owner_user_id")}
    form["kpi_name"] = current["kpi_name"]
    return _render(user, form, {}, current)


# ---- My Definitions (W12) ----------------------------------------------------------------------------------------

# Tabs as in the My Definitions wireframe; Rejected only appears when there is something in it.
MY_TABS = [("all", "All"), ("draft", "Draft"), ("in_review", "Pending Review"), ("approved", "Approved"),
           ("rejected", "Rejected")]
EMPTY_TABS = {"all": "You don't own any definitions yet.", "draft": "No drafts.",
              "in_review": "Nothing is waiting for review.", "approved": "None approved yet.",
              "rejected": "Nothing rejected."}
SHOW_COMMENT = ("in_review", "rejected")
# Why a row has no Edit button.
NOT_EDITABLE = {"in_review": "In review: can't be edited until a decision is made.",
                "approved": "Approved: changes come as a new version (later).",
                "rejected": "Rejected: start a new draft instead.",
                "deprecated": "Deprecated: superseded by a newer version."}


@require("definition.propose")
def my_definitions():
    con = get_db()
    user = current_user()
    rows = [dict(r) for r in con.execute(
        f"""SELECT {DEF_COLUMNS}, r.decision AS review_decision, r.comment AS review_comment,
                   r.reviewed_at, ru.full_name AS reviewer_name
              FROM definitions d {DEF_JOINS}
              LEFT JOIN reviews r ON r.review_id = (
                   SELECT r2.review_id FROM reviews r2 WHERE r2.definition_id = d.definition_id
                    ORDER BY r2.reviewed_at DESC, r2.review_id DESC LIMIT 1)
              LEFT JOIN users ru ON ru.user_id = r.reviewer_user_id
             WHERE d.owner_user_id = ?
             ORDER BY d.updated_at DESC, d.definition_id DESC""",
        (user["user_id"],),
    )]
    for d in rows:
        d["show_comment"] = d["review_comment"] and (
            d["status"] in SHOW_COMMENT or d["review_decision"] == "changes_requested")
        d["editable"] = d["status"] == "draft" and can_edit(user, d)
        d["edit_hint"] = None if d["editable"] else NOT_EDITABLE.get(d["status"])
    counts = {key: sum(1 for d in rows if key == "all" or d["status"] == key) for key, _ in MY_TABS}
    tab = request.args.get("tab", "all")
    tab = tab if tab in dict(MY_TABS) else "all"
    return render_template(
        "my_definitions.html",
        title="My Definitions",
        rows=[d for d in rows if tab == "all" or d["status"] == tab],
        tab=tab, tabs=[(k, label) for k, label in MY_TABS if k != "rejected" or counts[k] or tab == k],
        counts=counts, empty=EMPTY_TABS[tab], can_create=has_permission(user, "definition.propose"),
        status_labels=STATUS_LABELS,
    )
