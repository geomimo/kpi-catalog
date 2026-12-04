"""SPARQL query page (W22, PRD §9 F20): /sparql, open to everyone.

Runs a SPARQL 1.1 query (SELECT, ASK, CONSTRUCT, DESCRIBE) with rdflib against the catalog's whole vocabulary: the
same graph as the vocabulary download (`vocabulary.graph()`: the effective hand-authored schemes plus the generated
Division and KPI Glossary schemes), so the page shows nothing the public download doesn't. Read-only: the query runs
on a per-request copy, updates don't parse as queries, and federated SERVICE calls are refused so the page never
fetches anything from the network. Results are capped at MAX_ROWS.
"""

import re

from flask import render_template, request, url_for
from rdflib import RDF, RDFS, XSD, Literal, URIRef
from rdflib.namespace import DCTERMS, OWL, SKOS

from kpi_catalog.vocab import browse
from kpi_catalog.vocab.glossary import KPI
from kpi_catalog.vocab.skos import KV
from kpi_catalog.web.vocabulary import graph

PREFIXES = {"skos": SKOS, "kv": KV, "kpi": KPI, "dct": DCTERMS, "rdf": RDF, "rdfs": RDFS, "owl": OWL, "xsd": XSD}
MAX_ROWS = 500
MAX_QUERY = 5000
SERVICE = re.compile(r"\bSERVICE\b", re.I)

# Starting points; every one runs against the seed vocabulary.
EXAMPLES = [
    ("Themes of each perspective",
     "SELECT ?perspective ?theme WHERE {\n  ?t skos:inScheme kv:CategoryScheme ;\n     skos:broader ?p ;\n"
     "     skos:prefLabel ?theme .\n  ?p skos:prefLabel ?perspective .\n}\nORDER BY ?perspective ?theme"),
    ("Synonyms of every category",
     "SELECT ?concept ?synonym WHERE {\n  ?c skos:inScheme kv:CategoryScheme ;\n     skos:prefLabel ?concept ;\n"
     "     skos:altLabel ?synonym .\n}\nORDER BY ?concept ?synonym"),
    ("KPIs about Revenue",
     "SELECT ?kpi ?name WHERE {\n  ?kpi skos:inScheme kv:KpiGlossary ;\n       dct:subject kv:Revenue ;\n"
     "       skos:prefLabel ?name .\n}\nORDER BY ?name"),
    ("What each KPI is calculated from",
     "SELECT ?kpi ?input WHERE {\n  ?k kv:composedOf ?i .\n  ?k skos:prefLabel ?kpi .\n  ?i skos:prefLabel ?input .\n}\n"
     "ORDER BY ?kpi ?input"),
    ("Business lines and their NAICS codes",
     "SELECT ?line ?naics WHERE {\n  ?c skos:inScheme kv:BusinessLineScheme ;\n     skos:prefLabel ?line .\n"
     "  OPTIONAL { ?c skos:notation ?naics }\n}\nORDER BY ?line"),
    ("Concepts per scheme",
     "SELECT ?scheme (COUNT(?c) AS ?concepts) WHERE {\n  ?c skos:inScheme ?s .\n  ?s dct:title ?scheme .\n}\n"
     "GROUP BY ?scheme\nORDER BY DESC(?concepts)"),
]


def prefix_block() -> str:
    return "\n".join(f"PREFIX {p}: <{ns}>" for p, ns in PREFIXES.items())


def cell(term) -> dict:
    """How one result value is shown: {text, href, lang, kind}."""
    if term is None:
        return {"text": "", "href": None, "kind": "empty"}
    if isinstance(term, URIRef):
        own = browse.local_id(term)
        for p, ns in PREFIXES.items():
            if str(term).startswith(str(ns)):
                short = f"{p}:{str(term)[len(str(ns)):]}"
                break
        else:
            short = str(term)
        if own is not None:
            href = url_for("concept", concept_id=own)
        elif str(term).startswith(("http://", "https://")):
            href = str(term)
        else:
            href = None
        return {"text": short, "href": href, "kind": "uri", "external": own is None}
    if isinstance(term, Literal):
        return {"text": str(term), "href": None, "kind": "literal", "lang": term.language}
    return {"text": str(term), "href": None, "kind": "other"}


def run(query: str) -> dict:
    """{kind: select|ask|graph, ...} or {error}."""
    if len(query) > MAX_QUERY:
        return {"error": f"Keep the query under {MAX_QUERY} characters."}
    if SERVICE.search(query):
        return {"error": "SERVICE (federated queries) is turned off: this page only queries the catalog's vocabulary."}
    try:
        result = graph().query(query, initNs=PREFIXES)
    except Exception as e:  # parse errors, updates (not queries), bad functions
        message = str(e).splitlines()[0] if str(e) else type(e).__name__
        if re.search(r"\b(INSERT|DELETE|LOAD|CLEAR|DROP|CREATE)\b", query, re.I):
            message = "Only queries can run here (SELECT, ASK, CONSTRUCT, DESCRIBE); the vocabulary can't be changed."
        return {"error": message}
    if result.type == "ASK":
        return {"kind": "ask", "answer": bool(result.askAnswer)}
    if result.type == "SELECT":
        variables = [str(v) for v in result.vars]
        rows, total = [], 0
        for r in result:
            total += 1
            if len(rows) < MAX_ROWS:
                rows.append([cell(r[v]) for v in result.vars])
        return {"kind": "select", "variables": variables, "rows": rows, "total": total}
    text = result.serialize(format="turtle")
    text = text.decode("utf-8") if isinstance(text, bytes) else text
    return {"kind": "graph", "triples": len(result.graph) if hasattr(result, "graph") else None, "turtle": text}


def sparql_page():
    query = request.args.get("query")
    result = run(query) if query and query.strip() else None
    return render_template(
        "sparql.html", title="SPARQL Query", query=query if query is not None else EXAMPLES[0][1],
        result=result, examples=EXAMPLES, prefixes=PREFIXES, prefix_block=prefix_block(), max_rows=MAX_ROWS,
    )
