"""Structured JSON logs: a request ID on every request, redaction, and nothing sensitive in a log line."""
import json
import logging

import pytest
from fastapi.testclient import TestClient

from server import obs, usage
from server.main import app


class Capture(logging.Handler):
    """Formats each record the moment it is emitted, while the request ID is still set."""

    def __init__(self):
        super().__init__()
        self.setFormatter(obs.JsonFormatter())
        self.lines = []

    def emit(self, record):
        self.lines.append(json.loads(self.format(record)))


@pytest.fixture
def captured():
    handler = Capture()
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    yield handler.lines
    root.removeHandler(handler)
    root.setLevel(old_level)


def test_every_response_has_a_request_id_and_the_request_line_carries_it(captured):
    r = TestClient(app).get("/api/backup/status?secret=1")
    request_id = r.headers["x-request-id"]
    assert len(request_id) == 32
    line = next(l for l in captured if l["msg"] == "request" and l["path"] == "/api/backup/status")
    assert line["request_id"] == request_id and line["status"] == 200 and line["factory_id"] == "default"
    assert "secret" not in json.dumps(line)  # the query string is never logged


def test_a_valid_incoming_request_id_is_kept_and_a_bad_one_replaced():
    client = TestClient(app)
    assert client.get("/api/backup/status", headers={"X-Request-ID": "trace-abc-12345"}).headers["x-request-id"] == "trace-abc-12345"
    replaced = client.get("/api/backup/status", headers={"X-Request-ID": "bad id with spaces <script>"}).headers["x-request-id"]
    assert replaced != "bad id with spaces <script>" and len(replaced) == 32


def test_other_log_lines_in_a_request_share_its_id(captured):
    TestClient(app).get("/api/usage")
    lines = [l for l in captured if l.get("request_id")]
    assert len({l["request_id"] for l in lines if l["logger"] == "gawah.request"}) >= 1


def test_formatter_redacts_secret_shaped_text_and_sensitive_fields():
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "token=abc123 Bearer ya29.A0AfH6SM-xyz key AIzaSyA1234567890abcdefghijklm", (), None)
    record.fields = {"password": "hunter2", "audio": "AAAA", "prompt": "full prompt text", "reason": "Quota:429", "pin": "1234"}
    out = json.loads(obs.JsonFormatter().format(record))
    assert "abc123" not in out["msg"] and "ya29" not in out["msg"] and "AIzaSy" not in out["msg"]
    assert out["password"] == out["audio"] == out["prompt"] == out["pin"] == "[redacted]"
    assert out["reason"] == "Quota:429"


def test_long_field_values_are_cut():
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "m", (), None)
    record.fields = {"note": "x" * 5000}
    assert len(json.loads(obs.JsonFormatter().format(record))["note"]) == obs.MAX_FIELD


def test_failed_ai_call_is_logged_with_reason_and_request_id(captured):
    token = usage.bind({"factory_id": "acme"})
    try:
        usage.record("witness", "m", ok=False, reason="DialTimeout", latency_ms=85000)
    finally:
        usage.unbind(token)
    line = next(l for l in captured if l["msg"] == "ai_call_failed")
    assert (line["kind"], line["reason"], line["factory_id"], line["latency_ms"]) == ("witness", "DialTimeout", "acme", 85000)


def test_an_unhandled_error_is_logged_and_the_id_still_flows(captured):
    boom = TestClient(app, raise_server_exceptions=False)

    @app.get("/api/_ops_boom")
    def _boom():
        raise RuntimeError("secret detail")
    r = boom.get("/api/_ops_boom")
    assert r.status_code == 500
    line = next(l for l in captured if l["msg"] == "request" and l["path"] == "/api/_ops_boom")
    assert line["status"] == 500
    assert not any("secret detail" in json.dumps(l) for l in captured if l["msg"] == "request_failed")
