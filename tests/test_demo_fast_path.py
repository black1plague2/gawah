"""POST /api/demo/seed: the /demo page's "Fill a sample shift" button."""
import pytest
from fastapi.testclient import TestClient

from server.api import routes_demo
from server.main import app
from server.store import db

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    routes_demo._last.clear()
    yield
    routes_demo._last.clear()


def test_fills_a_sample_day_and_the_seal_stays_valid():
    r = client.post("/api/demo/seed")
    assert r.status_code == 201 and r.json()["added_rows"] == 11 and r.json()["added_downtime"] == 5
    rows = client.get("/api/rows").json()["rows"]
    typed = [x for x in rows if x["source"] == "typed"]
    assert len(typed) == 11 and all(x["transcript"] for x in typed)
    assert any(x["temp_out_of_limit"] for x in typed) and any(x["rejects_over_limit"] for x in typed)
    assert len(client.get("/api/downtime?station_id=oven-line").json()) == 3
    seal = client.get("/api/seal/verify").json()
    assert seal["ok"] is True


def test_second_call_adds_nothing_and_says_so(monkeypatch):
    assert client.post("/api/demo/seed").status_code == 201
    routes_demo._last.clear()  # past the one-a-minute limit, the day is still full of records
    r = client.post("/api/demo/seed")
    assert r.status_code == 409 and "already has records" in r.json()["message"]
    assert len([x for x in client.get("/api/rows").json()["rows"] if x["source"] == "typed"]) == 11


def test_seed_rows_do_not_count_as_real_records():
    assert len(client.get("/api/rows").json()["rows"]) == 5  # the five seed rows only
    assert client.post("/api/demo/seed").status_code == 201


def test_once_a_minute_per_ip():
    assert client.post("/api/demo/seed").status_code == 201
    r = client.post("/api/demo/seed")
    assert r.status_code == 429 and r.json()["error"] == "busy"


def test_refuses_when_the_table_is_full(monkeypatch):
    monkeypatch.setattr(db, "MAX_ROWS", 10)
    r = client.post("/api/demo/seed")
    assert r.status_code == 429 and r.json()["error"] == "full"
    assert len(client.get("/api/rows").json()["rows"]) == 5
