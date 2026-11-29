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
