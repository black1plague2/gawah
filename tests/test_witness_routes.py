from hashlib import sha256
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from server.agents import witness
from server.domain.contracts import WitnessResult
from server.main import app

client = TestClient(app)
PNG = b"\x89PNG\r\n\x1a\n" + b"synthetic image payload"
GOOD = dict(station_id="oven-line", batch_no=14, machine="Oven 2", temperature_c=180,
            rejects=3, source="typed")


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))


def upload(data=PNG, mime="image/png", **fields):
    return client.post("/api/witness", data={"station_id": "oven-line", "spoken_c": "180", **fields},
                       files={"file": ("../../unsafe.png", data, mime)})


def fake_read(monkeypatch, **changes):
    result = WitnessResult(reading=165, unit="C", legible=True, reason="Visible", status="none")
    monkeypatch.setattr(witness, "read_dial", lambda *_, **kwargs: result.model_copy(update=changes))


def test_upload_returns_independent_reading_and_serves_exact_bytes(monkeypatch):
    fake_read(monkeypatch)
    response = upload()
    assert response.status_code == 200
    data = response.json()
    assert data["reading"] == 165 and data["status"] == "mismatch"
    assert data["witness_id"]
    assert client.get(data["photo_url"]).content == PNG


@pytest.mark.parametrize("payload,mime,extension", [
    (b"\xff\xd8\xffdata", "image/jpeg", ".jpg"),
    (b"RIFF\x04\x00\x00\x00WEBPdata", "image/webp", ".webp"),
])
def test_other_supported_image_formats(monkeypatch, payload, mime, extension):
    fake_read(monkeypatch)
    response = upload(payload, mime)
    assert response.status_code == 200
    assert response.json()["photo_url"].endswith(extension)
    assert client.get(response.json()["photo_url"]).content == payload


def test_upload_passes_station_hint_to_reader(monkeypatch):
    from server import config
    reader = MagicMock(return_value=WitnessResult(reading=180, unit="C", legible=True,
                                                   reason="Visible", status="none"))
    monkeypatch.setattr(witness, "read_dial", reader)
    assert upload().status_code == 200
    assert reader.call_args.kwargs["dial_hint"] == config.get_station("oven-line")["dial_hint"]


@pytest.mark.parametrize("payload,mime,code", [
    (b"not an image", "image/png", 415), (PNG, "text/plain", 415),
    (PNG, "image/jpeg", 415), (PNG + b"x" * (5 * 1024 * 1024), "image/png", 413),
])
def test_upload_rejects_unsupported_and_large_files(payload, mime, code):
    assert upload(payload, mime).status_code == code


def test_upload_requires_vertex_readiness(monkeypatch):
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=False))
    assert upload().json()["error"] == "gemini_not_configured"
    assert upload().status_code == 503


def test_vision_failure_is_sanitized(monkeypatch):
    def failed(*_, **kwargs):
        raise RuntimeError("private provider details")
    monkeypatch.setattr(witness, "read_dial", failed)
    response = upload()
    assert response.status_code == 502
    assert response.json()["error"] == "vision_failed"
    assert "private" not in response.text


def test_session_hook_resolves_uploaded_observation(monkeypatch):
    fake_read(monkeypatch)
    data = upload().json()
    result = witness.check_dial_for_session({"station_id": "oven-line",
        "witness_id": data["witness_id"], "draft": {"temperature_c": 165}})
    assert result["result"]["status"] == "match"
    assert result["photo_url"] == data["photo_url"]


@pytest.mark.parametrize("changes, expected, review", [
    ({}, "mismatch", True),
    ({"legible": False}, "unreadable", True),
    ({"reading": 180}, "match", False),
])
def test_saved_record_uses_server_witness(monkeypatch, changes, expected, review):
    fake_read(monkeypatch, **changes)
    photo = upload().json()
    response = client.post("/api/rows", json={**GOOD, "witness_id": photo["witness_id"],
                           "witness_status": "match", "needs_review": False})
    assert response.status_code == 201
    row = response.json()
    assert (row["witness_status"], row["needs_review"]) == (expected, review)
    assert row["photo_url"] == photo["photo_url"]
    assert row["photo_sha256"] == sha256(PNG).hexdigest()


def test_saved_record_compares_final_temperature(monkeypatch):
    fake_read(monkeypatch)
    photo = upload().json()
    response = client.post("/api/rows", json={**GOOD, "temperature_c": 165, "witness_id": photo["witness_id"]})
    assert response.status_code == 201
    assert response.json()["witness_status"] == "match"
    assert not response.json()["needs_review"]


@pytest.mark.parametrize("identifier", ["not-an-id", "a" * 32, "../secret"])
def test_unknown_or_forged_witness_id_rejected(identifier):
    response = client.post("/api/rows", json={**GOOD, "witness_id": identifier})
    assert response.status_code == 422


def test_wrong_station_and_modified_photo_rejected(monkeypatch, tmp_path):
    fake_read(monkeypatch)
    photo = upload().json()
    other = {**GOOD, "station_id": "moulding-line", "machine": "Machine 1", "witness_id": photo["witness_id"]}
    assert client.post("/api/rows", json=other).status_code == 422
    (tmp_path / photo["photo_url"].lstrip("/")).write_bytes(b"changed")
    assert client.post("/api/rows", json={**GOOD, "witness_id": photo["witness_id"]}).status_code == 422


def test_witness_photo_is_single_use(monkeypatch):
    fake_read(monkeypatch, reading=180)
    photo = upload().json()
    body = {**GOOD, "witness_id": photo["witness_id"]}
    assert client.post("/api/rows", json=body).status_code == 201
    second = client.post("/api/rows", json=body)
    assert second.status_code == 422
    assert second.json() == client.post("/api/rows", json={**GOOD, "witness_id": "a" * 32}).json()


def test_simultaneous_attaches_give_one_success(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    fake_read(monkeypatch, reading=180)
    photo = upload().json()
    body = {**GOOD, "witness_id": photo["witness_id"]}
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: client.post("/api/rows", json=body).status_code, range(8)))
    assert sorted(codes) == [201] + [422] * 7


def test_failed_insert_does_not_burn_the_photo(monkeypatch):
    from server.store import db
    fake_read(monkeypatch, reading=180)
    photo = upload().json()
    body = {**GOOD, "witness_id": photo["witness_id"]}
    actual = db.add_row
    def failed(*args, **kwargs):
        raise OSError("storage unavailable")
    monkeypatch.setattr(db, "add_row", failed)
    with pytest.raises(OSError):
        client.post("/api/rows", json=body)
    monkeypatch.setattr(db, "add_row", actual)
    assert client.post("/api/rows", json=body).status_code == 201


def test_vision_gate_returns_429_busy_when_client_already_has_a_call_running(monkeypatch):
    from server.api import limits
    fake_read(monkeypatch)
    gate = limits.VisionGate()
    monkeypatch.setattr(limits, "vision", gate)
    assert gate.acquire("testclient")  # the TestClient address; an earlier call is still running
    response = upload()
    assert response.status_code == 429
    assert response.json()["error"] == "busy" and response.json()["message"]


def test_vision_gate_global_and_per_minute_caps(monkeypatch):
    from server.api import limits
    gate = limits.VisionGate()
    assert all(gate.acquire(f"ip{n}") for n in range(4))
    assert not gate.acquire("ip9")  # 4 running globally
    for n in range(4):
        gate.release(f"ip{n}")
    for n in range(16):
        assert gate.acquire("x") and not gate.release("x")
    assert not gate.acquire("y")  # 20 started this minute


def test_vision_slot_is_released_after_the_call(monkeypatch):
    from server.api import limits
    fake_read(monkeypatch)
    gate = limits.VisionGate()
    monkeypatch.setattr(limits, "vision", gate)
    assert upload().status_code == 200 and upload().status_code == 200
    monkeypatch.setattr(witness, "read_dial", MagicMock(side_effect=RuntimeError("boom")))
    assert upload().status_code == 502 and upload().status_code == 502
    assert gate.running == 0


def test_gemini_timeout_returns_clear_504(monkeypatch):
    def slow(*_, **__):
        raise witness.DialTimeout()
    monkeypatch.setattr(witness, "read_dial", slow)
    response = upload()
    assert response.status_code == 504
    assert response.json()["error"] == "vision_timeout"
    assert "take the photo again" in response.json()["message"]


def test_photo_is_isolated_to_owning_factory(monkeypatch, tmp_path):
    from server.auth import passwords
    from server.store import db, witness_store
    from tests.test_accounts import post, signup

    monkeypatch.setattr(passwords, "N", 2 ** 10)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "witness-secret-" + "x" * 40)
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))

    owner_a, _, data_a = signup(factory_name="Factory A")
    owner_b, _, data_b = signup(factory_name="Factory B")
    fid_a, fid_b = data_a["factory"]["id"], data_b["factory"]["id"]

    # 1. Pending witness photo saved for factory A -> A gets 200, B gets 404
    assert post(owner_a, "/api/stations", {
        "id": "st-a", "name": "Station A", "machines": [{"name": "M1"}], "register_ids": ["production"],
    }).status_code == 201
    fake_read(monkeypatch, reading=180)
    up = owner_a.post(
        "/api/witness",
        data={"station_id": "st-a", "spoken_c": "180"},
        files={"file": ("dial.png", PNG, "image/png")},
        headers={"X-CSRF-Token": owner_a.get("/api/auth/me").json()["csrf"]},
    )
    assert up.status_code == 200
    photo_url = up.json()["photo_url"]
    assert owner_a.get(photo_url).status_code == 200
    assert owner_b.get(photo_url).status_code == 404

    # 2. After entry save and without witness/*.json (e.g. post-restore), DB lookup still allows A and denies B
    entry = post(owner_a, "/api/entries", {
        "station_id": "st-a",
        "register_id": "production",
        "values": {"batch_no": 1, "machine": "M1", "temperature_c": 180, "rejects": 0},
        "witnesses": {"temperature_c": up.json()["witness_id"]},
        "source": "manual",
    })
    assert entry.status_code == 201
    (tmp_path / "witness" / f"{up.json()['witness_id']}.json").unlink()
    assert owner_a.get(photo_url).status_code == 200
    assert owner_b.get(photo_url).status_code == 404

    # 3. Legacy rows.photo_url fallback without witness/*.json
    row_saved = witness_store.save("oven-line", PNG, "png",
                                   WitnessResult(reading=180, unit="C", legible=True, reason="ok", status="none"),
                                   factory_id=fid_a)
    from server import config
    db.add_row(config.STATION, {"batch_no": 2, "machine": "Oven 1", "temperature_c": 180, "rejects": 0,
                                "transcript": "", "source": "typed", "audio_url": None},
               photo_url=row_saved["photo_url"], photo_sha256=row_saved["photo_sha256"], factory_id=fid_a)
    (tmp_path / "witness" / f"{row_saved['witness_id']}.json").unlink()
    assert owner_a.get(row_saved["photo_url"]).status_code == 200
    assert owner_b.get(row_saved["photo_url"]).status_code == 404
