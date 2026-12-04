from datetime import date, datetime, timezone

import pytest

from server import config


@pytest.mark.parametrize("station,text,machine,minutes,reason", [
    ("moulding-line", "Machine 3 band, mould change, 25 minute", "Machine 3", 25, "mould_change"),
    ("oven-line", "oven do band tha bees minute bijli gayi", "Oven 2", 20, "power_cut"),
    ("moulding-line", "machine ek breakdown aadha ghanta", "Machine 1", 30, "breakdown"),
    ("oven-line", "Oven 1 stopped for 15 minutes cleaning", "Oven 1", 15, "cleaning"),
    ("oven-line", "ओवन दो बंद बीस मिनट बिजली गई", "Oven 2", 20, "power_cut"),
    ("moulding-line", "मशीन तीन खराब आधा घंटा", "Machine 3", 30, "breakdown"),
    ("moulding-line", "machine two no material thirty minutes", "Machine 2", 30, "no_material"),
    ("moulding-line", "machine 1 die change 40 minutes", "Machine 1", 40, "mould_change"),
    ("oven-line", "oven ek safai 10 minute", "Oven 1", 10, "cleaning"),
    ("oven-line", "oven 2 operator absent 12 minutes", "Oven 2", 12, "no_operator"),
    ("moulding-line", "machine 3 quality hold 5 minute", "Machine 3", 5, "quality_hold"),
    ("oven-line", "oven 1 other 1 hour", "Oven 1", 60, "other"),
    ("moulding-line", "मशीन २ माल नहीं १५ मिनट", "Machine 2", 15, "no_material"),
    ("moulding-line", "machine do mould change pachis minute", "Machine 2", 25, "mould_change"),
    ("oven-line", "oven two power cut twenty five minutes", "Oven 2", 25, "power_cut"),
])
def test_utterances(station, text, machine, minutes, reason):
    from server.domain.parser.downtime import parse
    result = parse(text, config.get_station(station))
    assert result["status"] == "complete"
    assert result["fields"] == {"machine": machine, "minutes": minutes, "reason_code": reason}


def test_missing_and_followup():
    from server.domain.parser.downtime import parse
    station = config.get_station("oven-line")
    first = parse("oven one breakdown", station)
    assert first["ask"] == "minutes"
    second = parse("bees minute", station, draft=first["fields"], expect=first["ask"])
    assert second["status"] == "complete" and second["fields"]["minutes"] == 20
    assert parse("20 minute breakdown", station)["ask"] == "machine"
    assert parse("oven 1 20 minute", station)["ask"] == "reason_code"


def test_invalid_duration_and_unknown_machine_are_not_saved_as_valid():
    from server.domain.parser.downtime import parse
    station = config.get_station("oven-line")
    assert parse("oven 8 20 minute breakdown", station)["ask"] == "machine"
    assert parse("oven 1 0 minute breakdown", station)["ask"] == "minutes"


def test_downtime_api_and_pareto(monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from server.api import routes_downtime
    from server.store import db, seal

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "now", lambda: datetime(2026, 12, 4, 0, tzinfo=timezone.utc))
    app = FastAPI()
    app.include_router(routes_downtime.router)
    client = TestClient(app)
    body = {"station_id": "oven-line", "machine": "Oven 1", "minutes": 20,
            "reason_code": "breakdown", "source": "typed"}
    saved = client.post("/api/downtime", json=body)
    assert saved.status_code == 201
    assert saved.json()["seal_hash"]
    assert client.post("/api/downtime", json={**body, "machine": "wrong"}).status_code == 422
    assert client.post("/api/downtime", json={**body, "station_id": "wrong"}).status_code == 422
    assert client.post("/api/downtime", json={**body, "minutes": 0}).status_code == 422
    assert len(client.get("/api/downtime?date=2026-12-04").json()) == 1
    assert client.get("/api/downtime?date=2026-12-05").json() == []
    pareto = client.get("/api/pareto?date=2026-12-04&station_id=oven-line").json()
    assert pareto["downtime_by_reason"] == [{"reason_code": "breakdown", "minutes": 20, "cumulative_pct": 100.0}]
    assert pareto["rejects_by_machine"][0]["cumulative_pct"] <= 100
    assert seal.verify().ok


def test_pareto_orders_and_accumulates_each_measure(monkeypatch, tmp_path):
    from server.domain.contracts import DowntimeIn
    from server.store import db, events

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "now", lambda: datetime(2026, 12, 4, 0, tzinfo=timezone.utc))
    station = config.get_station("moulding-line")
    for machine, rejects in [("Machine 2", 2), ("Machine 1", 6), ("Machine 2", 1)]:
        db.add_row(station, dict(batch_no=1, machine=machine, temperature_c=220, rejects=rejects,
                                 transcript="", source="typed", audio_url=None))
    for reason, minutes in [("cleaning", 10), ("breakdown", 20), ("cleaning", 30)]:
        db.add_downtime(DowntimeIn(station_id="moulding-line", machine="Machine 1", minutes=minutes,
                                   reason_code=reason, source="typed"))
    result = events.pareto("moulding-line", date(2026, 12, 4))
    assert result["rejects_by_machine"] == [
        {"machine": "Machine 1", "rejects": 6, "cumulative_pct": 66.67},
        {"machine": "Machine 2", "rejects": 3, "cumulative_pct": 100.0}]
    assert result["downtime_by_reason"] == [
        {"reason_code": "cleaning", "minutes": 40, "cumulative_pct": 66.67},
        {"reason_code": "breakdown", "minutes": 20, "cumulative_pct": 100.0}]


def test_mounted_flow_from_voice_text_to_seal_and_savings(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from server.domain.parser.downtime import parse
    from server.main import app
    from server.store import db

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "now", lambda: datetime(2026, 12, 4, 0, tzinfo=timezone.utc))
    draft = parse("oven do band tha bees minute bijli gayi", config.get_station("oven-line"))
    assert draft["status"] == "complete"
    with TestClient(app) as client:
        saved = client.post("/api/downtime", json={"station_id": "oven-line", **draft["fields"],
                            "transcript": "oven do band tha bees minute bijli gayi", "source": "typed"})
        assert saved.status_code == 201
        assert client.get("/api/downtime?date=2026-12-04").json()[0]["id"] == saved.json()["id"]
        pareto = client.get("/api/pareto?date=2026-12-04").json()
        assert pareto["downtime_by_reason"][0]["minutes"] == 20
        saving = client.get("/api/savings?from=2026-12-04&to=2026-12-04")
        assert saving.status_code == 200
        assert saving.headers["X-Gawah-Downtime-Input"] == "observed_daily_average_projected_to_working_days"
        assert client.get("/api/seal/verify").json() == {
            "ok": True, "checked": 6, "broken_at": None, "broken_kind": None}
        db.query("UPDATE downtime SET minutes = 21 WHERE id = ?", (saved.json()["id"],))
        assert client.get("/api/seal/verify").json()["broken_kind"] == "downtime"
        assert client.get("/audit").status_code == 200
