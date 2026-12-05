"""Offline Analyst HTTP and orchestration contracts; ADK/Gemini never contact Google."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient


def test_analyst_request_validation_and_unconfigured(monkeypatch):
    from server.main import app
    from server import config
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    with TestClient(app) as client:
        for question in ["", "  ", "a" * 301]:
            assert client.post("/api/analyst", json={"question": question}).status_code == 422
        response = client.post("/api/analyst", json={"question": "Why did scrap go up?"})
        assert response.status_code == 503
        assert response.json()["message"] == "Owner Analyst is not configured."


@pytest.fixture
def fake_adk(monkeypatch):
    from server.agents import analyst, analyst_tools
    state = {"response": None, "closed": 0, "calls": 0}
    monkeypatch.setattr(analyst, "_ready", lambda: True)
    monkeypatch.setattr(analyst_tools, "snapshot", lambda station_id: [])
    monkeypatch.setattr(analyst_tools, "rejects_by", Mock(return_value={
        "period": "2026-12-04 to 2026-12-04 (IST)", "records": 2,
        "figures": [{"label": "Oven 2 rejects", "value": 7, "period": "2026-12-04 to 2026-12-04 (IST)"}],
        "truncated": False}))
    monkeypatch.setattr(analyst, "Gemini", Mock(return_value="mock-gemini"))
    monkeypatch.setattr(analyst, "LlmAgent", Mock(side_effect=lambda **kw: SimpleNamespace(**kw)))
    monkeypatch.setattr(analyst, "FunctionTool", Mock(side_effect=lambda function: function))
    monkeypatch.setattr(analyst, "InMemorySessionService", Mock(side_effect=lambda: SimpleNamespace(create_session=AsyncMock())))

    class FakeRunner:
        def __init__(self, **kw):
            self.__dict__.update(kw)
            state["runner"] = self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            if state.get("cleanup_wait"):
                state["close_started"].set()
                await state["cleanup_wait"].wait()
            state["closed"] += 1
            if state.get("finished"):
                state["finished"].set()

        async def run_async(self, **kw):
            state["calls"] += 1
            if state.get("started"):
                state["started"].set()
            state["invocation"] = kw
            if state.get("wait"):
                await state["wait"].wait()
            if state.get("failure"):
                raise RuntimeError("provider-private-error")
            result = self.agent.tools[0]("today", "machine")
            state["tool_result"] = result
            response = state["response"]
            if isinstance(response, list):
                response = response.pop(0)
            state.setdefault("messages", []).append(kw["new_message"].parts[0].text)
            response = response or {"answer": "Oven 2 had 7 rejects (2026-12-04 to 2026-12-04 (IST)).",
                                                "figure_ids": [result["figures"][0]["id"]]}
            text = response if isinstance(response, str) else json.dumps(response)
            yield SimpleNamespace(is_final_response=lambda: True, error_code=None,
                                  content=SimpleNamespace(parts=[SimpleNamespace(text=text, thought=False)]))

    monkeypatch.setattr(analyst, "Runner", FakeRunner)
    return state


def test_analyst_200_uses_server_figures_and_adk_text_runner(fake_adk):
    from server.main import app
    from server.agents import analyst, analyst_tools
    with TestClient(app) as client:
        response = client.post("/api/analyst", json={"question": "Which oven has the most rejects?", "station_id": "oven-line"})
    assert response.status_code == 200
    assert response.json() == {
        "answer": "Oven 2 had 7 rejects (2026-12-04 to 2026-12-04 (IST)).",
        "figures": [{"label": "Oven 2 rejects", "value": 7, "period": "2026-12-04 to 2026-12-04 (IST)"}],
        "tools_used": ["rejects_by"]}
    analyst_tools.rejects_by.assert_called_once_with("today", "machine", station_id="oven-line")
    analyst.Gemini.assert_called_once_with(model="gemini-3.8-flash", client_kwargs={"vertexai": True, "location": "global"})
    assert {fn.__name__ for fn in fake_adk["runner"].agent.tools} == {
        "rejects_by", "temperature_out_of_limit", "downtime_by", "review_flags", "savings_summary", "compare_periods"}
    assert fake_adk["invocation"]["new_message"].role == "user"
    assert fake_adk["closed"] == 1


def test_prompt_has_read_only_and_tool_number_rules():
    from pathlib import Path
    prompt = Path("server/agents/prompts/analyst.md").read_text(encoding="utf-8")
    for rule in ["read-only", "only numbers from tools", "date range", "I don't have that data", "Hindi", "English", "5 short sentences"]:
        assert rule in prompt


@pytest.mark.parametrize("response", [
    {"answer": "Oven 2 had 999 rejects (2026-12-04 to 2026-12-04 (IST)).", "figure_ids": ["F1"]},
    {"answer": "Oven 2 had 7 rejects.", "figure_ids": ["F1"]},
    {"answer": "Scrap was caused by cleaning.", "figure_ids": []},
    {"answer": "I don't have that data. " * 6, "figure_ids": []},
    {"answer": "I don't have that data.", "figure_ids": ["F999"]},
    {"answer": "I don't have that data.", "figure_ids": "F1"},
    {"answer": 7, "figure_ids": []}, "not JSON",
])
def test_invalid_or_ungrounded_model_answers_fail_closed(fake_adk, response):
    from server.main import app
    fake_adk["response"] = response
    with TestClient(app) as client:
        result = client.post("/api/analyst", json={"question": "Why?"})
    assert result.status_code == 503
    assert "figures" not in result.json()
    assert "provider-private-error" not in result.text


def test_missing_data_and_hindi_answers(fake_adk):
    from server.main import app
    with TestClient(app) as client:
        fake_adk["response"] = {"answer": "I don't have that data.", "figure_ids": []}
        assert client.post("/api/analyst", json={"question": "What caused it?"}).json()["figures"] == []
        fake_adk["response"] = {"answer": "ओवन 2 में 7 रिजेक्ट थे (2026-12-04 to 2026-12-04 (IST))।", "figure_ids": ["F1"]}
        response = client.post("/api/analyst", json={"question": "रिजेक्ट कितने थे?"})
        assert response.status_code == 200
        assert "रिजेक्ट" in response.json()["answer"]


def test_provider_failure_is_plain_503_and_next_request_can_run(fake_adk):
    from server.main import app
    fake_adk["failure"] = True
    with TestClient(app) as client:
        response = client.post("/api/analyst", json={"question": "Which oven?"})
        assert response.status_code == 503
        assert "provider-private-error" not in response.text
        fake_adk["failure"] = False
        assert client.post("/api/analyst", json={"question": "Which oven?"}).status_code == 200


def test_only_one_request_can_run_per_process(fake_adk, monkeypatch):
    from server.agents import analyst
    monkeypatch.setattr(analyst, "LOCK_WAIT_SECONDS", 0)
    async def check():
        fake_adk.update(wait=asyncio.Event(), started=asyncio.Event())
        first = asyncio.create_task(analyst.answer("Which oven?", "oven-line"))
        await fake_adk["started"].wait()
        try:
            with pytest.raises(analyst.Unavailable, match="busy"):
                await asyncio.wait_for(analyst.answer("Which oven?", "oven-line"), 0.1)
        finally:
            fake_adk["wait"].set()
            await first
        assert fake_adk["calls"] == 1
    asyncio.run(check())


def test_timeout_returns_promptly_and_lock_covers_runner_cleanup(fake_adk, monkeypatch):
    from server.agents import analyst
    monkeypatch.setattr(analyst, "TIMEOUT_SECONDS", 0.2)  # long enough for the threaded snapshot read
    monkeypatch.setattr(analyst, "LOCK_WAIT_SECONDS", 0)
    async def check():
        fake_adk.update(wait=asyncio.Event(), cleanup_wait=asyncio.Event(),
                        close_started=asyncio.Event(), finished=asyncio.Event())
        try:
            with pytest.raises(analyst.Unavailable, match="timed out"):
                await asyncio.wait_for(analyst.answer("Which oven?", "oven-line"), 1.0)
            await asyncio.wait_for(fake_adk["close_started"].wait(), 1.0)
            with pytest.raises(analyst.Unavailable, match="busy"):
                await analyst.answer("Which oven?", "oven-line")
        finally:
            fake_adk["cleanup_wait"].set()
            fake_adk["wait"].set()
            await asyncio.sleep(0)
        await asyncio.wait_for(fake_adk["finished"].wait(), 0.3)
        assert (await analyst.answer("Which oven?", "oven-line"))["figures"][0]["value"] == 7
    asyncio.run(check())


def test_json_answer_in_a_markdown_fence_is_accepted(fake_adk):
    from server.main import app
    body = {"answer": "Oven 2 had 7 rejects (2026-12-04 to 2026-12-04 (IST)).", "figure_ids": ["F1"]}
    fake_adk["response"] = "```json\n" + json.dumps(body) + "\n```"
    with TestClient(app) as client:
        response = client.post("/api/analyst", json={"question": "Which oven?"})
    assert response.status_code == 200
    assert response.json()["figures"][0]["value"] == 7


GOOD = {"answer": "Oven 2 had 7 rejects (2026-12-04 to 2026-12-04 (IST)).", "figure_ids": ["F1"]}


def test_one_retry_tells_the_model_which_number_failed(fake_adk):
    from server.main import app
    fake_adk["response"] = [{**GOOD, "answer": "Oven 2 had 8 rejects (2026-12-04 to 2026-12-04 (IST))."}, GOOD]
    with TestClient(app) as client:
        response = client.post("/api/analyst", json={"question": "Which oven?"})
    assert response.status_code == 200 and "7 rejects" in response.json()["answer"]
    assert fake_adk["calls"] == 2
    assert "number 8 is not the value of any selected figure" in fake_adk["messages"][1]


def test_only_one_retry_and_reason_is_logged(fake_adk, caplog):
    from server.main import app
    bad = {**GOOD, "answer": "Oven 2 had 9 rejects (2026-12-04 to 2026-12-04 (IST))."}
    fake_adk["response"] = [bad, bad, GOOD]
    with caplog.at_level("WARNING", logger="gawah.analyst"), TestClient(app) as client:
        response = client.post("/api/analyst", json={"question": "Which oven?"})
    assert response.status_code == 503 and fake_adk["calls"] == 2
    assert "number 9 is not the value" in caplog.text


def test_reformatted_numbers_and_signs_are_normalised_but_invented_ones_are_not():
    from server.agents.analyst import _Evidence, Rejected
    period = "2026-12-04 to 2026-12-04 (IST)"
    evidence = _Evidence("oven-line")
    evidence.figures = {"F1": {"label": "Oven 2 rejects change", "value": -23, "period": period}}
    ok = evidence.response('{"answer": "Oven 2 rejects fell by 23.0 (' + period + ').", "figure_ids": ["F1"]}')
    assert ok["figures"][0]["value"] == -23
    with pytest.raises(Rejected, match="number 24"):
        evidence.response('{"answer": "Oven 2 rejects fell by 24 (' + period + ').", "figure_ids": ["F1"]}')


def test_change_figures_need_both_date_ranges():
    from server.agents.analyst import _Evidence, Rejected
    a, b = "2026-12-04 to 2026-12-04 (IST)", "2026-12-03 to 2026-12-03 (IST)"
    evidence = _Evidence("oven-line")
    evidence.figures = {"F1": {"label": "rejects total change", "value": 23, "period": f"{a} vs {b}"}}
    good = f'{{"answer": "Rejects rose by 23 from {b} to {a}.", "figure_ids": ["F1"]}}'
    assert evidence.response(good)["figures"][0]["value"] == 23
    with pytest.raises(Rejected, match="date range"):
        evidence.response(f'{{"answer": "Rejects rose by 23 on {a}.", "figure_ids": ["F1"]}}')


def test_prompt_explains_why_questions_with_compare_periods():
    from pathlib import Path
    text = Path("server/agents/prompts/analyst.md").read_text(encoding="utf-8")
    assert "compare_periods" in text and "yesterday" in text and "cannot explain" in text


def test_snapshot_figures_are_in_the_first_message_and_validate_like_tool_figures(fake_adk, monkeypatch):
    from server.agents import analyst, analyst_tools
    from server.main import app
    a, b = "2026-12-04 to 2026-12-04 (IST)", "2026-12-03 to 2026-12-03 (IST)"
    monkeypatch.setattr(analyst_tools, "snapshot", lambda station_id: [("compare_periods", {"figures": [
        {"label": "rejects total change", "value": 23, "period": f"{a} vs {b}"}]})])
    fake_adk["response"] = {"answer": f"Rejects rose by 23 from {b} to {a}.", "figure_ids": ["F1"]}
    # The fake runner also calls rejects_by (F2); the answer cites only the snapshot figure.
    with TestClient(app) as client:
        response = client.post("/api/analyst", json={"question": "Why did scrap go up today?"})
    assert response.status_code == 200
    assert response.json()["figures"][0]["value"] == 23
    assert response.json()["tools_used"][0] == "snapshot"
    first = fake_adk["messages"][0]
    assert "Why did scrap go up today?" in first and "F1 rejects total change = 23 @P1 vs P2" in first
    assert first.count(a) == 1  # each date range is written once, in the legend
    assert len(first) < 6000


def test_prompt_prefers_the_snapshot():
    from pathlib import Path
    text = Path("server/agents/prompts/analyst.md").read_text(encoding="utf-8")
    assert "snapshot" in text and "no tool call" in text


def test_tool_budget_exhaustion_is_an_error_result_not_an_exception(monkeypatch):
    from server.agents import analyst, analyst_tools
    monkeypatch.setattr(analyst_tools, "rejects_by", Mock(return_value={
        "period": "p", "records": 1, "figures": [{"label": "x", "value": 1, "period": "p"}], "truncated": False}))
    evidence = analyst._Evidence("oven-line")
    for _ in range(10):
        assert "figures" in evidence.call("rejects_by", "today", "machine")
    over = evidence.call("rejects_by", "today", "machine")
    assert "error" in over and "figures" not in over


def test_figure_budget_exhaustion_is_an_error_result_not_an_exception(monkeypatch):
    from server.agents import analyst, analyst_tools
    monkeypatch.setattr(analyst_tools, "rejects_by", Mock(return_value={
        "period": "p", "records": 1, "truncated": False,
        "figures": [{"label": f"x{n}", "value": n, "period": "p"} for n in range(151)]}))
    result = analyst._Evidence("oven-line").call("rejects_by", "today", "machine")
    assert "error" in result



def test_second_concurrent_asker_waits_for_the_first_instead_of_getting_busy(fake_adk):
    from server.agents import analyst
    async def check():
        fake_adk.update(wait=asyncio.Event(), started=asyncio.Event())
        first = asyncio.create_task(analyst.answer("Which oven?", "oven-line"))
        await fake_adk["started"].wait()
        second = asyncio.create_task(analyst.answer("Which oven?", "oven-line"))
        await asyncio.sleep(0.2)
        assert not second.done()
        fake_adk["wait"].set()
        assert (await first)["figures"][0]["value"] == 7
        assert (await asyncio.wait_for(second, 2))["figures"][0]["value"] == 7
        assert fake_adk["calls"] == 2
    asyncio.run(check())


def test_waiting_asker_gives_up_with_busy_after_the_wait_limit(fake_adk, monkeypatch):
    from server.agents import analyst
    monkeypatch.setattr(analyst, "LOCK_WAIT_SECONDS", 0.2)
    async def check():
        fake_adk.update(wait=asyncio.Event(), started=asyncio.Event())
        first = asyncio.create_task(analyst.answer("Which oven?", "oven-line"))
        await fake_adk["started"].wait()
        try:
            with pytest.raises(analyst.Unavailable, match="busy"):
                await asyncio.wait_for(analyst.answer("Which oven?", "oven-line"), 2)
        finally:
            fake_adk["wait"].set()
            await first
    asyncio.run(check())
