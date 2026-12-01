"""Downloads (D9, PRD §9 F17, §10): /downloads and its two files, open to everyone.

Both files are made from the live database, so decisions made in the app are in them. The CSV holds only the
definitions everyone may read (approved, deprecated), whoever is logged in; the full dataset is data/annotated/.
"""

from flask import Response, render_template

from kpi_catalog import annotated
from kpi_catalog.auth import PUBLIC_STATUSES
from kpi_catalog.db import get_db
from kpi_catalog.vocab import export
from kpi_catalog.web.vocabulary import graph


def index():
    marks = ", ".join("?" * len(PUBLIC_STATUSES))
    con = get_db()
    count = con.execute(f"SELECT count(*) FROM definitions WHERE status IN ({marks})", PUBLIC_STATUSES).fetchone()[0]
    total = con.execute("SELECT count(*) FROM definitions").fetchone()[0]
    return render_template("downloads.html", title="Downloads", count=count, hidden=total - count)


def _file(text: str, mimetype: str, name: str) -> Response:
    return Response(text, content_type=f"{mimetype}; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def vocabulary_ttl():
    return _file(export.turtle(get_db(), graph()), "text/turtle", export.EXPORT.name)


def definitions_csv():
    return _file(annotated.flat_csv(get_db(), PUBLIC_STATUSES, graph()), "text/csv", annotated.FLAT)
