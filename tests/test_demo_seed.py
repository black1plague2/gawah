"""ops/tools/demo_seed.py against the real app, offline, with the dial read mocked."""
import importlib.util
from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from server.agents import witness
from server.domain.contracts import WitnessResult
from server.main import app

spec = importlib.util.spec_from_file_location(
    "demo_seed", Path(__file__).resolve().parent.parent / "ops" / "tools" / "demo_seed.py")
demo_seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo_seed)

client = TestClient(app)
PNG = b"\x89PNG\r\n\x1a\n" + b"synthetic dial"


class TestHttp:
    def request(self, method, path, json_body=None, multipart=None):
        if multipart is not None:
            fields, (name, filename, content, mime) = multipart
            r = client.request(method, path, data=fields, files={name: (filename, content, mime)})
        else:
            r = client.request(method, path, json=json_body)
        return r.status_code, r.json()


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    monkeypatch.setattr(witness, "read_dial", lambda *_, **kw: WitnessResult(
        reading=200, unit="C", legible=True, reason="Visible", status="none"))


def args(**kw):
    return Namespace(dial_mismatch=None, spoken=None, dry_run=False, **kw)


def run(a):
    lines = []
    code = demo_seed.run(TestHttp(), a, lines.append)
    return code, lines


def test_creates_rows_downtime_and_seal_ok():
    code, lines = run(args())
    assert code == 0
    rows = client.get("/api/rows").json()["rows"]
    typed = [r for r in rows if r["source"] == "typed"]
    assert len([r for r in typed if r["station_id"] == "oven-line"]) == 8
    assert len([r for r in typed if r["station_id"] == "moulding-line"]) == 3
    assert any(r["temp_out_of_limit"] for r in typed) and any(r["rejects_over_limit"] for r in typed)
    assert not any(r["needs_review"] for r in typed)
    assert len(client.get("/api/downtime?station_id=oven-line").json()) == 3
    assert len(client.get("/api/downtime?station_id=moulding-line").json()) == 2
    assert client.get("/api/reviews").json()["reviews"] == []
    assert "Seal verify: ok=True" in lines[-1]


def test_dial_mismatch_lands_in_needs_review(tmp_path):
    photo = tmp_path / "dial.png"
    photo.write_bytes(PNG)
    code, lines = run(Namespace(dial_mismatch=str(photo), spoken=180, dry_run=False))
    assert code == 0
    row = next(r for r in client.get("/api/rows").json()["rows"] if r["batch_no"] == demo_seed.DIAL_BATCH)
    assert row["needs_review"] and row["witness_status"] == "mismatch" and row["witness_reading"] == 200
    assert any("status mismatch" in l for l in lines) and not any("WARNING" in l for l in lines)


def test_dial_agreeing_is_called_out(tmp_path):
    photo = tmp_path / "dial.png"
    photo.write_bytes(PNG)
    _, lines = run(Namespace(dial_mismatch=str(photo), spoken=200, dry_run=False))
    assert any("NOT in Needs review" in l for l in lines)


def test_dry_run_creates_nothing():
    code, lines = run(Namespace(dial_mismatch=None, spoken=None, dry_run=True))
    assert code == 0 and any("Dry run" in l for l in lines)
    assert not [r for r in client.get("/api/rows").json()["rows"] if r["source"] == "typed"]
    assert client.get("/api/downtime?station_id=oven-line").json() == []


def test_second_run_skips():
    run(args())
    before = client.get("/api/rows").json()["rows"]
    code, lines = run(args())
    assert code == 0 and "Created 0, skipped 16." in lines
    assert client.get("/api/rows").json()["rows"] == before
