"""Dial knowledge: per-field gauge range & unit, reference photos, labelled examples, machine rates."""
import json
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from .. import config
from ..store import db, seal
from ..tenancy import DEFAULT_FACTORY

MIN_DIAL_SAMPLES = 2
HIGH_UNREADABLE_RATE = 0.25


def _safe_factory_dir(factory_id: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", factory_id or DEFAULT_FACTORY).strip("_")
    return cleaned or DEFAULT_FACTORY


def _ref_root(factory_id: str) -> Path:
    root = (config.data_dir() / "accuracy_dial_refs" / _safe_factory_dir(factory_id)).resolve()
    base = (config.data_dir() / "accuracy_dial_refs").resolve()
    if root != base and base not in root.parents:
        raise ValueError("Invalid factory reference photo path")
    return root


def _knowledge_dict(row: dict) -> dict[str, Any]:
    return {
        "factory_id": row["factory_id"],
        "register_id": row["register_id"],
        "field_key": row["field_key"],
        "gauge_min": row["gauge_min"],
        "gauge_max": row["gauge_max"],
        "unit": row["unit"],
        "has_reference_photo": bool(row["reference_photo_path"]),
        "reference_photo_path": row["reference_photo_path"],
        "reference_mime": row["reference_mime"],
        "reference_reading": row["reference_reading"],
        "notes": row["notes"],
        "updated_at": row["updated_at"],
    }


def get_knowledge(factory_id: str, register_id: str, field_key: str) -> dict[str, Any] | None:
    rows = db.query(
        "SELECT * FROM dial_knowledge WHERE factory_id = ? AND register_id = ? AND field_key = ?",
        (factory_id, register_id, field_key),
    )
    return _knowledge_dict(rows[0]) if rows else None


def list_knowledge(factory_id: str) -> list[dict[str, Any]]:
    rows = db.query(
        "SELECT * FROM dial_knowledge WHERE factory_id = ? ORDER BY register_id, field_key",
        (factory_id,),
    )
    return [_knowledge_dict(r) for r in rows]


def upsert_knowledge(
    factory_id: str,
    register_id: str,
    field_key: str,
    *,
    gauge_min: float | None = None,
    gauge_max: float | None = None,
    unit: str = "",
    reference_reading: int | None = None,
    notes: str = "",
) -> dict[str, Any]:
    if gauge_min is not None and gauge_max is not None and gauge_min > gauge_max:
        raise ValueError("gauge_min cannot exceed gauge_max")
    now_iso = db.iso(db.now())
    clean_unit = (unit or "").strip()[:20]
    clean_notes = (notes or "").strip()[:400]

    def work(tx):
        existing = tx.execute(
            "SELECT * FROM dial_knowledge WHERE factory_id = ? AND register_id = ? AND field_key = ?",
            (factory_id, register_id, field_key),
        )
        if existing:
            prev = existing[0]
            ref_val = reference_reading if reference_reading is not None else prev["reference_reading"]
            tx.execute(
                "UPDATE dial_knowledge SET gauge_min = ?, gauge_max = ?, unit = ?, "
                "reference_reading = ?, notes = ?, updated_at = ? "
                "WHERE factory_id = ? AND register_id = ? AND field_key = ?",
                (gauge_min, gauge_max, clean_unit, ref_val, clean_notes, now_iso,
                 factory_id, register_id, field_key),
            )
        else:
            tx.execute(
                "INSERT INTO dial_knowledge "
                "(factory_id, register_id, field_key, gauge_min, gauge_max, unit, "
                "reference_photo_path, reference_mime, reference_reading, notes, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)",
                (factory_id, register_id, field_key, gauge_min, gauge_max, clean_unit,
                 reference_reading, clean_notes, now_iso),
            )

    db.transaction(work)
    return get_knowledge(factory_id, register_id, field_key)  # type: ignore[return-value]


def save_reference_photo(
    factory_id: str,
    register_id: str,
    field_key: str,
    image_bytes: bytes,
    mime: str,
    extension: str,
    reading: int,
    *,
    gauge_min: float | None = None,
    gauge_max: float | None = None,
    unit: str | None = None,
) -> dict[str, Any]:
    """Store a factory-scoped reference dial photo with its known reading."""
    root = _ref_root(factory_id)
    root.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.{extension}"
    target = (root / name).resolve()
    target.write_bytes(image_bytes)
    rel_path = f"accuracy_dial_refs/{_safe_factory_dir(factory_id)}/{name}"
    now_iso = db.iso(db.now())

    def work(tx):
        existing = tx.execute(
            "SELECT * FROM dial_knowledge WHERE factory_id = ? AND register_id = ? AND field_key = ?",
            (factory_id, register_id, field_key),
        )
        old_path = existing[0]["reference_photo_path"] if existing else None
        if existing:
            prev = existing[0]
            tx.execute(
                "UPDATE dial_knowledge SET gauge_min = ?, gauge_max = ?, unit = ?, "
                "reference_photo_path = ?, reference_mime = ?, reference_reading = ?, updated_at = ? "
                "WHERE factory_id = ? AND register_id = ? AND field_key = ?",
                (
                    gauge_min if gauge_min is not None else prev["gauge_min"],
                    gauge_max if gauge_max is not None else prev["gauge_max"],
                    (unit if unit is not None else prev["unit"])[:20],
                    rel_path,
                    mime,
                    int(reading),
                    now_iso,
                    factory_id,
                    register_id,
                    field_key,
                ),
            )
        else:
            tx.execute(
                "INSERT INTO dial_knowledge "
                "(factory_id, register_id, field_key, gauge_min, gauge_max, unit, "
                "reference_photo_path, reference_mime, reference_reading, notes, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?)",
                (
                    factory_id,
                    register_id,
                    field_key,
                    gauge_min,
                    gauge_max,
                    (unit or "")[:20],
                    rel_path,
                    mime,
                    int(reading),
                    now_iso,
                ),
            )
        return old_path

    try:
        old_path = db.transaction(work)
    except BaseException:
        target.unlink(missing_ok=True)
        raise

    if old_path:
        base = config.data_dir().resolve()
        old_file = (base / old_path).resolve()
        if base in old_file.parents and old_file != target:
            old_file.unlink(missing_ok=True)
    return get_knowledge(factory_id, register_id, field_key)  # type: ignore[return-value]


def load_reference_bytes(knowledge: dict[str, Any] | None) -> tuple[bytes, str, int] | None:
    """Return (image_bytes, mime_type, reading) if a valid reference photo exists for this knowledge record."""
    if not knowledge:
        return None
    rel = knowledge.get("reference_photo_path")
    mime = knowledge.get("reference_mime")
    reading = knowledge.get("reference_reading")
    if not rel or not mime or reading is None:
        return None
    base = config.data_dir().resolve()
    path = (base / rel).resolve()
    if base not in path.parents or not path.is_file():
        return None
    return path.read_bytes(), mime, int(reading)


def record_dial_example(
    factory_id: str,
    *,
    register_id: str,
    field_key: str,
    station_id: str,
    machine: str = "",
    entry_id: int | None = None,
    row_id: int | None = None,
    spoken_value: int | None = None,
    dial_reading: int | None = None,
    witness_status: str = "none",
    decision: str,
    labelled_reading: int | None = None,
    photo_url: str | None = None,
    photo_sha256: str | None = None,
    reviewer: str = "",
) -> dict[str, Any]:
    """Save a supervisor-resolved dial review as a labelled example."""
    values = {
        "factory_id": factory_id, "register_id": register_id, "field_key": field_key, "station_id": station_id,
        "machine": machine or "", "entry_id": entry_id, "row_id": row_id, "spoken_value": spoken_value,
        "dial_reading": dial_reading, "witness_status": witness_status, "decision": decision,
        "labelled_reading": labelled_reading, "photo_url": photo_url, "photo_sha256": photo_sha256,
        "reviewer": (reviewer or "")[:60], "created_at": db.iso(db.now()),
    }

    def save(tx):
        if entry_id is not None:
            # Checked under the write lock, so two supervisors cannot both resolve the same entry.
            if tx.execute("SELECT id FROM dial_examples WHERE factory_id = ? AND entry_id = ?",
                          (factory_id, entry_id)):
                raise EntryReviewError(409, "This entry has already been reviewed")
            # A decision on a register entry joins the factory's seal chain, like a legacy row review does.
            values["prev_hash"], values["seal_hash"] = seal.stamp(tx.conn, "dial_examples", values)
        columns = tuple(values)
        return tx.execute(
            f"INSERT INTO dial_examples ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)}) RETURNING *",
            tuple(values.values()),
        )[0]

    return dict(db.transaction(save))


def list_dial_examples(factory_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
    rows = db.query(
        "SELECT * FROM dial_examples WHERE factory_id = ? ORDER BY id DESC LIMIT ?",
        (factory_id, limit),
    )
    return [dict(r) for r in rows]


class EntryReviewError(ValueError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def resolve_entry_review(
    factory_id: str,
    entry_id: int,
    *,
    decision: str,
    reviewer: str,
    field_key: str | None = None,
) -> dict[str, Any]:
    """Resolve a needs_review register entry's dial check, log review_choice and labelled dial example."""
    from . import log as accuracy_log

    if decision not in ("accept_spoken", "accept_dial", "reject"):
        raise EntryReviewError(422, "Invalid review decision")
    clean_reviewer = (reviewer or "").strip()[:60]
    if not clean_reviewer:
        raise EntryReviewError(422, "Enter the reviewer's name")

    rows = db.query("SELECT * FROM entries WHERE id = ? AND factory_id = ?", (entry_id, factory_id))
    if not rows:
        raise EntryReviewError(404, "Entry not found")
    entry = rows[0]
    if entry["status"] != "needs_review":
        raise EntryReviewError(409, "This entry does not need review")

    existing = db.query(
        "SELECT id FROM dial_examples WHERE factory_id = ? AND entry_id = ?",
        (factory_id, entry_id),
    )
    if existing:
        raise EntryReviewError(409, "This entry has already been reviewed")

    witness = json.loads(entry["witness_json"])
    values = json.loads(entry["values_json"])
    target_field = field_key or next(iter(witness), None)
    if target_field is None or target_field not in witness:
        raise EntryReviewError(422, "This entry has no dial photo observation to review")

    w_info = witness[target_field]
    spoken_val = values.get(target_field)
    dial_reading = w_info.get("reading")
    if decision == "accept_spoken":
        labelled = spoken_val
    elif decision == "accept_dial":
        if dial_reading is None:
            raise EntryReviewError(422, "The photo has no dial reading")
        labelled = dial_reading
    else:
        labelled = None

    example = record_dial_example(
        factory_id,
        register_id=entry["register_id"],
        field_key=target_field,
        station_id=entry["station_id"],
        machine=str(values.get("machine") or ""),
        entry_id=entry_id,
        spoken_value=spoken_val if isinstance(spoken_val, int) else None,
        dial_reading=dial_reading if isinstance(dial_reading, int) else None,
        witness_status=w_info.get("status", "none"),
        decision=decision,
        labelled_reading=labelled if isinstance(labelled, int) else None,
        photo_url=w_info.get("photo_url"),
        photo_sha256=w_info.get("photo_sha256"),
        reviewer=clean_reviewer,
    )
    accuracy_log.update_review_choice(factory_id, decision, entry_id=entry_id)
    return example


def dial_summary(factory_id: str) -> dict[str, Any]:
    """Aggregate dial agreement/unreadable rates overall and per machine for `factory_id`."""
    observations: list[tuple[str, str]] = []

    row_obs = db.query(
        "SELECT machine, witness_status FROM rows "
        "WHERE factory_id = ? AND witness_status != 'none' AND source != 'seed'",
        (factory_id,),
    )
    for r in row_obs:
        observations.append((r["machine"] or "unknown", r["witness_status"]))

    entry_obs = db.query(
        "SELECT station_id, values_json, witness_json FROM entries "
        "WHERE factory_id = ? AND witness_json != '{}'",
        (factory_id,),
    )
    for e in entry_obs:
        vals = json.loads(e["values_json"])
        witness = json.loads(e["witness_json"])
        machine = str(vals.get("machine") or e["station_id"] or "unknown")
        for w in witness.values():
            status = w.get("status")
            if status and status != "none":
                observations.append((machine, status))

    if not observations:
        return {
            "total_checks": 0,
            "match_count": 0,
            "disagreement_count": 0,
            "unreadable_count": 0,
            "agreement_rate": None,
            "disagreement_rate": None,
            "unreadable_rate": None,
            "by_machine": [],
            "notes": [],
        }

    by_machine_counts: dict[str, dict[str, int]] = {}
    match_total = disagree_total = unreadable_total = 0
    for machine, status in observations:
        bucket = by_machine_counts.setdefault(machine, {"total": 0, "match": 0, "mismatch": 0, "unreadable": 0})
        bucket["total"] += 1
        if status == "match":
            bucket["match"] += 1
            match_total += 1
        elif status == "mismatch":
            bucket["mismatch"] += 1
            disagree_total += 1
        elif status == "unreadable":
            bucket["unreadable"] += 1
            unreadable_total += 1

    total = len(observations)
    by_machine = []
    notes = []
    for machine in sorted(by_machine_counts):
        b = by_machine_counts[machine]
        t = b["total"]
        u_rate = round(b["unreadable"] / t, 4)
        d_rate = round(b["mismatch"] / t, 4)
        a_rate = round(b["match"] / t, 4)
        note = None
        if t >= MIN_DIAL_SAMPLES and u_rate >= HIGH_UNREADABLE_RATE:
            note = f"Fix the camera angle or add a phone stand at {machine}"
            notes.append({"machine": machine, "unreadable_rate": u_rate, "message": note})
        by_machine.append(
            {
                "machine": machine,
                "total": t,
                "match": b["match"],
                "disagreements": b["mismatch"],
                "unreadable": b["unreadable"],
                "agreement_rate": a_rate,
                "disagreement_rate": d_rate,
                "unreadable_rate": u_rate,
                "note": note,
            }
        )

    return {
        "total_checks": total,
        "match_count": match_total,
        "disagreement_count": disagree_total,
        "unreadable_count": unreadable_total,
        "agreement_rate": round(match_total / total, 4),
        "disagreement_rate": round(disagree_total / total, 4),
        "unreadable_rate": round(unreadable_total / total, 4),
        "by_machine": by_machine,
        "notes": notes,
    }
