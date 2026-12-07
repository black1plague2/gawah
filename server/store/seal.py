"""One insert-ordered chain, advanced under the caller's transaction write lock.

IDs are local to each table, so predecessor links establish the combined order. Each factory has its own chain
over rows, downtime, reviews and entries, so one factory's records never appear in another's seal check.
Legacy unsealed observations are reported as breaks, never silently resealed.
An unanchored chain cannot detect deletion of its tail or a complete rewrite.
"""
import hashlib
import json
import sqlite3
from typing import Literal

from ..domain.contracts import SealVerify
from ..accuracy.schema import DIAL_REVIEW_COLUMNS
from ..registers.schema import ENTRY_COLUMNS, ENTRY_REVIEW_COLUMNS
from ..tenancy import DEFAULT_FACTORY

GENESIS = "0" * 64
EMPTY_PHOTO = hashlib.sha256(b"").hexdigest()
# Every table in the chain. Register-entry review decisions are chained too: rule reviews (entry_reviews) and dial
# reviews of entries (dial_examples with an entry_id). A dial example of a legacy row is not chained itself, its
# `reviews` row is. The filter also keeps an example that was sealed and then had its entry_id wiped, so that edit
# shows up as a break instead of making the record vanish.
TABLES = ("rows", "downtime", "reviews", "entries", "entry_reviews", "dial_examples")
SEALED_FILTER = {"dial_examples": " AND (entry_id IS NOT NULL OR seal_hash IS NOT NULL)"}
KIND = {"rows": "row", "downtime": "downtime", "reviews": "review", "entries": "entry",
        "entry_reviews": "entry_review", "dial_examples": "dial_review"}
INTEGER_COLUMNS = ("row_id", "register_version", "entry_id", "spoken_value", "dial_reading", "labelled_reading")
BOOLEAN_FIELDS = {"temp_out_of_limit", "rejects_over_limit", "needs_review"}


class ChainVerify(SealVerify):
    # Add the review kind without modifying the frozen foundation contract.
    broken_kind: Literal["row", "downtime", "review", "entry", "entry_review", "dial_review"] | None = None


def _digest(values, previous):
    fields = {k: bool(v) if k in BOOLEAN_FIELDS else v for k, v in values.items()
              if k not in {"id", "kind", "prev_hash", "seal_hash", "photo_sha256"}}
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    photo = values.get("photo_sha256") or EMPTY_PHOTO
    return hashlib.sha256((previous + canonical + photo).encode("utf-8")).hexdigest()


def stamp(conn, table: str, values: dict) -> tuple[str, str]:
    """Return the next link in the chain of the factory named in `values` (default: "default"); db.py holds the
    cross-table write lock.

    Hash only stored fields. IDs are assigned after this hook; the server's
    photo digest is appended separately from the canonical record JSON.
    """
    from . import db

    if table not in TABLES:
        raise ValueError("Unsupported observation table")
    factory_id = values.get("factory_id") or DEFAULT_FACTORY
    mark = "?" if isinstance(conn, sqlite3.Connection) else "%s"
    links = conn.execute(" UNION ALL ".join(f"SELECT seal_hash, prev_hash FROM {t} WHERE factory_id = {mark}"
                                            f"{SEALED_FILTER.get(t, '')}" for t in TABLES),
                         (factory_id,) * len(TABLES)).fetchall()
    referenced = {r["prev_hash"] for r in links}
    tips = [r["seal_hash"] for r in links if r["seal_hash"] and r["seal_hash"] not in referenced]
    if len(tips) > 1 or (links and not tips and all(r["seal_hash"] for r in links)):
        raise ValueError("Seal chain has no unique tip")
    previous = tips[0] if tips else GENESIS
    columns = {"rows": db.COLUMNS, "downtime": db.DOWNTIME_COLUMNS, "reviews": db.REVIEW_COLUMNS,
               "entries": ENTRY_COLUMNS, "entry_reviews": ENTRY_REVIEW_COLUMNS,
               "dial_examples": DIAL_REVIEW_COLUMNS}[table]
    return previous, _digest({k: values.get(k) for k in columns}, previous)


def verify(factory_id: str = DEFAULT_FACTORY) -> ChainVerify:
    """Check one factory's chain in one database snapshot; checked includes the broken observation."""
    from . import db

    columns_by_kind = {"row": db.COLUMNS, "downtime": db.DOWNTIME_COLUMNS, "review": db.REVIEW_COLUMNS,
                       "entry": ENTRY_COLUMNS, "entry_review": ENTRY_REVIEW_COLUMNS,
                       "dial_review": DIAL_REVIEW_COLUMNS}
    columns = list(dict.fromkeys(("id",) + db.COLUMNS + db.DOWNTIME_COLUMNS + db.REVIEW_COLUMNS + ENTRY_COLUMNS
                                 + ENTRY_REVIEW_COLUMNS + DIAL_REVIEW_COLUMNS))
    selects = []
    for table in TABLES:
        kind = KIND[table]
        available = columns_by_kind[kind]
        # Postgres resolves the first NULL UNION NULL to text; columns that first appear in a later SELECT and
        # are not text (reviews.row_id, entries.register_version) need a typed NULL in the earlier ones.
        projection = ", ".join(c if c == "id" or c in available else
                               f"CAST(NULL AS BIGINT) AS {c}" if c in INTEGER_COLUMNS else f"NULL AS {c}"
                               for c in columns)
        selects.append(f"SELECT '{kind}' AS kind, {projection} FROM {table} WHERE factory_id = ?"
                       f"{SEALED_FILTER.get(table, '')}")
    observations = db.query(" UNION ALL ".join(selects), (factory_id,) * len(TABLES))
    children = {}
    for row in observations:
        children.setdefault(row["prev_hash"], []).append(row)
    previous, checked = GENESIS, 0
    visited, last_id = set(), {}
    while children.get(previous):
        candidates = children[previous]
        row = candidates[0]
        checked += 1
        identity = (row["kind"], row["id"])
        columns = columns_by_kind[row["kind"]]
        values = {k: row[k] for k in columns}
        # IDs are not hashed, so swapped records keep valid links; ids must rise along the chain per table.
        if (len(candidates) != 1 or identity in visited or row["seal_hash"] != _digest(values, previous)
                or row["id"] <= last_id.get(row["kind"], 0)):
            return ChainVerify(ok=False, checked=checked, broken_at=row["id"], broken_kind=row["kind"])
        visited.add(identity)
        last_id[row["kind"]] = row["id"]
        previous = row["seal_hash"]
    if len(visited) != len(observations):
        unreached = [r for r in observations if (r["kind"], r["id"]) not in visited]
        known = {r["seal_hash"] for r in observations if r["seal_hash"]}
        # Name the record whose predecessor is missing (a deletion or an edited link), not merely the first leftover.
        row = next((r for r in unreached if r["prev_hash"] not in known and r["prev_hash"] != GENESIS), unreached[0])
        return ChainVerify(ok=False, checked=checked + 1, broken_at=row["id"], broken_kind=row["kind"])
    return ChainVerify(ok=True, checked=checked)
