"""Analyst snapshot cache and the shift handover: cache invalidation, honesty fallback, endpoint, dashboard."""
import json
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from server import config
from server.agents import analyst, analyst_tools
from server.domain.contracts import DowntimeIn, WitnessResult
from server.store import db

PERIOD = "2026-12-04 to 2026-12-04 (IST)"


@pytest.fixture
def day(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    clock = [datetime(2026, 12, 4, 6, tzinfo=timezone.utc)]
    monkeypatch.setattr(db, "now", lambda: clock[0])
    analyst_tools.clear_cache()

    def record(batch, machine="Oven 1", rejects=2, temp=180, review=False, station="oven-line"):
        return db.add_row(config.get_station(station), dict(batch_no=batch, machine=machine, temperature_c=temp,
                          rejects=rejects, transcript="", source="typed", audio_url=None),
                          witness=WitnessResult(reading=200, legible=True, unit="C", status="mismatch", reason="t")
                          if review else None)

    record(1)
    record(2, "Oven 2", rejects=7, temp=230)
    record(3, "Oven 2", temp=181, review=True)
    # The store adds sample records on first use; drop them so the day holds only these three.
    with closing(db._connect()) as conn, conn:
        conn.execute("DELETE FROM rows WHERE source = 'seed'")
    yield record, clock
    analyst_tools.clear_cache()


def count_queries(monkeypatch):
    calls = []
    real = analyst_tools.query
    monkeypatch.setattr(analyst_tools, "query", lambda sql, params=(): calls.append(sql) or real(sql, params))
    return calls


def test_snapshot_cache_hits_then_invalidates_when_log_changes(day, monkeypatch):
    record, clock = day
    calls = count_queries(monkeypatch)
    first = analyst_tools.snapshot("oven-line")
    cold = len(calls)
    assert cold >= 10  # includes the fingerprint query
    calls.clear()
    assert analyst_tools.snapshot("oven-line") == first
    assert len(calls) == 1  # only the fingerprint query
    record(4, "Oven 1", rejects=9)  # a new record changes the answer immediately
    calls.clear()
    fresh = analyst_tools.snapshot("oven-line")
    assert len(calls) == cold and fresh != first
    # A new downtime row also invalidates.
    calls.clear()
    analyst_tools.snapshot("oven-line")
    db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 1", minutes=20, reason_code="breakdown", source="typed"))
    analyst_tools.snapshot("oven-line")
    assert len(calls) == 1 + cold
    # Another station has its own entry.
    calls.clear()
    analyst_tools.snapshot("moulding-line")
    assert len(calls) > 5


def test_snapshot_cache_expires_after_ttl_and_on_a_new_day(day, monkeypatch):
    record, clock = day
    calls = count_queries(monkeypatch)
    now = [1000.0]
    monkeypatch.setattr(analyst_tools.time, "monotonic", lambda: now[0])
    analyst_tools.snapshot("oven-line")
    calls.clear()
    now[0] += analyst_tools.CACHE_TTL_SECONDS - 1
    analyst_tools.snapshot("oven-line")
    assert len(calls) == 1
    calls.clear()
    now[0] += 2
    analyst_tools.snapshot("oven-line")
    assert len(calls) > 5
    calls.clear()
    clock[0] = datetime(2026, 12, 5, 6, tzinfo=timezone.utc)  # IST day rolls over
    analyst_tools.snapshot("oven-line")
    assert len(calls) > 5


def test_cached_snapshot_cannot_be_altered_by_a_caller(day):
    first = analyst_tools.snapshot("oven-line")
    first[0][1]["figures"].clear()
    assert analyst_tools.snapshot("oven-line")[0][1]["figures"]


def test_handover_facts_cover_the_five_lines(day):
    record, _ = day
    db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 1", minutes=45, reason_code="breakdown", source="typed"))
    facts = analyst_tools.handover_facts("oven-line")
    assert (facts["records"], facts["out_of_limit"], facts["needs_review"]) == (3, 1, 1)
    assert facts["out_batches"] == [(2, "Oven 2")] and facts["review_batches"] == [(3, "Oven 2")]
    assert (facts["top_reason"], facts["top_minutes"]) == ("breakdown", 45)
    values = {f["label"]: f["value"] for f in facts["figures"]}
    assert values["Records logged"] == 3 and values["Out-of-limit batch number on Oven 2"] == 2
    assert all(f["period"] == PERIOD for f in facts["figures"])


def test_template_lines_use_only_tool_numbers_in_both_languages(day):
    facts = analyst_tools.handover_facts("oven-line")
    for lang in ("en", "hi"):
        lines = analyst.handover_template(facts, lang)
        assert len(lines) == 5 and PERIOD in lines[0]
        evidence = analyst._Evidence("oven-line")
        evidence.register(facts["figures"])
        # The template passes the very same honesty check the model's answer must pass.
        evidence.response(json.dumps({"answer": "\n".join(lines), "figure_ids": list(evidence.figures)}))


@pytest.fixture
def model(day, monkeypatch):
    state = {"replies": [], "turns": 0}
    monkeypatch.setattr(analyst, "_ready", lambda: True)

    @asynccontextmanager
    async def runner(functions, prompt="analyst.md"):
        state["prompt"] = prompt
        yield SimpleNamespace(session_service=SimpleNamespace(create_session=AsyncMock()))

    async def turn(_runner, _session, text):
        state["turns"] += 1
        state.setdefault("messages", []).append(text)
        return state["replies"].pop(0)

    monkeypatch.setattr(analyst, "build_runner", runner)
    monkeypatch.setattr(analyst, "_turn", turn)
    return state


def good_answer(facts=None):
    ids = {}
    facts = facts or analyst_tools.handover_facts("oven-line")
    evidence = analyst._Evidence("oven-line")
    figures = evidence.register(facts["figures"])
    lines = [f"Records logged: 3 in {PERIOD}.", "Out-of-limit records: 1, batch 2 on Oven 2.",
             "Needs review: 1, batch 3 on Oven 2.", "No downtime was logged today.",
             "Suggested check: look at the Oven 2 dial before the next batch."]
    return json.dumps({"answer": "\n".join(lines), "figure_ids": [f["id"] for f in figures]})


async def run_handover(lang="en"):
    return await analyst.handover("oven-line", lang)


def test_handover_model_answer_passes_the_same_honesty_check(model):
    import asyncio
    model["replies"] = [good_answer()]
    result = asyncio.run(run_handover())
    assert result["source"] == "model" and len(result["lines"]) == 5 and model["turns"] == 1
    assert model["prompt"] == "analyst_handover.md"
    assert "Write the shift handover in English" in model["messages"][0]
    assert {f["label"] for f in result["figures"]} >= {"Records logged", "Out-of-limit records"}


def test_fabricated_number_triggers_the_template_fallback(model):
    import asyncio
    bad = json.loads(good_answer())
    bad["answer"] = bad["answer"].replace("Records logged: 3", "Records logged: 30")
    model["replies"] = [json.dumps(bad), json.dumps(bad)]  # the retry repeats the lie
    result = asyncio.run(run_handover())
    assert result["source"] == "template" and model["turns"] == 2
    assert result["lines"][0] == f"Records logged: 3 in {PERIOD}."
    assert "30" not in "".join(result["lines"])


def test_wrong_line_count_or_unparseable_reply_falls_back(model):
    import asyncio
    short = json.loads(good_answer())
    short["answer"] = short["answer"].splitlines()[0]
    model["replies"] = [json.dumps(short), "not json"]
    assert asyncio.run(run_handover("hi"))["source"] == "template"


def test_model_failure_or_unconfigured_still_returns_a_handover(model, monkeypatch):
    import asyncio
    async def boom(*args):
        raise ValueError("provider-private-error")
    monkeypatch.setattr(analyst, "_turn", boom)
    result = asyncio.run(run_handover())
    assert result["source"] == "template" and "provider-private-error" not in json.dumps(result)
    monkeypatch.setattr(analyst, "_ready", lambda: False)
    assert asyncio.run(run_handover("hi"))["lang"] == "hi"


def test_handover_endpoint_shape_and_validation(model):
    from server.main import app
    model["replies"] = [good_answer()]
    with TestClient(app) as client:
        response = client.post("/api/analyst/handover", json={"station_id": "oven-line", "lang": "en"})
        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"lines", "figures", "source", "lang"}
        assert len(body["lines"]) == 5 and body["source"] == "model" and body["lang"] == "en"
        assert all({"label", "value", "period"} <= set(f) for f in body["figures"])
        assert client.post("/api/analyst/handover", json={"lang": "fr"}).status_code == 422
        assert client.post("/api/analyst/handover", json={"station_id": "nope"}).status_code == 422
        model["replies"] = ["garbage", "garbage"]
        again = client.post("/api/analyst/handover", json={"station_id": "oven-line", "lang": "hi"}).json()
        assert again["source"] == "template" and len(again["lines"]) == 5


def test_dashboard_has_the_handover_button_and_only_token_colours():
    html = Path("web/dashboard.html").read_text(encoding="utf-8")
    assert 'id="handover-write"' in html and "Write shift handover" in html
    assert 'id="handover-copy"' in html and 'data-handover-lang="hi"' in html
    assert "/dashboard/handover.js" in html
    css = Path("web/dashboard/dashboard.css").read_text(encoding="utf-8")
    assert "#" not in "".join(line for line in css.splitlines() if ".handover" in line)
    assert analyst.MAX_OUTPUT_TOKENS < 4096


def test_handover_facts_run_off_the_event_loop_and_a_model_crash_gives_the_template(model, monkeypatch):
    import asyncio, threading
    seen = {}
    real = analyst_tools.handover_facts
    def spy(station_id):
        seen["thread"] = threading.current_thread()
        return real(station_id)
    monkeypatch.setattr(analyst_tools, "handover_facts", spy)
    async def boom(*args, **kw):
        raise RuntimeError("unexpected")
    monkeypatch.setattr(analyst, "_converse", boom)
    result = asyncio.run(run_handover())
    assert result["source"] == "template"
    assert seen["thread"] is not threading.main_thread()


def test_handover_endpoint_503_not_500_when_facts_cannot_be_read(monkeypatch):
    from server.main import app
    def broken(station_id):
        raise RuntimeError("db down")
    monkeypatch.setattr(analyst_tools, "handover_facts", broken)
    with TestClient(app) as client:
        response = client.post("/api/analyst/handover", json={"station_id": "oven-line"})
    assert response.status_code == 503 and "db down" not in response.text
