"""One insert-ordered chain, advanced under the caller's transaction write lock.

IDs are local to each table, so predecessor links establish the combined order.
Legacy unsealed observations are reported as breaks, never silently resealed.
An unanchored chain cannot detect deletion of its tail or a complete rewrite.
"""
import hashlib
import json

from ..domain.contracts import SealVerify

GENESIS = "0" * 64
EMPTY_PHOTO = hashlib.sha256(b"").hexdigest()
BOOLEAN_FIELDS = {"temp_out_of_limit", "rejects_over_limit", "needs_review"}


def _digest(values, previous):
    fields = {k: bool(v) if k in BOOLEAN_FIELDS else v for k, v in values.items()
              if k not in {"id", "kind", "prev_hash", "seal_hash", "photo_sha256"}}
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    photo = values.get("photo_sha256") or EMPTY_PHOTO
    return hashlib.sha256((previous + canonical + photo).encode("utf-8")).hexdigest()


def stamp(conn, table: str, values: dict) -> tuple[str, str]:
    """Return the next link; db.py holds the cross-table write lock.

    Hash only stored fields. IDs are assigned after this hook; the server's
    photo digest is appended separately from the canonical record JSON.
    """
    from . import db

    if table not in ("rows", "downtime"):
        raise ValueError("Unsupported observation table")
    links = conn.execute("SELECT seal_hash, prev_hash FROM rows UNION ALL "
                         "SELECT seal_hash, prev_hash FROM downtime").fetchall()
    referenced = {r["prev_hash"] for r in links}
    tips = [r["seal_hash"] for r in links if r["seal_hash"] and r["seal_hash"] not in referenced]
    if len(tips) > 1 or (links and not tips and all(r["seal_hash"] for r in links)):
        raise ValueError("Seal chain has no unique tip")
    previous = tips[0] if tips else GENESIS
    columns = db.COLUMNS if table == "rows" else db.DOWNTIME_COLUMNS
    return previous, _digest({k: values.get(k) for k in columns}, previous)


def verify() -> SealVerify:
    """Check one database snapshot; checked includes the broken observation."""
    from . import db

    columns = list(dict.fromkeys(("id",) + db.COLUMNS + db.DOWNTIME_COLUMNS))
    selects = []
    for table, kind, available in (("rows", "row", db.COLUMNS), ("downtime", "downtime", db.DOWNTIME_COLUMNS)):
        projection = ", ".join(c if c == "id" or c in available else f"NULL AS {c}" for c in columns)
        selects.append(f"SELECT '{kind}' AS kind, {projection} FROM {table}")
    observations = db.query(" UNION ALL ".join(selects))
    children = {}
    for row in observations:
        children.setdefault(row["prev_hash"], []).append(row)
    previous, checked = GENESIS, 0
    visited = set()
    while children.get(previous):
        candidates = children[previous]
        row = candidates[0]
        checked += 1
        identity = (row["kind"], row["id"])
        columns = db.COLUMNS if row["kind"] == "row" else db.DOWNTIME_COLUMNS
        values = {k: row[k] for k in columns}
        if len(candidates) != 1 or identity in visited or row["seal_hash"] != _digest(values, previous):
            return SealVerify(ok=False, checked=checked, broken_at=row["id"], broken_kind=row["kind"])
        visited.add(identity)
        previous = row["seal_hash"]
    if len(visited) != len(observations):
        row = next(r for r in observations if (r["kind"], r["id"]) not in visited)
        return SealVerify(ok=False, checked=checked + 1, broken_at=row["id"], broken_kind=row["kind"])
    return SealVerify(ok=True, checked=checked)
