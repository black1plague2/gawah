"""Real-data accuracy metrics and dashboard payload (returns empty/nulls rather than invented figures)."""
import json
import statistics
from datetime import timedelta
from typing import Any

from ..registers import store as register_store
from ..store import db, events
from . import consent, dial, examples, phrases


def _bucket_stats(items: list[dict]) -> dict[str, Any]:
    n = len(items)
    if not n:
        return {"attempts": 0, "first_try": 0, "corrected": 0, "first_try_accuracy": None, "correction_rate": None}
    ft = sum(1 for x in items if x["first_try"] and not x["discarded"])
    corr = n - ft
    return {
        "attempts": n,
        "first_try": ft,
        "corrected": corr,
        "first_try_accuracy": round(ft / n, 4),
        "correction_rate": round(corr / n, 4),
    }


def compute_metrics(factory_id: str, logs: list[dict] | None = None) -> dict[str, Any]:
    """Compute first-try accuracy, correction rates by field/worker/machine, median seconds, and WoW trend."""
    if logs is None:
        rows = db.query("SELECT * FROM correction_logs WHERE factory_id = ? ORDER BY id DESC", (factory_id,))
        logs = [
            {
                "id": r["id"],
                "register_id": r["register_id"],
                "worker_id": r["worker_id"],
                "machine": r["machine"],
                "changed_fields": json.loads(r["changed_fields_json"]),
                "first_try": bool(r["first_try"]),
                "nahi_count": int(r["nahi_count"]),
                "discarded": bool(r["discarded"]),
                "duration_s": r["duration_s"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    if not logs:
        today = events.today()
        return {
            "has_data": False,
            "empty_label": "no data yet",
            "total_attempts": 0,
            "saved_attempts": 0,
            "discarded_count": 0,
            "first_try_count": 0,
            "first_try_accuracy": None,
            "correction_rate": None,
            "median_seconds_per_entry": None,
            "by_field": [],
            "by_worker": [],
            "by_machine": [],
            "week_over_week": {
                "current_week": {
                    "from": (today - timedelta(days=6)).isoformat(),
                    "to": today.isoformat(),
                    **_bucket_stats([]),
                },
                "previous_week": {
                    "from": (today - timedelta(days=13)).isoformat(),
                    "to": (today - timedelta(days=7)).isoformat(),
                    **_bucket_stats([]),
                },
                "delta": None,
            },
        }

    total = len(logs)
    saved = sum(1 for item in logs if not item["discarded"])
    discarded = total - saved
    first_try = sum(1 for item in logs if item["first_try"] and not item["discarded"])
    corrected = total - first_try

    durations = [float(item["duration_s"]) for item in logs if item["duration_s"] is not None]
    median_s = round(statistics.median(durations), 2) if durations else None

    field_counts: dict[str, int] = {}
    for item in logs:
        seen_in_entry = {d["field"] for d in item["changed_fields"]}
        for fk in seen_in_entry:
            field_counts[fk] = field_counts.get(fk, 0) + 1
    by_field = [
        {
            "field": fk,
            "corrections": count,
            "attempts": total,
            "correction_rate": round(count / total, 4),
        }
        for fk, count in sorted(field_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    workers: dict[str, list[dict]] = {}
    machines: dict[str, list[dict]] = {}
    for item in logs:
        w = item["worker_id"] or "unassigned"
        workers.setdefault(w, []).append(item)
        m = item["machine"] or "unknown"
        machines.setdefault(m, []).append(item)

    by_worker = [
        {"worker_id": w, **_bucket_stats(items)}
        for w, items in sorted(workers.items())
    ]
    by_machine = [
        {"machine": m, **_bucket_stats(items)}
        for m, items in sorted(machines.items())
    ]

    today = events.today()
    cur_start_day = today - timedelta(days=6)
    prev_start_day = today - timedelta(days=13)
    prev_end_day = today - timedelta(days=7)
    cur_start, cur_end = events.day_bounds(cur_start_day, today)
    prev_start, prev_end = events.day_bounds(prev_start_day, prev_end_day)

    cur_items = [item for item in logs if cur_start <= item["created_at"] < cur_end]
    prev_items = [item for item in logs if prev_start <= item["created_at"] < prev_end]
    cur_stats = _bucket_stats(cur_items)
    prev_stats = _bucket_stats(prev_items)
    delta = (
        round(cur_stats["first_try_accuracy"] - prev_stats["first_try_accuracy"], 4)
        if cur_stats["first_try_accuracy"] is not None and prev_stats["first_try_accuracy"] is not None
        else None
    )

    return {
        "has_data": True,
        "empty_label": None,
        "total_attempts": total,
        "saved_attempts": saved,
        "discarded_count": discarded,
        "first_try_count": first_try,
        "first_try_accuracy": round(first_try / total, 4),
        "correction_rate": round(corrected / total, 4),
        "median_seconds_per_entry": median_s,
        "by_field": by_field,
        "by_worker": by_worker,
        "by_machine": by_machine,
        "week_over_week": {
            "current_week": {"from": cur_start_day.isoformat(), "to": today.isoformat(), **cur_stats},
            "previous_week": {"from": prev_start_day.isoformat(), "to": prev_end_day.isoformat(), **prev_stats},
            "delta": delta,
        },
    }


def dashboard_summary(factory_id: str) -> dict[str, Any]:
    """Assemble the full accuracy dashboard payload for one factory."""
    consent.purge_expired(factory_id=factory_id)
    metrics = compute_metrics(factory_id)
    dial_stats = dial.dial_summary(factory_id)
    consent_state = consent.get_consent(factory_id)
    phrase_list = phrases.list_phrases(factory_id)
    knowledge = dial.list_knowledge(factory_id)
    dial_examples = dial.list_dial_examples(factory_id)
    registers = register_store.list_registers(factory_id)
    dial_fields = [
        {
            "register_id": tpl.id,
            "register_name": tpl.name_en,
            "field_key": f.key,
            "label_en": f.label_en,
            "unit": f.unit,
            "min": f.min,
            "max": f.max,
        }
        for tpl in registers
        for f in tpl.dial_fields()
    ]
    recent_examples = {
        tpl.id: examples.recent_examples(factory_id, tpl.id)
        for tpl in registers
    }
    return {
        "factory_id": factory_id,
        "metrics": metrics,
        "dial": dial_stats,
        "consent": consent_state,
        "phrases": phrase_list,
        "dial_knowledge": knowledge,
        "dial_fields": dial_fields,
        "dial_examples": dial_examples,
        "examples": recent_examples,
    }
