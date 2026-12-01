"""Skosify on the whole vocabulary, hand-authored and generated schemes together (task V5, PRD §5).

Skosify logs SKOS violations (two prefLabels, a label that is both pref and alt, hierarchy cycles, related concepts
within one hierarchy) as *warnings* and repairs some of them on the way. So the test allows only the warnings
explained in reports/vocab_validation.md, requires that nothing was removed, and checks that planted faults are seen.
"""

import logging

import pytest
from rdflib import RDF, Graph, Literal
from rdflib.namespace import DCTERMS, RDFS, SKOS
from skosify import skosify

from kpi_catalog import db
from kpi_catalog.vocab import glossary
from kpi_catalog.vocab.skos import KV

EXPLAINED = "Multiple concept schemes found."  # six schemes in one vocabulary, by design


@pytest.fixture(scope="module")
def vocab(seed_db):
    con = db.connect(seed_db)
    yield glossary.combined(con)
    con.close()


def run(g, caplog):
    """Skosify's output graph and its unexplained warnings. `infer` applies rdfs:subPropertyOf, so that lineage
    counts as skos:related."""
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        out = skosify(g, infer=True)
    return out, [r.getMessage() for r in caplog.records
                 if r.levelno >= logging.WARNING and not r.getMessage().startswith(EXPLAINED)]


def test_no_unexplained_warnings_and_nothing_repaired(vocab, caplog):
    out, warnings = run(vocab, caplog)
    assert warnings == []
    assert set(vocab) - set(out) == set()


def test_every_scheme_is_labelled_with_its_title(vocab):
    for s in vocab.subjects(RDF.type, SKOS.ConceptScheme):
        assert list(vocab.objects(s, RDFS.label)) == list(vocab.objects(s, DCTERMS.title)) != []


@pytest.mark.parametrize("fault, message", [
    ((KV.Revenue, SKOS.altLabel, Literal("Revenue", lang="en")), "both prefLabel and altLabel"),
    ((KV.Revenue, SKOS.prefLabel, Literal("Income", lang="en")), "more than one prefLabel"),
    ((KV.FinancialPerspective, SKOS.broader, KV.Revenue), "Hierarchy cycle"),
    ((KV.Revenue, SKOS.related, KV.FinancialPerspective), "skos:broaderTransitive and skos:related"),
    ((KV.Revenue, KV.composedOf, KV.FinancialPerspective), "skos:broaderTransitive and skos:related"),
])
def test_planted_faults_are_found(vocab, caplog, fault, message):
    broken = Graph()
    broken += vocab
    broken.add(fault)
    _, warnings = run(broken, caplog)
    assert any(message in w for w in warnings)
