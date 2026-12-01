"""The annotated dataset deliverable (task D9, PRD §4.5, §9 F17).

    uv run kpi-catalog annotate [--db instance/catalog.sqlite] [--out data/annotated]

`write()` fills `data/annotated/` from a built database: the seed's tables with the seed's columns (tags and
definition_tags now with the official tags), `similarity_flags.csv`, the seed's `excluded.csv`, and
`definitions_annotated.csv`, a flat file with one row per definition. It covers every definition, whatever its
status, like `data/seed/`. Curator decisions are included if the database has any.

`flat_csv(con, statuses)` is the flat file alone; the Downloads page serves it for the public statuses only, so a
download never shows more than the site does (PRD §4.5 visibility).
"""

import csv
import io
import shutil
import sqlite3
from collections import defaultdict
from pathlib import Path

from rdflib import RDF, Graph
from rdflib.namespace import SKOS

from kpi_catalog.vocab import glossary, skos
from kpigen.paths import ROOT, SEED
from kpigen.write import SEED_TABLES, schema_columns

ANNOTATED = ROOT / "data" / "annotated"
TABLES = [*SEED_TABLES, "similarity_flags"]
FLAT = "definitions_annotated.csv"
SEP = " | "  # several themes, business lines or community tags of one definition
FACETS = {"category": "theme", "business_line": "business_line"}
FLAT_COLUMNS = [
    "definition_id", "kpi_id", "kpi_name", "kpi_uri", "display_name", "division", "division_uri", "status",
    "version", "superseded_by_id", "definition_text", "formula", "unit", "grain",
    "measure_type", "measure_type_uri", "metric_type", "metric_type_uri",
    *(f"{name}{part}" for name in FACETS.values() for part in ("", "_uri", "_confidence", "_source", "_status")),
    "community_tags", "origin", "origin_ref",
]


class AnnotatedError(Exception):
    pass


def _cell(v) -> str:
    return "" if v is None else str(v)


def _csv(header, rows) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(header)
    w.writerows([_cell(v) for v in row] for row in rows)
    return out.getvalue()


def table_csv(con: sqlite3.Connection, table: str) -> str:
    """One table, with schema.sql's columns, in insertion order: a table the app didn't touch equals its seed file."""
    cols = schema_columns()[table]
    return _csv(cols, con.execute(f"SELECT {', '.join(cols)} FROM {table} ORDER BY rowid"))


def flat_rows(con: sqlite3.Connection, statuses: tuple[str, ...] | None = None, g: Graph | None = None) -> list[dict]:
    """One dict per definition (of these statuses; all if None), by definition ID. Rejected tags are left out. With
    several tags in a facet, the cells hold them in the same order: tags a person added first (no confidence), then
    by confidence. A KPI with only drafts has no glossary concept, so no URI. `g` is the whole vocabulary."""
    g = g if g is not None else glossary.combined(con)
    measure_types = skos.measure_types(g)
    metric_types = {str(n): (str(g.value(c, SKOS.prefLabel)), str(c)) for c, n in g.subject_objects(SKOS.notation)
                    if n.datatype == skos.KV.MetricTypeCode}
    tags = defaultdict(list)
    for t in con.execute("SELECT dt.definition_id, t.label, t.concept_uri, t.facet, dt.confidence, dt.source, dt.status"
                         " FROM definition_tags dt JOIN tags t USING (tag_id)"
                         " WHERE t.kind = 'community' OR dt.status <> 'rejected'"
                         " ORDER BY dt.confidence IS NOT NULL, dt.confidence DESC, t.label"):
        tags[t["definition_id"], t["facet"]].append(t)
    rows = []
    for d in con.execute("SELECT d.*, k.slug, k.name AS kpi_name, v.name AS division FROM definitions d"
                         " JOIN kpis k USING (kpi_id) JOIN divisions v USING (division_id) ORDER BY d.definition_id"):
        if statuses is not None and d["status"] not in statuses:
            continue
        row = {c: d[c] for c in FLAT_COLUMNS if c in d.keys()}
        kpi = glossary.kpi_concept(d["slug"])
        row["kpi_uri"] = str(kpi) if (kpi, RDF.type, SKOS.Concept) in g else None
        row["division_uri"] = str(glossary.division_concept(d["division"]))
        mt = measure_types[d["unit"]]
        row["measure_type"], row["measure_type_uri"] = mt.label, mt.uri
        row["metric_type"], row["metric_type_uri"] = metric_types[d["metric_type"]]
        for facet, name in FACETS.items():
            found = tags[d["definition_id"], facet]
            for part, key in (("", "label"), ("_uri", "concept_uri"), ("_confidence", "confidence"),
                              ("_source", "source"), ("_status", "status")):
                row[name + part] = SEP.join(_cell(t[key]) for t in found)
        row["community_tags"] = SEP.join(t["label"] for t in tags[d["definition_id"], None])
        rows.append(row)
    return rows


def flat_csv(con: sqlite3.Connection, statuses: tuple[str, ...] | None = None, g: Graph | None = None) -> str:
    return _csv(FLAT_COLUMNS, ([r.get(c) for c in FLAT_COLUMNS] for r in flat_rows(con, statuses, g)))


def write(con: sqlite3.Connection, out: Path = ANNOTATED) -> Path:
    """Write the whole dataset to `out` (its README is hand-written and left alone). Refuses the seed folder, and a
    database that the ML batch hasn't tagged."""
    out = Path(out)
    if out.resolve() == SEED.resolve():
        raise AnnotatedError(f"{out} is the seed, which only kpigen writes; choose another folder.")
    if not con.execute("SELECT 1 FROM definition_tags WHERE source = 'ml' LIMIT 1").fetchone():
        raise AnnotatedError("The database has no ML tags; run `uv run kpi-catalog build` first.")
    files = {f"{t}.csv": table_csv(con, t) for t in TABLES}
    files[FLAT] = flat_csv(con)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        with (out / name).open("w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    shutil.copyfile(SEED / "excluded.csv", out / "excluded.csv")
    return out
