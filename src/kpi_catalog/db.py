"""The app database (PRD §4, §11): build instance/catalog.sqlite from schema.sql + data/seed/, official tags,
search index, Flask access.

Build it with `uv run kpi-catalog build` (this, then ML tagging and flags; M6), or untagged with
`uv run flask --app kpi_catalog.web init-db`.
"""

import os
import sqlite3
from pathlib import Path

import click
from flask import Flask, current_app, g
from flask.cli import with_appcontext

from kpi_catalog.vocab import skos
from kpigen.paths import ROOT, SCHEMA, SEED
from kpigen.validate import SeedError, fill_from_seed

INSTANCE = ROOT / "instance"
DATABASE = INSTANCE / "catalog.sqlite"

__all__ = ["DATABASE", "INSTANCE", "SeedError", "build", "build_search_index", "connect", "get_db", "index_definition",
           "init_app", "refresh_search_index"]


def connect(path: Path) -> sqlite3.Connection:
    """A connection with foreign keys enforced and rows readable by column name."""
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def build(db_path: Path = DATABASE, seed_dir: Path = SEED, schema: Path = SCHEMA) -> None:
    """Build the database from scratch: schema.sql, every seed CSV (foreign-key order), an official tag for every
    Category and Business line concept in the vocabulary (V3, PRD §4.3), then the search index. No ML tags yet.

    Any old file is deleted first. The build writes to a temporary file that only replaces the target once
    everything has loaded and passed PRAGMA foreign_key_check, so a failed build (SeedError) leaves no database.
    Called by `flask init-db` and by `kpi-catalog build` (M6), which then tags the result.
    """
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_name(db_path.name + ".building")
    db_path.unlink(missing_ok=True)
    tmp.unlink(missing_ok=True)
    try:
        con = connect(tmp)
        try:
            con.executescript(schema.read_text(encoding="utf-8"))
            fill_from_seed(con, seed_dir)
            with con:
                skos.ensure_official_tags(con, skos.effective_vocab(con))
            build_search_index(con)
        finally:
            con.close()
        os.replace(tmp, db_path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def build_search_index(con: sqlite3.Connection) -> None:
    """(Re)build the FTS5 table definitions_fts: one row per definition with its KPI name, display name,
    definition text and the labels of its tags (official and community; not the rejected ones, which are hidden).

    Safe to re-run whenever tags change (the ML batch, `tagger.run`, re-runs it after tagging). Every definition is
    indexed; the visibility rule (PRD §4.5) is applied when querying, by joining back to definitions.
    """
    with con:
        con.execute("DROP TABLE IF EXISTS definitions_fts")
        con.execute(
            "CREATE VIRTUAL TABLE definitions_fts USING fts5("
            " definition_id UNINDEXED, kpi_name, display_name, definition_text, tag_labels,"
            " tokenize = 'porter unicode61')"
        )
        con.execute(_FTS_INSERT)


# One row per definition; the WHERE clause is added for single-definition updates.
_FTS_INSERT = """
    INSERT INTO definitions_fts (definition_id, kpi_name, display_name, definition_text, tag_labels)
    SELECT d.definition_id, k.name, d.display_name, d.definition_text,
           (SELECT group_concat(t.label, ' ; ')
              FROM definition_tags dt JOIN tags t ON t.tag_id = dt.tag_id
             WHERE dt.definition_id = d.definition_id AND (dt.status IS NULL OR dt.status <> 'rejected'))
      FROM definitions d JOIN kpis k ON k.kpi_id = d.kpi_id
"""


def refresh_search_index(con: sqlite3.Connection) -> None:
    """Refresh every row of definitions_fts (after tag labels change, e.g. a concept renamed in Vocabulary
    Management). Runs in the caller's transaction."""
    con.execute("DELETE FROM definitions_fts")
    con.execute(_FTS_INSERT)


def index_definition(con: sqlite3.Connection, definition_id: str) -> None:
    """Refresh one definition's row in definitions_fts (after it is created or edited in the app). Runs in the
    caller's transaction."""
    con.execute("DELETE FROM definitions_fts WHERE definition_id = ?", (definition_id,))
    con.execute(_FTS_INSERT + " WHERE d.definition_id = ?", (definition_id,))


def get_db() -> sqlite3.Connection:
    """The current request's connection (opened on first use, closed at teardown)."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


@click.command("init-db")
@with_appcontext
def init_db_command() -> None:
    """Build instance/catalog.sqlite from schema.sql and data/seed/, without ML tags (deletes the old file)."""
    path = Path(current_app.config["DATABASE"])
    try:
        build(path)
    except SeedError as e:
        raise click.ClickException(str(e)) from e
    con = connect(path)
    counts = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("kpis", "definitions", "users")}
    con.close()
    click.echo(f"Built {path}: " + ", ".join(f"{n} {t}" for t, n in counts.items())
               + "; search index ready; no ML tags (use `uv run kpi-catalog build` for those).")


def init_app(app: Flask) -> None:
    app.config.setdefault("DATABASE", str(DATABASE))
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
