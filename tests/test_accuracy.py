"""Accuracy loop tests: correction diffs, alias threshold & approval, consent & purge, factory isolation, dial & examples."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from google.adk.sessions.state import State

from registers_fixtures import MAINTENANCE, PRESSURE, STATION, setup_factory
from server import config
from server.accuracy import consent, dial, examples, log as accuracy_log, phrases, routes as routes_accuracy
from server.agents import live_agent, tools, witness
from server.api import routes_registers, routes_rows, routes_witness
from server.domain import parser
from server.domain.contracts import WitnessResult
from server.registers import builtin, entries, store as register_store, voice
from server.registers.template import RegisterTemplate
from server.store import db, reviews, witness_store

A = {"x-test-factory": "factory-a"}
B = {"x-test-factory": "factory-b"}


def _make_app():
    app = FastAPI()

    @app.middleware("http")
    async def pick_factory(request, call_next):
        request.state.factory_id = request.headers.get("x-test-factory")
        request.state.user_id = request.headers.get("x-test-user")
        return await call_next(request)

    for module in (routes_registers, routes_rows, routes_witness, routes_accuracy):
        app.include_router(module.router)
    return app


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    c = TestClient(_make_app())
    setup_factory(c, "factory-a")
    setup_factory(c, "factory-b")
    return c


# ---- Correction diff & logging ----

def test_correction_diff_logic():
    diffs = accuracy_log.diff_fields(
        {"batch_no": 14, "machine": "Oven 1", "temperature_c": 180, "rejects": None},
        {"batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3},
    )
    assert diffs == [
        {"field": "machine", "kind": "changed", "from": "Oven 1", "to": "Oven 2"},
        {"field": "rejects", "kind": "added", "from": None, "to": 3},
    ]
    assert accuracy_log.is_first_try([]) is True
    assert accuracy_log.is_first_try(diffs) is False
    assert accuracy_log.is_first_try([], nahi_count=1) is False
    assert accuracy_log.is_first_try([], discarded=True) is False


def test_entries_create_logs_voice_correction_and_not_duplicates_on_replay(client):
    r1 = client.post(
        "/api/entries",
        json={
            "register_id": "maintenance",
            "station_id": "line-3",
            "worker_id": "w1",
            "values": {"machine": "Press 1", "repaired": True, "downtime_min": 30},
            "source": "voice",
            "transcript": "press 1 repair haan downtime 20 minute",
        },
        headers={**A, "Idempotency-Key": "voice-entry-1"},
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/entries",
        json={
            "register_id": "maintenance",
            "station_id": "line-3",
            "worker_id": "w1",
            "values": {"machine": "Press 1", "repaired": True, "downtime_min": 30},
            "source": "voice",
            "transcript": "press 1 repair haan downtime 20 minute",
        },
        headers={**A, "Idempotency-Key": "voice-entry-1"},
    )
    assert r2.status_code == 201 and r2.headers.get("Idempotent-Replay") == "true"

    logs = accuracy_log.list_logs("factory-a")
    assert len(logs) == 1
    item = logs[0]
    assert item["entry_id"] == r1.json()["id"]
    assert item["proposed_values"]["downtime_min"] == 20
    assert item["final_values"]["downtime_min"] == 30
    assert item["changed_fields"] == [{"field": "downtime_min", "kind": "changed", "from": 20, "to": 30}]
    assert item["first_try"] is False


def test_live_tools_capture_proposed_correction_nahi_and_timing(client):
    station = register_store.get_station("factory-a", "line-3")
    tpl = register_store.template_for_station("factory-a", station, "maintenance")
    token = tools.register_session({
        "station_id": "line-3",
        "lang": "hi",
        "factory_id": "factory-a",
        "prompt_version": "pv-test",
        "register_session": {"factory_id": "factory-a", "template": tpl, "station": station, "worker_id": "w7"},
    })
    model = SimpleNamespace(state=State({"station_id": "line-3", "lang": "hi", "live_session_token": token}, {}))
    trusted = tools.trusted_context(token)

    # Attempt 1: discarded with nahi
    tools.propose_record("press 1 repair haan downtime 20 minute", model)
    assert tools.confirm("nahi", trusted)["status"] == "discarded"

    # Attempt 2: corrected before haan
    tools.propose_record("press 1 repair haan downtime 20 minute", model)
    tools.propose_record("downtime 35 minute", model)
    tools.confirm("haan", trusted)
    saved = tools.save_record(trusted)
    assert saved["values"]["downtime_min"] == 35

    logs = accuracy_log.list_logs("factory-a")
    assert len(logs) == 2
    saved_log, discarded_log = logs[0], logs[1]
    assert discarded_log["discarded"] is True and discarded_log["nahi_count"] == 1
    assert discarded_log["first_try"] is False
    assert saved_log["entry_id"] == saved["id"]
    assert saved_log["prompt_version"] == "pv-test"
    assert saved_log["proposed_values"]["downtime_min"] == 20
    assert saved_log["final_values"]["downtime_min"] == 35
    assert saved_log["duration_s"] is not None and saved_log["duration_s"] >= 0


def test_legacy_rows_and_supervisor_review_log_correction_and_dial_example(client):
    res = client.post(
        "/api/rows",
        json={
            "station_id": "oven-line",
            "batch_no": 14,
            "machine": "Oven 2",
            "temperature_c": 185,
            "rejects": 3,
            "transcript": "batch 14 oven 2 180 degree 3 reject",
            "source": "mic_browser",
        },
    )
    assert res.status_code == 201
    row = res.json()
    db.query("UPDATE rows SET needs_review = 1, witness_reading = 190, witness_status = 'mismatch' WHERE id = ?", (row["id"],))
    rev = client.post(
        f"/api/rows/{row['id']}/review",
        json={"decision": "accept_dial", "reviewer": "Sunita"},
    )
    assert rev.status_code == 200

    logs = accuracy_log.list_logs("default")
    assert len(logs) == 1
    assert logs[0]["row_id"] == row["id"]
    assert logs[0]["review_choice"] == "accept_dial"
    assert logs[0]["changed_fields"] == [{"field": "temperature_c", "kind": "changed", "from": 180, "to": 185}]

    dial_ex = dial.list_dial_examples("default")
    assert len(dial_ex) == 1
    assert dial_ex[0]["labelled_reading"] == 190
    assert dial_ex[0]["decision"] == "accept_dial"


# ---- Learned phrases threshold (>= 2) & approval ----

def test_learned_phrase_threshold_and_builtin_factory_alias_table(client):
    # Register a production station in factory-a
    client.post(
        "/api/stations",
        json={
            "id": "oven-a",
            "name": "Oven A",
            "machines": [{"name": "Oven 1"}, {"name": "Oven 2"}],
            "register_ids": ["production"],
        },
        headers=A,
    )
    # 1st occurrence: "garmi" -> temperature_c (candidate, NOT suggested yet)
    for idx in range(2):
        r = client.post(
            "/api/entries",
            json={
                "register_id": "production",
                "station_id": "oven-a",
                "values": {"batch_no": 10 + idx, "machine": "Oven 2", "temperature_c": 180 + idx, "rejects": 2},
                "source": "voice",
                "transcript": f"batch {10 + idx} oven 2 garmi {180 + idx} 2 reject",
            },
            headers=A,
        )
        assert r.status_code == 201
        if idx == 0:
            cands = phrases.list_phrases("factory-a")
            assert len(cands) == 1 and cands[0]["status"] == "candidate" and cands[0]["occurrences"] == 1
            assert phrases.list_phrases("factory-a", status="suggested") == []

    # After 2nd occurrence: becomes 'suggested', still NOT auto-applied!
    suggested = phrases.list_phrases("factory-a", status="suggested")
    assert len(suggested) == 1
    ph = suggested[0]
    assert (ph["field_key"], ph["phrase"], ph["occurrences"]) == ("temperature_c", "garmi", 2)

    station_a = register_store.get_station("factory-a", "oven-a")
    prod_a = register_store.template_for_station("factory-a", station_a, "production")
    assert "temperature_c" not in voice.parse(prod_a, station_a, "garmi 182", factory_id="factory-a")["values"]

    # Approve via API -> goes into per-factory alias table (built-in production version stays 1)
    approved = client.post(
        f"/api/accuracy/phrases/{ph['id']}/approve",
        json={"reviewer": "Owner A"},
        headers=A,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert register_store.get_register("factory-a", "production").version == 1

    # Now both register voice parser AND legacy parser understand "garmi" ONLY for factory-a
    # (use 35 °C so legacy Rule L 50..400 fallback does not guess temperature without the keyword)
    parsed_reg = voice.parse(prod_a, station_a, "batch 12 oven 2 garmi 35 2 reject", factory_id="factory-a")
    assert parsed_reg["values"]["temperature_c"] == 35
    parsed_legacy_a = parser.parse("batch 12 oven 2 garmi 35 2 reject", config.STATION, factory_id="factory-a")
    assert parsed_legacy_a["fields"]["temperature_c"] == 35
    # Factory B is isolated and does NOT see factory-a's alias
    parsed_legacy_b = parser.parse("batch 12 oven 2 garmi 35 2 reject", config.STATION, factory_id="factory-b")
    assert parsed_legacy_b["fields"]["temperature_c"] is None
    assert client.get("/api/accuracy/logs", headers=B).json()["logs"] == []
    assert client.get("/api/accuracy/phrases", headers=B).json()["phrases"] == []


def test_custom_register_phrase_approval_bumps_version_and_reject_stays_unapplied(client):
    # 2 corrections of "aag" -> pressure on custom pressure register, plus 2 corrections of "bandh" -> downtime_min
    for _ in range(2):
        phrases.record_phrase_correction("factory-a", "pressure", "pressure", "dabav", "pressure")
        phrases.record_phrase_correction("factory-a", "maintenance", "downtime_min", "ruka", "downtime_min")

    suggested = {p["phrase"]: p for p in phrases.list_phrases("factory-a", status="suggested")}
    assert set(suggested) == {"dabav", "ruka"}

    # Approve "dabav" on custom register -> bumps template version 1 -> 2
    res = client.post(
        f"/api/accuracy/phrases/{suggested['dabav']['id']}/approve",
        json={"reviewer": "Supervisor"},
        headers=A,
    )
    assert res.status_code == 200
    assert res.json()["applied_version"] == 2
    v2 = register_store.get_register("factory-a", "pressure")
    assert v2.version == 2
    assert "dabav" in v2.field("pressure").spoken_aliases
    assert register_store.get_register("factory-b", "pressure").version == 1

    # Reject "ruka" -> never applied
    rej = client.post(
        f"/api/accuracy/phrases/{suggested['ruka']['id']}/reject",
        json={"reviewer": "Supervisor"},
        headers=A,
    )
    assert rej.status_code == 200 and rej.json()["status"] == "rejected"
    assert register_store.get_register("factory-a", "maintenance").version == 1
    assert "ruka" not in register_store.get_register("factory-a", "maintenance").field("downtime_min").spoken_aliases


def test_approve_phrase_returns_409_when_custom_register_changes_concurrently(client, monkeypatch):
    for _ in range(2):
        phrases.record_phrase_correction("factory-a", "pressure", "pressure", "dabav", "pressure")
    ph = phrases.list_phrases("factory-a", status="suggested")[0]

    real_get = register_store.get_register
    published = [False]

    def racing_get(factory_id, register_id, version=None):
        tpl = real_get(factory_id, register_id, version)
        if not published[0] and factory_id == "factory-a" and register_id == "pressure" and version is None:
            published[0] = True
            # Simulate a Studio publish saving v2 right after approve_phrase read v1
            updated_tpl = tpl.model_copy(update={"name_en": "Pressure Log v2"})
            register_store.save_register("factory-a", updated_tpl)
        return tpl

    monkeypatch.setattr(register_store, "get_register", racing_get)
    res = client.post(
        f"/api/accuracy/phrases/{ph['id']}/approve",
        json={"reviewer": "Supervisor"},
        headers=A,
    )
    monkeypatch.setattr(register_store, "get_register", real_get)
    assert res.status_code == 409
    assert "the register changed, try again" in res.json()["message"]
    assert phrases.list_phrases("factory-a", status="suggested")[0]["id"] == ph["id"]
    assert register_store.get_register("factory-a", "pressure").version == 2

    # Retrying succeeds and bumps v2 -> v3
    retry = client.post(
        f"/api/accuracy/phrases/{ph['id']}/approve",
        json={"reviewer": "Supervisor"},
        headers=A,
    )
    assert retry.status_code == 200 and retry.json()["applied_version"] == 3


def test_approve_phrase_for_station_machines_does_not_bump_custom_register_version(client):
    custom_prod = RegisterTemplate.model_validate({
        "id": "custom_prod",
        "name_en": "Custom Production",
        "name_hi": "कस्टम उत्पादन",
        "fields": [
            {"key": "machine", "label_en": "Machine", "label_hi": "मशीन", "type": "choice",
             "choices_from": "station_machines", "spoken_aliases": ["machine"]},
            {"key": "batch", "label_en": "Batch", "label_hi": "बैच", "type": "number", "integer": True},
        ],
    })
    register_store.save_register("factory-a", custom_prod)
    for _ in range(2):
        phrases.record_phrase_correction("factory-a", "custom_prod", "machine", "bhatti", "Press 1")
    ph = phrases.list_phrases("factory-a", status="suggested")[0]

    res = client.post(
        f"/api/accuracy/phrases/{ph['id']}/approve",
        json={"reviewer": "Supervisor"},
        headers=A,
    )
    assert res.status_code == 200
    assert res.json()["status"] == "approved"
    assert res.json()["applied_version"] == 1
    assert register_store.get_register("factory-a", "custom_prod").version == 1
    assert phrases.get_factory_aliases("factory-a", "custom_prod")["choice_aliases"]["machine"]["Press 1"] == ["bhatti"]


def test_approve_phrase_refuses_409_when_phrase_conflicts_with_different_field_choice_or_machine(client):
    # 1. Template spoken_aliases conflict on built-in production ("temp" is already on temperature_c)
    for _ in range(2):
        phrases.record_phrase_correction("factory-a", "production", "batch_no", "temp", "batch_no")
    p_field = [p for p in phrases.list_phrases("factory-a", status="suggested") if p["phrase"] == "temp"][0]
    r1 = client.post(f"/api/accuracy/phrases/{p_field['id']}/approve", json={"reviewer": "Sup"}, headers=A)
    assert r1.status_code == 409

    # 2. factory_aliases conflict across different fields on built-in production
    for _ in range(2):
        phrases.record_phrase_correction("factory-a", "production", "temperature_c", "garmi", "temperature_c")
    p_garmi = [p for p in phrases.list_phrases("factory-a", status="suggested") if p["phrase"] == "garmi"][0]
    assert client.post(f"/api/accuracy/phrases/{p_garmi['id']}/approve", json={"reviewer": "Sup"}, headers=A).status_code == 200
    for _ in range(2):
        phrases.record_phrase_correction("factory-a", "production", "rejects", "garmi", "rejects")
    p_garmi_other = [p for p in phrases.list_phrases("factory-a", status="suggested")
                     if p["phrase"] == "garmi" and p["field_key"] == "rejects"][0]
    assert client.post(f"/api/accuracy/phrases/{p_garmi_other['id']}/approve", json={"reviewer": "Sup"}, headers=A).status_code == 409

    # 3. factory_aliases conflict across different station_machines choices
    for _ in range(2):
        phrases.record_phrase_correction("factory-a", "production", "machine", "bhatti", "Oven 1")
    p_m1 = [p for p in phrases.list_phrases("factory-a", status="suggested") if p["phrase"] == "bhatti"][0]
    assert client.post(f"/api/accuracy/phrases/{p_m1['id']}/approve", json={"reviewer": "Sup"}, headers=A).status_code == 200
    for _ in range(2):
        phrases.record_phrase_correction("factory-a", "production", "machine", "bhatti", "Oven 2")
    p_m2 = [p for p in phrases.list_phrases("factory-a", status="suggested")
            if p["phrase"] == "bhatti" and p["target_value"] == "Oven 2"][0]
    assert client.post(f"/api/accuracy/phrases/{p_m2['id']}/approve", json={"reviewer": "Sup"}, headers=A).status_code == 409

    # 4. Template choice spoken_aliases conflict on a custom register
    custom = RegisterTemplate.model_validate({
        "id": "qa_check",
        "name_en": "QA Check",
        "fields": [
            {
                "key": "defect",
                "label_en": "Defect",
                "type": "choice",
                "choices": [
                    {"value": "crack", "label_en": "Crack", "spoken_aliases": ["darar"]},
                    {"value": "burn", "label_en": "Burn", "spoken_aliases": ["jala"]},
                ],
            },
        ],
    })
    register_store.save_register("factory-a", custom)
    for _ in range(2):
        phrases.record_phrase_correction("factory-a", "qa_check", "defect", "darar", "burn")
    p_choice = [p for p in phrases.list_phrases("factory-a", status="suggested") if p["register_id"] == "qa_check"][0]
    assert client.post(f"/api/accuracy/phrases/{p_choice['id']}/approve", json={"reviewer": "Sup"}, headers=A).status_code == 409
    assert register_store.get_register("factory-a", "qa_check").version == 1


def test_approve_phrase_refuses_candidate_with_409(client):
    cand = phrases.record_phrase_correction("factory-a", "production", "temperature_c", "aanch", "temperature_c")
    assert cand is not None and cand["status"] == "candidate"

    refused = client.post(
        f"/api/accuracy/phrases/{cand['id']}/approve",
        json={"reviewer": "Supervisor"},
        headers=A,
    )
    assert refused.status_code == 409
    assert phrases.list_phrases("factory-a", status="candidate")[0]["id"] == cand["id"]
    assert phrases.get_factory_aliases("factory-a", "production")["field_aliases"] == {}

    # Second correction promotes to suggested -> approval succeeds
    promoted = phrases.record_phrase_correction("factory-a", "production", "temperature_c", "aanch", "temperature_c")
    assert promoted["status"] == "suggested"
    ok = client.post(
        f"/api/accuracy/phrases/{cand['id']}/approve",
        json={"reviewer": "Supervisor"},
        headers=A,
    )
    assert ok.status_code == 200 and ok.json()["status"] == "approved"


# ---- Consent & retention purge ----

def test_consent_off_stores_no_audio_and_retention_purge_deletes_expired(client, tmp_path):
    assert consent.get_consent("factory-a")["enabled"] is False
    # Off by default -> save_audio returns None and creates no directory
    assert consent.save_audio("factory-a", b"RIFFfake", mime_type="audio/wav", transcript="hi") is None
    assert not (tmp_path / "accuracy_audio").exists()

    # Owner enables consent
    resp = client.post(
        "/api/accuracy/consent",
        json={"enabled": True, "retention_days": 7, "agreed_by": "Meera"},
        headers=A,
    )
    assert resp.status_code == 200
    assert resp.json()["enabled"] is True and resp.json()["agreed_by"] == "Meera"
    assert resp.json()["agreed_at"] is not None
    # Factory B stays off
    assert consent.get_consent("factory-b")["enabled"] is False
    assert consent.save_audio("factory-b", b"RIFFfake", mime_type="audio/wav") is None

    # Save an audio clip for factory-a under <data_dir>/accuracy_audio/factory-a/
    clip = consent.save_audio("factory-a", b"WAVBYTES", mime_type="audio/wav", station_id="line-3", register_id="maintenance")
    assert clip is not None
    clip_file = tmp_path / clip["file_path"]
    assert clip_file.is_file()
    assert clip["file_path"].startswith("accuracy_audio/factory-a/")

    # Before expiry: purge removes 0
    assert consent.purge_expired(now=db.now() + timedelta(days=3), factory_id="factory-a") == 0
    assert clip_file.is_file()

    # Past 7-day retention: purge removes clip from disk and DB
    purged = consent.purge_expired(now=db.now() + timedelta(days=8), factory_id="factory-a")
    assert purged == 1
    assert not clip_file.exists()
    assert consent.list_audio("factory-a") == []


def test_turning_consent_off_deletes_only_that_factory_audio_immediately(client, tmp_path):
    assert client.post("/api/accuracy/consent", json={"enabled": True, "retention_days": 30, "agreed_by": "A"}, headers=A).status_code == 200
    assert client.post("/api/accuracy/consent", json={"enabled": True, "retention_days": 30, "agreed_by": "B"}, headers=B).status_code == 200
    log_a = accuracy_log.record_correction("factory-a", station_id="line-3", register_id="maintenance", transcript="x")
    clip_a = consent.save_audio("factory-a", b"WAV_A", mime_type="audio/wav", log_id=log_a["id"])
    clip_b = consent.save_audio("factory-b", b"WAV_B", mime_type="audio/wav")
    assert clip_a is not None and clip_b is not None
    file_a, file_b = tmp_path / clip_a["file_path"], tmp_path / clip_b["file_path"]
    assert file_a.is_file() and file_b.is_file()

    off = client.post("/api/accuracy/consent", json={"enabled": False, "retention_days": 30}, headers=A)
    assert off.status_code == 200 and off.json()["enabled"] is False
    assert consent.list_audio("factory-a") == []
    assert not file_a.exists()
    assert accuracy_log.list_logs("factory-a")[0]["audio_path"] is None
    # Factory B's clip is untouched
    assert len(consent.list_audio("factory-b")) == 1
    assert file_b.is_file()


def test_lowering_retention_days_tightens_existing_clips_expires_at(client, monkeypatch):
    from datetime import datetime, timezone

    clock = [datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)]
    monkeypatch.setattr(db, "now", lambda: clock[0])

    assert client.post("/api/accuracy/consent", json={"enabled": True, "retention_days": 30, "agreed_by": "A"}, headers=A).status_code == 200
    clip = consent.save_audio("factory-a", b"WAV_A", mime_type="audio/wav")
    assert clip["expires_at"] == db.iso(clock[0] + timedelta(days=30))

    t0 = clock[0]
    clock[0] = t0 + timedelta(days=2)
    assert client.post("/api/accuracy/consent", json={"enabled": True, "retention_days": 5, "agreed_by": "A"}, headers=A).status_code == 200
    updated = consent.list_audio("factory-a")[0]
    assert updated["expires_at"] == db.iso(t0 + timedelta(days=5))

    # Raising retention_days later must not extend existing clips' expires_at
    assert client.post("/api/accuracy/consent", json={"enabled": True, "retention_days": 20, "agreed_by": "A"}, headers=A).status_code == 200
    assert consent.list_audio("factory-a")[0]["expires_at"] == db.iso(t0 + timedelta(days=5))

    # After day 6 from t0, purge deletes it
    clock[0] = t0 + timedelta(days=6)
    assert consent.purge_expired(factory_id="factory-a") == 1
    assert consent.list_audio("factory-a") == []


# ---- Per-factory examples & Dial knowledge ----

def test_per_factory_examples_added_to_live_instructions_and_isolated(client):
    for i in range(7):
        client.post(
            "/api/entries",
            json={
                "register_id": "maintenance",
                "station_id": "line-3",
                "values": {"machine": "Press 1", "repaired": True, "downtime_min": 10 + i},
                "source": "voice",
                "transcript": f"press 1 repair haan downtime {10 + i} minute",
            },
            headers=A,
        )
    station_a = register_store.get_station("factory-a", "line-3")
    tpl_a = register_store.template_for_station("factory-a", station_a, "maintenance")
    inst_a = live_agent.instruction(tpl_a, station_a, factory_id="factory-a")
    assert "Recent confirmed examples for this factory (examples_v=" in inst_a
    # Capped at 5 examples
    assert len(examples.recent_examples("factory-a", "maintenance")) == 5
    # Factory B sees none of factory A's examples
    station_b = register_store.get_station("factory-b", "line-3")
    tpl_b = register_store.template_for_station("factory-b", station_b, "maintenance")
    inst_b = live_agent.instruction(tpl_b, station_b, factory_id="factory-b")
    assert "Recent confirmed examples" not in inst_b


def test_dial_knowledge_reference_photo_and_machine_unreadable_warning(client, monkeypatch):
    png = b"\x89PNG\r\n\x1a\n" + b"refimg"
    # Upload reference photo & gauge spec for factory-a pressure field
    up = client.post(
        "/api/accuracy/dial/pressure/pressure/reference",
        data={"reading": "8", "gauge_min": "0", "gauge_max": "16", "unit": "bar"},
        files={"file": ("ref.png", png, "image/png")},
        headers=A,
    )
    assert up.status_code == 200 and up.json()["reference_reading"] == 8

    # Factory B cannot fetch factory A's reference photo
    assert client.get("/api/accuracy/dial/reference/pressure/pressure", headers=B).status_code == 404
    assert client.get("/api/accuracy/dial/reference/pressure/pressure", headers=A).content == png

    # Witness prompt receives gauge range/unit AND reference photo
    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = SimpleNamespace(
        text=WitnessResult(reading=9, unit="bar", legible=True, reason="ok", status="none").model_dump_json()
    )
    monkeypatch.setattr(witness, "_client", fake_client)
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    res = client.post(
        "/api/witness",
        data={"station_id": "line-3", "spoken_c": "8", "field": "pressure"},
        files={"file": ("dial.png", b"\x89PNG\r\n\x1a\n" + b"target", "image/png")},
        headers=A,
    )
    assert res.status_code == 200
    contents = fake_client.models.generate_content.call_args.kwargs["contents"]
    assert "range 0 to 16" in contents[0]
    assert "known reading 8 bar" in contents[1]
    assert contents[2].inline_data.data == png

    # Create 2 unreadable dial observations on Machine X (Press 2) -> surfaces owner note
    for _ in range(2):
        unreadable = WitnessResult(reading=None, unit="bar", legible=False, reason="blur", status="none")
        wid = witness_store.save("line-3", b"x", "jpg", unreadable, factory_id="factory-a")["witness_id"]
        saved = client.post(
            "/api/entries",
            json={
                "register_id": "pressure",
                "station_id": "line-3",
                "values": {"pressure": 8, "approved": True},
                "witnesses": {"pressure": wid},
            },
            headers=A,
        )
        assert saved.status_code == 201 and saved.json()["status"] == "needs_review"

    # Supervisor resolves one entry dial review -> saved as labelled example
    entry_id = client.get("/api/entries", headers=A).json()["entries"][0]["id"]
    rev = client.post(
        f"/api/accuracy/entries/{entry_id}/review",
        json={"decision": "accept_spoken", "reviewer": "Sunita"},
        headers=A,
    )
    assert rev.status_code == 200 and rev.json()["labelled_reading"] == 8

    summary_a = dial.dial_summary("factory-a")
    assert summary_a["unreadable_count"] == 2
    assert any(n["message"] == "Fix the camera angle or add a phone stand at line-3" for n in summary_a["notes"])
    assert dial.dial_summary("factory-b")["total_checks"] == 0
