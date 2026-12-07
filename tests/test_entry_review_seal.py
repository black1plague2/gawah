"""Register-entry review decisions (rule and dial) are sealed in the factory's chain, like legacy row reviews."""
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from registers_fixtures import PRESSURE, setup_factory
from server import config
from server.accuracy import routes as routes_accuracy
from server.api import routes_registers, routes_rows, routes_seal
from server.store import db, seal, witness_store
from server.domain.contracts import WitnessResult

A = {"x-test-factory": "factory-a"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GAWAH_AUTH_REQUIRED", raising=False)
    app = FastAPI()

    @app.middleware("http")
    async def pick_factory(request, call_next):
        request.state.factory_id = request.headers.get("x-test-factory")
        return await call_next(request)

    for module in (routes_registers, routes_rows, routes_seal, routes_accuracy):
        app.include_router(module.router)
    c = TestClient(app)
    setup_factory(c, "factory-a")
    return c


def rule_entry(client, minutes=90):
    r = client.post("/api/entries", headers={**A, "Idempotency-Key": f"k{minutes}-{id(client)}-{minutes}"},
                    json={"register_id": "maintenance", "station_id": "line-3",
                          "values": {"machine": "Press 1", "repaired": True, "downtime_min": minutes}})
    assert r.status_code == 201 and r.json()["status"] == "needs_review", r.text
    return r.json()["id"]


def dial_entry(client):
    wid = witness_store.save("line-3", b"x", "jpg", WitnessResult(reading=None, unit="bar", legible=False,
                                                                reason="blur", status="none"),
                             factory_id="factory-a")["witness_id"]
    r = client.post("/api/entries", headers=A, json={"register_id": "pressure", "station_id": "line-3",
                                                      "values": {"pressure": 8, "approved": True},
                                                      "witnesses": {"pressure": wid}})
    assert r.status_code == 201 and r.json()["status"] == "needs_review", r.text
    return r.json()["id"]


def verify(client):
    r = client.get("/api/seal/verify", headers=A)
    assert r.status_code == 200
    return r.json()


def test_rule_review_joins_the_chain_and_editing_it_is_detected(client):
    entry_id = rule_entry(client)
    before = verify(client)["checked"]
    r = client.post(f"/api/entries/{entry_id}/review", headers=A, json={"decision": "approve", "reviewer": "Asha"})
    assert r.status_code == 200, r.text
    assert r.json()["seal_hash"] and r.json()["prev_hash"]
    ok = verify(client)
    assert ok["ok"] is True and ok["checked"] == before + 1

    db.query("UPDATE entry_reviews SET decision = 'reject' WHERE entry_id = ?", (entry_id,))
    broken = verify(client)
    assert broken["ok"] is False and broken["broken_kind"] == "entry_review"


def test_changing_the_reviewer_of_a_rule_review_is_detected(client):
    entry_id = rule_entry(client)
    client.post(f"/api/entries/{entry_id}/review", headers=A, json={"decision": "approve", "reviewer": "Asha"})
    db.query("UPDATE entry_reviews SET reviewer = 'Someone else' WHERE entry_id = ?", (entry_id,))
    assert verify(client)["broken_kind"] == "entry_review"


def test_dial_review_of_an_entry_joins_the_chain_and_editing_it_is_detected(client):
    entry_id = dial_entry(client)
    before = verify(client)["checked"]
    r = client.post(f"/api/entries/{entry_id}/review", headers=A, json={"decision": "accept_spoken", "reviewer": "Sunita"})
    assert r.status_code == 200 and r.json()["review_kind"] == "dial", r.text
    assert verify(client) == {"ok": True, "checked": before + 1, "broken_at": None, "broken_kind": None}

    db.query("UPDATE dial_examples SET labelled_reading = 12 WHERE entry_id = ?", (entry_id,))
    broken = verify(client)
    assert broken["ok"] is False and broken["broken_kind"] == "dial_review"


def test_removing_the_entry_link_of_a_sealed_dial_review_is_still_detected(client):
    entry_id = dial_entry(client)
    client.post(f"/api/entries/{entry_id}/review", headers=A, json={"decision": "accept_spoken", "reviewer": "Sunita"})
    db.query("UPDATE dial_examples SET entry_id = NULL WHERE entry_id = ?", (entry_id,))
    assert verify(client)["ok"] is False


def test_second_review_of_the_same_entry_is_refused_and_chain_stays_valid(client):
    entry_id = dial_entry(client)
    body = {"decision": "accept_spoken", "reviewer": "Sunita"}
    assert client.post(f"/api/entries/{entry_id}/review", headers=A, json=body).status_code == 200
    assert client.post(f"/api/entries/{entry_id}/review", headers=A, json=body).status_code == 409
    assert verify(client)["ok"] is True


def test_old_database_gets_review_columns_and_sealed_reviews_on_open(client):
    rule_id = rule_entry(client)
    dial_id = dial_entry(client)
    for entry_id, decision in ((rule_id, "approve"), (dial_id, "accept_spoken")):
        assert client.post(f"/api/entries/{entry_id}/review", headers=A,
                           json={"decision": decision, "reviewer": "R"}).status_code == 200
    conn = sqlite3.connect(config.data_dir() / "bolo.db")
    for table in ("entry_reviews", "dial_examples"):
        for column in ("prev_hash", "seal_hash"):
            conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
    conn.commit()
    conn.close()  # now it looks like a database from before this change

    after = verify(client)  # opening it migrates and seals the two old decisions at the end of the chain
    assert after["ok"] is True
    sealed = db.query("SELECT seal_hash FROM entry_reviews") + db.query("SELECT seal_hash FROM dial_examples")
    assert all(r["seal_hash"] for r in sealed) and len(sealed) == 2
    # and from then on tampering shows
    db.query("UPDATE entry_reviews SET decision = 'reject'")
    assert verify(client)["broken_kind"] == "entry_review"
    assert seal.verify("factory-a").ok is False
