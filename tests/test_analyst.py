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
            response = state["response"] or {"answer": "Oven 2 had 7 rejects (2026-12-04 to 2026-12-04 (IST)).",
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
        "rejects_by", "temperature_out_of_limit", "downtime_by", "review_flags", "savings_summary"}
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


def test_only_one_request_can_run_per_process(fake_adk):
    from server.agents import analyst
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
    monkeypatch.setattr(analyst, "TIMEOUT_SECONDS", 0.01)
    async def check():
        fake_adk.update(wait=asyncio.Event(), cleanup_wait=asyncio.Event(),
                        close_started=asyncio.Event(), finished=asyncio.Event())
        try:
            with pytest.raises(analyst.Unavailable, match="timed out"):
                await asyncio.wait_for(analyst.answer("Which oven?", "oven-line"), 0.3)
            await asyncio.wait_for(fake_adk["close_started"].wait(), 0.3)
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
