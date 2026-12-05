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


def test_demo_has_the_judge_fast_path():
    text = client.get("/demo").text
    assert "No mic or no Hindi? Try the 3-step fast path" in text
    for label in ("Fill a sample shift", "Log one record by sample", "Ask Gawah a question"):
        assert label in text
    assert "/api/demo/seed" in text


def test_home_is_gawah_placeholder():
    r = client.get("/")
    assert r.status_code == 200
    assert "Bolo. Dikhao. Gawah hai." in r.text and 'href="/demo"' in r.text


def test_removed_marketing_pages_return_not_found():
    for path in ("/how-it-works", "/use-cases", "/owners", "/languages", "/try", "/faq"):
        assert client.get(path).status_code == 404, path


def test_home_links_open_working_screens():
    import re

    targets = re.findall(r'href="(/[^"#]*)', client.get("/").text)
    assert {"/operator", "/dashboard", "/audit", "/demo", "/shared/measurements.txt"}.issubset(targets)
    for ref in targets:
        assert client.get(ref).status_code == 200, ref
