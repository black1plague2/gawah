import pytest
from fastapi.testclient import TestClient

from server.api import limits
from server.main import app
from server.store import db

client = TestClient(app)
ROW = {"station_id": "oven-line", "batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3,
       "transcript": "", "source": "typed", "audio_url": None}
EVENT = {"station_id": "oven-line", "kind": "saved", "first_try": True, "engine": "typed", "lang": "hi-IN"}
DOWNTIME = {"station_id": "oven-line", "machine": "Oven 2", "reason_code": "power_cut", "minutes": 5,
            "transcript": "", "source": "typed"}


def ip(address):
    return {"x-forwarded-for": f"203.0.113.9, {address}"}  # a client-sent hop first, Cloud Run's real hop last


@pytest.fixture(autouse=True)
def fresh(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(limits, "writes", limits.WriteLimiter())


def test_31st_write_in_a_minute_from_one_ip_is_429_in_the_error_shape():
    for _ in range(30):
        assert client.post("/api/events", json=EVENT, headers=ip("8.8.8.8")).status_code == 204
    response = client.post("/api/events", json=EVENT, headers=ip("8.8.8.8"))
    assert response.status_code == 429 and response.json()["error"] == "busy" and response.json()["message"]
    assert client.post("/api/events", json=EVENT, headers=ip("8.8.4.4")).status_code == 204  # another IP is fine


def test_limit_is_shared_across_the_four_write_routes():
    for _ in range(30):
        client.post("/api/events", json=EVENT, headers=ip("1.1.1.1"))
    assert client.post("/api/rows", json=ROW, headers=ip("1.1.1.1")).status_code == 429
    assert client.post("/api/downtime", json=DOWNTIME, headers=ip("1.1.1.1")).status_code == 429
    assert client.post("/api/rows/1/review", json={"decision": "reject", "reviewer": "Asha"}, headers=ip("1.1.1.1")).status_code == 429


def test_loopback_and_unforwarded_local_clients_are_exempt():
    for _ in range(60):
        assert client.post("/api/events", json=EVENT).status_code == 204  # TestClient host, no header
        assert client.post("/api/events", json=EVENT, headers=ip("127.0.0.1")).status_code == 204


def test_rows_refused_with_429_once_the_table_is_full(monkeypatch):
    count = db.query("SELECT COUNT(*) AS n FROM rows")[0]["n"]
    monkeypatch.setattr(db, "MAX_ROWS", count)
    response = client.post("/api/rows", json=ROW)
    assert response.status_code == 429 and response.json()["error"] == "full"
    monkeypatch.setattr(db, "MAX_ROWS", count + 1)
    assert client.post("/api/rows", json=ROW).status_code == 201


def test_live_save_is_not_ip_limited_but_returns_an_error_dict_when_full(monkeypatch):
    from server.agents import tools
    monkeypatch.setattr(db, "MAX_ROWS", 0)
    assert db.rows_full()
    # save_record's cap guard runs after save_error; exercise the guard directly through a ready state.
    from unittest.mock import MagicMock
    ctx = MagicMock()
    monkeypatch.setattr(tools, "_untrusted", lambda c: False)
    monkeypatch.setattr(tools, "_state", lambda c: {"draft_id": "d", "draft_kind": "record"})
    monkeypatch.setattr(tools, "save_error", lambda state: None)
    result = tools.save_record(ctx)
    assert result["error"] == "log_full"


def test_a_forged_first_hop_does_not_buy_a_fresh_bucket():
    for n in range(30):
        forged = {"x-forwarded-for": f"10.9.{n}.1, 8.8.4.4"}
        assert client.post("/api/events", json=EVENT, headers=forged).status_code == 204
    response = client.post("/api/events", json=EVENT, headers={"x-forwarded-for": "10.9.99.1, 8.8.4.4"})
    assert response.status_code == 429


@pytest.mark.parametrize("path,body,table", [("/api/downtime", DOWNTIME, "downtime"), ("/api/events", EVENT, "events")])
def test_downtime_and_events_are_capped_too(monkeypatch, path, body, table):
    monkeypatch.setattr(db, "MAX_ROWS", db.query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"])
    response = client.post(path, json=body)
    assert response.status_code == 429 and response.json()["error"] == "full"
