"""Small gaps the coverage report showed in limits.py and analyst.py."""
import asyncio
from types import SimpleNamespace

import pytest

from server.agents import analyst, analyst_tools
from server.api import limits


def test_vision_gate_allows_one_per_ip_and_a_global_cap():
    gate = limits.VisionGate()
    assert gate.acquire("a") and not gate.acquire("a")
    for ip in "bcd":
        assert gate.acquire(ip)
    assert not gate.acquire("e")  # MAX_GLOBAL reached
    gate.release("a")
    gate.release("a")  # a second release must not undercount
    assert gate.running == 3 and gate.acquire("e")


def test_vision_gate_per_minute_window(monkeypatch):
    gate = limits.VisionGate()
    clock = [1000.0]
    monkeypatch.setattr(limits.time, "monotonic", lambda: clock[0])
    for i in range(gate.PER_MINUTE):
        assert gate.acquire(f"ip{i}")
        gate.release(f"ip{i}")
    assert not gate.acquire("late")
    clock[0] += 61
    assert gate.acquire("late")


def test_write_limiter_blocks_the_31st_write_and_exempts_loopback(monkeypatch):
    w = limits.WriteLimiter()
    clock = [0.0]
    monkeypatch.setattr(limits.time, "monotonic", lambda: clock[0])
    assert all(w.allow("9.9.9.9") for _ in range(w.PER_MINUTE))
    assert not w.allow("9.9.9.9") and w.allow("8.8.8.8")
    assert all(w.allow("127.0.0.1") for _ in range(100))
    clock[0] = 61
    assert w.allow("9.9.9.9")


def test_write_limiter_forgets_idle_ips(monkeypatch):
    w = limits.WriteLimiter()
    clock = [0.0]
    monkeypatch.setattr(limits.time, "monotonic", lambda: clock[0])
    for i in range(5001):
        w.allow(f"ip{i}")
    clock[0] = 120
    w.allow("fresh")
    assert len(w.hits) < 5001


def test_client_ip_uses_the_last_forwarded_hop():
    req = SimpleNamespace(headers={"x-forwarded-for": "6.6.6.6, 1.2.3.4"}, client=SimpleNamespace(host="h"))
    assert limits.client_ip(req) == "1.2.3.4"
    assert limits.client_ip(SimpleNamespace(headers={}, client=None)) == "unknown"


@pytest.mark.parametrize("name,args", [("rejects_by", ("today", "machine")), ("temperature_out_of_limit", ("today",)),
                                       ("downtime_by", ("today", "reason")), ("review_flags", ("today",)),
                                       ("savings_summary", ("today",)),
                                       ("compare_periods", ("rejects", "today", "yesterday", "machine"))])
def test_every_model_tool_goes_through_the_evidence_budget_with_the_request_station(monkeypatch, name, args):
    seen = {}

    def fake(*a, station_id):
        seen["call"] = (a, station_id)
        return {"figures": [{"label": "x", "value": 1, "period": "p"}]}

    monkeypatch.setattr(analyst_tools, name, fake)
    ev = analyst._Evidence("oven-line")
    fn = next(f for f in ev.functions() if f.__name__ == name)
    out = fn(*args)
    assert seen["call"] == (args, "oven-line") and out["figures"][0]["id"] == "F1"


def test_tool_value_error_becomes_an_error_result(monkeypatch):
    def boom(*a, station_id):
        raise ValueError("bad period")
    monkeypatch.setattr(analyst_tools, "rejects_by", boom)
    assert analyst._Evidence("oven-line").call("rejects_by", "x", "y") == {"error": "bad period"}


def run_turn(events):
    class Runner:
        async def run_async(self, **kw):
            for e in events:
                yield e
    return asyncio.run(analyst._turn(Runner(), "s", "q"))


def test_model_error_event_and_empty_final_answer_fail_closed():
    with pytest.raises(ValueError, match="Model failed"):
        run_turn([SimpleNamespace(error_code="500", is_final_response=lambda: False, content=None)])
    with pytest.raises(ValueError, match="No answer"):
        run_turn([SimpleNamespace(error_code=None, is_final_response=lambda: True, content=None)])


def test_thought_parts_are_not_part_of_the_answer():
    parts = [SimpleNamespace(text="secret reasoning", thought=True), SimpleNamespace(text="answer", thought=False)]
    out = run_turn([SimpleNamespace(error_code=None, is_final_response=lambda: True, content=SimpleNamespace(parts=parts))])
    assert out == "answer"
