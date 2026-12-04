"""Offline tests for the Agent Runtime copy of the Owner Analyst (ops/gemini_enterprise)."""
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ops" / "gemini_enterprise"))
from gawah_analyst import agent  # noqa: E402

STATS = {"date": "2026-12-05", "station_id": "oven-line",
         "shift": {"batches": 5, "out_of_limit": [{"batch_no": 11}, {"batch_no": 12}],
                   "rejects_by_machine": {"Oven 1": 5, "Oven 2": 10}}}
PARETO = {"date": "2026-12-05", "station_id": "oven-line",
          "rejects_by_machine": [{"machine": "Oven 2", "rejects": 10, "cumulative_pct": 66.67}],
          "downtime_by_reason": [{"reason_code": "jam", "minutes": 25, "cumulative_pct": 100.0}]}
ROWS = {"rows": [{"needs_review": True, "review": None, "temp_out_of_limit": True, "rejects_over_limit": False,
                  "witness_status": "mismatch"},
                 {"needs_review": True, "review": {"id": 1}, "temp_out_of_limit": False, "rejects_over_limit": True,
                  "witness_status": "none"}]}


@pytest.fixture
def http(monkeypatch):
    """Serve canned JSON for the API paths and record every request."""
    seen, bodies = [], {"/api/stats": STATS, "/api/pareto": PARETO, "/api/rows": ROWS,
                        "/api/reviews": {"reviews": [{"id": 1}]}, "/api/seal/verify": {"ok": True, "checked": 7}}

    def fake(request, timeout):
        seen.append(request)
        path = request.full_url.split(agent.BASE_URL)[1].split("?")[0]
        return io.BytesIO(json.dumps(bodies[path]).encode())
    monkeypatch.setattr(agent.urllib.request, "urlopen", fake)
    return seen


def ctx():
    return SimpleNamespace(state={})


def values(result):
    return {f["label"]: f["value"] for f in result["figures"]}


def test_tools_parse_mocked_responses(http):
    c = ctx()
    day = agent.day_summary("2026-12-05", c)
    assert values(day) == {"Batches logged": 5, "Out-of-limit records": 2, "Oven 1 rejects": 5, "Oven 2 rejects": 10}
    assert day["figures"][0]["period"] == "2026-12-05 (IST)"
    assert values(agent.pareto("", c))["jam downtime minutes"] == 25
    rows = values(agent.recent_records(20, c))
    assert rows["Needs-review records"] == 1 and rows["Camera mismatch records"] == 1 and rows["Records read"] == 2
    assert values(agent.reviews("", "", c))["Sealed supervisor reviews"] == 1
    seal = agent.seal_status(c)
    assert seal["chain_intact"] is True and values(seal)["Records checked by the seal"] == 7


def test_figure_ids_are_stable_within_a_session(http):
    c = ctx()
    first = agent.day_summary("2026-12-05", c)["figures"]
    again = agent.day_summary("2026-12-05", c)["figures"]
    assert [f["id"] for f in first] == [f["id"] for f in again] == ["F1", "F2", "F3", "F4"]


def test_only_get_to_allowed_public_endpoints(http):
    c = ctx()
    agent.day_summary("2026-12-05", c), agent.pareto("", c), agent.recent_records(99, c)
    agent.reviews("2026-12-01", "2026-12-05", c), agent.seal_status(c)
    assert {r.get_method() for r in http} == {"GET"}
    assert all(r.full_url.startswith(agent.BASE_URL + "/api/") for r in http)
    assert "limit=50" in http[2].full_url  # the cap holds
    with pytest.raises(ValueError):
        agent._get("/api/rows/1/review")  # write endpoints are not on the allow-list
    with pytest.raises(ValueError):
        agent._get("/api/downtime")


def test_bad_date_and_network_errors_become_tool_errors(http, monkeypatch):
    with pytest.raises(ValueError):
        agent._day("12/05/2026")
    monkeypatch.setattr(agent.urllib.request, "urlopen", lambda r, timeout: (_ for _ in ()).throw(OSError("down")))
    assert agent.seal_status(ctx()) == {"error": "Could not read the records: OSError"}


def test_honesty_check():
    c = ctx()
    figures = {f["id"]: {k: v for k, v in f.items() if k != "id"} for f in
               agent._register(c.state, [{"label": "Oven 2 rejects", "value": 10, "period": "2026-12-05 (IST)"}])}
    ok = "Oven 2 had 10 rejects [F1] in 2026-12-05 (IST)."
    assert agent.check_answer(ok, figures) is None
    assert agent.check_answer("Oven 2 had 12 rejects [F1] in 2026-12-05 (IST).", figures)  # invented number
    assert agent.check_answer("Oven 2 had 10 rejects [F9].", figures)  # unknown figure
    assert agent.check_answer("Oven 2 had 10 rejects [F1].", figures)  # period missing
    assert agent.check_answer("I don't have that data.", figures) is None


def test_agent_builds_offline_and_is_read_only():
    root = agent.root_agent
    assert root.name == "gawah_owner_analyst" and root.after_model_callback is agent.verify_final_answer
    names = {t.__name__ for t in root.tools}
    assert names == {"day_summary", "pareto", "recent_records", "reviews", "seal_status"}
    source = Path(agent.__file__).read_text(encoding="utf-8")
    assert "POST" not in source and "DELETE" not in source and "API_KEY" not in source


def test_callback_replaces_unverified_answer():
    from google.adk.models import LlmResponse
    from google.genai import types
    state = {"figures": {"F1": {"label": "Oven 2 rejects", "value": 10, "period": "2026-12-05 (IST)"}}}
    callback = SimpleNamespace(state=state)

    def response(text):
        return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))

    assert agent.verify_final_answer(callback, response("Oven 2 had 10 rejects [F1] in 2026-12-05 (IST).")) is None
    assert agent.verify_final_answer(callback, response("It was 99.")).content.parts[0].text == agent.REFUSAL
    call = LlmResponse(content=types.Content(role="model", parts=[types.Part.from_function_call(name="pareto", args={})]))
    assert agent.verify_final_answer(callback, call) is None  # tool calls pass through
