"""Read-only Owner Analyst summaries. Dates are inclusive Asia/Kolkata days.

Only application-owned SELECTs cross the store query interface. No caller can
supply SQL, table names or a write function. Sample (seed) records are counted, exactly as the
dashboard shows them.
"""
from datetime import date, timedelta

from .. import config
from ..store.db import query
from ..store.events import day_bounds, today, to_ist
from ..store.savings import estimate

MAX_ITEMS = 50


def period_bounds(period: str | dict) -> tuple[date, date]:
    """Named periods or {from,to}/YYYY-MM-DD/YYYY-MM-DD, at most 31 days."""
    day = today()
    monday = day - timedelta(days=day.weekday())
    named = {"today": (day, day), "yesterday": (day - timedelta(days=1), day - timedelta(days=1)),
             "last_7_days": (day - timedelta(days=6), day), "this_week": (monday, day),
             "last_week": (monday - timedelta(days=7), monday - timedelta(days=1))}
    try:
        if isinstance(period, str) and period in named:
            first, last = named[period]
        elif isinstance(period, dict) and set(period) == {"from", "to"}:
            first, last = date.fromisoformat(period["from"]), date.fromisoformat(period["to"])
        else:
            start, end = period.split("/")
            first, last = date.fromisoformat(start), date.fromisoformat(end)
    except (ValueError, TypeError, AttributeError, KeyError):
        raise ValueError("Use a named period or from/to ISO dates") from None
    if not 0 <= (last - first).days < 31:
        raise ValueError("Period must contain 1 to 31 days")
    return first, last


def _scope(period, station_id):
    if station_id is not None and config.get_station(station_id) is None:
        raise ValueError("Unknown station")
    first, last = period_bounds(period)
    start, end = day_bounds(first, last)
    # Count the same records the dashboard shows, sample records included.
    where = "created_at >= ? AND created_at < ?"
    params = (start, end)
    if station_id is not None:
        where += " AND station_id = ?"
        params += (station_id,)
    return first, last, where, params


def _result(first, last, station_id, figures, **metadata):
    period = f"{first.isoformat()} to {last.isoformat()} (IST)"
    return {"period": period, "station_id": station_id, 
            "figures": [{**f, "period": period} for f in figures[:MAX_ITEMS]],
            "truncated": len(figures) > MAX_ITEMS, **metadata}


def rejects_by(period: str | dict, group_by: str, station_id: str | None = None) -> dict:
    """Observed reject counts grouped by day, machine or station; highest first."""
    if group_by not in {"day", "machine", "station"}:
        raise ValueError("Group rejects by day, machine or station")
    first, last, where, params = _scope(period, station_id)
    records = query("SELECT created_at, station_id, machine, rejects FROM rows WHERE " + where, params)
    totals = {}
    for row in records:
        key = (to_ist(row["created_at"])[:10] if group_by == "day" else
               row["station_id"] if group_by == "station" else
               f'{row["station_id"]} / {row["machine"]}' if station_id is None else row["machine"])
        totals[key] = totals.get(key, 0) + row["rejects"]
    figures = [{"label": f"{key} rejects", "value": value}
               for key, value in sorted(totals.items(), key=lambda item: (-item[1], item[0]))]
    return _result(first, last, station_id, figures, total=sum(totals.values()), records=len(records))


def temperature_out_of_limit(period: str | dict, station_id: str | None = None) -> dict:
    """Counts of saved temperature flags by machine, not inferred causes."""
    first, last, where, params = _scope(period, station_id)
    rows = query("SELECT station_id, machine, temp_out_of_limit FROM rows WHERE " + where, params)
    totals = {}
    for row in rows:
        if row["temp_out_of_limit"]:
            key = row["machine"] if station_id else f'{row["station_id"]} / {row["machine"]}'
            totals[key] = totals.get(key, 0) + 1
    return _result(first, last, station_id,
                   [{"label": f"{key} out-of-limit temperature records", "value": value}
                    for key, value in sorted(totals.items(), key=lambda item: (-item[1], item[0]))],
                   total=sum(totals.values()), records=len(rows))


def review_flags(period: str | dict, station_id: str | None = None) -> dict:
    """Counts of overlapping review/limit flags; flagged_records counts records once."""
    first, last, where, params = _scope(period, station_id)
    # A sealed supervisor review clears a needs-review flag without changing the record.
    rows = query("SELECT needs_review, temp_out_of_limit, rejects_over_limit, "
                 "EXISTS (SELECT 1 FROM reviews WHERE reviews.row_id = rows.id) AS reviewed FROM rows WHERE "
                 + where, params)
    pending = sum(bool(r["needs_review"]) and not r["reviewed"] for r in rows)
    figures = [{"label": "Needs review records", "value": pending},
               {"label": "Reviewed records", "value": sum(bool(r["reviewed"]) for r in rows)},
               {"label": "Out-of-limit temperature records", "value": sum(bool(r["temp_out_of_limit"]) for r in rows)},
               {"label": "Rejects over limit records", "value": sum(bool(r["rejects_over_limit"]) for r in rows)}]
    flagged = sum(bool(r["temp_out_of_limit"] or r["rejects_over_limit"] or (r["needs_review"] and not r["reviewed"]))
                  for r in rows)
    return _result(first, last, station_id, figures, flagged_records=flagged, records=len(rows))


def downtime_by(period: str | dict, group_by: str, station_id: str | None = None) -> dict:
    """Observed downtime minutes grouped by reason or machine."""
    if group_by not in {"reason", "machine"}:
        raise ValueError("Group downtime by reason or machine")
    first, last, where, params = _scope(period, station_id)
    rows = query("SELECT station_id, machine, reason_code, minutes FROM downtime WHERE " + where, params)
    totals = {}
    for row in rows:
        key = (row["reason_code"] if group_by == "reason" else row["machine"] if station_id
               else f'{row["station_id"]} / {row["machine"]}')
        totals[key] = totals.get(key, 0) + row["minutes"]
    return _result(first, last, station_id,
                   [{"label": f"{key} downtime minutes", "value": value}
                    for key, value in sorted(totals.items(), key=lambda item: (-item[1], item[0]))],
                   total=sum(totals.values()), records=len(rows))


def savings_summary(period: str | dict, station_id: str | None = None) -> dict:
    """Monthly estimates using savings.estimate; period identifies observations only."""
    first, last, _, _ = _scope(period, station_id)
    stations = [config.get_station(station_id)] if station_id else list(config.STATIONS.values())
    figures, assumptions, provenance = [], {}, {}
    for station in stations[:MAX_ITEMS // 5]:
        result, sources = estimate(station, first, last, {})
        key = station["id"]
        figures.append({"label": f"{key} estimated monthly savings INR", "value": result.total_inr})
        figures.extend({"label": f"{key} estimated monthly {line.label} INR", "value": line.value_inr}
                       for line in result.lines)
        assumptions[key] = station["savings_assumptions"]
        provenance[key] = sources
    result = _result(first, last, station_id, figures, estimate=True,
                     assumptions=assumptions, provenance=provenance,
                     note="Monthly projections, not measured savings; dates identify the observation window.")
    result["truncated"] = len(stations) > MAX_ITEMS // 5
    return result


_GROUPS = {"rejects": {"machine", "station"}, "batches": {"machine", "station"},
           "out_of_limit": {"machine", "station"}, "downtime_minutes": {"reason", "machine", "station"}}
MAX_GROUPS = 10


def _totals(metric, group_by, period, station_id):
    first, last, where, params = _scope(period, station_id)
    if metric == "downtime_minutes":
        rows = query("SELECT station_id, machine, reason_code, minutes FROM downtime WHERE " + where, params)
    else:
        rows = query("SELECT station_id, machine, rejects, temp_out_of_limit FROM rows WHERE " + where, params)
    totals = {}
    for row in rows:
        key = (row["reason_code"] if group_by == "reason" else row["station_id"] if group_by == "station"
               else row["machine"] if station_id else f'{row["station_id"]} / {row["machine"]}')
        amount = (row["minutes"] if metric == "downtime_minutes" else row["rejects"] if metric == "rejects"
                  else 1 if metric == "batches" else int(bool(row["temp_out_of_limit"])))
        totals[key] = totals.get(key, 0) + amount
    return f"{first.isoformat()} to {last.isoformat()} (IST)", totals


def compare_periods(metric: str, period_a: str | dict, period_b: str | dict, group_by: str,
                    station_id: str | None = None, max_groups: int = MAX_GROUPS) -> dict:
    """Totals for period_a (current) and period_b (baseline), their difference (a minus b)
    and per-group differences, largest change first."""
    if metric not in _GROUPS:
        raise ValueError("Metric must be rejects, batches, out_of_limit or downtime_minutes")
    if group_by not in _GROUPS[metric]:
        raise ValueError(f"Group {metric} by " + " or ".join(sorted(_GROUPS[metric])))
    if station_id is not None and config.get_station(station_id) is None:
        raise ValueError("Unknown station")
    label_a, a = _totals(metric, group_by, period_a, station_id)
    label_b, b = _totals(metric, group_by, period_b, station_id)
    both = f"{label_a} vs {label_b}"
    total_a, total_b = sum(a.values()), sum(b.values())
    figures = [{"label": f"{metric} total", "value": total_a, "period": label_a},
               {"label": f"{metric} total", "value": total_b, "period": label_b},
               {"label": f"{metric} total change (first period minus second)", "value": total_a - total_b, "period": both}]
    keys = sorted(set(a) | set(b), key=lambda k: (-abs(a.get(k, 0) - b.get(k, 0)), k))
    for key in keys[:max_groups]:
        figures += [{"label": f"{key} {metric} change (first period minus second)",
                     "value": a.get(key, 0) - b.get(key, 0), "period": both},
                    {"label": f"{key} {metric}", "value": a.get(key, 0), "period": label_a},
                    {"label": f"{key} {metric}", "value": b.get(key, 0), "period": label_b}]
    return {"period": both, "station_id": station_id, "metric": metric, 
            "figures": figures[:MAX_ITEMS], "truncated": len(keys) > max_groups}


def snapshot(station_id: str) -> list[tuple[str, dict]]:
    """Facts most owner questions need, read once with no model involved: today vs yesterday and this
    week vs last week by machine for rejects, out-of-limit temperatures and downtime, plus today's
    review flags and downtime reasons. Small by construction: top 4 machines per comparison."""
    out = []
    for metric in ("rejects", "out_of_limit", "downtime_minutes"):
        for current, baseline in (("today", "yesterday"), ("this_week", "last_week")):
            out.append(("compare_periods", compare_periods(metric, current, baseline, "machine", station_id, 4)))
    out.append(("review_flags", review_flags("today", station_id)))
    out.append(("downtime_by", downtime_by("today", "reason", station_id)))
    return out
