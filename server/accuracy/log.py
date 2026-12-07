"""Correction log: proposed vs confirmed values, field diffs, Nahi counts, review choices, timing."""
import json
from typing import Any

from ..store import db
from ..tenancy import DEFAULT_FACTORY


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def clean_values(values: dict | None) -> dict[str, Any]:
    """Drop None entries so legacy {field: None} and register {} compare identically."""
    return {k: v for k, v in (values or {}).items() if v is not None}


def diff_fields(proposed: dict | None, final: dict | None) -> list[dict[str, Any]]:
    """Return sorted per-field differences between proposed and final confirmed values."""
    before = clean_values(proposed)
    after = clean_values(final)
    diffs = []
    for key in sorted(set(before) | set(after)):
        in_before = key in before
        in_after = key in after
        if in_before and in_after:
            if before[key] != after[key]:
                diffs.append({"field": key, "kind": "changed", "from": before[key], "to": after[key]})
        elif in_after:
            diffs.append({"field": key, "kind": "added", "from": None, "to": after[key]})
        else:
            diffs.append({"field": key, "kind": "removed", "from": before[key], "to": None})
    return diffs


def is_first_try(changed_fields: list[dict], *, nahi_count: int = 0, discarded: bool = False) -> bool:
    """True only when accepted with zero field edits, zero Nahi rejections, and not discarded."""
    return not discarded and nahi_count == 0 and len(changed_fields) == 0


def _row_to_dict(row: dict) -> dict[str, Any]:
    return {
        "id": row["id"],
        "factory_id": row["factory_id"],
        "entry_id": row["entry_id"],
        "row_id": row["row_id"],
        "register_id": row["register_id"],
        "template_version": row["template_version"],
        "prompt_version": row["prompt_version"],
        "station_id": row["station_id"],
        "worker_id": row["worker_id"],
        "machine": row["machine"],
        "transcript": row["transcript"],
        "proposed_values": json.loads(row["proposed_values_json"]),
        "final_values": json.loads(row["final_values_json"]),
        "changed_fields": json.loads(row["changed_fields_json"]),
        "first_try": bool(row["first_try"]),
        "nahi_count": int(row["nahi_count"]),
        "discarded": bool(row["discarded"]),
        "review_choice": row["review_choice"],
        "duration_s": row["duration_s"],
        "audio_path": row["audio_path"],
        "created_at": row["created_at"],
    }


def build_record(
    factory_id: str,
    *,
    entry_id: int | None = None,
    row_id: int | None = None,
    register_id: str = "production",
    template_version: int = 1,
    prompt_version: str = "",
    station_id: str = "",
    worker_id: str | None = None,
    machine: str | None = None,
    transcript: str = "",
    proposed_values: dict | None = None,
    final_values: dict | None = None,
    nahi_count: int = 0,
    discarded: bool = False,
    review_choice: str | None = None,
    duration_s: float | None = None,
    audio_path: str | None = None,
    created_at: str | None = None,
) -> dict[str, Any]:
    proposed_clean = clean_values(proposed_values)
    final_clean = clean_values(final_values)
    changed = [] if discarded else diff_fields(proposed_clean, final_clean)
    first_try = is_first_try(changed, nahi_count=nahi_count, discarded=discarded)
    resolved_machine = machine or final_clean.get("machine") or proposed_clean.get("machine")
    return {
        "factory_id": factory_id or DEFAULT_FACTORY,
        "entry_id": entry_id,
        "row_id": row_id,
        "register_id": register_id,
        "template_version": int(template_version or 1),
        "prompt_version": prompt_version or "",
        "station_id": station_id or "",
        "worker_id": worker_id,
        "machine": str(resolved_machine) if resolved_machine else None,
        "transcript": (transcript or "")[:1000],
        "proposed_values_json": _canonical(proposed_clean),
        "final_values_json": _canonical(final_clean),
        "changed_fields_json": _canonical(changed),
        "first_try": 1 if first_try else 0,
        "nahi_count": max(0, int(nahi_count or 0)),
        "discarded": 1 if discarded else 0,
        "review_choice": review_choice,
        "duration_s": round(float(duration_s), 3) if duration_s is not None else None,
        "audio_path": audio_path,
        "created_at": created_at or db.iso(db.now()),
    }


_COLUMNS = (
    "factory_id",
    "entry_id",
    "row_id",
    "register_id",
    "template_version",
    "prompt_version",
    "station_id",
    "worker_id",
    "machine",
    "transcript",
    "proposed_values_json",
    "final_values_json",
    "changed_fields_json",
    "first_try",
    "nahi_count",
    "discarded",
    "review_choice",
    "duration_s",
    "audio_path",
    "created_at",
)


def insert_correction_tx(tx, payload: dict[str, Any]) -> dict[str, Any]:
    """Insert a correction log inside an active db.transaction(tx)."""
    placeholders = ", ".join("?" * len(_COLUMNS))
    sql = f"INSERT INTO correction_logs ({', '.join(_COLUMNS)}) VALUES ({placeholders}) RETURNING *"
    saved = tx.execute(sql, [payload[c] for c in _COLUMNS])[0]
    return _row_to_dict(saved)


def record_correction(factory_id: str, **kwargs) -> dict[str, Any]:
    """Persist a correction log record and return the stored dict."""
    payload = build_record(factory_id, **kwargs)
    saved = db.transaction(lambda tx: insert_correction_tx(tx, payload))
    return saved


def record_discarded(
    factory_id: str,
    *,
    register_id: str = "production",
    template_version: int = 1,
    prompt_version: str = "",
    station_id: str = "",
    worker_id: str | None = None,
    transcript: str = "",
    proposed_values: dict | None = None,
    nahi_count: int = 1,
    duration_s: float | None = None,
) -> dict[str, Any]:
    """Log an attempt discarded when the worker said Nahi."""
    return record_correction(
        factory_id,
        register_id=register_id,
        template_version=template_version,
        prompt_version=prompt_version,
        station_id=station_id,
        worker_id=worker_id,
        transcript=transcript,
        proposed_values=proposed_values,
        final_values={},
        nahi_count=max(1, int(nahi_count or 1)),
        discarded=True,
        duration_s=duration_s,
    )


def update_review_choice(
    factory_id: str,
    decision: str,
    *,
    row_id: int | None = None,
    entry_id: int | None = None,
) -> int:
    """Attach the supervisor's dial/voice review decision to matching correction logs."""
    if row_id is not None:
        def work(tx):
            rows = tx.execute(
                "UPDATE correction_logs SET review_choice = ? WHERE factory_id = ? AND row_id = ? RETURNING id",
                (decision, factory_id, row_id),
            )
            return len(rows)
        return db.transaction(work)
    if entry_id is not None:
        def work(tx):
            rows = tx.execute(
                "UPDATE correction_logs SET review_choice = ? WHERE factory_id = ? AND entry_id = ? RETURNING id",
                (decision, factory_id, entry_id),
            )
            return len(rows)
        return db.transaction(work)
    return 0


def list_logs(
    factory_id: str,
    *,
    register_id: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    where = ["factory_id = ?"]
    params: list[Any] = [factory_id]
    if register_id:
        where.append("register_id = ?")
        params.append(register_id)
    params.append(limit)
    rows = db.query(
        f"SELECT * FROM correction_logs WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?",
        tuple(params),
    )
    return [_row_to_dict(r) for r in rows]
