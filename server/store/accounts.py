"""Factories, people, shared-phone devices and attempt counters. Same database as the logbook: SQLite file bolo.db by
default, Postgres when DATABASE_URL is set (same switch as db.py). Times are Unix seconds. Booleans are 0/1 integers
so one SQL text runs on both engines ("?" is turned into "%s" for Postgres)."""
import secrets
import sqlite3
import time
from contextlib import contextmanager
from threading import Lock

from .. import config
from . import db

DEMO_FACTORY_ID = "default"

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS factories (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        demo INTEGER NOT NULL DEFAULT 0,
        created_at BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        factory_id TEXT NOT NULL REFERENCES factories(id),
        role TEXT NOT NULL CHECK (role IN ('owner', 'supervisor', 'worker')),
        name TEXT NOT NULL,
        email TEXT,
        password_hash TEXT,
        pin_hash TEXT,
        active INTEGER NOT NULL DEFAULT 1,
        session_version INTEGER NOT NULL DEFAULT 1,
        created_at BIGINT NOT NULL,
        CHECK ((role = 'worker' AND pin_hash IS NOT NULL)
               OR (role != 'worker' AND password_hash IS NOT NULL AND email IS NOT NULL)))""",
    "CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users(email)",
    "CREATE INDEX IF NOT EXISTS users_factory ON users(factory_id)",
    """CREATE TABLE IF NOT EXISTS devices (
        id TEXT PRIMARY KEY,
        factory_id TEXT NOT NULL REFERENCES factories(id),
        label TEXT NOT NULL,
        created_by TEXT NOT NULL,
        created_at BIGINT NOT NULL,
        revoked INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS throttle (
        key TEXT PRIMARY KEY,
        fails INTEGER NOT NULL DEFAULT 0,
        first_at BIGINT NOT NULL,
        locked_until BIGINT NOT NULL DEFAULT 0)""",
)

PG_LOCK = 4243
_ready: set[str] = set()
_ready_lock = Lock()


class EmailTaken(Exception):
    pass


class _Conn:
    def __init__(self, conn, pg: bool):
        self.conn, self.pg = conn, pg

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.pg else sql

    def run(self, sql: str, params: tuple = ()):
        return self.conn.execute(self._sql(sql), params)

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        row = self.run(sql, params).fetchone()
        return dict(row) if row else None

    def all(self, sql: str, params: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.run(sql, params).fetchall()]


def _init(c: _Conn, key: str) -> None:
    if key in _ready:
        return
    with _ready_lock:
        if key in _ready:
            return
        if c.pg:
            c.run("SELECT pg_advisory_xact_lock(?)", (PG_LOCK,))
        for statement in SCHEMA:
            c.run(statement)
        c.run("INSERT INTO factories (id, name, demo, created_at) VALUES (?, ?, 1, ?) ON CONFLICT (id) DO NOTHING",
              (DEMO_FACTORY_ID, "Demo factory", int(time.time())))
        _ready.add(key)


@contextmanager
def connect():
    """One transaction: commits when the block ends normally, rolls back on an exception."""
    url = db._pg_url()
    if url:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(url, row_factory=dict_row, connect_timeout=10) as conn:
            c = _Conn(conn, True)
            key = "pg:" + url
            try:
                _init(c, key)
                yield c
            except BaseException:
                _ready.discard(key)  # the rollback also undid first-run DDL, so run it again next time
                raise
        return
    path = config.data_dir() / "bolo.db"
    conn = sqlite3.connect(path, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        c = _Conn(conn, False)
        key = "sqlite:" + str(path)
        try:
            _init(c, key)
            yield c
        except BaseException:
            conn.execute("ROLLBACK")
            _ready.discard(key)
            raise
        conn.execute("COMMIT")
    finally:
        conn.close()


def _id(prefix: str) -> str:
    return prefix + secrets.token_hex(8)


def _is_duplicate(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError):
        return True
    try:
        import psycopg
        return isinstance(exc, psycopg.errors.UniqueViolation)
    except ImportError:
        return False


# ---- factories -------------------------------------------------------------------------------------------------

def get_factory(factory_id: str) -> dict | None:
    with connect() as c:
        return c.one("SELECT * FROM factories WHERE id = ?", (factory_id,))


def rename_factory(factory_id: str, name: str) -> None:
    with connect() as c:
        c.run("UPDATE factories SET name = ? WHERE id = ?", (name, factory_id))


def create_factory_with_owner(factory_name: str, owner_name: str, email: str, password_hash: str) -> tuple[dict, dict]:
    """New real (non-demo) factory plus its owner in one transaction. Raises EmailTaken."""
    factory_id, user_id, at = _id("f_"), _id("u_"), int(time.time())
    try:
        with connect() as c:
            c.run("INSERT INTO factories (id, name, demo, created_at) VALUES (?, ?, 0, ?)", (factory_id, factory_name, at))
            c.run("INSERT INTO users (id, factory_id, role, name, email, password_hash, created_at) "
                  "VALUES (?, ?, 'owner', ?, ?, ?, ?)", (user_id, factory_id, owner_name, email, password_hash, at))
            return (c.one("SELECT * FROM factories WHERE id = ?", (factory_id,)),
                    c.one("SELECT * FROM users WHERE id = ?", (user_id,)))
    except Exception as exc:
        if _is_duplicate(exc):
            raise EmailTaken from exc
        raise


# ---- users -----------------------------------------------------------------------------------------------------

def get_user(user_id: str) -> dict | None:
    with connect() as c:
        return c.one("SELECT * FROM users WHERE id = ?", (user_id,))


def get_user_by_email(email: str) -> dict | None:
    with connect() as c:
        return c.one("SELECT * FROM users WHERE email = ?", (email,))


def list_users(factory_id: str) -> list[dict]:
    with connect() as c:
        return c.all("SELECT * FROM users WHERE factory_id = ? ORDER BY CASE role WHEN 'owner' THEN 0 "
                     "WHEN 'supervisor' THEN 1 ELSE 2 END, name", (factory_id,))


def create_user(factory_id: str, role: str, name: str, *, email: str | None = None,
                password_hash: str | None = None, pin_hash: str | None = None) -> dict:
    """Raises EmailTaken for a duplicate email and ValueError for a worker name already used in this factory."""
    user_id = _id("u_")
    try:
        with connect() as c:
            if role == "worker" and c.one("SELECT 1 AS x FROM users WHERE factory_id = ? AND role = 'worker' "
                                          "AND active = 1 AND LOWER(name) = LOWER(?)", (factory_id, name)):
                raise ValueError("name_taken")
            c.run("INSERT INTO users (id, factory_id, role, name, email, password_hash, pin_hash, created_at) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                  (user_id, factory_id, role, name, email, password_hash, pin_hash, int(time.time())))
            return c.one("SELECT * FROM users WHERE id = ?", (user_id,))
    except ValueError:
        raise
    except Exception as exc:
        if _is_duplicate(exc):
            raise EmailTaken from exc
        raise


def set_active(user_id: str, active: bool) -> None:
    """Switching a person off also bumps session_version, so their open sessions stop working at once."""
    with connect() as c:
        c.run("UPDATE users SET active = ?, session_version = session_version + 1 WHERE id = ?",
              (1 if active else 0, user_id))


def set_pin_hash(user_id: str, pin_hash: str) -> None:
    with connect() as c:
        c.run("UPDATE users SET pin_hash = ?, session_version = session_version + 1 WHERE id = ?", (pin_hash, user_id))


# ---- shared-phone devices --------------------------------------------------------------------------------------

def create_device(factory_id: str, label: str, created_by: str) -> dict:
    device_id = _id("d_")
    with connect() as c:
        c.run("INSERT INTO devices (id, factory_id, label, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
              (device_id, factory_id, label, created_by, int(time.time())))
        return c.one("SELECT * FROM devices WHERE id = ?", (device_id,))


def get_device(device_id: str) -> dict | None:
    with connect() as c:
        return c.one("SELECT * FROM devices WHERE id = ?", (device_id,))


def list_devices(factory_id: str) -> list[dict]:
    with connect() as c:
        return c.all("SELECT * FROM devices WHERE factory_id = ? ORDER BY created_at", (factory_id,))


def revoke_device(factory_id: str, device_id: str) -> bool:
    with connect() as c:
        if not c.one("SELECT 1 AS x FROM devices WHERE id = ? AND factory_id = ?", (device_id, factory_id)):
            return False
        c.run("UPDATE devices SET revoked = 1 WHERE id = ?", (device_id,))
        return True


# ---- attempt counters (PIN, password, per device, per IP) ------------------------------------------------------

def locked_for(key: str, now: int | None = None) -> int:
    """Seconds left on a lock, 0 when the key is free."""
    now = int(now if now is not None else time.time())
    with connect() as c:
        row = c.one("SELECT locked_until FROM throttle WHERE key = ?", (key,))
    return max(0, row["locked_until"] - now) if row else 0


def record_failure(key: str, *, limit: int, window: int, lock: int, now: int | None = None) -> int:
    """Count one failure. `limit` failures inside `window` seconds lock the key for `lock` seconds.
    Returns the failures left before the lock (0 once locked)."""
    now = int(now if now is not None else time.time())
    with connect() as c:
        c.run("INSERT INTO throttle (key, first_at) VALUES (?, ?) ON CONFLICT (key) DO NOTHING", (key, now))
        row = c.one("SELECT * FROM throttle WHERE key = ?" + (" FOR UPDATE" if c.pg else ""), (key,))
        fails, first_at = row["fails"], row["first_at"]
        if now - first_at > window or (row["locked_until"] and row["locked_until"] <= now):
            fails, first_at = 0, now  # old window or an expired lock: start counting afresh
        fails += 1
        locked_until = now + lock if fails >= limit else 0
        c.run("UPDATE throttle SET fails = ?, first_at = ?, locked_until = ? WHERE key = ?",
              (fails, first_at, locked_until, key))
        return max(0, limit - fails)


def clear(key: str) -> None:
    with connect() as c:
        c.run("DELETE FROM throttle WHERE key = ?", (key,))
