"""Owner Analyst tools read seeded SQLite observations through their public interface."""
from datetime import datetime, timezone

import pytest

from server import config
from server.domain.contracts import DowntimeIn, WitnessResult
from server.store import db


@pytest.fixture
def observations(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    clock = [datetime(2026, 12, 4, 6, tzinfo=timezone.utc)]
    monkeypatch.setattr(db, "now", lambda: clock[0])

    def record(when, station="oven-line", machine="Oven 1", rejects=3, temp=180, review=False):
        clock[0] = datetime.fromisoformat(when.replace("Z", "+00:00"))
        return db.add_row(config.get_station(station), dict(batch_no=1, machine=machine,
                          temperature_c=temp, rejects=rejects, transcript="", source="typed", audio_url=None),
                          witness=WitnessResult(reading=200, legible=True, unit="C", status="mismatch", reason="test")
                          if review else None)

    record("2026-12-03T18:29:59Z", rejects=100)  # Yesterday, just before IST midnight.
    record("2026-12-03T18:30:00Z", rejects=3)
    record("2026-12-04T06:00:00Z", machine="Oven 2", rejects=7, temp=230, review=True)
    record("2026-12-04T06:00:00Z", station="moulding-line", machine="Machine 1", rejects=5, temp=220)
    record("2026-12-04T18:30:00Z", rejects=200)  # Tomorrow.
    # The store adds sample records on first use; each test adds any it needs itself.
    # Remove them and re-chain, so the samples do not leave a gap in the seal.
    from contextlib import closing
    with closing(db._connect()) as conn, conn:
        conn.execute("DELETE FROM rows WHERE source = 'seed'")
    clock[0] = datetime(2026, 12, 4, 6, tzinfo=timezone.utc)
    return record, clock


def test_reject_groups_use_ist_bounds_and_station_scope(observations):
    from server.agents.analyst_tools import rejects_by

    result = rejects_by("today", "machine", "oven-line")
    assert [(x["label"], x["value"]) for x in result["figures"]] == [("Oven 2 rejects", 7), ("Oven 1 rejects", 3)]
    assert result["period"] == "2026-12-04 to 2026-12-04 (IST)"
    assert result["total"] == 10
    assert rejects_by("today", "day", "oven-line")["figures"][0]["value"] == 10
    stations = rejects_by("today", "station")
    assert [(x["label"], x["value"]) for x in stations["figures"]] == [("oven-line rejects", 10), ("moulding-line rejects", 5)]


@pytest.mark.parametrize("period,expected", [
    ("today", ("2026-12-04", "2026-12-04")),
    ("yesterday", ("2026-12-03", "2026-12-03")),
    ("last_7_days", ("2026-11-28", "2026-12-04")),
    ("this_week", ("2026-11-30", "2026-12-04")),
    ("last_week", ("2026-11-23", "2026-11-29")),
    ({"from": "2026-11-01", "to": "2026-12-01"}, ("2026-11-01", "2026-12-01")),
    ("2026-11-01/2026-12-01", ("2026-11-01", "2026-12-01")),
])
def test_periods(observations, period, expected):
    from server.agents.analyst_tools import period_bounds
    assert tuple(d.isoformat() for d in period_bounds(period)) == expected


@pytest.mark.parametrize("period", ["month", "2026-11-01/2026-12-02", "2026-12-04/2026-12-03",
                                    {"from": "bad", "to": "2026-12-04"}, None])
def test_invalid_periods_are_refused(observations, period):
    from server.agents.analyst_tools import rejects_by
    with pytest.raises(ValueError):
        rejects_by(period, "day")


def test_temperature_and_review_counts_include_overlapping_flags(observations):
    from server.agents.analyst_tools import temperature_out_of_limit, review_flags
    temp = temperature_out_of_limit("today", "oven-line")
    assert [(f["label"], f["value"]) for f in temp["figures"]] == [("Oven 2 out-of-limit temperature records", 1)]
    review = review_flags("today", "oven-line")
    assert {f["label"]: f["value"] for f in review["figures"]} == {
        "Needs review records": 1, "Reviewed records": 0, "Out-of-limit temperature records": 1,
        "Rejects over limit records": 1}
    assert review["flagged_records"] == 1


def test_downtime_grouping_and_exclusive_end(observations):
    from server.agents.analyst_tools import downtime_by
    _, clock = observations
    for machine, reason, minutes in [("Oven 1", "breakdown", 25), ("Oven 2", "cleaning", 10), ("Oven 1", "cleaning", 5)]:
        db.add_downtime(DowntimeIn(station_id="oven-line", machine=machine, minutes=minutes,
                                  reason_code=reason, source="typed"))
    clock[0] = datetime(2026, 12, 4, 18, 30, tzinfo=timezone.utc)
    db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 1", minutes=100,
                              reason_code="breakdown", source="typed"))
    clock[0] = datetime(2026, 12, 4, 6, tzinfo=timezone.utc)
    reasons = downtime_by("today", "reason", "oven-line")
    assert [(f["label"], f["value"]) for f in reasons["figures"]] == [("breakdown downtime minutes", 25), ("cleaning downtime minutes", 15)]
    assert reasons["total"] == 40
    assert [f["value"] for f in downtime_by("today", "machine", "oven-line")["figures"]] == [30, 10]


def test_savings_reuses_estimates_and_discloses_assumptions(observations):
    from server.agents.analyst_tools import savings_summary
    result = savings_summary("today", "oven-line")
    assert result["figures"][0] == {"label": "oven-line estimated monthly savings INR", "value": 27560,
                                     "period": "2026-12-04 to 2026-12-04 (IST)"}
    assert [f["value"] for f in result["figures"][1:]] == [14040, 0, 8320, 5200]
    assert "assumptions" in result and "provenance" in result
    assert result["estimate"] is True


@pytest.mark.parametrize("tool_name,args", [("rejects_by", ("machine",)), ("temperature_out_of_limit", ()),
                                            ("downtime_by", ("machine",)), ("review_flags", ()), ("savings_summary", ())])
def test_tools_cap_results_and_are_json_serializable(observations, monkeypatch, tool_name, args):
    import json
    from server.agents import analyst_tools
    record, _ = observations
    for index in range(55):
        record("2026-12-04T06:00:00Z", machine=f"Machine {index}", temp=230)
        db.add_downtime(DowntimeIn(station_id="oven-line", machine=f"Machine {index}", minutes=1,
                                  reason_code="other", source="typed"))
    # Check SELECT-only use at the shared store interface as well as static imports.
    original = analyst_tools.query
    statements = []
    def read(sql, params=()):
        assert sql.lstrip().upper().startswith("SELECT ")
        statements.append(sql)
        return original(sql, params)
    monkeypatch.setattr(analyst_tools, "query", read)
    result = getattr(analyst_tools, tool_name)("today", *args, station_id="oven-line")
    assert len(result["figures"]) <= analyst_tools.MAX_ITEMS
    assert len(json.dumps(result)) < 20000
    if tool_name in {"rejects_by", "temperature_out_of_limit", "downtime_by"}:
        assert result["truncated"] is True
        assert statements


def test_tools_import_only_allowlisted_store_read_functions():
    import ast
    import inspect
    from server.agents import analyst_tools
    allowed = {"store.db": {"query"}, "store.events": {"today", "day_bounds", "to_ist"},
               "store.savings": {"estimate"}}
    for node in ast.walk(ast.parse(inspect.getsource(analyst_tools))):
        if isinstance(node, ast.ImportFrom) and node.module and "store" in node.module.split("."):
            assert node.module in allowed
            assert {a.name for a in node.names} <= allowed[node.module]
        if isinstance(node, ast.Import):
            assert all("store" not in a.name.split(".") for a in node.names)


@pytest.mark.parametrize("tool_name,args", [("rejects_by", ("bad",)), ("downtime_by", ("day",)),
                                            ("review_flags", ())])
def test_invalid_group_or_station_is_refused(observations, tool_name, args):
    from server.agents import analyst_tools
    with pytest.raises(ValueError):
        getattr(analyst_tools, tool_name)("today", *args, station_id="missing")


def test_compare_periods_returns_totals_difference_and_group_changes(observations):
    from server.agents.analyst_tools import compare_periods
    result = compare_periods("rejects", "today", "yesterday", "machine", station_id="oven-line")
    values = {(f["label"], f["period"]): f["value"] for f in result["figures"]}
    today, yday = "2026-12-04 to 2026-12-04 (IST)", "2026-12-03 to 2026-12-03 (IST)"
    assert values[("rejects total", today)] == 10
    assert values[("rejects total", yday)] == 100
    assert values[("rejects total change (first period minus second)", f"{today} vs {yday}")] == -90
    assert values[("Oven 2 rejects change (first period minus second)", f"{today} vs {yday}")] == 7
    assert values[("Oven 1 rejects", yday)] == 100


def test_compare_periods_metrics_and_refusals(observations):
    from server.agents.analyst_tools import compare_periods
    out = compare_periods("out_of_limit", "today", "yesterday", "machine", station_id="oven-line")
    assert out["figures"][0]["value"] == 1
    assert compare_periods("batches", "today", "yesterday", "station")["figures"][0]["value"] == 3
    db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 1", minutes=12, reason_code="other", source="typed"))
    assert compare_periods("downtime_minutes", "today", "yesterday", "reason", station_id="oven-line")["figures"][0]["value"] == 12
    for args in (("bad", "machine"), ("rejects", "reason"), ("rejects", "day")):
        with pytest.raises(ValueError):
            compare_periods(args[0], "today", "yesterday", args[1])
    with pytest.raises(ValueError):
        compare_periods("rejects", "today", "2026-01-01/2026-12-31", "machine")


def test_snapshot_is_small_read_only_and_station_scoped(observations):
    import json
    from server.agents.analyst_tools import snapshot
    parts = snapshot("oven-line")
    assert {name for name, _ in parts} == {"compare_periods", "review_flags", "downtime_by"}
    figures = [f for _, result in parts for f in result["figures"]]
    assert 0 < len(figures) <= 100
    assert len(json.dumps(figures)) < 25000
    assert all("moulding" not in f["label"] for f in figures)


def test_counts_match_the_dashboard_and_reviewed_records_are_not_pending(observations):
    """The analyst counts the records the owner sees, and a sealed review clears the flag."""
    from server.agents.analyst_tools import review_flags
    from server.store import reviews

    record, clock = observations
    seed = db.add_row(config.get_station("oven-line"), dict(batch_no=2, machine="Oven 1", temperature_c=230,
                      rejects=0, transcript="", source="seed", audio_url=None))
    flagged = record("2026-12-04T07:00:00Z", machine="Oven 1", review=True)
    clock[0] = datetime(2026, 12, 4, 8, tzinfo=timezone.utc)
    reviews.create(flagged["id"], reviews.ReviewIn(decision="accept_spoken", reviewer="Asha"))

    figures = {x["label"]: x["value"] for x in review_flags("today", "oven-line")["figures"]}
    assert seed["temp_out_of_limit"]
    assert figures["Out-of-limit temperature records"] == 2  # the 230 °C record and the 230 °C seed
    assert figures["Needs review records"] == 1  # flagged and not yet reviewed
    assert figures["Reviewed records"] == 1
