"""Append a supervisor decision without changing the witnessed record.

Both backends hold the common chain write lock before checking eligibility,
so concurrent attempts cannot clear the same record twice or fork the seal.
"""
import json
from contextlib import closing
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, StrictInt, field_validator

from ..accuracy import dial as accuracy_dial, log as accuracy_log
from ..tenancy import DEFAULT_FACTORY
from . import db, events, seal

Decision = Literal["accept_spoken", "accept_dial", "reject"]
EntryDecision = Literal["accept_spoken", "accept_dial", "approve", "reject"]


class ReviewIn(BaseModel):
    decision: Decision
    temperature_c: StrictInt | None = None
    note: str | None = Field(default=None, max_length=200)
    reviewer: str = Field(min_length=1, max_length=60)

    @field_validator("reviewer")
    @classmethod
    def named_reviewer(cls, value):
        if not value.strip():
            raise ValueError("Enter the reviewer's name")
        return value.strip()


class ReviewSummary(BaseModel):
    decision: Decision
    temperature_c: int | None
    reviewer: str
    created_at: str
    seal_hash: str


class Review(ReviewSummary):
    id: int
    row_id: int
    note: str | None
    prev_hash: str


class ReviewError(ValueError):
    def __init__(self, status_code, message):
        super().__init__(message)
        self.status_code = status_code


def create(row_id: int, data: ReviewIn, factory_id: str = DEFAULT_FACTORY) -> dict:
    """Return the sealed review, or raise ReviewError (404, 409 or 422).

    Accepted temperatures come from the original observation. An optional
    temperature supplied by the caller must match that decision's stored value.
    """
    postgres = bool(db._pg_url())

    def save(conn):
        placeholder = "%s" if postgres else "?"
        if postgres:
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (db.PG_SEED_LOCK,))
        row = conn.execute(f"SELECT * FROM rows WHERE id = {placeholder} AND factory_id = {placeholder}",
                           (row_id, factory_id)).fetchone()
        if row is None:
            raise ReviewError(404, "Record not found")
        if not row["needs_review"]:
            raise ReviewError(409, "This record does not need review")
        if conn.execute(f"SELECT id FROM reviews WHERE row_id = {placeholder}", (row_id,)).fetchone():
            raise ReviewError(409, "This record has already been reviewed")
        temperature = None
        if data.decision == "accept_spoken":
            temperature = row["temperature_c"]
        elif data.decision == "accept_dial":
            temperature = row["witness_reading"]
            if temperature is None:
                raise ReviewError(422, "The photo has no dial reading")
        if data.temperature_c is not None and data.temperature_c != temperature:
            raise ReviewError(422, "Temperature must match the selected observation")
        values = {"row_id": row_id, "decision": data.decision, "temperature_c": temperature,
                  "note": data.note, "reviewer": data.reviewer, "created_at": db.iso(db.now())}
        values["factory_id"] = factory_id
        values["prev_hash"], values["seal_hash"] = seal.stamp(conn, "reviews", values)
        columns = (*db.REVIEW_COLUMNS, "factory_id")
        sql = f"INSERT INTO reviews ({', '.join(columns)}) VALUES ({', '.join([placeholder] * len(columns))})"
        params = [values[c] for c in columns]
        if postgres:
            saved = dict(conn.execute(sql + " RETURNING *", params).fetchone())
        else:
            review_id = conn.execute(sql, params).lastrowid
            saved = {"id": review_id, **{k: v for k, v in values.items() if k != "factory_id"}}
        return saved, dict(row), temperature

    if postgres:
        saved, row_snapshot, labelled = db._pg(save)
    else:
        with closing(db._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            saved, row_snapshot, labelled = save(conn)
    accuracy_dial.record_dial_example(
        factory_id,
        register_id="production",
        field_key="temperature_c",
        station_id=row_snapshot["station_id"],
        machine=row_snapshot.get("machine") or "",
        row_id=row_id,
        spoken_value=row_snapshot.get("temperature_c"),
        dial_reading=row_snapshot.get("witness_reading"),
        witness_status=row_snapshot.get("witness_status") or "none",
        decision=data.decision,
        labelled_reading=labelled,
        photo_url=row_snapshot.get("photo_url"),
        photo_sha256=row_snapshot.get("photo_sha256"),
        reviewer=data.reviewer,
    )
    accuracy_log.update_review_choice(factory_id, data.decision, row_id=row_id)
    return saved


def attach(rows: list[dict]) -> list[dict]:
    """Attach review summaries to a page of records, preserving saved flags."""
    if not rows:
        return rows
    ids = [r["id"] for r in rows]
    found = db.query(f"SELECT * FROM reviews WHERE row_id IN ({', '.join('?' for _ in ids)})", tuple(ids))
    by_row = {r["row_id"]: ReviewSummary.model_validate(r).model_dump() for r in found}
    return [{**r, "review": by_row.get(r["id"])} for r in rows]


def between(station_id: str, first: date, last: date, factory_id: str = DEFAULT_FACTORY) -> list[dict]:
    """Reviews created on these IST days, including reviews of older records."""
    start, end = events.day_bounds(first, last)
    return db.query("SELECT reviews.* FROM reviews JOIN rows ON rows.id = reviews.row_id "
                    "WHERE reviews.factory_id = ? AND rows.station_id = ? AND reviews.created_at >= ? "
                    "AND reviews.created_at < ? ORDER BY reviews.id", (factory_id, station_id, start, end))


def attach_entries(factory_id: str, entries: list[dict]) -> list[dict]:
    """Attach dial or rule review summaries to register entries for one factory."""
    if not entries:
        return entries
    ids = [e["id"] for e in entries]
    marks = ", ".join("?" for _ in ids)
    by_entry: dict[int, dict] = {}
    dial_rows = db.query(
        f"SELECT * FROM dial_examples WHERE factory_id = ? AND entry_id IN ({marks}) ORDER BY id DESC",
        (factory_id, *ids),
    )
    for r in dial_rows:
        eid = r["entry_id"]
        if eid is not None and eid not in by_entry:
            by_entry[eid] = {
                "decision": r["decision"],
                "labelled_reading": r["labelled_reading"],
                "field_key": r["field_key"],
                "reviewer": r["reviewer"],
                "created_at": r["created_at"],
                "kind": "dial",
            }
    rule_rows = db.query(
        f"SELECT * FROM entry_reviews WHERE factory_id = ? AND entry_id IN ({marks}) ORDER BY id DESC",
        (factory_id, *ids),
    )
    for r in rule_rows:
        eid = r["entry_id"]
        if eid not in by_entry:
            by_entry[eid] = {
                "decision": r["decision"],
                "labelled_reading": None,
                "field_key": None,
                "note": r["note"],
                "reviewer": r["reviewer"],
                "created_at": r["created_at"],
                "kind": "rule",
            }
    return [{**e, "review": by_entry.get(e["id"])} for e in entries]


def resolve_entry(
    factory_id: str,
    entry_id: int,
    *,
    decision: str,
    reviewer: str,
    note: str | None = None,
    field_key: str | None = None,
) -> dict:
    """Resolve a needs_review register entry (via dial review when a dial witness exists, else rule review)."""
    if decision not in ("accept_spoken", "accept_dial", "approve", "reject"):
        raise ReviewError(422, "Invalid review decision")
    clean_reviewer = (reviewer or "").strip()[:60]
    if not clean_reviewer:
        raise ReviewError(422, "Enter the reviewer's name")
    clean_note = note.strip()[:200] if note and note.strip() else None

    rows = db.query("SELECT * FROM entries WHERE id = ? AND factory_id = ?", (entry_id, factory_id))
    if not rows:
        raise ReviewError(404, "Entry not found")
    entry = rows[0]
    if entry["status"] != "needs_review":
        raise ReviewError(409, "This entry does not need review")

    if (
        db.query("SELECT id FROM dial_examples WHERE factory_id = ? AND entry_id = ?", (factory_id, entry_id))
        or db.query("SELECT id FROM entry_reviews WHERE factory_id = ? AND entry_id = ?", (factory_id, entry_id))
    ):
        raise ReviewError(409, "This entry has already been reviewed")

    witness = json.loads(entry["witness_json"])
    if witness:
        mapped = "accept_spoken" if decision == "approve" else decision
        try:
            saved = accuracy_dial.resolve_entry_review(
                factory_id,
                entry_id,
                decision=mapped,
                reviewer=clean_reviewer,
                field_key=field_key,
            )
        except accuracy_dial.EntryReviewError as exc:
            raise ReviewError(exc.status_code, str(exc)) from None
        return {**saved, "review_kind": "dial"}

    if decision == "accept_dial":
        raise ReviewError(422, "The entry has no dial photo observation")

    now_iso = db.iso(db.now())

    def save_rule(tx):
        if tx.execute("SELECT id FROM entry_reviews WHERE factory_id = ? AND entry_id = ?", (factory_id, entry_id)):
            raise ReviewError(409, "This entry has already been reviewed")
        values = {"factory_id": factory_id, "entry_id": entry_id, "decision": decision, "note": clean_note,
                  "reviewer": clean_reviewer, "created_at": now_iso}
        # Same chain, same write lock as legacy reviews: the decision can no longer be edited quietly.
        values["prev_hash"], values["seal_hash"] = seal.stamp(tx.conn, "entry_reviews", values)
        columns = tuple(values)
        return tx.execute(
            f"INSERT INTO entry_reviews ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)}) RETURNING *",
            tuple(values.values()),
        )[0]

    saved = db.transaction(save_rule)
    accuracy_log.update_review_choice(factory_id, decision, entry_id=entry_id)
    return {**dict(saved), "review_kind": "rule"}
