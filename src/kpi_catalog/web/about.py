"""About page (W18, PRD §9 F18): /about, open to everyone.

The problem, the personas, the use cases, the method and the site map, for visitors and for the demo. The numbers
are counted from the database and the site map is built from web.PAGES, so neither can drift from the site; the
personas are the "log in as" users (auth.PERSONA_USER_IDS). The use cases follow PRD §8 (UC9 is out of scope).
"""

from flask import render_template

from kpi_catalog.auth import PUBLIC_STATUSES
from kpi_catalog.db import get_db

# Who may open each page of the site map (PRD §10, §10.1). tests/test_about.py checks every page has an entry.
ACCESS = {
    "home": "Everyone",
    "browse": "Everyone",
    "kpi": "Everyone",
    "compare": "Everyone",
    "definition": "Everyone (drafts: their division only)",
    "new_definition": "Contributors, Curators, Admin",
    "edit_definition": "Drafts: owner, the division's Curators, Admin · published: Admin",
    "my_definitions": "Contributors, Curators, Admin",
    "review": "Reviewers, Admin",
    "review_detail": "Reviewers of the division, Admin",
    "vocabulary": "Everyone",
    "sparql": "Everyone",
    "vocab_manage": "Curators, Admin",
    "concept": "Everyone",
    "curate_tags": "Curators, Admin",
    "curate_community_tags": "Logged-in users (merging and promoting: Curators, Admin)",
    "governance_flags": "Admin",
    "downloads": "Everyone",
    "about": "Everyone",
}

# (ID, title, demo user, goal, entry page endpoint, its URL arguments), from PRD §8 and docs/user-journeys.md.
USE_CASES = [
    ("UC1", "Explore KPI concepts", "Emma", "Understand Turnover and how each division defines it",
     "kpi", {"slug": "turnover"}),
    ("UC2", "View a definition's details", "Emma", "See how Finance defines and calculates Turnover",
     "kpi", {"slug": "turnover", "tab": "definitions"}),
    ("UC3", "Compare definitions", "Emma", "Spot the differences between the divisions' Turnover",
     "compare", {"slug": "turnover"}),
    ("UC4", "Create and submit a definition", "Katerina", "Write Commercial's Stock Turn Ratio and submit it for review",
     "new_definition", {}),
    ("UC5", "Search for a KPI", "Emma", "Find ATOPU quickly, also by a synonym", "browse", {"q": "ATOPU"}),
    ("UC6", "Track my definitions", "Anna", "Follow their own drafts and submissions through review",
     "my_definitions", {}),
    ("UC7", "Review and curate", "Katerina, Dimitris", "Check the ML tags and decide submitted definitions",
     "curate_tags", {}),
    ("UC8", "Govern the catalog", "Noah", "Resolve possible synonyms and diverging definitions", "governance_flags", {}),
]


def counts() -> dict:
    """Published definitions, the KPIs and divisions they cover, and dashboards; the same rule as /downloads."""
    marks = ", ".join("?" * len(PUBLIC_STATUSES))
    row = get_db().execute(
        f"""SELECT count(*) AS definitions, count(DISTINCT kpi_id) AS kpis, count(DISTINCT division_id) AS divisions,
                   (SELECT count(*) FROM assets) AS dashboards
              FROM definitions WHERE status IN ({marks})""",
        PUBLIC_STATUSES,
    ).fetchone()
    return dict(row)


def site_map() -> list[dict]:
    """One row per page of web.PAGES: title, URL rule, what it does, who may open it; plain URLs are links."""
    from kpi_catalog.web import PAGES, VIEWS

    return [
        {"endpoint": endpoint, "rule": rule, "title": title, "summary": summary,
         "who": ACCESS[endpoint], "link": "<" not in rule, "placeholder": endpoint not in VIEWS}
        for endpoint, rule, title, summary in PAGES
    ]


def index():
    return render_template("about.html", title="About", counts=counts(), use_cases=USE_CASES, pages=site_map())
