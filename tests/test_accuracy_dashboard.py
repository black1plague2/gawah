"""Tests for accuracy dashboard maths, empty 'no data yet' state, CSP, and replay CLI."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from registers_fixtures import MAINTENANCE, STATION, setup_factory
from server.accuracy import consent, log as accuracy_log, metrics, replay
from server.agents import live_agent
from server.main import app
from server.registers import store as register_store
from server.store import db

A = {"x-test-factory": "factory-a"}


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return tmp_path


def test_dashboard_empty_state_shows_no_data_yet(isolated):
    client = TestClient(app)
    dash = client.get("/api/accuracy/dashboard").json()
    m = dash["metrics"]
    assert m["has_data"] is False
    assert m["empty_label"] == "no data yet"
    assert m["first_try_accuracy"] is None
    assert m["median_seconds_per_entry"] is None
    assert m["by_field"] == [] and m["by_worker"] == [] and m["by_machine"] == []
    assert dash["dial"]["total_checks"] == 0 and dash["dial"]["agreement_rate"] is None

    page = client.get("/accuracy")
    assert page.status_code == 200
    assert "no data yet" in page.text
    # No inline <script> or <style> blocks in accuracy.html (CSP safe)
    assert "<style" not in page.text.lower()
    assert page.text.lower().count("<script") == 2
    assert page.text.lower().count("<script src=") + page.text.lower().count('<script type="module" src=') == 2
    assert 'src="/shared/auth.js"' in page.text
    assert 'src="/accuracy/accuracy.js"' in page.text


def test_dashboard_metrics_math_and_week_over_week(isolated, monkeypatch):
    now = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(db, "now", lambda: now)

    # Previous week: 2 entries, 1 first_try (50%)
    accuracy_log.record_correction(
        "acme", register_id="production", station_id="oven-line", worker_id="w1", machine="Oven 1",
        transcript="a", proposed_values={"temperature_c": 180}, final_values={"temperature_c": 180},
        duration_s=10.0, created_at=db.iso(now - timedelta(days=8)),
    )
    accuracy_log.record_correction(
        "acme", register_id="production", station_id="oven-line", worker_id="w2", machine="Oven 2",
        transcript="b", proposed_values={"temperature_c": 180}, final_values={"temperature_c": 185},
        duration_s=20.0, created_at=db.iso(now - timedelta(days=9)),
    )
    # Current week: 3 entries, 2 first_try (66.67%)
    accuracy_log.record_correction(
        "acme", register_id="production", station_id="oven-line", worker_id="w1", machine="Oven 1",
        transcript="c", proposed_values={"temperature_c": 180}, final_values={"temperature_c": 180},
        duration_s=12.0, created_at=db.iso(now - timedelta(days=1)),
    )
    accuracy_log.record_correction(
        "acme", register_id="production", station_id="oven-line", worker_id="w1", machine="Oven 1",
        transcript="d", proposed_values={"temperature_c": 180}, final_values={"temperature_c": 180},
        duration_s=14.0, created_at=db.iso(now),
    )
    accuracy_log.record_correction(
        "acme", register_id="production", station_id="oven-line", worker_id="w2", machine="Oven 2",
        transcript="e", proposed_values={"rejects": 2}, final_values={"rejects": 4},
        duration_s=30.0, created_at=db.iso(now),
    )

    m = metrics.compute_metrics("acme")
    assert m["has_data"] is True
    assert m["total_attempts"] == 5
    assert m["first_try_count"] == 3
    assert m["first_try_accuracy"] == 0.6
    assert m["correction_rate"] == 0.4
    assert m["median_seconds_per_entry"] == 14.0  # median of [10, 12, 14, 20, 30]
    assert {f["field"]: f["corrections"] for f in m["by_field"]} == {"rejects": 1, "temperature_c": 1}
    assert {w["worker_id"]: w["first_try_accuracy"] for w in m["by_worker"]} == {"w1": 1.0, "w2": 0.0}
    assert m["week_over_week"]["previous_week"]["first_try_accuracy"] == 0.5
    assert m["week_over_week"]["current_week"]["first_try_accuracy"] == 0.6667
    assert m["week_over_week"]["delta"] == 0.1667


def test_replay_cli_improves_with_alias_and_refuses_regressions(isolated, capsys):
    register_store.save_register("acme", register_store.RegisterTemplate.model_validate(MAINTENANCE))
    register_store.create_station("acme", {**STATION, "register_ids": ["maintenance"]})

    # 1 clean entry + 1 entry with unknown phrase "ruka" for downtime_min
    accuracy_log.record_correction(
        "acme",
        register_id="maintenance",
        station_id="line-3",
        transcript="press 1 repair haan downtime 20 minute",
        proposed_values={"machine": "Press 1", "repaired": True, "downtime_min": 20},
        final_values={"machine": "Press 1", "repaired": True, "downtime_min": 20},
    )
    accuracy_log.record_correction(
        "acme",
        register_id="maintenance",
        station_id="line-3",
        transcript="press 2 repair haan ruka 35",
        proposed_values={"machine": "Press 2", "repaired": True},
        final_values={"machine": "Press 2", "repaired": True, "downtime_min": 35},
    )

    # Baseline -> with proposed alias "ruka" for downtime_min: 50% -> 100%, exit code 0
    res = replay.run_replay(
        "acme",
        proposed_aliases=[{"register_id": "maintenance", "field_key": "downtime_min", "phrase": "ruka"}],
    )
    assert res["total"] == 2
    assert res["before_accuracy"] == 0.5
    assert res["after_accuracy"] == 1.0
    assert res["regressed"] is False
    assert replay.main(["--factory", "acme", "--alias", "maintenance:downtime_min:ruka"]) == 0
    assert "after=2/2 (100.0%)" in capsys.readouterr().out

    # Regression: adding "press 1 repair" as alias for choice "Press 2" overrides "Press 1" and breaks entry 1
    bad = replay.run_replay(
        "acme",
        proposed_aliases=[{
            "register_id": "maintenance",
            "field_key": "machine",
            "phrase": "press 1 repair",
            "target_value": "Press 2",
        }],
    )
    assert bad["regressed"] is True
    assert bad["after_accuracy"] < bad["before_accuracy"]
    assert replay.main(["--factory", "acme", "--alias", "maintenance:machine:press 1 repair:Press 2"]) == 2
    assert "REGRESSION DETECTED" in capsys.readouterr().out


def test_replay_audio_opt_in_respects_consent(isolated):
    register_store.save_register("acme", register_store.RegisterTemplate.model_validate(MAINTENANCE))
    register_store.create_station("acme", {**STATION, "register_ids": ["maintenance"]})
    log_row = accuracy_log.record_correction(
        "acme",
        register_id="maintenance",
        station_id="line-3",
        transcript="kuch nahi",
        proposed_values={},
        final_values={"machine": "Press 1", "repaired": True, "downtime_min": 20},
    )
    # Without consent: audio replay refuses/skips
    no_consent = replay.run_replay("acme", include_audio=True, transcribe_fn=lambda *_: "should not run")
    assert no_consent["audio_skipped_reason"] == "consent_disabled"
    assert no_consent["audio_replayed"] == 0

    # With consent: audio replay uses transcribe_fn and improves accuracy
    consent.set_consent("acme", enabled=True, retention_days=30, agreed_by="Owner")
    consent.save_audio("acme", b"WAVDATA", mime_type="audio/wav", log_id=log_row["id"])
    with_consent = replay.run_replay(
        "acme",
        include_audio=True,
        transcribe_fn=lambda data, mime: "press 1 repair haan downtime 20 minute",
    )
    assert with_consent["audio_replayed"] == 1
    assert with_consent["after_accuracy"] == 1.0


def test_ws_live_audio_capture_only_when_consent_enabled(isolated, monkeypatch):
    from google.adk.events import Event
    from google.genai import types
    from server.agents import tools
    from test_live_ws import EchoRunner

    register_store.save_register("default", register_store.RegisterTemplate.model_validate(MAINTENANCE))
    register_store.create_station("default", {**STATION, "register_ids": ["maintenance"]})
    runner = EchoRunner()
    monkeypatch.setattr(live_agent, "vertex_ready", lambda: True)
    monkeypatch.setattr(live_agent, "build_runner", lambda **kwargs: runner)

    async def scripted(*, user_id, session_id, live_request_queue, run_config):
        session = await runner.session_service.get_session(
            app_name=live_agent.APP_NAME, user_id=user_id, session_id=session_id
        )
        ctx = SimpleNamespace(state=session.state)
        while True:
            req = await live_request_queue.get()
            if req.activity_end is not None:
                res = tools.propose_record("press 1 repair haan downtime 20 minute", ctx)
                yield Event(content=types.Content(role="user", parts=[types.Part(
                    function_response=types.FunctionResponse(name="propose_record", response=res)
                )]))
            if req.close:
                return

    runner.run_live = scripted

    # 1. Consent OFF -> zero audio clips stored
    with TestClient(app) as c, c.websocket_connect("/ws/live?station=line-3&lang=hi") as ws:
        ws.send_json({"type": "activity_start"})
        ws.send_bytes(bytes(640))
        ws.send_json({"type": "activity_end"})
        ws.receive_json()
        ws.send_json({"type": "text", "text": "haan"})
        ws.receive_json()
        ws.receive_json()
        ws.send_json({"type": "end"})
    assert consent.list_audio("default") == []

    # 2. Consent ON -> WAV audio clip stored under default factory
    consent.set_consent("default", enabled=True, retention_days=30, agreed_by="Owner")
    with TestClient(app) as c, c.websocket_connect("/ws/live?station=line-3&lang=hi") as ws:
        ws.send_json({"type": "activity_start"})
        ws.send_bytes(bytes(640))
        ws.send_json({"type": "activity_end"})
        ws.receive_json()
        ws.send_json({"type": "text", "text": "haan"})
        ws.receive_json()
        ws.receive_json()
        ws.send_json({"type": "end"})
    clips = consent.list_audio("default")
    assert len(clips) == 1
    assert (isolated / clips[0]["file_path"]).is_file()
