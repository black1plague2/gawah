import os
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from server import config
from server.api import limits
from server.main import app
from server.domain.contracts import WitnessResult
from server.store import witness_store

client = TestClient(app)
ROW = {"station_id": "oven-line", "batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3,
       "transcript": "", "source": "typed", "audio_url": None}


@pytest.fixture(autouse=True)
def fresh(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(limits, "writes", limits.WriteLimiter())
    monkeypatch.setattr(limits, "analyst", limits.AnalystLimiter())
    return tmp_path


def test_oversized_content_length_is_refused_with_413():
    response = client.post("/api/rows", content=b"x" * (64 * 1024 + 1), headers={"content-type": "application/json"})
    assert response.status_code == 413
    assert response.json()["error"] == "too_large"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_witness_allows_more_but_not_over_six_mb():
    big = client.post("/api/witness", content=b"x" * (6 * 1024 * 1024 + 1), headers={"content-type": "multipart/form-data; boundary=a"})
    assert big.status_code == 413
    mid = client.post("/api/witness", content=b"x" * (100 * 1024), headers={"content-type": "multipart/form-data; boundary=a"})
    assert mid.status_code != 413


def test_chunked_body_is_cut_off_while_streaming():
    def chunks():
        for _ in range(10):
            yield b"x" * 10_000
    response = client.post("/api/rows", content=chunks(), headers={"content-type": "application/json"})
    assert response.status_code == 413
    assert response.json()["error"] == "too_large"


def test_normal_row_still_works():
    assert client.post("/api/rows", json=ROW).status_code == 201


def test_seed_source_is_refused_over_http():
    assert client.post("/api/rows", json={**ROW, "source": "seed"}).status_code == 422
    down = {"station_id": "oven-line", "machine": "Oven 2", "reason_code": "power_cut", "minutes": 5,
            "transcript": "", "source": "seed"}
    assert client.post("/api/downtime", json=down).status_code == 422


@pytest.mark.parametrize("path", ["/api/rows.csv?from=0001-01-01", "/api/rows.json?to=9999-12-31",
                                  "/api/stats?date=0001-01-01", "/api/savings?to=9999-12-31",
                                  "/api/downtime?date=9999-12-31", "/api/pareto?date=0001-01-01"])
def test_extreme_dates_are_422_not_500(path):
    assert client.get(path).status_code == 422


def test_headers_hsts_permissions_and_report_only_csp():
    h = client.get("/api/config").headers
    assert h["strict-transport-security"] == "max-age=31536000"
    assert h["permissions-policy"] == "camera=(self), microphone=(self), geolocation=()"
    assert "default-src 'self'" in h["content-security-policy-report-only"]
    assert "content-security-policy" not in h


def test_analyst_is_limited_per_ip(monkeypatch):
    from server.agents import analyst

    async def fake(question, station_id):
        return {"ok": True}
    monkeypatch.setattr(analyst, "answer", fake)
    headers = {"x-forwarded-for": "198.51.100.7"}
    codes = [client.post("/api/analyst", json={"question": "hi"}, headers=headers).status_code for _ in range(13)]
    assert codes[:12] == [200] * 12 and codes[12] == 429
    assert client.post("/api/analyst", json={"question": "hi"}, headers=headers).json()["error"] == "busy"
    other = {"x-forwarded-for": "198.51.100.8"}
    assert client.post("/api/analyst", json={"question": "hi"}, headers=other).status_code == 200


def test_ws_gate_caps_concurrent_and_rate():
    gate = limits.WsGate()
    assert all(gate.acquire("9.9.9.9") for _ in range(4))
    assert not gate.acquire("9.9.9.9")
    gate.release("9.9.9.9")
    assert gate.acquire("9.9.9.9")
    rate = limits.WsGate()
    for _ in range(10):
        assert rate.acquire("8.8.8.8")
        rate.release("8.8.8.8")
    assert not rate.acquire("8.8.8.8")
    assert rate.acquire("127.0.0.1")


def test_live_socket_refused_with_busy_when_ip_over_cap(monkeypatch):
    monkeypatch.setattr(limits, "ws_gate", limits.WsGate())
    monkeypatch.setattr(limits.WsGate, "EXEMPT", set())
    for _ in range(limits.WsGate.MAX_PER_IP):
        assert limits.ws_gate.acquire("testclient")
    url = f"/ws/live?station={config.STATION['id']}&lang=hi"
    with client.websocket_connect(url) as ws:
        assert ws.receive_json()["error"] == "busy"
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 1013


RESULT = WitnessResult(reading=165, unit="C", legible=True, reason="Visible", status="none")


def test_total_photo_bytes_cap_evicts_unclaimed_then_oldest_claimed(monkeypatch, fresh):
    monkeypatch.setattr(witness_store, "MAX_TOTAL_BYTES", 2500)
    monkeypatch.setattr(witness_store, "PENDING_GRACE_SECONDS", 0)
    saved = []
    for n in range(4):
        saved.append(witness_store.save("oven-line", b"\x89PNG\r\n\x1a\n" + bytes(992) + bytes([n]), "png", RESULT))
        time.sleep(0.02)
        if n == 0:
            witness_store.consume(saved[0]["witness_id"])  # claimed
    photos = {p.stem for p in (fresh / "photos").glob("*.png")}
    total = sum(p.stat().st_size for p in (fresh / "photos").glob("*"))
    assert total <= 2500
    assert saved[3]["witness_id"] in photos
    assert saved[0]["witness_id"] in photos  # claimed is evicted only after unclaimed ones
    assert saved[1]["witness_id"] not in photos


def _png(n: int) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + bytes(992) + bytes([n])


def test_just_saved_photo_survives_when_claimed_files_fill_the_cap(monkeypatch, fresh):
    monkeypatch.setattr(witness_store, "MAX_TOTAL_BYTES", 2500)
    monkeypatch.setattr(witness_store, "PENDING_GRACE_SECONDS", 0)
    claimed = []
    for n in range(3):
        item = witness_store.save("oven-line", _png(n), "png", RESULT)
        witness_store.consume(item["witness_id"])
        claimed.append(item)
        time.sleep(0.02)
    newest = witness_store.save("oven-line", _png(9), "png", RESULT)
    photos = {p.stem for p in (fresh / "photos").glob("*.png")}
    assert newest["witness_id"] in photos
    assert (fresh / "witness" / f"{newest['witness_id']}.json").exists()
    assert claimed[0]["witness_id"] not in photos


def test_recent_unclaimed_photo_is_not_evicted_by_the_byte_cap(monkeypatch, fresh):
    monkeypatch.setattr(witness_store, "MAX_TOTAL_BYTES", 1500)
    first = witness_store.save("oven-line", _png(1), "png", RESULT)
    time.sleep(0.02)
    second = witness_store.save("oven-line", _png(2), "png", RESULT)
    photos = {p.stem for p in (fresh / "photos").glob("*.png")}
    assert {first["witness_id"], second["witness_id"]} <= photos  # both are pending saves under 30 min old


def test_csp_header_contains_the_hash_of_every_inline_block():
    import base64, hashlib, re
    from server import main
    header = main.CSP_REPORT_ONLY
    pages = list(config.WEB_DIR.rglob("*.html"))
    assert pages
    seen = 0
    for page in pages:
        html = page.read_text(encoding="utf-8")
        for tag in ("script", "style"):
            for attrs, body in re.findall(rf"<{tag}\b([^>]*)>(.*?)</{tag}>", html, re.S | re.I):
                if (tag == "script" and "src=" in attrs) or not body.strip():
                    continue
                digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
                assert f"'sha256-{digest}'" in header, f"{page.name} inline <{tag}> is missing from the CSP"
                seen += 1
    assert seen >= 3


def test_live_save_records_typed_or_voice_source():
    from server.agents import tools
    assert tools._source({"input_source": "typed"}) == "typed"
    assert tools._source({"input_source": "live"}) == "live"
    assert tools._source({}) == "live"


def test_seed_source_is_still_refused_over_http():
    from fastapi.testclient import TestClient
    from server.main import app
    body = {"station_id": "oven-line", "batch_no": 1, "machine": "Oven 1", "temperature_c": 180, "rejects": 1,
            "transcript": "x", "source": "seed"}
    assert TestClient(app).post("/api/rows", json=body).status_code == 422
