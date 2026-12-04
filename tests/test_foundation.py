"""Frozen L0 contracts, additive storage migration, and typed fallback."""
import sqlite3

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from server.main import app
from server import config
from server.store import db
from server.domain.contracts import DowntimeIn, RowIn
from server.domain.live_protocol import ClientMessage, ServerMessage


@pytest.fixture(autouse=True)
def isolated_data(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)


def test_typed_record_round_trip_and_server_set_seal():
    with TestClient(app) as client:
        for page in ("/operator", "/dashboard", "/audit"):
            assert client.get(page).status_code == 200
        draft = client.post("/api/parse", json={"station_id": "oven-line", "text":
            "Batch chaudah, oven do, ek sau assi degree, teen reject"}).json()
        assert draft["status"] == "complete"
        assert client.post("/api/confirm", json={"text": "haan"}).json() == {"answer": "yes"}
        saved = client.post("/api/rows", json={"station_id": "oven-line", **draft["fields"],
            "source": "typed", "seal_hash": "forged", "prev_hash": "forged"})
        assert saved.status_code == 201, saved.text
        row = saved.json()
        assert row["seal_hash"] is None and row["prev_hash"] is None
        assert row["witness_status"] == "none" and row["needs_review"] is False
        assert client.get("/api/rows").json()["rows"][0] == row


def test_existing_database_is_migrated_without_replacing_records(tmp_path):
    legacy = """CREATE TABLE rows (
        id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, station_id TEXT NOT NULL,
        station_name TEXT NOT NULL, operator TEXT NOT NULL, batch_no INTEGER NOT NULL,
        machine TEXT NOT NULL, temperature_c INTEGER NOT NULL, rejects INTEGER NOT NULL,
        temp_out_of_limit INTEGER NOT NULL, rejects_over_limit INTEGER NOT NULL,
        transcript TEXT NOT NULL, source TEXT NOT NULL, audio_url TEXT)"""
    with sqlite3.connect(tmp_path / "bolo.db") as conn:
        conn.execute(legacy)
        conn.execute("INSERT INTO rows VALUES (42, '2026-12-04T00:00:00Z', 'oven-line', 'Oven Line',"
                     " 'Asha', 14, 'Oven 2', 180, 3, 0, 0, 'original', 'typed', NULL)")
    rows = db.list_rows(0, 200)
    assert len(rows) == 1 and rows[0]["id"] == 42 and rows[0]["transcript"] == "original"
    assert rows[0]["witness_status"] == "none" and not rows[0]["needs_review"]
    assert rows[0]["seal_hash"] is None and rows[0]["photo_url"] is None
    assert db.list_rows(0, 200) == rows  # migration is repeatable
    assert db.query("SELECT * FROM downtime") == []


def test_photo_metadata_survives_storage_and_client_hashes_do_not():
    with TestClient(app) as client:
        saved = client.post("/api/rows", json={"station_id": "oven-line", "batch_no": 14,
            "machine": "Oven 2", "temperature_c": 180, "rejects": 3, "source": "photo",
            "photo_url": "/photos/abc.jpg", "witness_reading": 210, "witness_status": "mismatch",
            "needs_review": True, "seal_hash": "forged", "prev_hash": "forged"})
        assert saved.status_code == 201, saved.text
        row = client.get("/api/rows").json()["rows"][0]
        assert row["photo_url"] == "/photos/abc.jpg" and row["witness_reading"] == 210
        assert row["witness_status"] == "mismatch" and row["needs_review"] is True
        assert row["seal_hash"] is None and row["prev_hash"] is None


def test_live_readiness_requires_vertex_env_and_adc_and_is_cached(monkeypatch):
    import google.auth
    from google.auth.exceptions import DefaultCredentialsError
    config.live_configured.cache_clear()
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "test-project")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    monkeypatch.setenv("GAWAH_GEMINI_LOCATION", "asia-south1")
    calls = []
    monkeypatch.setattr(google.auth, "default", lambda: (calls.append(True), "test-project"))
    try:
        with TestClient(app) as client:
            assert client.get("/api/config").json()["engines"]["live"]["configured"] is True
            assert client.get("/api/config").json()["engines"]["live"]["configured"] is True
        assert len(calls) == 1
        assert config.os.environ["GOOGLE_CLOUD_LOCATION"] == "asia-south1"
        config.live_configured.cache_clear()

        def missing():
            raise DefaultCredentialsError("not configured")
        monkeypatch.setattr(google.auth, "default", missing)
        assert config.live_configured() is False
        config.live_configured.cache_clear()
        monkeypatch.delenv("GOOGLE_CLOUD_PROJECT")
        monkeypatch.setattr(google.auth, "default", lambda: pytest.fail("ADC lookup without Vertex config"))
        assert config.live_configured() is False
    finally:
        config.live_configured.cache_clear()



@pytest.mark.parametrize("status", ["mismatch", "unreadable"])
def test_witness_problem_cannot_be_cleared_by_client(status):
    with TestClient(app) as client:
        saved = client.post("/api/rows", json={"station_id": "oven-line", "batch_no": 14,
            "machine": "Oven 2", "temperature_c": 180, "rejects": 3, "source": "live",
            "witness_status": status, "needs_review": False})
        assert saved.status_code == 201
        assert saved.json()["needs_review"] is True


def test_historical_source_is_readable_but_refused_for_new_records():
    db.query("UPDATE rows SET source = ? WHERE id = ?", ("retired_microphone", 1))
    with TestClient(app) as client:
        response = client.get("/api/rows")
        assert response.status_code == 200
        assert response.json()["rows"][-1]["source"] == "retired_microphone"
        assert client.post("/api/rows", json={"station_id": "oven-line", "batch_no": 14,
            "machine": "Oven 2", "temperature_c": 180, "rejects": 3,
            "source": "retired_microphone"}).status_code == 422


@pytest.mark.parametrize("minutes", [0, 1441, -1])
def test_downtime_contract_refuses_invalid_duration(minutes):
    with pytest.raises(ValidationError):
        DowntimeIn(station_id="oven-line", machine="Oven 2", minutes=minutes,
                   reason_code="power_cut", source="live")


def test_downtime_codes_are_available_in_hindi_at_every_station():
    expected = {"mould_change", "breakdown", "no_material", "power_cut", "cleaning",
                "no_operator", "quality_hold", "other"}
    for station in config.STATIONS.values():
        reasons = station["downtime_reasons"]
        assert {r["code"] for r in reasons} == expected
        for reason in reasons:
            assert any(any("\u0900" <= c <= "\u097f" for c in a) for a in reason["aliases"])
            for minutes in (1, 1440):
                DowntimeIn(station_id=station["id"], machine=station["machines"][0]["name"],
                           minutes=minutes, reason_code=reason["code"], source="live")
    with pytest.raises(ValidationError):
        DowntimeIn(station_id="oven-line", machine="Oven 2", minutes=25,
                   reason_code="unrecognized", source="typed")


def test_live_json_discriminators_and_required_payloads():
    assert ClientMessage.model_validate({"type": "text", "text": "haan"}).root.text == "haan"
    assert ClientMessage.model_validate({"type": "photo", "data": "/9j/"}).root.mime_type == "image/jpeg"
    assert ServerMessage.model_validate({"type": "interrupted"}).root.type == "interrupted"
    for data in ({"type": "unknown"}, {"type": "text"}, {"type": "photo"}):
        with pytest.raises(ValidationError):
            ClientMessage.model_validate(data)
    with pytest.raises(ValidationError):
        ServerMessage.model_validate({"type": "saved"})


@pytest.mark.parametrize("url", ["https://example.com/dial.jpg", "/photos/../private.jpg", "/photos/a.jpg\n"])
def test_photo_links_are_local_and_bounded(url):
    with pytest.raises(ValidationError):
        RowIn(station_id="oven-line", batch_no=14, machine="Oven 2", temperature_c=180,
              rejects=3, source="photo", photo_url=url)
