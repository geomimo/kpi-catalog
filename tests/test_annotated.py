"""The annotated dataset and the Downloads page (task D9, PRD §4.5, §9 F17)."""

import csv
import io
import shutil
import sqlite3

import pytest
from rdflib import RDF, Graph, URIRef
from rdflib.namespace import SKOS
from test_tagger import fake_encode

from kpi_catalog import annotated, cli, db
from kpi_catalog.auth import PUBLIC_STATUSES
from kpi_catalog.vocab import glossary
from kpi_catalog.web import create_app
from kpigen.paths import SCHEMA, SEED
from kpigen.validate import load_seed
from kpigen.write import SEED_TABLES

EMMA, KATERINA, NOAH = "USR-005", "USR-007", "USR-053"
DRAFT = "DEF-0310"  # Katerina's draft in Commercial
DEPRECATED = "DEF-0025"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    path = tmp_path_factory.mktemp("annotated") / "catalog.sqlite"
    cli.build(path, encode=fake_encode)
    return path


@pytest.fixture
def path(built, tmp_path):
    return shutil.copy(built, tmp_path / "catalog.sqlite")


@pytest.fixture
def con(path):
    c = db.connect(path)
    yield c
    c.close()


@pytest.fixture
def out(con, tmp_path):
    return annotated.write(con, tmp_path / "annotated")


def read(text):
    return list(csv.DictReader(io.StringIO(text)))


def flat(out):
    return {r["definition_id"]: r for r in read((out / annotated.FLAT).read_text(encoding="utf-8"))}


def test_files_load_back_into_the_schema(out, con):
    """Same layout as the seed: the seed loader takes it, and the flags fit their table too."""
    loaded = load_seed(out)
    for table in SEED_TABLES:
        n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        assert loaded.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == n, table
    flags = read((out / "similarity_flags.csv").read_text(encoding="utf-8"))
    assert len(flags) == con.execute("SELECT count(*) FROM similarity_flags").fetchone()[0] > 0
    cols = list(flags[0])
    loaded.executemany(f"INSERT INTO similarity_flags ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                       [[r[c] or None for c in cols] for r in flags])
    loaded.close()


def test_only_the_tag_tables_differ_from_the_seed(out):
    changed = {t for t in [*SEED_TABLES, "excluded"]
               if (out / f"{t}.csv").read_bytes() != (SEED / f"{t}.csv").read_bytes()}
    assert changed == {"tags", "definition_tags"}
    for t in changed:  # seed rows first, unchanged
        assert (out / f"{t}.csv").read_text(encoding="utf-8").startswith((SEED / f"{t}.csv").read_text(encoding="utf-8"))


def test_writing_twice_gives_the_same_files(con, out, tmp_path):
    again = annotated.write(con, tmp_path / "again")
    assert {p.name: p.read_bytes() for p in out.iterdir()} == {p.name: p.read_bytes() for p in again.iterdir()}


def test_flat_file_has_every_definition_with_both_facets(out, con):
    rows = flat(out)
    assert list(next(iter(rows.values()))) == annotated.FLAT_COLUMNS
    assert set(rows) == {r[0] for r in con.execute("SELECT definition_id FROM definitions")}
    for i, r in rows.items():
        for name in annotated.FACETS.values():
            parts = [r[f"{name}{p}"] for p in ("", "_uri", "_confidence", "_source", "_status")]
            if i == DEPRECATED:
                assert parts == [""] * 5
            else:
                assert all(parts), i
                assert set(parts[3].split(annotated.SEP)) == {"ml"} and set(parts[4].split(annotated.SEP)) == {"auto"}
            assert len({p.count(annotated.SEP) for p in parts}) == 1  # cells line up


def test_every_uri_is_a_concept_with_that_label(out, con):
    g = glossary.combined(con)
    for r in flat(out).values():
        for label, uri in (("kpi_name", "kpi_uri"), ("division", "division_uri"), ("measure_type", "measure_type_uri"),
                           ("metric_type", "metric_type_uri"), ("theme", "theme_uri"),
                           ("business_line", "business_line_uri")):
            for l, u in zip(r[label].split(annotated.SEP), r[uri].split(annotated.SEP), strict=True):
                if not u:
                    assert uri == "kpi_uri" or r["definition_id"] == DEPRECATED
                    continue
                assert (URIRef(u), RDF.type, SKOS.Concept) in g
                assert str(g.value(URIRef(u), SKOS.prefLabel)) == l


def test_curator_decisions_are_included_and_rejected_tags_left_out(con):
    tags = {r["facet"]: r for r in con.execute("SELECT t.facet, t.tag_id FROM definition_tags dt JOIN tags t USING (tag_id)"
                                               " WHERE dt.definition_id = 'DEF-0301' AND dt.source = 'ml'"
                                               " ORDER BY dt.confidence")}
    con.execute("UPDATE definition_tags SET status = 'rejected' WHERE definition_id = 'DEF-0301' AND source = 'ml'"
                " AND tag_id IN (SELECT tag_id FROM tags WHERE facet = 'category')")
    con.execute("UPDATE definition_tags SET status = 'accepted' WHERE definition_id = 'DEF-0301' AND tag_id = ?",
                (tags["business_line"]["tag_id"],))
    new = con.execute("SELECT tag_id, label FROM tags WHERE facet = 'category' AND tag_id NOT IN"
                      " (SELECT tag_id FROM definition_tags WHERE definition_id = 'DEF-0301') LIMIT 1").fetchone()
    con.execute("INSERT INTO definition_tags VALUES ('DEF-0301', ?, 'curator', NULL, 'accepted', ?,"
                " '2026-12-01T10:00:00Z')", (new["tag_id"], KATERINA))
    row = next(r for r in annotated.flat_rows(con) if r["definition_id"] == "DEF-0301")
    assert (row["theme"], row["theme_confidence"], row["theme_source"], row["theme_status"]) == \
        (new["label"], "", "curator", "accepted")
    assert "accepted" in row["business_line_status"]


def test_refuses_the_seed_folder_and_an_untagged_database(con, seed_db, tmp_path):
    before = {p.name: p.read_bytes() for p in SEED.iterdir() if p.is_file()}
    with pytest.raises(annotated.AnnotatedError):
        annotated.write(con, SEED)
    assert before == {p.name: p.read_bytes() for p in SEED.iterdir() if p.is_file()}
    untagged = db.connect(seed_db)
    with pytest.raises(annotated.AnnotatedError):
        annotated.write(untagged, tmp_path / "no")
    untagged.close()
    assert not (tmp_path / "no").exists()


def test_command(path, tmp_path, capsys):
    assert cli.main(["annotate", "--db", str(path), "--out", str(tmp_path / "x")]) == 0
    assert (tmp_path / "x" / annotated.FLAT).exists()
    assert cli.main(["annotate", "--db", str(path), "--out", str(SEED)]) == 1
    assert cli.main(["annotate", "--db", str(tmp_path / "none.sqlite"), "--out", str(tmp_path / "y")]) == 1
    assert not (tmp_path / "none.sqlite").exists() and not (tmp_path / "y").exists()


@pytest.mark.parametrize("user_id", [None, EMMA, KATERINA, NOAH])
def test_downloaded_csv_holds_public_definitions_only(path, con, user_id):
    """The same file for everyone: a draft's owner and the Admin don't get unpublished definitions here either."""
    client = create_app({"DATABASE": str(path), "TESTING": True}).test_client()
    with client.session_transaction() as s:
        if user_id:
            s["user_id"] = user_id
    page = client.get("/downloads").get_data(as_text=True)
    assert "/downloads/definitions_annotated.csv" in page and "/downloads/kpi-vocabulary.export.ttl" in page
    response = client.get("/downloads/definitions_annotated.csv")
    assert response.content_type.startswith("text/csv") and "attachment" in response.headers["Content-Disposition"]
    rows = read(response.get_data(as_text=True))
    public = {r[0] for r in con.execute("SELECT definition_id FROM definitions WHERE status IN (?, ?)", PUBLIC_STATUSES)}
    assert {r["definition_id"] for r in rows} == public and DRAFT not in public
    assert f"{len(public)} approved and deprecated" in page


def test_downloaded_vocabulary(path, con):
    client = create_app({"DATABASE": str(path), "TESTING": True}).test_client()
    response = client.get("/downloads/kpi-vocabulary.export.ttl")
    assert response.content_type.startswith("text/turtle")
    assert set(Graph().parse(data=response.get_data(as_text=True), format="turtle")) == set(glossary.combined(con))


def test_schema_covers_every_exported_table():
    con = sqlite3.connect(":memory:")
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    for t in annotated.TABLES:
        from_db = [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
        assert annotated.schema_columns()[t] == from_db
