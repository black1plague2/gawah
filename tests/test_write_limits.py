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
    return {"x-forwarded-for": f"{address}, 10.0.0.1"}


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
