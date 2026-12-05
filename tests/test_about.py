"""W18: the About page (PRD §9 F18) covers the problem, personas, use cases, method and site map."""

import re

from kpi_catalog.auth import PERSONA_USER_IDS, PUBLIC_STATUSES
from kpi_catalog.web import PAGES, VIEWS
from kpi_catalog.web.about import ACCESS, USE_CASES


def test_about_is_public_and_has_every_section(client):
    response = client.get("/about")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for section in ("The problem", "Who it is for", "Use cases", "How it was made", "Site map"):
        assert section in html
    assert "This page is not built yet" not in html


def test_lists_every_demo_user(client, app):
    html = client.get("/about").get_data(as_text=True)
    with app.app_context():
        from kpi_catalog.db import get_db
        names = [get_db().execute("SELECT full_name FROM users WHERE user_id = ?", (uid,)).fetchone()[0]
                 for uid in PERSONA_USER_IDS]
    for name in names:
        assert name in html


def test_counts_match_the_database(client, app):
    html = client.get("/about").get_data(as_text=True)
    with app.app_context():
        from kpi_catalog.db import get_db
        marks = ", ".join("?" * len(PUBLIC_STATUSES))
        published = get_db().execute(f"SELECT count(*) FROM definitions WHERE status IN ({marks})",
                                     PUBLIC_STATUSES).fetchone()[0]
    assert f"{published} published definitions" in html


def test_site_map_lists_every_page_with_who_may_open_it(client):
    assert set(ACCESS) == {endpoint for endpoint, *_ in PAGES}
    html = client.get("/about").get_data(as_text=True)
    for _, rule, title, _ in PAGES:
        assert f"<code>{rule.replace('<', '&lt;').replace('>', '&gt;')}</code>" in html
    # Only the pages without a real view are marked as placeholders.
    placeholders = [title for endpoint, _, title, _ in PAGES if endpoint not in VIEWS]
    assert html.count("<mark>Placeholder</mark>") == len(placeholders)


def test_use_case_links_open(client, login_as):
    login_as("USR-053")  # the Admin may open every entry page
    html = client.get("/about").get_data(as_text=True)
    links = re.findall(r'<td><a href="([^"]+)">', html.split('id="use-cases"')[1].split('id="method"')[0])
    assert len(links) == len(USE_CASES)
    for link in links:
        assert client.get(link.replace("&amp;", "&")).status_code == 200, link
