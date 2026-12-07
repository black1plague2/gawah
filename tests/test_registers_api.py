"""Registers, stations and entries over HTTP, plus backwards compatibility with the production rows."""
import copy
import re

import pytest
from fastapi.testclient import TestClient

from registers_fixtures import MAINTENANCE, PRESSURE, STATION, make_app, setup_factory
from server.main import app as real_app

FACTORY = {"x-test-factory": "acme"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return TestClient(make_app())


def entry(**changes):
    body = {"register_id": "maintenance", "station_id": "line-3",
            "values": {"machine": "Press 1", "repaired": True, "downtime_min": 20}, "source": "typed"}
    return {**body, **changes}


def test_registers_list_starts_with_the_builtin_production_register(client):
    listed = client.get("/api/registers", headers=FACTORY).json()["registers"]
    assert [(r["id"], r["version"], r["builtin"]) for r in listed] == [("production", 1, True)]


def test_publishing_a_register_makes_versions_and_old_ones_stay(client):
    first = client.post("/api/registers", json=MAINTENANCE, headers=FACTORY)
    assert first.status_code == 201 and first.json()["version"] == 1
    changed = copy.deepcopy(MAINTENANCE)
    changed["rules"][0]["max"] = 30
    second = client.post("/api/registers", json=changed, headers=FACTORY)
    assert second.json()["version"] == 2
    assert client.get("/api/registers/maintenance", headers=FACTORY).json()["rules"][0]["max"] == 30
    assert client.get("/api/registers/maintenance?version=1", headers=FACTORY).json()["rules"][0]["max"] == 60
    assert client.get("/api/registers/maintenance?version=9", headers=FACTORY).status_code == 404
    assert [r["version"] for r in client.get("/api/registers", headers=FACTORY).json()["registers"]
            if r["id"] == "maintenance"] == [2]


@pytest.mark.parametrize("body", [{"id": "production", "name_en": "Mine", "fields": [
    {"key": "a", "label_en": "A", "type": "text"}]}, {"id": "x"}, {"id": "y", "name_en": "Y", "fields": [
        {"key": "a", "label_en": "A", "type": "number", "min": 5, "max": 1}]}, "not json"])
def test_bad_register_is_422_and_saves_nothing(client, body):
    r = client.post("/api/registers", json=body, headers=FACTORY) if not isinstance(body, str) \
        else client.post("/api/registers", content=body, headers=FACTORY)
    assert r.status_code == 422 and r.json()["error"] == "invalid_register" and r.json()["message"]
    assert len(client.get("/api/registers", headers=FACTORY).json()["registers"]) == 1


def test_station_returns_its_registers(client):
    setup_factory(client, "acme")
    station = client.get("/api/stations/line-3", headers=FACTORY).json()
    assert station["name"] == "Line 3" and [m["name"] for m in station["machines"]] == ["Press 1", "Press 2"]
    assert [r["id"] for r in station["registers"]] == ["production", "maintenance", "pressure"]
    assert station["register"]["id"] == "production"
    assert client.get("/api/stations/nope", headers=FACTORY).status_code == 404


def test_station_needs_known_registers_and_a_fresh_id(client):
    r = client.post("/api/stations", json={**STATION, "register_ids": ["nope"]}, headers=FACTORY)
    assert r.status_code == 422 and "unknown register" in r.json()["message"]
    assert client.post("/api/stations", json={**STATION, "register_ids": ["production"]}, headers=FACTORY).status_code == 201
    assert client.post("/api/stations", json={**STATION, "register_ids": ["production"]}, headers=FACTORY).status_code == 422


def test_an_entry_is_saved_sealed_and_listed(client):
    setup_factory(client, "acme")
    r = client.post("/api/entries", json=entry(worker_id="w1", transcript="press ek"), headers=FACTORY)
    assert r.status_code == 201
    saved = r.json()
    assert (saved["register_id"], saved["register_version"], saved["status"], saved["flags"]) == \
        ("maintenance", 1, "saved", [])
    assert saved["values"] == {"machine": "Press 1", "repaired": True, "downtime_min": 20}
    assert len(saved["seal_hash"]) == 64 and saved["prev_hash"] == "0" * 64
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", saved["created_at"]) and saved["worker_id"] == "w1"
    listed = client.get("/api/entries", headers=FACTORY).json()["entries"]
    assert listed == [saved]


def test_rules_decide_the_status_and_flags(client):
    setup_factory(client, "acme")
    r = client.post("/api/entries", json=entry(values={"machine": "Press 2", "repaired": False, "downtime_min": 90}),
                    headers=FACTORY).json()
    assert r["status"] == "needs_review" and r["flags"] == ["long_stop", "not_repaired"]


@pytest.mark.parametrize("changes, message", [
    ({"station_id": "ghost"}, "unknown station"),
    ({"register_id": "ghost"}, "does not keep register"),
    ({"register_version": 7}, "version 7"),
    ({"values": {"machine": "Press 9", "repaired": True, "downtime_min": 20}}, "not one of"),
    ({"values": {"machine": "Press 1", "repaired": True}}, "downtime_min is required"),
    ({"values": {"machine": "Press 1", "repaired": True, "downtime_min": 5000}}, "outside"),
    ({"values": {"machine": "Press 1", "repaired": True, "downtime_min": 5, "colour": "red"}}, "not a field"),
    ({"witnesses": {"downtime_min": "a" * 32}}, "no dial photo check"),
])
def test_bad_entries_are_422_and_nothing_is_saved(client, changes, message):
    setup_factory(client, "acme")
    r = client.post("/api/entries", json=entry(**changes), headers=FACTORY)
    assert r.status_code == 422 and r.json()["error"] == "invalid_entry" and message in r.json()["message"]
    assert client.get("/api/entries", headers=FACTORY).json()["entries"] == []


def test_a_bad_shape_is_the_standard_422(client):
    setup_factory(client, "acme")
    assert client.post("/api/entries", json={"station_id": "line-3"}, headers=FACTORY).status_code == 422
    assert client.post("/api/entries", json=entry(source="seed"), headers=FACTORY).status_code == 422


def test_an_old_register_version_still_validates_its_own_entries(client):
    setup_factory(client, "acme")
    changed = copy.deepcopy(MAINTENANCE)
    changed["fields"][3]["max"] = 100
    client.post("/api/registers", json=changed, headers=FACTORY)  # version 2: downtime may only reach 100
    over = entry(values={"machine": "Press 1", "repaired": True, "downtime_min": 500})
    assert client.post("/api/entries", json=over, headers=FACTORY).status_code == 422
    old = client.post("/api/entries", json={**over, "register_version": 1}, headers=FACTORY)
    assert old.status_code == 201 and old.json()["register_version"] == 1


def test_entries_filter_by_register_station_and_day(client):
    setup_factory(client, "acme")
    client.post("/api/stations", json={**STATION, "id": "line-4", "register_ids": ["maintenance"]}, headers=FACTORY)
    client.post("/api/entries", json=entry(), headers=FACTORY)
    client.post("/api/entries", json=entry(station_id="line-4"), headers=FACTORY)
    client.post("/api/entries", json=entry(register_id="pressure", values={"pressure": 8, "approved": True}), headers=FACTORY)

    def ids(**params):
        return [e["id"] for e in client.get("/api/entries", params=params, headers=FACTORY).json()["entries"]]

    assert ids() == [3, 2, 1]
    assert ids(register="maintenance") == [2, 1]
    assert ids(station="line-4") == [2]
    assert ids(register="pressure", station="line-3") == [3]
    assert ids(after_id=1) == [3, 2]
    assert ids(**{"from": "2000-01-01"}) == [3, 2, 1]  # from then until today
    assert ids(**{"from": "2000-01-01", "to": "2000-01-02"}) == []
    assert client.get("/api/entries?from=2026-02-01&to=2026-01-01", headers=FACTORY).status_code == 422


def test_unsigned_requests_use_the_default_factory(client):
    assert client.get("/api/registers").status_code == 200
    r = client.get("/api/stations/oven-line")  # the original station belongs to the default factory
    assert r.status_code == 200 and r.json()["register"]["id"] == "production"
    assert client.get("/api/stations/oven-line", headers=FACTORY).status_code == 404


# ---- backwards compatibility: the production register is built-in template #1 ----

PRODUCTION_CASES = [(180, 3), (210, 2), (181, 7), (196, 9), (170, 5), (190, 0), (169, 6)]


@pytest.mark.parametrize("temp, rejects", PRODUCTION_CASES)
def test_production_register_flags_match_the_original_rows(client, temp, rejects):
    """The same values give the same out-of-limit flags through the engine as through /api/rows."""
    legacy = TestClient(real_app).post("/api/rows", json={
        "station_id": "oven-line", "batch_no": 14, "machine": "Oven 2", "temperature_c": temp, "rejects": rejects,
        "transcript": "", "source": "typed"}).json()
    r = client.post("/api/entries", json={"register_id": "production", "station_id": "oven-line", "values": {
        "batch_no": 14, "machine": "Oven 2", "temperature_c": temp, "rejects": rejects}})
    assert r.status_code == 201
    flags = set(r.json()["flags"])
    assert ("temp_out_of_limit" in flags) == legacy["temp_out_of_limit"]
    assert ("rejects_over_limit" in flags) == legacy["rejects_over_limit"]
    assert r.json()["status"] == "saved"  # out of limit is flagged, not held: same as the original rows


@pytest.mark.parametrize("values", [
    {"batch_no": 0, "machine": "Oven 2", "temperature_c": 180, "rejects": 3},
    {"batch_no": 10000, "machine": "Oven 2", "temperature_c": 180, "rejects": 3},
    {"batch_no": 14, "machine": "Oven 3", "temperature_c": 180, "rejects": 3},
    {"batch_no": 14, "machine": "Oven 2", "temperature_c": 900, "rejects": 3},
    {"batch_no": 14, "machine": "Oven 2", "temperature_c": -1, "rejects": 3},
    {"batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 1001},
])
def test_production_register_refuses_what_the_original_rows_refuse(client, values):
    legacy = TestClient(real_app).post("/api/rows", json={"station_id": "oven-line", **values, "transcript": "",
                                                          "source": "typed"})
    r = client.post("/api/entries", json={"register_id": "production", "station_id": "oven-line", "values": values})
    assert legacy.status_code == r.status_code == 422


def test_the_original_rows_flow_still_works_next_to_entries(client):
    real = TestClient(real_app)
    first = real.post("/api/rows", json={"station_id": "oven-line", "batch_no": 14, "machine": "Oven 2",
                                         "temperature_c": 180, "rejects": 3, "transcript": "", "source": "typed"})
    assert first.status_code == 201 and first.json()["id"] == 6
    assert real.get("/api/rows").json()["rows"][0]["id"] == 6
    assert real.get("/api/seal/verify").json()["ok"] is True


def test_station_without_machines_is_its_own_single_machine(client):
    made = client.post("/api/stations", json={"id": "bare", "name": "Bare Press", "register_ids": ["production"]},
                       headers=FACTORY)
    assert made.status_code == 201
    for view in (made.json(), client.get("/api/stations/bare", headers=FACTORY).json()):
        assert [m["name"] for m in view["machines"]] == ["Bare Press"]
    body = {"register_id": "production", "station_id": "bare", "source": "typed",
            "values": {"batch_no": 5, "machine": "Bare Press", "temperature_c": 180, "rejects": 0}}
    saved = client.post("/api/entries", json=body, headers=FACTORY)
    assert saved.status_code == 201, saved.text
    wrong = client.post("/api/entries", json={**body, "values": {**body["values"], "machine": "Other"}}, headers=FACTORY)
    assert wrong.status_code == 422
