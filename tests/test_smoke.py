from fastapi.testclient import TestClient

from server.main import app

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_config_without_vertex(monkeypatch):
    from server import config
    config.live_configured.cache_clear()
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    body = client.get("/api/config").json()
    assert body["station"]["id"] == "oven-line"
    assert body["engines"]["live"] == {"configured": False}
    assert [s["id"] for s in body["samples"]] == ["s1", "s2", "s3", "s3b", "s4"]
    assert body["prompts"]["saved"]["roman"] == "Save ho gaya"


def test_pages_and_assets():
    for path in ("/", "/operator", "/dashboard", "/demo", "/shared/tokens.css", "/shared/base.css",
                 "/shared/components.css", "/shared/instrument.js", "/samples/s1.m4a"):
        assert client.get(path).status_code == 200, path


def test_removed_speech_routes():
    for path in ("/api/stt", "/api/tts"):
        assert client.post(path).status_code == 404


def test_malformed_body_uses_error_shape():
    r = client.post("/api/rows", json={"station_id": "oven-line", "batch_no": "fourteen"})
    assert r.status_code == 422
    assert r.json()["error"] == "invalid_request" and "batch_no" in r.json()["message"]
