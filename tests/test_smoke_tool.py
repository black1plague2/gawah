import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import config
from server.main import app

TOOLS = Path(__file__).resolve().parents[1] / "ops" / "tools"
spec = importlib.util.spec_from_file_location("smoke_tool", TOOLS / "smoke.py")
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)

BASE = "http://testserver"


class Rewrite:
    """Wraps the TestClient and lets a test tamper with chosen paths."""

    def __init__(self, inner, overrides):
        self.inner, self.overrides = inner, overrides

    def get(self, url, **kw):
        path = url.replace(BASE, "")
        if path in self.overrides:
            return self.overrides[path](self.inner, url, **kw)
        return self.inner.get(url, **kw)

    def post(self, url, **kw):
        return self.inner.post(url, **kw)


def _set_live(monkeypatch, value):
    fake = lambda: value
    fake.cache_clear = lambda: None
    monkeypatch.setattr(config, "live_configured", fake)


@pytest.fixture
def configured(monkeypatch):
    _set_live(monkeypatch, True)


def run(client, capsys, **kw):
    code = smoke.run(client, BASE, **kw)
    return code, capsys.readouterr().out


def test_all_pass(configured, capsys):
    code, out = run(TestClient(app), capsys)
    assert code == 0, out
    assert "FAIL" not in out and out.count("PASS") >= 9 and "ALL PASS" in out


def test_missing_asset_fails(configured, capsys):
    def fake_page(inner, url, **kw):
        r = inner.get(url, **kw)
        return type("R", (), {"status_code": 200, "headers": {"content-type": "text/html"},
                              "text": r.text + '<script src="/shared/nope.js"></script>'})()
    code, out = run(Rewrite(TestClient(app), {"/operator": fake_page}), capsys)
    assert code == 1
    assert "FAIL  page /operator" in out and "/shared/nope.js=404" in out


def test_seal_not_ok_fails(configured, capsys):
    def bad_seal(inner, url, **kw):
        return type("R", (), {"status_code": 200, "json": lambda self: {"ok": False, "checked": 3, "broken_at": 2}})()
    code, out = run(Rewrite(TestClient(app), {"/api/seal/verify": bad_seal}), capsys)
    assert code == 1 and "FAIL  seal" in out


def test_unconfigured_live_fails_and_expect_video(monkeypatch, capsys):
    _set_live(monkeypatch, False)
    code, out = run(TestClient(app), capsys)
    assert code == 1 and "FAIL  config" in out


def test_expect_video(configured, monkeypatch, capsys):
    monkeypatch.setattr(config, "live_video_enabled", lambda: False)
    code, out = run(TestClient(app), capsys, expect_video=True)
    assert code == 1 and "FAIL  config" in out
    code, out = run(TestClient(app), capsys)
    assert code == 0
    monkeypatch.setattr(config, "live_video_enabled", lambda: True)
    code, out = run(TestClient(app), capsys, expect_video=True)
    assert code == 0, out


def test_no_rows_created_without_live(configured, capsys):
    c = TestClient(app)
    before = c.get("/api/rows").json()["rows"]
    run(c, capsys)
    assert c.get("/api/rows").json()["rows"] == before  # server_time may tick over a second


def test_main_exit_code(monkeypatch):
    calls = []
    monkeypatch.setattr(smoke, "run", lambda *a: calls.append(a) or 1)
    assert smoke.main(["https://x.example", "--analyst"]) == 1
    assert calls[0][1] == "https://x.example" and calls[0][4] is True
