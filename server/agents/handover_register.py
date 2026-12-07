"""Shift-handover facts for any register of any factory.

The analyst's own tools (analyst_tools.py) stay read-only and production-only. This module builds the same kind of
facts from register entries (plus legacy production rows for the demo factory) so the handover button works for
every register. Every figure comes from the database; nothing is estimated.
"""
from .. import config
from ..registers import builtin, store as register_store
from ..store import reviews
from ..store.db import query
from ..store.events import day_bounds, today
from ..tenancy import DEFAULT_FACTORY
from . import analyst_tools

DOWNTIME_KEYS = ("downtime_min", "downtime_minutes", "downtime")


def _entry_number(entry: dict) -> int:
    """The number shown for an entry: its batch number when it has one, else its id."""
    batch = (entry.get("values") or {}).get("batch_no")
    if isinstance(batch, int) and not isinstance(batch, bool):
        return batch
    return entry["id"]


def _entry_downtime(entry: dict) -> int:
    vals = entry.get("values") or {}
    for key in DOWNTIME_KEYS:
        val = vals.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0:
            return int(val)
    return 0


def facts_for(station_id: str | None, *, factory_id: str = DEFAULT_FACTORY, register_id: str | None = None) -> dict:
    """Today's handover facts for one factory, optionally narrowed to one station and/or one register."""
    first = last = today()
    start, end = day_bounds(first, last)
    period = f"{first.isoformat()} to {last.isoformat()} (IST)"

    if station_id is not None and register_store.get_station(factory_id, station_id) is None:
        raise ValueError("Unknown station")
    tpl = None
    if register_id is not None:
        tpl = register_store.get_register(factory_id, register_id)
        if tpl is None:
            raise ValueError("Unknown register")

    legacy = (factory_id == DEFAULT_FACTORY and register_id in (None, builtin.PRODUCTION_ID)
              and station_id is not None and config.get_station(station_id) is not None)
    entries = reviews.attach_entries(factory_id, list(reversed(register_store.list_entries(
        factory_id, register_id=register_id, station_id=station_id, first=first, last=last, limit=10000))))
    if legacy and not entries:
        return analyst_tools.handover_facts(station_id)  # the exact legacy shape and wording

    rows = []
    if legacy:
        rows = query(
            "SELECT batch_no, machine, temp_out_of_limit, rejects_over_limit, needs_review, "
            "EXISTS (SELECT 1 FROM reviews WHERE reviews.row_id = rows.id) AS reviewed FROM rows "
            "WHERE factory_id = ? AND station_id = ? AND created_at >= ? AND created_at < ? ORDER BY id",
            (factory_id, station_id, start, end))
    names = {s["id"]: s["name"] for s in register_store.list_stations(factory_id)}

    def machine_of(entry):
        return str((entry.get("values") or {}).get("machine") or names.get(entry["station_id"], entry["station_id"]))

    out_entries = [e for e in entries if e["flags"]
                   or any(w.get("status") in ("mismatch", "unreadable") for w in e["witness"].values())]
    pending_entries = [e for e in entries if e["status"] == "needs_review" and not e.get("review")]
    out_rows = [r for r in rows if r["temp_out_of_limit"] or r["rejects_over_limit"]]
    pending_rows = [r for r in rows if r["needs_review"] and not r["reviewed"]]

    def listed(row_items, entry_items):
        items = [(r["batch_no"], r["machine"]) for r in row_items] + [(_entry_number(e), machine_of(e)) for e in entry_items]
        items = list(dict.fromkeys(items))
        return items[:analyst_tools.MAX_BATCHES], max(len(items) - analyst_tools.MAX_BATCHES, 0)

    out_shown, out_more = listed(out_rows, out_entries)
    rev_shown, rev_more = listed(pending_rows, pending_entries)

    sql = "SELECT reason_code, minutes FROM downtime WHERE factory_id = ? AND created_at >= ? AND created_at < ?"
    params: tuple = (factory_id, start, end)
    if station_id is not None:
        sql += " AND station_id = ?"
        params += (station_id,)
    durations: dict[str, int] = {}
    for d in query(sql, params):
        durations[d["reason_code"]] = durations.get(d["reason_code"], 0) + int(d["minutes"])
    for e in entries:
        mins = _entry_downtime(e)
        if mins:
            key = str((e.get("values") or {}).get("problem") or e["register_id"]).strip() or "maintenance"
            durations[key] = durations.get(key, 0) + mins
    top_reason, top_minutes = (max(durations.items(), key=lambda kv: (kv[1], kv[0])) if durations else (None, 0))

    reg_name = tpl.name_en if tpl else "All registers"
    reg_name_hi = (tpl.name_hi or tpl.name_en) if tpl else "सभी रजिस्टर"
    total, total_out, total_rev = (len(rows) + len(entries), len(out_rows) + len(out_entries),
                                   len(pending_rows) + len(pending_entries))
    figures = [
        {"label": f"{reg_name} records logged", "value": total},
        {"label": f"{reg_name} flagged or out-of-limit records", "value": total_out},
        {"label": f"{reg_name} records needing review", "value": total_rev},
    ]
    figures += [{"label": f"Flagged entry number on {m}", "value": n} for n, m in out_shown]
    figures += [{"label": f"Needs-review entry number on {m}", "value": n} for n, m in rev_shown]
    if top_reason is not None:
        figures.append({"label": f"Top downtime reason {top_reason} minutes", "value": top_minutes})
    figures = [{**f, "period": period} for f in figures]
    return {
        "period": period, "station_id": station_id, "register_id": register_id,
        "register_name": reg_name, "register_name_hi": reg_name_hi, "has_entries": True,
        "figures": figures[:analyst_tools.MAX_ITEMS], "truncated": len(figures) > analyst_tools.MAX_ITEMS,
        "records": total, "out_of_limit": total_out, "out_batches": out_shown, "out_more": out_more,
        "needs_review": total_rev, "review_batches": rev_shown, "review_more": rev_more,
        "top_reason": top_reason, "top_minutes": top_minutes,
    }
