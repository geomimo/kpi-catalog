"""Governance dashboard (UC8, W17, PRD §4.4, §9 F16): /governance/flags, needs governance.manage.

Tabs: Conflicts (definitions_diverge), Duplicates (possible_synonym), Inconsistencies (unit_mismatch) and Tags (ML)
(a per-division summary that links to the validation queue). A side panel (?flag=) resolves one open flag; each
option maps onto an existing flag status, and "Fix unit" also corrects the definition's unit. The flags come from
`kpi-catalog build` (units M4, conflicts and duplicates M7).
"""

from pathlib import Path

import numpy as np
from flask import abort, current_app, flash, redirect, render_template, request, url_for

from kpi_catalog.auth import current_user, require
from kpi_catalog.db import get_db, index_definition
from kpi_catalog.fields import UNITS
from kpi_catalog.ml import similarity, tagger
from kpi_catalog.vocab import skos
from kpi_catalog.web.editor import _now

TABS = {
    "conflicts": ("Conflicts", "definitions_diverge"),
    "duplicates": ("Duplicates", "possible_synonym"),
    "inconsistencies": ("Inconsistencies", "unit_mismatch"),
    "tags": ("Tags (ML)", None),
}
EMPTY = {
    "conflicts": "No open conflicts. Similarity detection runs with `kpi-catalog build`.",
    "duplicates": "No open duplicates. Similarity detection runs with `kpi-catalog build`.",
    "inconsistencies": "No unit inconsistencies. The unit check runs with `kpi-catalog build`.",
}
# Resolve options per flag type: (key, label, resulting flag status).
OPTIONS = {
    "definitions_diverge": [("keep_both", "Keep both definitions (division-specific)", "dismissed"),
                            ("related", "Mark as related", "related")],
    "possible_synonym": [("merge", "Merge as synonym", "merged"),
                         ("related", "Mark as related", "related"),
                         ("not_duplicate", "Not a duplicate", "dismissed")],
    "unit_mismatch": [("fix_unit", "Fix unit", "fixed"),
                      ("unit_ok", "Unit is correct", "dismissed")],
}
FLAG_STATUS_LABELS = {"open": "Open", "merged": "Merged", "related": "Related", "dismissed": "Dismissed",
                      "fixed": "Fixed"}
MAX_COMMENT = 2000

FLAG_SQL = """
    SELECT f.flag_id, f.type, f.score, f.status, f.resolved_at, f.resolution_comment,
           ru.full_name AS resolved_by_name,
           a.definition_id AS a_id, a.display_name AS a_name, a.unit AS a_unit,
           a.formula AS a_formula, b.formula AS b_formula, ka.name AS a_kpi, ka.slug AS a_slug,
           va.name AS a_division,
           b.definition_id AS b_id, b.display_name AS b_name, kb.name AS b_kpi, kb.slug AS b_slug,
           vb.name AS b_division
      FROM similarity_flags f
      JOIN definitions a ON a.definition_id = f.a_definition_id
      JOIN kpis ka ON ka.kpi_id = a.kpi_id
      JOIN divisions va ON va.division_id = a.division_id
      LEFT JOIN definitions b ON b.definition_id = f.b_definition_id
      LEFT JOIN kpis kb ON kb.kpi_id = b.kpi_id
      LEFT JOIN divisions vb ON vb.division_id = b.division_id
      LEFT JOIN users ru ON ru.user_id = f.resolved_by
"""


def flags(con, flag_type: str, resolved: bool) -> list[dict]:
    order = "ASC" if flag_type == "definitions_diverge" else "DESC"  # the clearest case first
    rows = con.execute(FLAG_SQL + f" WHERE f.type = ? AND (f.status = 'open') = ? ORDER BY f.score {order}, f.flag_id",
                       (flag_type, not resolved))
    return [{**dict(r), "formulas_differ": similarity.formulas_differ(r["a_formula"], r["b_formula"])} for r in rows]


def predicted_measure_type(con, definition_id: str) -> tuple[str | None, str | None, float | None]:
    """(recorded measure type, predicted measure type, vote share) for a unit flag, recomputed from the saved
    embeddings with the unit check's own vote (tagger.unit_vote). No encoding happens. (None, None, None) if the
    database has no embeddings (built with init-db rather than kpi-catalog build)."""
    lookup = skos.measure_types(skos.effective_vocab(get_db()))
    unit = con.execute("SELECT unit FROM definitions WHERE definition_id = ?", (definition_id,)).fetchone()
    recorded = lookup[unit[0]].label if unit and unit[0] in lookup else None
    path = Path(current_app.config["DATABASE"]).with_name("embeddings.npy")
    if not path.exists():
        return recorded, None, None
    ids, vectors = tagger.load_embeddings(path)
    if definition_id not in ids:
        return recorded, None, None
    units = dict(con.execute("SELECT definition_id, unit FROM definitions"))
    own = [lookup[units[i]].label for i in ids]
    a = ids.index(definition_id)
    sims = vectors @ vectors[a]
    sims[a] = -np.inf
    predicted, share = tagger.unit_vote(sims, own)
    return recorded, predicted, share


def ml_tag_summary(con) -> list[dict]:
    """ML tags per division: how many are auto, accepted and rejected."""
    rows = con.execute(
        """SELECT v.name AS division, sum(dt.status = 'auto') AS auto, sum(dt.status = 'accepted') AS accepted,
                  sum(dt.status = 'rejected') AS rejected
             FROM definition_tags dt JOIN definitions d ON d.definition_id = dt.definition_id
             JOIN divisions v ON v.division_id = d.division_id
            WHERE dt.source = 'ml' GROUP BY v.division_id ORDER BY v.name""")
    return [dict(r) for r in rows]


@require("governance.manage")
def dashboard():
    con = get_db()
    tab = request.args.get("tab", "conflicts")
    tab = tab if tab in TABS else "conflicts"
    resolved = request.args.get("show") == "resolved"
    counts = {key: con.execute("SELECT count(*) FROM similarity_flags WHERE type = ? AND status = 'open'",
                               (flag_type,)).fetchone()[0]
              for key, (_, flag_type) in TABS.items() if flag_type}
    counts["tags"] = con.execute("SELECT count(*) FROM definition_tags WHERE source = 'ml' AND status = 'auto'"
                                 ).fetchone()[0]
    flag_type = TABS[tab][1]
    rows = flags(con, flag_type, resolved) if flag_type else []
    if flag_type == "unit_mismatch":
        for r in rows:
            r["recorded"], r["predicted"], r["share"] = predicted_measure_type(con, r["a_id"])
    selected = None
    if request.args.get("flag"):
        found = con.execute(FLAG_SQL + " WHERE f.flag_id = ?", (request.args["flag"],)).fetchone()
        if found:
            selected = dict(found)
            selected["options"] = OPTIONS[selected["type"]]
            if selected["type"] == "unit_mismatch":
                selected["recorded"], selected["predicted"], selected["share"] = predicted_measure_type(con, selected["a_id"])
                lookup = skos.measure_types(skos.effective_vocab(get_db()))
                selected["suggested_unit"] = next((u for u in UNITS if u in lookup and lookup[u].label == selected["predicted"]
                                                   and u != selected["a_unit"]), selected["a_unit"])
    return render_template(
        "governance.html", title="Governance Dashboard", tab=tab, tabs=TABS, counts=counts, rows=rows,
        resolved=resolved, selected=selected, empty=EMPTY.get(tab), summary=ml_tag_summary(con) if tab == "tags" else [],
        units=UNITS, flag_status_labels=FLAG_STATUS_LABELS,
    )


@require("governance.manage")
def resolve():
    """POST /governance/flags/resolve: flag_id, option, comment (optional), unit (for "Fix unit")."""
    con = get_db()
    user = current_user()
    flag = con.execute("SELECT flag_id, type, status, a_definition_id FROM similarity_flags WHERE flag_id = ?",
                       (request.form.get("flag_id", ""),)).fetchone()
    if flag is None:
        abort(404)
    tab = next(key for key, (_, t) in TABS.items() if t == flag["type"])
    back = url_for("governance_flags", tab=tab)
    if flag["status"] != "open":
        flash("This flag is already resolved; nothing was changed.", "error")
        return redirect(back)
    options = {key: status for key, _, status in OPTIONS[flag["type"]]}
    option = request.form.get("option", "")
    if option not in options:
        flash("Choose how to resolve the flag.", "error")
        return redirect(url_for("governance_flags", tab=tab, flag=flag["flag_id"]))
    comment = (request.form.get("comment") or "").strip() or None
    if comment and len(comment) > MAX_COMMENT:
        flash(f"Keep the comment under {MAX_COMMENT} characters.", "error")
        return redirect(url_for("governance_flags", tab=tab, flag=flag["flag_id"]))
    unit = request.form.get("unit", "")
    if option == "fix_unit" and unit not in UNITS:
        flash("Choose the correct unit.", "error")
        return redirect(url_for("governance_flags", tab=tab, flag=flag["flag_id"]))
    now = _now()
    with con:
        if option == "fix_unit":
            con.execute("UPDATE definitions SET unit = ?, updated_at = ? WHERE definition_id = ?",
                        (unit, now, flag["a_definition_id"]))
            index_definition(con, flag["a_definition_id"])
        con.execute("UPDATE similarity_flags SET status = ?, resolved_by = ?, resolved_at = ?, resolution_comment = ?"
                    " WHERE flag_id = ?", (options[option], user["user_id"], now, comment, flag["flag_id"]))
    flash(f"Flag resolved: {FLAG_STATUS_LABELS[options[option]].lower()}"
          + (f", unit set to {unit}." if option == "fix_unit" else "."))
    return redirect(back)
