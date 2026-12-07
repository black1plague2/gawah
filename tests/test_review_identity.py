"""Who a review is credited to, and that there is one review route for entries (the accuracy one is an alias)."""
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from registers_fixtures import setup_factory
from server import config
from server.accuracy import routes as routes_accuracy
from server.api import routes_registers, routes_rows, routes_seal
from server.domain.contracts import WitnessResult
from server.store import db, witness_store

CSRF = {"X-CSRF-Token": "t"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GAWAH_AUTH_REQUIRED", raising=False)
    app = FastAPI()

    @app.middleware("http")
    async def who(request, call_next):
        h = request.headers
        request.state.factory_id = h.get("x-test-factory")
        request.state.user_id = h.get("x-test-user")
        request.state.user_name = h.get("x-test-name")
        request.state.role = h.get("x-test-role", "demo")
        request.state.csrf = "t"
        return await call_next(request)

    for module in (routes_registers, routes_rows, routes_seal, routes_accuracy):
        app.include_router(module.router)
    c = TestClient(app)
    setup_factory(c, "factory-a")
    return c


A = {"x-test-factory": "factory-a"}
SIGNED_IN = {**A, **CSRF, "x-test-user": "u7", "x-test-name": "Asha Verma", "x-test-role": "supervisor"}
_n = [0]


def rule_entry(client):
    _n[0] += 1
    r = client.post("/api/entries", headers={**A, "Idempotency-Key": f"review-test-{_n[0]}"},
                    json={"register_id": "maintenance", "station_id": "line-3",
                          "values": {"machine": "Press 1", "repaired": True, "downtime_min": 90}})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def dial_entry(client):
    wid = witness_store.save("line-3", b"x", "jpg", WitnessResult(reading=None, unit="bar", legible=False,
                                                                reason="blur", status="none"),
                             factory_id="factory-a")["witness_id"]
    r = client.post("/api/entries", headers=A, json={"register_id": "pressure", "station_id": "line-3",
                                                      "values": {"pressure": 8, "approved": True},
                                                      "witnesses": {"pressure": wid}})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_signed_in_reviewer_is_the_session_user_not_the_posted_name(client, monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    rule, dial = rule_entry(client), dial_entry(client)
    r = client.post(f"/api/entries/{rule}/review", headers=SIGNED_IN, json={"decision": "approve", "reviewer": "The Boss"})
    assert r.status_code == 200, r.text
    assert r.json()["reviewer"] == "Asha Verma (u7)"
    r = client.post(f"/api/entries/{dial}/review", headers=SIGNED_IN,
                    json={"decision": "accept_spoken", "reviewer": "The Boss"})
    assert r.status_code == 200, r.text
    assert r.json()["reviewer"] == "Asha Verma (u7)"
    stored = db.query("SELECT reviewer FROM entry_reviews") + db.query("SELECT reviewer FROM dial_examples")
    assert {s["reviewer"] for s in stored} == {"Asha Verma (u7)"}


def test_signed_in_reviewer_needs_no_posted_name(client, monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    entry = rule_entry(client)
    r = client.post(f"/api/entries/{entry}/review", headers=SIGNED_IN, json={"decision": "reject"})
    assert r.status_code == 200 and r.json()["reviewer"] == "Asha Verma (u7)"


def test_demo_mode_keeps_the_typed_name_and_still_needs_one(client):
    entry = rule_entry(client)
    assert client.post(f"/api/entries/{entry}/review", headers=A, json={"decision": "approve"}).status_code == 422
    r = client.post(f"/api/entries/{entry}/review", headers=A, json={"decision": "approve", "reviewer": "  Sunita "})
    assert r.status_code == 200 and r.json()["reviewer"] == "Sunita"


def test_demo_scoped_caller_under_required_auth_keeps_typed_name(client, monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    entry = rule_entry(client)  # role "demo" (a demo-scoped request): nobody signed in
    r = client.post(f"/api/entries/{entry}/review", headers=A, json={"decision": "approve", "reviewer": "Demo Visitor"})
    assert r.status_code == 200 and r.json()["reviewer"] == "Demo Visitor"


def test_accuracy_route_is_an_alias_of_the_real_route(client, monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    via_alias, via_real = dial_entry(client), dial_entry(client)
    a = client.post(f"/api/accuracy/entries/{via_alias}/review", headers=SIGNED_IN,
                    json={"decision": "accept_spoken", "reviewer": "Fake"})
    b = client.post(f"/api/entries/{via_real}/review", headers=SIGNED_IN,
                    json={"decision": "accept_spoken", "reviewer": "Fake"})
    assert a.status_code == b.status_code == 200
    assert a.json()["review_kind"] == b.json()["review_kind"] == "dial"
    assert a.json()["reviewer"] == b.json()["reviewer"] == "Asha Verma (u7)"
    assert a.json()["seal_hash"] and b.json()["seal_hash"]  # both are sealed
    assert client.post(f"/api/accuracy/entries/{via_real}/review", headers=SIGNED_IN,
                       json={"decision": "reject"}).status_code == 409
    assert client.get("/api/seal/verify", headers=A).json()["ok"] is True


def test_no_web_page_calls_the_accuracy_alias():
    web = Path(config.WEB_DIR)
    offenders = [str(p) for p in web.rglob("*") if p.suffix in (".js", ".html", ".mjs")
                 and "/api/accuracy/entries" in p.read_text(encoding="utf-8", errors="ignore")]
    assert offenders == []
