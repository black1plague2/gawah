from fastapi.testclient import TestClient

from server.main import app

client = TestClient(app)


def test_operator_moved():
    r = client.get("/operator")
    assert r.status_code == 200 and 'id="mic"' in r.text


def test_old_tester_link_redirects():
    r = client.get("/?tester=1", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/operator?tester=1"


def test_tour_redirects():
    r = client.get("/tour", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/operator?tour=1"


def test_demo_points_at_operator():
    r = client.get("/demo")
    assert r.status_code == 200 and "/operator?tester=1" in r.text


SITE_PAGES = {
    "/": "Bolo Line: a voice logbook for frontline work",
    "/how-it-works": "How Bolo Line works: one sentence, four fields, a clear yes",
    "/use-cases": "Bolo Line use cases: one voice logbook, many registers",
    "/owners": "Bolo Line for owners: see a bad batch in the same shift",
    "/languages": "Bolo Line languages: Hindi and Hinglish ready; Marathi, Gujarati and Tamil in beta",
    "/try": "Try Bolo Line: guided tour, operator screen, dashboard",
    "/faq": "Bolo Line FAQ: accuracy, cost, privacy, offline",
}


def test_site_pages_answer_with_their_titles():
    for path, title in SITE_PAGES.items():
        r = client.get(path)
        assert r.status_code == 200, path
        assert f"<title>{title}</title>" in r.text, path


def test_every_internal_link_on_the_site_answers():
    import re

    targets = set()
    for path in SITE_PAGES:
        html = client.get(path).text
        for ref in re.findall(r'(?:href|src)="(/[^"#]*)', html):
            if not ref.startswith("//"):
                targets.add(ref)
    assert len(targets) > 10, targets  # the pages link to the app, each other and their assets
    for ref in sorted(targets):
        status = client.get(ref, follow_redirects=False).status_code
        assert status in (200, 307), (ref, status)
