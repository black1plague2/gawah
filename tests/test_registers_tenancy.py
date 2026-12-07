"""Factory isolation: one factory can never read or write another's registers, stations, entries or seal."""
import pytest
from fastapi.testclient import TestClient

from registers_fixtures import MAINTENANCE, STATION, make_app, setup_factory
from server import tenancy
from server.store import db, seal

A, B = {"x-test-factory": "factory-a"}, {"x-test-factory": "factory-b"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    c = TestClient(make_app())
    setup_factory(c, "factory-a")
    return c


def entry(**changes):
    return {"register_id": "maintenance", "station_id": "line-3",
            "values": {"machine": "Press 1", "repaired": True, "downtime_min": 20}, **changes}


def test_current_factory_id_reads_the_request_state_and_defaults():
    from types import SimpleNamespace
    assert tenancy.current_factory_id(SimpleNamespace(state=SimpleNamespace())) == "default"
    assert tenancy.current_factory_id(SimpleNamespace(state=SimpleNamespace(factory_id=None))) == "default"
    assert tenancy.current_factory_id(SimpleNamespace(state=SimpleNamespace(factory_id="acme"))) == "acme"
    assert tenancy.current_user_id(SimpleNamespace(state=SimpleNamespace(user_id=7))) == "7"
    assert tenancy.current_user_id(SimpleNamespace(state=SimpleNamespace())) is None


def test_another_factory_sees_none_of_it(client):
    saved = client.post("/api/entries", json=entry(), headers=A).json()
    assert client.get("/api/entries", headers=B).json()["entries"] == []
    assert client.get("/api/entries", headers=A).json()["entries"] == [saved]
    assert client.get("/api/stations/line-3", headers=B).status_code == 404
    assert client.get("/api/registers/maintenance", headers=B).status_code == 404
    assert [r["id"] for r in client.get("/api/registers", headers=B).json()["registers"]] == ["production"]
    assert client.get("/api/stations", headers=B).json()["stations"] == []


def test_another_factory_cannot_write_into_it(client):
    r = client.post("/api/entries", json=entry(), headers=B)
    assert r.status_code == 422 and "unknown station" in r.json()["message"]
    assert client.get("/api/entries", headers=A).json()["entries"] == []


def test_two_factories_may_use_the_same_ids_without_touching(client):
    # same register id and station id in factory b (it keeps fewer registers)
    setup_factory(client, "factory-b", register_templates=[MAINTENANCE],
                  station={**STATION, "register_ids": ["production", "maintenance"]})
    client.post("/api/entries", json=entry(), headers=A)
    client.post("/api/entries", json=entry(), headers=B)
    client.post("/api/entries", json=entry(), headers=B)
    assert len(client.get("/api/entries", headers=A).json()["entries"]) == 1
    assert len(client.get("/api/entries", headers=B).json()["entries"]) == 2
    assert [e["id"] for e in client.get("/api/entries", headers=B).json()["entries"]] == [3, 2]


def test_each_factory_has_its_own_seal_chain(client):
    setup_factory(client, "factory-b")
    a1 = client.post("/api/entries", json=entry(), headers=A).json()
    b1 = client.post("/api/entries", json=entry(), headers=B).json()
    a2 = client.post("/api/entries", json=entry(), headers=A).json()
    assert a1["prev_hash"] == b1["prev_hash"] == "0" * 64
    assert a2["prev_hash"] == a1["seal_hash"]
    assert client.get("/api/seal/verify", headers=A).json() == {"ok": True, "checked": 2, "broken_at": None, "broken_kind": None}
    assert client.get("/api/seal/verify", headers=B).json()["checked"] == 1
    # tampering with a's record shows in a's check only
    db.query("UPDATE entries SET transcript = 'edited' WHERE id = ?", (a1["id"],))
    assert client.get("/api/seal/verify", headers=A).json()["broken_at"] == a1["id"]
    assert client.get("/api/seal/verify", headers=B).json()["ok"] is True


def test_the_original_stations_and_data_belong_to_the_default_factory_only(client):
    row = {"station_id": "oven-line", "batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3,
           "transcript": "", "source": "typed"}
    assert client.post("/api/rows", json=row, headers=A).status_code == 422  # unknown station there
    assert client.post("/api/rows", json=row).status_code == 201  # the default factory
    assert client.get("/api/rows", headers=A).json()["rows"] == []
    assert len(client.get("/api/rows").json()["rows"]) == 6
    assert client.get("/api/rows.csv", headers=A).text.count("\n") == 1  # header only
    assert client.get("/api/stats", headers=A).status_code == 404
    assert client.get("/api/downtime", headers=A).status_code == 404
    assert client.get("/api/savings", headers=A).status_code == 404
    assert client.get("/api/seal/verify", headers=A).json()["checked"] == 0
    assert client.get("/api/seal/verify").json()["checked"] == 6


def test_reviews_cannot_cross_factories(client):
    from server.store import reviews
    dial = {"station_id": "oven-line", "batch_no": 15, "machine": "Oven 1", "temperature_c": 180, "rejects": 1,
            "transcript": "", "source": "typed"}
    row = client.post("/api/rows", json=dial).json()
    db.query("UPDATE rows SET needs_review = 1 WHERE id = ?", (row["id"],))
    decision = {"decision": "accept_spoken", "reviewer": "Asha"}
    assert client.post(f"/api/rows/{row['id']}/review", json=decision, headers=A).status_code == 404
    assert client.post(f"/api/rows/{row['id']}/review", json=decision).status_code == 200


def test_witness_ids_do_not_cross_factories(client, tmp_path):
    from server.domain.contracts import WitnessResult
    from server.store import witness_store
    result = WitnessResult(reading=8, unit="bar", legible=True, reason="clear", status="none")
    stored = witness_store.save("line-3", b"x", "jpg", result, factory_id="factory-a")
    with pytest.raises(ValueError):
        witness_store.resolve(stored["witness_id"], "line-3", 8, "factory-b")
    assert witness_store.resolve(stored["witness_id"], "line-3", 8, "factory-a")["witness"].status in ("match", "unreadable")
