"""Merge integration tests: route roles, WebSocket identity & Origin, manual source, and 120/min signed write bucket."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.adk.events import Event
from google.genai import types
from starlette.websockets import WebSocketDisconnect

from server import config
from server.agents import live_agent, tools
from server.api import limits
from server.auth import passwords
from server.main import app
from tests.test_accounts import PASSWORD, add_worker, email, new_client, post, signup, station_phone
from tests.test_live_ws import EchoRunner


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(passwords, "N", 2 ** 10)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "merge-secret-" + "x" * 40)
    monkeypatch.setattr(limits, "writes", limits.WriteLimiter())
    monkeypatch.setattr(limits, "signed_writes", limits.SignedWriteLimiter())


def make_supervisor(owner):
    sup_mail = email()
    assert post(owner, "/api/users", {"role": "supervisor", "name": "Kiran", "email": sup_mail, "password": PASSWORD}).status_code == 201
    sup = new_client()
    assert post(sup, "/api/auth/login", {"email": sup_mail, "password": PASSWORD}).status_code == 200
    return sup


def make_worker(owner):
    wid = add_worker(owner, "Ravi", "2580")
    phone = station_phone(owner)
    assert post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 200
    return phone, wid


def test_every_protected_route_enforces_roles_when_auth_required(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    monkeypatch.setenv("GAWAH_DEMO_PUBLIC", "0")

    owner, _, _ = signup(factory_name="Acme")
    sup = make_supervisor(owner)
    worker, _ = make_worker(owner)
    device = station_phone(owner)
    anon = new_client()

    # Open routes stay 200 for anonymous callers.
    for path in ("/api/health", "/api/config", "/api/auth/me", "/operator", "/dashboard", "/audit"):
        assert anon.get(path).status_code == 200, path

    # Every protected endpoint rejects anonymous with 401 and an unlogged station device with 403.
    protected = [
        ("GET", "/api/registers", None),
        ("GET", "/api/registers/production", None),
        ("POST", "/api/registers", {"id": "qc", "name_en": "QC", "name_hi": "QC", "fields": [{"key": "ok", "label_en": "OK", "label_hi": "OK", "type": "yes_no"}]}),
        ("GET", "/api/stations", None),
        ("GET", "/api/stations/s1", None),
        ("POST", "/api/stations", {"id": "s1", "name": "S1", "machines": [{"name": "M1"}], "register_ids": ["production"]}),
        ("POST", "/api/entries", {"station_id": "s1", "register_id": "production", "values": {}}),
        ("GET", "/api/entries", None),
        ("POST", "/api/rows", {"station_id": "oven-line", "batch_no": 1, "machine": "Oven 1", "temperature_c": 180, "rejects": 0}),
        ("GET", "/api/rows", None),
        ("POST", "/api/rows/1/review", {"decision": "reject", "reviewer": "Asha"}),
        ("GET", "/api/reviews", None),
        ("POST", "/api/downtime", {"station_id": "oven-line", "machine": "Oven 1", "minutes": 5, "reason_code": "power_cut"}),
        ("GET", "/api/downtime", None),
        ("GET", "/api/pareto", None),
        ("GET", "/photos/0123456789abcdef0123456789abcdef.jpg", None),
        ("POST", "/api/parse", {"station_id": "oven-line", "text": "batch 1"}),
        ("POST", "/api/confirm", {"text": "haan"}),
        ("POST", "/api/events", {"station_id": "oven-line", "kind": "saved", "first_try": True, "engine": "typed", "lang": "hi-IN"}),
        ("GET", "/api/stats", None),
        ("GET", "/api/rows.csv", None),
        ("GET", "/api/rows.json", None),
        ("GET", "/api/rows.xlsx", None),
        ("GET", "/api/register.html", None),
        ("GET", "/api/seal/verify", None),
        ("GET", "/api/savings", None),
        ("POST", "/api/analyst", {"question": "why"}),
        ("POST", "/api/analyst/handover", {}),
        ("POST", "/api/demo/seed", {}),
        ("GET", "/api/usage", None),
        ("GET", "/api/backup/status", None),
    ]
    for method, url, body in protected:
        r_anon = anon.get(url) if method == "GET" else post(anon, url, body)
        assert r_anon.status_code == 401, (method, url, r_anon.text)
        r_dev = device.get(url) if method == "GET" else post(device, url, body)
        expected_dev = 401 if url == "/api/demo/seed" else 403
        assert r_dev.status_code == expected_dev, (method, url, r_dev.text)

    # POST /api/witness also requires worker/supervisor/owner (401 for anonymous, 403 for device).
    assert anon.post("/api/witness").status_code == 401
    assert device.post("/api/witness", headers={"X-CSRF-Token": device.get("/api/auth/me").json()["csrf"]}).status_code == 403

    # Owner creates a register and station; worker and supervisor cannot.
    reg = {"id": "qc", "name_en": "QC", "name_hi": "QC", "fields": [{"key": "ok", "label_en": "OK", "label_hi": "OK", "type": "yes_no"}]}
    station = {"id": "s1", "name": "S1", "machines": [{"name": "M1"}], "register_ids": ["production", "qc"]}
    assert post(worker, "/api/registers", reg).status_code == 403
    assert post(sup, "/api/registers", reg).status_code == 403
    assert post(owner, "/api/registers", reg).status_code == 201
    assert post(worker, "/api/stations", station).status_code == 403
    assert post(sup, "/api/stations", station).status_code == 403
    assert post(owner, "/api/stations", station).status_code == 201

    # Worker can read registers/stations/entries/exports-read and write entries/parse/confirm,
    # but is forbidden from owner/supervisor routes.
    assert worker.get("/api/registers").status_code == 200
    assert worker.get("/api/stations/s1").status_code == 200
    assert post(worker, "/api/entries", {"station_id": "s1", "register_id": "qc", "values": {"ok": True}, "source": "manual"}).status_code == 201
    assert len(worker.get("/api/entries").json()["entries"]) == 1
    assert worker.get("/api/rows").status_code == 200
    assert worker.get("/api/rows.csv").status_code == 200
    assert worker.get("/api/rows.json").status_code == 200
    assert worker.get("/api/reviews").status_code == 200
    assert worker.get("/api/seal/verify").status_code == 200
    assert worker.get("/photos/0123456789abcdef0123456789abcdef.jpg").status_code == 404
    assert post(worker, "/api/parse", {"station_id": "oven-line", "text": "batch 1"}).status_code == 200
    assert post(worker, "/api/confirm", {"text": "haan"}).status_code == 200

    for method, url, body in (
        ("POST", "/api/rows/1/review", {"decision": "reject", "reviewer": "Ravi"}),
        ("GET", "/api/savings", None),
        ("POST", "/api/analyst", {"question": "why"}),
        ("POST", "/api/analyst/handover", {}),
        ("GET", "/api/rows.xlsx", None),
        ("GET", "/api/register.html", None),
        ("GET", "/api/usage", None),
        ("GET", "/api/backup/status", None),
        ("POST", "/api/demo/seed", {}),
    ):
        r = worker.get(url) if method == "GET" else post(worker, url, body)
        expected = 401 if url == "/api/demo/seed" else 403
        assert r.status_code == expected, (method, url, r.text)

    # Supervisor gets xlsx/html exports, review, handover (or 404 on legacy-only station), but not usage/backup/demo.
    assert sup.get("/api/rows.xlsx").status_code == 200
    assert sup.get("/api/register.html").status_code == 200
    assert post(sup, "/api/rows/1/review", {"decision": "reject", "reviewer": "Kiran"}).status_code == 404
    assert sup.get("/api/usage").status_code == 403
    assert sup.get("/api/backup/status").status_code == 403
    assert post(sup, "/api/demo/seed", {}).status_code == 401

    # Owner gets usage, backup status, and exports; demo scope stays locked while GAWAH_DEMO_PUBLIC=0.
    assert owner.get("/api/usage").status_code == 200
    assert owner.get("/api/backup/status").status_code == 200
    assert post(owner, "/api/demo/seed", {}).status_code == 401

    # When GAWAH_DEMO_PUBLIC=1, /api/demo/seed runs in the demo factory even for an owner/demo caller.
    monkeypatch.setenv("GAWAH_DEMO_PUBLIC", "1")
    assert post(anon, "/api/demo/seed", {}).status_code == 201


def test_websocket_identity_and_origin_check(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    monkeypatch.setenv("GAWAH_DEMO_PUBLIC", "0")

    owner, _, factory_data = signup(factory_name="Steel Co")
    assert post(owner, "/api/stations", {
        "id": "press-1", "name": "Press 1",
        "machines": [{"name": "P1"}], "register_ids": ["production"],
    }).status_code == 201
    worker, wid = make_worker(owner)
    device = station_phone(owner)
    anon = new_client()

    runner = EchoRunner()
    monkeypatch.setattr(live_agent, "vertex_ready", lambda: True)
    monkeypatch.setattr(live_agent, "build_runner", lambda template=None, station=None: runner)

    # Anonymous and unlogged device are rejected on handshake.
    with pytest.raises(WebSocketDisconnect):
        with anon.websocket_connect("/ws/live?station=press-1&lang=hi"):
            pass
    with pytest.raises(WebSocketDisconnect):
        with device.websocket_connect("/ws/live?station=press-1&lang=hi"):
            pass

    # Cross-site Origin is rejected even for a signed-in worker.
    with pytest.raises(WebSocketDisconnect):
        with worker.websocket_connect("/ws/live?station=press-1&lang=hi", headers={"origin": "https://evil.example"}):
            pass

    # Signed-in worker with matching Origin runs in their own factory and saves an entry with their worker_id.
    async def scripted(*, user_id, session_id, live_request_queue, run_config):
        session = await runner.session_service.get_session(
            app_name=live_agent.APP_NAME, user_id=user_id, session_id=session_id,
        )
        context = SimpleNamespace(state=session.state)
        while True:
            request = await live_request_queue.get()
            if request.close:
                return
            if request.content and request.content.parts[0].text == "batch 12":
                result = tools.propose_record("batch 12 P1 temperature 180 rejects 1", context)
                yield Event(content=types.Content(role="user", parts=[types.Part(
                    function_response=types.FunctionResponse(name="propose_record", response=result),
                )]))

    runner.run_live = scripted
    with worker.websocket_connect("/ws/live?station=press-1&lang=hi", headers={"origin": "http://testserver"}) as ws:
        ws.send_json({"type": "text", "text": "batch 12"})
        tool_msg = ws.receive_json()
        assert tool_msg["type"] == "tool" and tool_msg["result"]["status"] == "complete"
        ws.send_json({"type": "text", "text": "haan"})
        assert ws.receive_json()["name"] == "confirm"
        saved_msg = ws.receive_json()
        assert saved_msg["name"] == "save_record"
        assert saved_msg["result"]["worker_id"] == wid
        assert saved_msg["result"]["station_id"] == "press-1"
        ws.send_json({"type": "end"})

    entries = owner.get("/api/entries").json()["entries"]
    assert len(entries) == 1 and entries[0]["worker_id"] == wid


def test_manual_source_accepted_on_rows_and_entries():
    c = new_client()
    r_row = c.post("/api/rows", json={
        "station_id": "oven-line", "batch_no": 9, "machine": "Oven 1",
        "temperature_c": 180, "rejects": 1, "transcript": "Manual entry", "source": "manual",
    })
    assert r_row.status_code == 201 and r_row.json()["source"] == "manual"

    r_entry = c.post("/api/entries", json={
        "station_id": "oven-line", "register_id": "production",
        "values": {"batch_no": 10, "machine": "Oven 1", "temperature_c": 180, "rejects": 1},
        "source": "manual",
    })
    assert r_entry.status_code == 201 and r_entry.json()["source"] == "manual"


def test_signed_worker_and_device_get_120_per_minute_write_bucket():
    owner, _, _ = signup(factory_name="Burst Co")
    assert post(owner, "/api/stations", {
        "id": "s1", "name": "S1", "machines": [{"name": "M1"}], "register_ids": ["production"],
    }).status_code == 201
    worker, _ = make_worker(owner)
    csrf = worker.get("/api/auth/me").json()["csrf"]
    worker_headers = {"X-CSRF-Token": csrf, "x-forwarded-for": "8.8.8.8"}

    # Signed-in worker drains 120 writes from a non-exempt IP and hits 429 on 121.
    for i in range(120):
        r = worker.post("/api/entries", json={
            "station_id": "s1", "register_id": "production",
            "values": {"batch_no": i + 1, "machine": "M1", "temperature_c": 180, "rejects": 0},
            "source": "offline", "client_created_at": "2026-12-07T10:00:00Z",
        }, headers=worker_headers)
        assert r.status_code == 201, (i, r.text)
    refused = worker.post("/api/entries", json={
        "station_id": "s1", "register_id": "production",
        "values": {"batch_no": 999, "machine": "M1", "temperature_c": 180, "rejects": 0},
        "source": "offline",
    }, headers=worker_headers)
    assert refused.status_code == 429 and refused.json()["error"] == "busy"

    # Signed-in owner/worker on /api/rows also uses the 120/min signed bucket (not the 30/min IP bucket),
    # and a signed device key gets its own 120/min bucket via limits.write_refusal.
    owner_headers = {"X-CSRF-Token": owner.get("/api/auth/me").json()["csrf"], "x-forwarded-for": "8.8.8.8"}
    for i in range(40):
        r = owner.post("/api/rows", json={
            "station_id": "oven-line", "batch_no": i + 1, "machine": "Oven 1",
            "temperature_c": 180, "rejects": 0, "source": "manual",
        }, headers=owner_headers)
        assert r.status_code == 422, (i, r.text)  # unknown legacy station, passed the 30/min IP limit

    dev_req = SimpleNamespace(
        state=SimpleNamespace(auth_kind="device", device_id="dev_1", user_id=None),
        headers={"x-forwarded-for": "8.8.8.8"}, client=None,
    )
    for _ in range(120):
        assert limits.write_refusal(dev_req, signed_bucket=True) is None
    assert limits.write_refusal(dev_req, signed_bucket=True).status_code == 429


def test_auth_js_redirects_401_workers_and_owners():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "web" / "shared" / "auth.js").read_text(encoding="utf-8")
    assert "401" in text and '"/worker"' in text and '"/signin"' in text
