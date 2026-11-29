"""Size and shape limits on what anyone can send (audit SEC-1 and ROB-4), and the daily Sarvam limits reaching
the Docker route (CLAIM-4). Each test gets its own empty DATA_DIR."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import budget
from server.main import app

client = TestClient(app)

ROW = {"station_id": "oven-line", "batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3,
       "transcript": "", "source": "typed", "audio_url": None}


@pytest.fixture(autouse=True)
def fresh_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


def post_row(**changes):
    return client.post("/api/rows", json={**ROW, **changes})


@pytest.mark.parametrize("n, status", [(1000, 201), (1001, 422)])
def test_transcript_is_capped_at_1000_characters(n, status):
    r = post_row(transcript="क" * n)  # characters, not bytes: Devanagari is 3 bytes each
    assert r.status_code == status, r.text


def test_transcript_over_the_cap_uses_the_error_shape():
    r = post_row(transcript="x" * 2_000_000)
    assert r.status_code == 422 and r.json()["error"] == "invalid_request"
    assert r.json()["message"].startswith("transcript:")


@pytest.mark.parametrize("url", [
    None,
    "/audio/0123456789abcdef0123456789abcdef.webm",  # what POST /api/stt returns
    "/audio/0123456789abcdef0123456789abcdef.m4a",
    "/samples/s1.m4a",                               # what a sample click sends
    "/samples/s3b.m4a",
    "/audio/" + "a" * 64 + ".wav",
])
def test_audio_url_from_the_app_is_accepted(url):
    r = post_row(audio_url=url)
    assert r.status_code == 201 and r.json()["audio_url"] == url


@pytest.mark.parametrize("url", [
    "javascript:window.x=1",
    "https://example.com/beacon.mp3",
    "//example.com/audio/0123456789abcdef0123456789abcdef.webm",
    "/audio/0123456789abcdef0123456789abcdef.exe",
    "/audio/0123456789ABCDEF0123456789ABCDEF.webm",  # uuid4().hex is lower case
    "/audio/" + "a" * 65 + ".webm",                   # the name is bounded too
    "/audio/.webm",
    "/other/s1.m4a",
    "/audio/sub/s1.m4a",
    "/audio/../server/config.py",
    "/samples/../../server/config.py",
    "/samples/s1.m4a?x=1",
    "/audio/0123456789abcdef0123456789abcdef.webm\n",
    "",
])
def test_any_other_audio_url_is_refused(url):
    r = post_row(audio_url=url)
    assert r.status_code == 422 and r.json()["message"].startswith("audio_url:"), r.text


@pytest.mark.parametrize("limit, status", [(1, 200), (200, 200), (0, 422), (-1, 422), (201, 422)])
def test_rows_limit_is_between_1_and_200(limit, status):
    assert client.get("/api/rows", params={"limit": limit}).status_code == status


def test_rows_limit_still_defaults_to_200():
    for i in range(200):
        assert post_row(batch_no=100 + i).status_code == 201
    assert len(client.get("/api/rows").json()["rows"]) == 200  # 205 stored with the 5 seed rows


@pytest.mark.parametrize("path, body", [
    ("/api/parse", {"station_id": "oven-line", "lang": "hi"}),
    ("/api/confirm", {"lang": "hi"}),
])
@pytest.mark.parametrize("n, status", [(1000, 200), (1001, 422)])
def test_parse_and_confirm_text_is_capped_at_1000_characters(path, body, n, status):
    r = client.post(path, json={**body, "text": "ह" * n})
    assert r.status_code == status, r.text


def test_compose_passes_the_daily_limits():  # the README documents them right after `docker compose up`
    compose = (Path(__file__).parent.parent / "docker-compose.yml").read_text()
    env = re.search(r"\n    environment:\n((?:      \S.*\n)+)", compose).group(1).splitlines()
    for var in (budget.STT_CALLS, budget.TTS_CHARS):
        assert f"      {var}: ${{{var}:-}}" in env  # unset stays empty, which budget.py reads as no limit
