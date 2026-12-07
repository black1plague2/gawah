"""Usage meter: per-call rows, price arithmetic, factory separation, failure reasons, and the Gemini call-site hooks."""
import asyncio
import json
import logging
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from server import config, obs, usage
from server.agents import analyst, witness
from server.main import app
from server.store import events
from tests.ops_helpers import save_row

PRICES = {"m": {"input_per_m": 1.0, "output_per_m": 2.0}, "default": {"input_per_m": 10.0, "output_per_m": 20.0}}


@pytest.fixture(autouse=True)
def fresh(monkeypatch, tmp_path):
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("GAWAH_PRICE_TABLE", json.dumps(PRICES))
    monkeypatch.setattr(config, "USD_TO_INR", 100.0)


def week():
    today = events.today()
    return today, today


def meta(prompt, out, thoughts=0):
    return SimpleNamespace(usage_metadata=SimpleNamespace(prompt_token_count=prompt, candidates_token_count=out,
                                                          thoughts_token_count=thoughts))


def test_cost_arithmetic():
    # 1000 input at $1/M + 500 output at $2/M = $0.002 -> 0.2 rupees at 100 per dollar
    assert usage.cost_usd("m", 1000, 500) == pytest.approx(0.002)
    assert usage.cost_inr("m", 1000, 500) == pytest.approx(0.2)
    assert usage.cost_usd("unlisted-model", 1_000_000, 0) == pytest.approx(10.0)  # falls back to the default price


def test_track_records_tokens_latency_and_success():
    with usage.track("analyst", "m") as call:
        call.observe(meta(1000, 300, thoughts=200))  # thinking bills as output
    summary = usage.summary("default", *week())
    line = summary["by_model"][0]
    assert (line["kind"], line["calls"], line["failed"], line["input_tokens"], line["output_tokens"]) == ("analyst", 1, 0, 1000, 500)
    assert line["estimated_cost_inr"] == pytest.approx(0.2)
    assert summary["estimated_cost_inr"] == pytest.approx(0.2)
    assert summary["price_note"] == "estimate, check current Vertex pricing"


def test_a_failed_call_is_recorded_with_its_class_not_its_message(caplog):
    class QuotaError(Exception):
        code = 429
    with caplog.at_level(logging.WARNING, logger="gawah.usage"):
        with pytest.raises(QuotaError):
            with usage.track("witness", "m"):
                raise QuotaError("prompt text: the secret dial hint")
    line = usage.summary("default", *week())["by_model"][0]
    assert line["failed"] == 1
    stored = usage._connect().execute("SELECT reason, ok FROM usage").fetchone()
    assert (stored["reason"], stored["ok"]) == ("QuotaError:429", 0)
    failure = [r for r in caplog.records if r.getMessage() == "ai_call_failed"][0]
    assert failure.fields["reason"] == "QuotaError:429" and failure.fields["kind"] == "witness"
    assert "secret dial hint" not in json.dumps(failure.fields)


def test_factories_are_metered_separately():
    usage.record("analyst", "m", input_tokens=1000, factory_id="acme")
    usage.record("analyst", "m", input_tokens=5000, factory_id="other")
    assert usage.summary("acme", *week())["by_model"][0]["input_tokens"] == 1000
    assert usage.summary("other", *week())["by_model"][0]["input_tokens"] == 5000
    assert usage.summary("nobody", *week())["by_model"] == []


def test_factory_comes_from_the_request_state_when_present():
    token = usage.bind({"factory_id": "acme"})
    try:
        usage.record("analyst", "m", input_tokens=1)
    finally:
        usage.unbind(token)
    usage.record("analyst", "m", input_tokens=1)  # no request: default
    assert usage.summary("acme", *week())["calls"] == 1 and usage.summary("default", *week())["calls"] == 1


def test_cost_per_saved_record():
    usage.record("analyst", "m", input_tokens=1_000_000)  # $1 -> 100 rupees
    client = TestClient(app)
    assert usage.summary("default", *week())["cost_per_saved_record_inr"] is None  # nothing saved yet: no number
    for batch in (1, 2, 3, 4):
        save_row(client, batch=batch)
    result = usage.summary("default", *week())
    assert result["saved_records"] == 4  # the demo seed rows are not counted
    assert result["cost_per_saved_record_inr"] == pytest.approx(25.0)


def test_no_usage_means_no_cost_per_record_number():
    save_row(TestClient(app), batch=1)
    assert usage.summary("default", *week())["cost_per_saved_record_inr"] is None


def test_saved_count_includes_entries_and_filters_by_factory():
    from tests.test_accounts import post, signup

    client = TestClient(app)
    client.get("/api/rows")  # seed 5 demo rows in default factory (excluded from saved_count)
    save_row(client, batch=1)
    assert client.post("/api/entries", json={
        "station_id": "oven-line", "register_id": "production",
        "values": {"batch_no": 2, "machine": "Oven 1", "temperature_c": 180, "rejects": 0},
        "source": "manual",
    }).status_code == 201

    a, _, data_a = signup(factory_name="Factory A")
    b, _, data_b = signup(factory_name="Factory B")
    for c, sid in ((a, "line-a"), (b, "line-b")):
        assert post(c, "/api/stations", {"id": sid, "name": sid, "machines": [{"name": "M1"}], "register_ids": ["production"]}).status_code == 201
        assert post(c, "/api/entries", {
            "station_id": sid, "register_id": "production",
            "values": {"batch_no": 10, "machine": "M1", "temperature_c": 180, "rejects": 0},
            "source": "manual",
        }).status_code == 201
    assert post(a, "/api/entries", {
        "station_id": "line-a", "register_id": "production",
        "values": {"batch_no": 11, "machine": "M1", "temperature_c": 181, "rejects": 0},
        "source": "manual",
    }).status_code == 201

    assert usage.summary("default", *week())["saved_records"] == 2
    assert usage.summary(data_a["factory"]["id"], *week())["saved_records"] == 2
    assert usage.summary(data_b["factory"]["id"], *week())["saved_records"] == 1


def test_usage_endpoint_shape_and_range_errors():
    client = TestClient(app)
    usage.record("witness", "m", input_tokens=10, output_tokens=5)
    body = client.get("/api/usage").json()
    assert body["calls"] == 1 and body["factory_id"] == "default" and "price_note" in body
    assert client.get("/api/usage", params={"from": "2026-12-05", "to": "2026-12-01"}).status_code == 422
    assert client.get("/api/usage", params={"from": "1999-01-01"}).status_code == 422


def test_a_broken_meter_never_breaks_the_caller(monkeypatch):
    monkeypatch.setattr(usage, "_connect", lambda: (_ for _ in ()).throw(OSError("disk full")))
    with usage.track("analyst", "m") as call:
        call.observe(meta(1, 1))  # no exception escapes


# ---- the call-site hooks ----

DIAL_JSON = json.dumps({"reading": 180, "unit": "C", "scale_min": 0, "scale_max": 300, "legible": True, "reason": "clear"})


class FakeModels:
    def __init__(self, error=None):
        self.error = error

    def generate_content(self, **kwargs):
        if self.error:
            raise self.error
        return SimpleNamespace(text=DIAL_JSON, usage_metadata=SimpleNamespace(
            prompt_token_count=1200, candidates_token_count=40, thoughts_token_count=0))


def patch_vision(monkeypatch, error=None):
    import google.auth
    for name, value in (("GOOGLE_GENAI_USE_VERTEXAI", "TRUE"), ("GOOGLE_CLOUD_PROJECT", "p"), ("GOOGLE_CLOUD_LOCATION", "l")):
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("GOOGLE_GENAI_USE_ENTERPRISE", raising=False)
    monkeypatch.setattr(google.auth, "default", lambda: (None, "p"))
    config.live_configured.cache_clear()
    monkeypatch.setattr(witness, "_get_client", lambda: SimpleNamespace(models=FakeModels(error)))
    monkeypatch.setenv("GAWAH_VISION_MODEL", "m")


def test_witness_call_is_metered(monkeypatch):
    patch_vision(monkeypatch)
    witness.read_dial(b"x", "image/jpeg")
    line = usage.summary("default", *week())["by_model"][0]
    assert (line["kind"], line["model"], line["input_tokens"], line["output_tokens"]) == ("witness", "m", 1200, 40)


def test_witness_failure_is_metered_and_still_raises(monkeypatch):
    patch_vision(monkeypatch, error=RuntimeError("contains a prompt"))
    with pytest.raises(RuntimeError):
        witness.read_dial(b"x", "image/jpeg")
    row = usage._connect().execute("SELECT ok, reason FROM usage").fetchone()
    assert (row["ok"], row["reason"]) == (0, "RuntimeError")


def run_turn(events_list):
    class Runner:
        async def run_async(self, **kwargs):
            for e in events_list:
                yield e
    return asyncio.run(analyst._turn(Runner(), "s", "q"))


def final_event(text, prompt=300, out=50):
    return SimpleNamespace(error_code=None, is_final_response=lambda: True,
                           content=SimpleNamespace(parts=[SimpleNamespace(text=text, thought=False)]),
                           usage_metadata=SimpleNamespace(prompt_token_count=prompt, candidates_token_count=out,
                                                          thoughts_token_count=0))


def test_analyst_turn_is_metered():
    assert run_turn([final_event("ok")]) == "ok"
    line = usage.summary("default", *week())["by_model"][0]
    assert (line["kind"], line["input_tokens"], line["output_tokens"]) == ("analyst", 300, 50)


def test_analyst_model_error_is_metered_with_its_code():
    with pytest.raises(ValueError):
        run_turn([SimpleNamespace(error_code="500", is_final_response=lambda: False, content=None)])
    row = usage._connect().execute("SELECT ok, reason FROM usage").fetchone()
    assert (row["ok"], row["reason"]) == (0, "error_code:500")


def test_live_session_is_metered(monkeypatch):
    from google.adk.events import Event
    from google.adk.sessions import InMemorySessionService
    from google.genai import types
    from server.agents import live_agent

    class Runner:
        session_service = InMemorySessionService()

        async def run_live(self, *, user_id, session_id, live_request_queue, run_config):
            while True:
                request = await live_request_queue.get()
                if request.close:
                    return
                if request.content:
                    yield Event(input_transcription=types.Transcription(text="haan", finished=True),
                                usage_metadata=types.GenerateContentResponseUsageMetadata(
                                    prompt_token_count=700, candidates_token_count=90))

    monkeypatch.setattr(live_agent, "vertex_ready", lambda: True)
    monkeypatch.setattr(live_agent, "build_runner", lambda: Runner())
    with TestClient(app) as client:
        with client.websocket_connect(f"/ws/live?station={config.STATION['id']}&lang=hi") as ws:
            ws.send_json({"type": "text", "text": "haan"})
            assert ws.receive_json()["type"] == "transcript_in"
            ws.send_json({"type": "end"})
    line = usage.summary("default", *week())["by_model"][0]
    assert line["kind"] == "live" and line["input_tokens"] == 700 and line["output_tokens"] == 90
    assert line["audio_seconds"] >= 0
