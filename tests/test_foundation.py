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
        assert len(row["seal_hash"]) == 64 and len(row["prev_hash"]) == 64
        assert row["seal_hash"] != "forged" and row["prev_hash"] != "forged"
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


def test_client_cannot_set_witness_photo_review_or_hashes():
    with TestClient(app) as client:
        saved = client.post("/api/rows", json={"station_id": "oven-line", "batch_no": 14,
            "machine": "Oven 2", "temperature_c": 180, "rejects": 3, "source": "photo",
            "photo_url": "/photos/abc.jpg", "witness_reading": 210, "witness_status": "mismatch",
            "needs_review": True, "photo_sha256": "forged", "seal_hash": "forged", "prev_hash": "forged"})
        assert saved.status_code == 201, saved.text
        row = client.get("/api/rows").json()["rows"][0]
        assert row["photo_url"] is None and row["witness_reading"] is None
        assert row["photo_sha256"] is None
        assert row["witness_status"] == "none" and row["needs_review"] is False
        assert len(row["seal_hash"]) == 64 and len(row["prev_hash"]) == 64
        assert row["seal_hash"] != "forged" and row["prev_hash"] != "forged"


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



@pytest.mark.parametrize("status,review", [("match", False), ("none", False), ("mismatch", True), ("unreadable", True)])
def test_server_witness_sets_review_and_photo_metadata(status, review):
    from server.domain.contracts import WitnessResult
    fields = dict(batch_no=14, machine="Oven 2", temperature_c=180, rejects=3,
                  source="live", transcript="", audio_url=None, needs_review=not review,
                  witness_status="match", photo_sha256="forged")
    witness = WitnessResult(reading=210, legible=True, reason="test", status=status)
    row = db.add_row(config.STATION, fields, witness=witness,
                     photo_url="/photos/abc.jpg", photo_sha256="a" * 64)
    assert row["witness_status"] == status and bool(row["needs_review"]) is review
    assert row["witness_reading"] == 210 and row["photo_url"] == "/photos/abc.jpg"
    assert row["photo_sha256"] == "a" * 64
    assert db.list_rows(0, 200)[0] == row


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


def test_row_input_has_no_server_owned_metadata():
    assert not {"photo_url", "photo_sha256", "witness_reading", "witness_status",
                "needs_review", "seal_hash", "prev_hash"} & RowIn.model_fields.keys()


def test_seal_contract_identifies_broken_table():
    from server.domain.contracts import SealVerify
    assert SealVerify(ok=False, checked=1, broken_at=3, broken_kind="downtime").broken_kind == "downtime"
    assert SealVerify(ok=True, checked=0).broken_kind is None
    with pytest.raises(ValidationError):
        SealVerify(ok=False, checked=1, broken_kind="events")


def test_seal_hook_covers_seed_rows_and_downtime_atomically(monkeypatch):
    from server.store import seal
    calls = []
    def stamp(conn, table, values):
        assert conn.in_transaction
        calls.append((table, dict(values)))
        return "previous", "sealed"
    monkeypatch.setattr(seal, "stamp", stamp)
    seeds = db.list_rows(0, 200)
    assert len(calls) == len(seeds) == 5
    assert all(r["prev_hash"] == "previous" and r["seal_hash"] == "sealed" for r in seeds)
    downtime = db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 2", minutes=25,
                                        reason_code="power_cut", source="live"))
    assert calls[-1][0] == "downtime"
    assert downtime["prev_hash"] == "previous" and downtime["seal_hash"] == "sealed"
    fields = dict(batch_no=14, machine="Oven 2", temperature_c=180, rejects=3, source="typed", transcript="", audio_url=None)
    row = db.add_row(config.STATION, fields, photo_sha256="digest")
    assert calls[-1][0] == "rows" and calls[-1][1]["photo_sha256"] == "digest"
    assert row["seal_hash"] == "sealed"

    def fail(conn, table, values):
        conn.execute("UPDATE rows SET transcript = 'should roll back'")
        raise RuntimeError("seal failed")
    monkeypatch.setattr(seal, "stamp", fail)
    with pytest.raises(RuntimeError, match="seal failed"):
        db.add_row(config.STATION, fields)
    with pytest.raises(RuntimeError, match="seal failed"):
        db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 2", minutes=1,
                                   reason_code="other", source="typed"))
    assert db.list_rows(0, 200)[0] == row
    assert len(db.query("SELECT * FROM downtime")) == 1


@pytest.mark.parametrize("fail_first", [False, True])
def test_postgres_migrates_once_and_retries_failed_initialization(monkeypatch, fail_first):
    import psycopg
    statements = []
    commits = []
    class Connection:
        description = None
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def execute(self, sql, params=()):
            statements.append(sql)
            return self
        def fetchone(self):
            return {"n": 5}
        def commit(self):
            commits.append(True)
            if fail_first and len(commits) == 1:
                raise RuntimeError("commit failed")
    monkeypatch.setenv("DATABASE_URL", "postgresql://test")
    monkeypatch.setattr(db, "_pg_ready", False)
    monkeypatch.setattr(psycopg, "connect", lambda *a, **kw: Connection())
    if fail_first:
        with pytest.raises(RuntimeError, match="commit failed"):
            db.query("SELECT 1")
        assert db._pg_ready is False
        statements.clear()
    db.query("SELECT 1")
    migration_count = sum(sql.startswith("ALTER TABLE") for sql in statements)
    assert migration_count > 0 and db._pg_ready is True
    db.query("SELECT 2")
    assert sum(sql.startswith("ALTER TABLE") for sql in statements) == migration_count


def test_postgres_seal_hook_receives_seed_record_and_downtime(monkeypatch):
    import psycopg
    from server.store import seal
    observations = []
    connections = []
    class Connection:
        def __init__(self):
            self.locked = False
            self.result = None
        def __enter__(self):
            connections.append(self)
            return self
        def __exit__(self, *args):
            return False
        def commit(self):
            self.locked = False
        def execute(self, sql, params=()):
            if "pg_advisory_xact_lock" in sql:
                self.locked = True
            if sql.startswith("INSERT"):
                assert self.locked
                columns = sql.split("(", 1)[1].split(")", 1)[0].split(", ")
                self.result = dict(zip(columns, params), id=len(observations))
            else:
                self.result = {"n": 0}
            return self
        def fetchone(self):
            return self.result
    def stamp(conn, table, values):
        assert conn in connections and conn.locked
        observations.append((table, dict(values)))
        return "previous", "sealed"
    monkeypatch.setenv("DATABASE_URL", "postgresql://test")
    monkeypatch.setattr(db, "_pg_ready", False)
    monkeypatch.setattr(psycopg, "connect", lambda *a, **kw: Connection())
    monkeypatch.setattr(seal, "stamp", stamp)
    row = db.add_row(config.STATION, dict(batch_no=14, machine="Oven 2", temperature_c=180,
                     rejects=3, transcript="", source="typed", audio_url=None), photo_sha256="digest")
    downtime = db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 2", minutes=25,
                                        reason_code="power_cut", source="live"))
    assert len(observations) == 7  # five seeds, one record, one downtime
    assert [table for table, _ in observations] == ["rows"] * 6 + ["downtime"]
    assert observations[-2][1]["photo_sha256"] == "digest"
    assert row["prev_hash"] == downtime["prev_hash"] == "previous"
    assert row["seal_hash"] == downtime["seal_hash"] == "sealed"
