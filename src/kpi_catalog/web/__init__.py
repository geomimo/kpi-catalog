"""Flask app for the KPI Catalog (PRD §10–11).

Run with: uv run flask --app kpi_catalog.web run --debug
"""

from flask import Flask, render_template, request

from kpi_catalog import db
from kpi_catalog.auth import require
from kpi_catalog.web import (about, account, catalog, curation, downloads, editor, governance, home, kpis, review,
                             sparql, tags, vocab_manage, vocabulary)

# The PRD §10 site map: (endpoint, URL rule, page title, what the page will do).
# Pages without an entry in VIEWS are placeholders. Database access: db.get_db().
PAGES = [
    ("home", "/", "Home", 'Search, "KPIs of <your divisions>", facet entry points.'),
    ("browse", "/kpis", "Browse KPIs", "Facets, community-tag filter, A–Z index, tag cloud."),
    ("kpi", "/kpis/<slug>", "KPI", "Definitions by division, divergence, lineage, used-in, versions, tags."),
    ("compare", "/kpis/<slug>/compare", "Compare definitions", "The KPI's definitions side by side."),
    ("new_definition", "/definitions/new", "Create New KPI Definition", "Editor; save a draft or submit for review."),
    ("definition", "/definitions/<definition_id>", "Definition", "One definition: details, lineage, usage, history."),
    ("edit_definition", "/definitions/<definition_id>/edit", "Edit definition", "Edit a draft; submit for review."),
    ("my_definitions", "/my-definitions", "My definitions", "Own drafts, in-review and rejected definitions with review comments."),
    ("review", "/review", "Review queue", "Definitions awaiting review in the reviewer's divisions."),
    ("review_detail", "/review/<definition_id>", "Review definition", "One submitted definition: approve, request changes or reject."),
    ("vocabulary", "/vocabulary", "Vocabulary", "SKOS concept schemes."),
    ("sparql", "/sparql", "SPARQL", "Query the vocabulary with SPARQL."),
    ("vocab_manage", "/vocabulary/manage", "Manage vocabulary", "Edit Category and Business line concepts, synonyms and relations."),
    ("concept", "/vocabulary/<concept_id>", "Concept", "Broader, narrower and related concepts; tagged definitions."),
    ("curate_tags", "/curate/tags", "Validate auto tags", 'Accept or reject "auto" (ML) tags.'),
    ("curate_community_tags", "/curate/community-tags", "Community tags", "Community tags by frequency; curators also see spelling variants and merge or promote tags into the vocabulary."),
    ("governance_flags", "/governance/flags", "Governance flags", "Synonyms, divergences; TTL export."),
    ("downloads", "/downloads", "Downloads", "SKOS vocabulary (Turtle) and the annotated dataset."),
    ("about", "/about", "About", "Problem, personas, use cases, methodology."),
]

# Top-bar section each page belongs to; the matching link is underlined.
NAV_SECTION = {
    "home": "home",
    "browse": "catalog", "sparql": "catalog", "kpi": "catalog", "compare": "catalog", "definition": "catalog",
    "new_definition": "catalog", "edit_definition": "catalog", "my_definitions": "catalog",
    "review": "catalog", "review_detail": "catalog", "curate_tags": "catalog", "curate_community_tags": "catalog",
    "vocabulary": "vocabulary", "concept": "vocabulary", "vocab_manage": "vocabulary",
    "governance_flags": "governance",
}

# Pages with a real view; every other page in PAGES is still a placeholder.
VIEWS = {
    "home": home.index,
    "browse": catalog.browse_page,
    "kpi": kpis.kpi_page,
    "compare": kpis.compare_page,
    "definition": kpis.definition_page,
    "new_definition": editor.new_definition,
    "edit_definition": editor.edit_definition,
    "my_definitions": editor.my_definitions,
    "review": review.review_queue,
    "review_detail": review.review_detail,
    "curate_tags": curation.tag_queue,
    "curate_community_tags": tags.community_tags_page,
    "governance_flags": governance.dashboard,
    "vocabulary": vocabulary.index,
    "concept": vocabulary.concept_page,
    "sparql": sparql.sparql_page,
    "vocab_manage": vocab_manage.manage,
    "downloads": downloads.index,
    "about": about.index,
}

# Form posts behind the pages above: (endpoint, URL rule, view). Each view checks its own permission.
ACTIONS = [
    ("review_decide", "/review/decide", review.decide),
    ("curate_tags_accept", "/curate/tags/accept", curation.accept_all),
    ("curate_tags_save", "/curate/tags/save", curation.save_tags),
    ("governance_resolve", "/governance/flags/resolve", governance.resolve),
    ("vocab_manage_save", "/vocabulary/manage/concept", vocab_manage.save_concept),
    ("vocab_manage_new", "/vocabulary/manage/new", vocab_manage.create_concept),
    ("vocab_manage_delete", "/vocabulary/manage/delete", vocab_manage.delete_concept),
    ("vocab_manage_synonym_remove", "/vocabulary/manage/synonym/remove", vocab_manage.remove_synonym),
    ("vocab_manage_related", "/vocabulary/manage/related", vocab_manage.related),
    ("tag_add", "/definitions/<definition_id>/tags", tags.add_tag),
    ("tag_add_any", "/tags/add", tags.add_tag),  # the KPI page picks the definition in the form
    ("tag_merge", "/tags/<tag_id>/merge", tags.merge_tag),
    ("tag_promote", "/tags/<tag_id>/promote", tags.promote_tag),
]

# Files served by the Downloads page: (endpoint, URL rule, view).
FILES = [
    ("download_definitions", "/downloads/definitions_annotated.csv", downloads.definitions_csv),
    ("download_vocabulary", "/downloads/kpi-vocabulary.export.ttl", downloads.vocabulary_ttl),
]

# Pages that take form posts.
POST_PAGES = {"new_definition", "edit_definition", "review_detail"}

# Placeholder pages already guarded by the permission they will need (PRD §10). Real views check their own.
PLACEHOLDER_PERMISSIONS = {}


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_path=str(db.INSTANCE))
    # The session holds the "log in as" user and "Recently Viewed". Local demo, no hosting (PRD §11), so a
    # fixed dev key is fine; FLASK_SECRET_KEY overrides it.
    app.config["SECRET_KEY"] = "konfusio-local-demo"
    app.config.from_prefixed_env()
    app.config.update(config or {})
    db.init_app(app)

    @app.context_processor
    def inject_nav():
        return {"section": NAV_SECTION.get(request.endpoint), **account.nav_context()}

    for endpoint, rule, title, summary in PAGES:
        view = VIEWS.get(endpoint) or _placeholder(title, summary)
        if endpoint in PLACEHOLDER_PERMISSIONS:
            view = require(PLACEHOLDER_PERMISSIONS[endpoint])(view)
        methods = ["GET", "POST"] if endpoint in POST_PAGES else ["GET"]
        app.add_url_rule(rule, endpoint, view, methods=methods)

    for endpoint, rule, view in FILES:
        app.add_url_rule(rule, endpoint, view)
    for endpoint, rule, view in ACTIONS:
        app.add_url_rule(rule, endpoint, view, methods=["POST"])
    app.add_url_rule("/login-as", "login_as", account.login_as, methods=["POST"])
    app.add_url_rule("/logout", "logout", account.logout, methods=["POST"])
    app.register_error_handler(403, account.forbidden)
    app.add_template_filter(us_date)
    return app


def _placeholder(title: str, summary: str):
    def view(**params):
        return render_template("placeholder.html", title=title, summary=summary, params=params)

    view.__name__ = f"placeholder_{title}"
    return view


def us_date(iso: str | None) -> str:
    """"2026-04-20T10:00:00Z" → "Apr 20, 2026" (as in the wireframes)."""
    if not iso:
        return ""
    from datetime import date
    d = date.fromisoformat(iso[:10])
    return f"{d:%b} {d.day}, {d.year}"
