"""Idempotency-Key support for POST /api/entries and POST /api/rows.

A phone that lost its connection resends the same request with the same key. The first successful save stores its
answer under (factory, endpoint, key) in the same transaction as the record; a repeat finds it and gets that same
answer back, and nothing new is saved. Only successes are remembered, so a request that failed can be corrected and
sent again. The transaction lock the database already holds for every write is what makes two simultaneous requests
with one key safe: the second waits, then finds the first one's answer.
"""
import json
import re
import sqlite3

KEY = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")
HEADER = "Idempotency-Key"


class Replay(Exception):
    """The key was used before: send the first answer again."""

    def __init__(self, status_code: int, body):
        super().__init__("replay")
        self.status_code, self.body = status_code, body


def key_from(request) -> str | None:
    """The key the client sent, None when it sent none. ValueError when it is not a usable key."""
    raw = request.headers.get(HEADER)
    if raw is None:
        return None
    if not KEY.fullmatch(raw.strip()):
        raise ValueError(f"{HEADER} must be 8 to 128 letters, digits or . _ : -")
    return raw.strip()


def _marks(conn) -> str:
    return "?" if isinstance(conn, sqlite3.Connection) else "%s"


def check(conn, factory_id: str, scope: str, key: str) -> None:
    """Inside a write transaction: raise Replay if this key was already used."""
    p = _marks(conn)
    row = conn.execute(f"SELECT status_code, response_json FROM idempotency "
                       f"WHERE factory_id = {p} AND scope = {p} AND key = {p}", (factory_id, scope, key)).fetchone()
    if row is not None:
        raise Replay(row["status_code"], json.loads(row["response_json"]))


def remember(conn, factory_id: str, scope: str, key: str, status_code: int, body, created_at: str) -> None:
    p = _marks(conn)
    conn.execute(f"INSERT INTO idempotency (factory_id, scope, key, status_code, response_json, created_at) "
                 f"VALUES ({p}, {p}, {p}, {p}, {p}, {p})",
                 (factory_id, scope, key, status_code, json.dumps(body, sort_keys=True), created_at))


def lookup(factory_id: str, scope: str, key: str) -> Replay | None:
    """Outside a transaction: the earlier answer, or None."""
    from ..store import db

    rows = db.query("SELECT status_code, response_json FROM idempotency WHERE factory_id = ? AND scope = ? AND key = ?",
                    (factory_id, scope, key))
    return Replay(rows[0]["status_code"], json.loads(rows[0]["response_json"])) if rows else None
