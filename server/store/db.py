"""Storage for rows (PRD 3.3). SQLite by default (Docker, local); Postgres when DATABASE_URL is set (the hosted demo,
where a function's disk is not shared between instances). A short-lived connection per call; the table is created and
seeded lazily."""
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from threading import Lock

from .. import config
from ..accuracy import schema as accuracy_schema
from ..registers import idempotency, schema as register_schema
from ..tenancy import DEFAULT_FACTORY
from . import seed, seal
from ..domain.contracts import DowntimeIn, WitnessResult

SCHEMA = """CREATE TABLE IF NOT EXISTS rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    station_id TEXT NOT NULL,
    station_name TEXT NOT NULL,
    operator TEXT NOT NULL,
    batch_no INTEGER NOT NULL,
    machine TEXT NOT NULL,
    temperature_c INTEGER NOT NULL,
    rejects INTEGER NOT NULL,
    temp_out_of_limit INTEGER NOT NULL,
    rejects_over_limit INTEGER NOT NULL,
    transcript TEXT NOT NULL,
    source TEXT NOT NULL,
    audio_url TEXT
)"""
COLUMNS = ("created_at", "station_id", "station_name", "operator", "batch_no", "machine", "temperature_c",
           "rejects", "temp_out_of_limit", "rejects_over_limit", "transcript", "source", "audio_url")


ROW_ADDITIONS = {
    "photo_url": "TEXT",
    "photo_sha256": "TEXT",
    "witness_reading": "INTEGER",
    "witness_status": "TEXT NOT NULL DEFAULT 'none' CHECK (witness_status IN ('match', 'mismatch', 'unreadable', 'none'))",
    "needs_review": "INTEGER NOT NULL DEFAULT 0",
    "seal_hash": "TEXT",
    "prev_hash": "TEXT",
}
COLUMNS += tuple(ROW_ADDITIONS)
# Every data table also says which factory a record belongs to. It is not part of the seal for the older tables
# (their seals were made before it existed); each factory has its own chain, so moving a record breaks the chain.
FACTORY_TABLES = ("rows", "downtime", "events", "reviews")
FACTORY_COLUMN = f"TEXT NOT NULL DEFAULT '{DEFAULT_FACTORY}'"
ROW_DEFAULTS = {"photo_url": None, "photo_sha256": None, "witness_reading": None, "witness_status": "none",
                "needs_review": False, "seal_hash": None, "prev_hash": None}
DOWNTIME_SCHEMA = """CREATE TABLE IF NOT EXISTS downtime (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    station_id TEXT NOT NULL,
    machine TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK (minutes BETWEEN 1 AND 1440),
    reason_code TEXT NOT NULL CHECK (reason_code IN
        ('mould_change', 'breakdown', 'no_material', 'power_cut', 'cleaning', 'no_operator', 'quality_hold', 'other')),
    transcript TEXT NOT NULL,
    source TEXT NOT NULL,
    seal_hash TEXT,
    prev_hash TEXT
)"""
EVENTS_SCHEMA = """CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    station_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    first_try INTEGER NOT NULL,
    engine TEXT NOT NULL,
    lang TEXT NOT NULL
)"""

REVIEWS_SCHEMA = """CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    row_id INTEGER NOT NULL UNIQUE REFERENCES rows(id),
    decision TEXT NOT NULL CHECK (decision IN ('accept_spoken', 'accept_dial', 'reject')),
    temperature_c INTEGER,
    note TEXT CHECK (length(note) <= 200),
    reviewer TEXT NOT NULL CHECK (length(reviewer) BETWEEN 1 AND 60),
    created_at TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    seal_hash TEXT NOT NULL,
    CHECK ((decision = 'reject' AND temperature_c IS NULL) OR
           (decision != 'reject' AND temperature_c IS NOT NULL))
)"""
REVIEW_COLUMNS = ("row_id", "decision", "temperature_c", "note", "reviewer", "created_at", "prev_hash", "seal_hash")


def _row_values(station: dict, fields: dict, created_at: datetime) -> dict:
    return {**ROW_DEFAULTS, "created_at": iso(created_at), "station_id": station["id"],
            "station_name": station["name"], "operator": station["operator"], **fields,
            "seal_hash": None, "prev_hash": None,
            "needs_review": fields.get("witness_status") in ("mismatch", "unreadable"),
            **flags(station, fields["temperature_c"], fields["rejects"])}


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def flags(station: dict, temperature_c: int, rejects: int) -> dict:
    """Always computed here from the station limits; a client never sets them."""
    lim = station["limits"]
    return {"temp_out_of_limit": not lim["temperature_c"]["min"] <= temperature_c <= lim["temperature_c"]["max"],
            "rejects_over_limit": rejects > lim["rejects"]["max"]}


DOWNTIME_COLUMNS = ("created_at", "station_id", "machine", "minutes", "reason_code",
                    "transcript", "source", "prev_hash", "seal_hash")


def _insert_values(station, fields, created_at, table):
    if table == "rows":
        values = _row_values(station, fields, created_at)
        columns = COLUMNS
    elif table == "downtime":
        values = {**fields, "created_at": iso(created_at)}
        columns = DOWNTIME_COLUMNS
    else:
        raise ValueError("Unsupported observation table")
    return values, columns


def _insert(conn: sqlite3.Connection, station: dict | None, fields: dict, created_at: datetime,
            *, table: str = "rows", factory_id: str = DEFAULT_FACTORY) -> int:
    row, columns = _insert_values(station, fields, created_at, table)
    row["factory_id"] = factory_id  # picks the chain; the older tables do not hash it
    row["prev_hash"], row["seal_hash"] = seal.stamp(conn, table, row)
    columns = (*columns, "factory_id")
    cur = conn.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                       [row[c] for c in columns])
    return cur.lastrowid


REVIEW_SEAL_TABLES = (("entry_reviews", "1 = 1"), ("dial_examples", "entry_id IS NOT NULL"))


def _seal_old_entry_reviews(conn, postgres: bool) -> None:
    """One-time migration for a database made before entry reviews were chained: add the two hash columns, then
    chain the decisions already stored, oldest first, at the end of their factory's chain. Runs only when a column
    had to be added (a new table already has them), inside the caller's write lock. If a factory's chain is already
    broken the stamp refuses, and that review is left unsealed so /api/seal/verify reports it."""
    mark = "%s" if postgres else "?"
    migrated = []
    for table, where in REVIEW_SEAL_TABLES:  # every column first: the stamp reads both tables
        if postgres:
            if conn.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
                            "AND table_name = %s AND column_name = 'seal_hash'", (table,)).fetchone():
                continue
            for name in ("prev_hash", "seal_hash"):
                conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} TEXT")
        else:
            have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            if "seal_hash" in have and "prev_hash" in have:
                continue
            for name in ("prev_hash", "seal_hash"):
                if name not in have:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} TEXT")
        migrated.append((table, where))
    for table, where in migrated:
        last_id = 0
        while True:  # one row at a time, so a stamp sees the previous one
            row = conn.execute(f"SELECT * FROM {table} WHERE {where} AND id > {mark} ORDER BY id LIMIT 1",
                               (last_id,)).fetchone()
            if not row:
                break
            values = dict(row)
            last_id = values["id"]
            try:
                values["prev_hash"], values["seal_hash"] = seal.stamp(conn, table, values)
            except ValueError:
                continue
            conn.execute(f"UPDATE {table} SET prev_hash = {mark}, seal_hash = {mark} WHERE id = {mark}",
                         (values["prev_hash"], values["seal_hash"], values["id"]))


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.data_dir() / "bolo.db", isolation_level=None)  # autocommit outside BEGIN
    conn.row_factory = sqlite3.Row
    # Take the write lock before the empty check, so two first requests cannot both seed.
    conn.execute("BEGIN IMMEDIATE")
    conn.execute(SCHEMA)
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(rows)")}
    for name, definition in ROW_ADDITIONS.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE rows ADD COLUMN {name} {definition}")
    conn.execute(DOWNTIME_SCHEMA)
    conn.execute(REVIEWS_SCHEMA)
    conn.execute(EVENTS_SCHEMA)
    for ddl in register_schema.ENTRY_TABLES:
        conn.execute(ddl)
    for ddl in accuracy_schema.ACCURACY_TABLES:
        conn.execute(ddl)
    for table in FACTORY_TABLES:
        if "factory_id" not in {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN factory_id {FACTORY_COLUMN}")
    _seal_old_entry_reviews(conn, False)
    for ddl in register_schema.INDEXES:
        conn.execute(ddl)
    for ddl in accuracy_schema.ACCURACY_INDEXES:
        conn.execute(ddl)
    if conn.execute("SELECT COUNT(*) FROM rows").fetchone()[0] == 0:
        for created_at, fields in seed.seed_rows(now() - timedelta(hours=3)):
            _insert(conn, config.STATION, fields, created_at)
    conn.execute("COMMIT")
    return conn


PG_SCHEMA = """CREATE TABLE IF NOT EXISTS rows (
    id BIGSERIAL PRIMARY KEY,
    created_at TEXT NOT NULL,
    station_id TEXT NOT NULL,
    station_name TEXT NOT NULL,
    operator TEXT NOT NULL,
    batch_no INTEGER NOT NULL,
    machine TEXT NOT NULL,
    temperature_c INTEGER NOT NULL,
    rejects INTEGER NOT NULL,
    temp_out_of_limit BOOLEAN NOT NULL,
    rejects_over_limit BOOLEAN NOT NULL,
    transcript TEXT NOT NULL,
    source TEXT NOT NULL,
    audio_url TEXT
)"""
_pg_ready = False
_pg_init_lock = Lock()
PG_SEED_LOCK = 4242  # advisory lock id: one transaction at a time creates and seeds the table


def _pg_url() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


def _pg_insert(conn, station: dict | None, fields: dict, created_at: datetime, *, table: str = "rows",
               factory_id: str = DEFAULT_FACTORY) -> dict:
    row, columns = _insert_values(station, fields, created_at, table)
    # Serializes chain advancement across both observation tables, including seeds.
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (PG_SEED_LOCK,))
    row["factory_id"] = factory_id
    row["prev_hash"], row["seal_hash"] = seal.stamp(conn, table, row)
    columns = (*columns, "factory_id")
    return conn.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))}) RETURNING *",
                        [row[c] for c in columns]).fetchone()


def _pg(work):
    """Initialize once per process, then run work in one Postgres transaction."""
    import psycopg
    from psycopg.rows import dict_row

    global _pg_ready
    with psycopg.connect(_pg_url(), row_factory=dict_row, connect_timeout=10) as conn:
        if not _pg_ready:
            with _pg_init_lock:
                if not _pg_ready:
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (PG_SEED_LOCK,))
                    conn.execute(PG_SCHEMA)
                    for name, definition in ROW_ADDITIONS.items():
                        if name == "needs_review":
                            definition = "BOOLEAN NOT NULL DEFAULT FALSE"
                        conn.execute(f"ALTER TABLE rows ADD COLUMN IF NOT EXISTS {name} {definition}")
                    conn.execute(DOWNTIME_SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"))
                    conn.execute(REVIEWS_SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
                                 .replace("row_id INTEGER", "row_id BIGINT"))
                    conn.execute(EVENTS_SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
                                 .replace("first_try INTEGER", "first_try BOOLEAN"))
                    for ddl in register_schema.ENTRY_TABLES:
                        conn.execute(ddl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"))
                    for ddl in accuracy_schema.ACCURACY_TABLES:
                        conn.execute(ddl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"))
                    for table in FACTORY_TABLES:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS factory_id {FACTORY_COLUMN}")
                    _seal_old_entry_reviews(conn, True)
                    for ddl in register_schema.INDEXES:
                        conn.execute(ddl)
                    for ddl in accuracy_schema.ACCURACY_INDEXES:
                        conn.execute(ddl)
                    if conn.execute("SELECT COUNT(*) AS n FROM rows").fetchone()["n"] == 0:
                        for created_at, fields in seed.seed_rows(now() - timedelta(hours=3)):
                            _pg_insert(conn, config.STATION, fields, created_at)
                    conn.commit()
                    _pg_ready = True  # only after migration and seed commit succeeds
        return work(conn)


def add_row(station: dict, fields: dict, *, witness: WitnessResult | None = None,
            photo_url: str | None = None, photo_sha256: str | None = None,
            factory_id: str = DEFAULT_FACTORY, idempotency_key: str | None = None, render=None) -> dict:
    """Insert validated fields with server-owned witness and photo metadata.

    With an idempotency key the answer `render(row)` returns is stored in the same transaction; a second call with
    the key raises idempotency.Replay (the first answer) and saves nothing."""
    fields = {**fields, **ROW_DEFAULTS, "photo_url": photo_url, "photo_sha256": photo_sha256,
              "witness_reading": witness.reading if witness else None,
              "witness_status": witness.status if witness else "none"}

    def remember(conn, row):
        if idempotency_key:
            idempotency.remember(conn, factory_id, "rows", idempotency_key, 201,
                                 render(row) if render else row, iso(now()))

    if _pg_url():
        def work(conn):
            if idempotency_key:
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (PG_SEED_LOCK,))
                idempotency.check(conn, factory_id, "rows", idempotency_key)
            row = dict(_pg_insert(conn, station, fields, now(), factory_id=factory_id))
            remember(conn, row)
            return row
        return _pg(work)
    with closing(_connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if idempotency_key:
            idempotency.check(conn, factory_id, "rows", idempotency_key)
        row_id = _insert(conn, station, fields, now(), factory_id=factory_id)
        row = dict(conn.execute("SELECT * FROM rows WHERE id = ?", (row_id,)).fetchone())
        remember(conn, row)
        return row


def add_downtime(data: DowntimeIn, factory_id: str = DEFAULT_FACTORY) -> dict:
    """Insert validated downtime through the same transactional seal hook as rows."""
    fields = data.model_dump()
    if _pg_url():
        return dict(_pg(lambda conn: _pg_insert(conn, None, fields, now(), table="downtime", factory_id=factory_id)))
    with closing(_connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        row_id = _insert(conn, None, fields, now(), table="downtime", factory_id=factory_id)
        return dict(conn.execute("SELECT * FROM downtime WHERE id = ?", (row_id,)).fetchone())


def list_rows(after_id: int, limit: int, factory_id: str = DEFAULT_FACTORY) -> list[dict]:
    """Rows with id > after_id, newest first."""
    if _pg_url():
        return _pg(lambda conn: [dict(r) for r in conn.execute(
            "SELECT * FROM rows WHERE factory_id = %s AND id > %s ORDER BY id DESC LIMIT %s", (factory_id, after_id, limit))])
    with closing(_connect()) as conn:
        cur = conn.execute("SELECT * FROM rows WHERE factory_id = ? AND id > ? ORDER BY id DESC LIMIT ?",
                           (factory_id, after_id, limit))
        return [dict(r) for r in cur]


MAX_ROWS = 5000  # The demo's data dir is memory-backed; stop growing before it threatens the instance.


def table_full(table: str) -> bool:
    if table not in ("rows", "downtime", "events", "reviews"):
        raise ValueError(table)
    return query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"] >= MAX_ROWS


def rows_full() -> bool:
    return table_full("rows")


def query(sql: str, params: tuple = ()) -> list[dict]:
    """Execute parameterized SQL using ? placeholders on either database.

    Schema initialization, migration, seeding and backend differences stay here.
    Callers supply application-owned SQL; never interpolate user input into it.
    """
    if _pg_url():
        def work(conn):
            cur = conn.execute(sql.replace("?", "%s"), params)
            return [dict(r) for r in cur.fetchall()] if cur.description else []
        return _pg(work)
    with closing(_connect()) as conn:
        cur = conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()] if cur.description else []


class Tx:
    """One write transaction. `execute` takes ? placeholders on either database and returns rows as dicts;
    `conn` is the raw connection for code (the seal) that needs it."""

    def __init__(self, conn, postgres: bool):
        self.conn, self.postgres = conn, postgres

    def execute(self, sql: str, params=()) -> list[dict]:
        cur = self.conn.execute(sql.replace("?", "%s") if self.postgres else sql, tuple(params))
        return [dict(r) for r in cur.fetchall()] if cur.description else []


def transaction(work):
    """Run work(Tx) as the only writer: the same lock rows, downtime and reviews take, so seal links never fork.
    Commits when work returns, rolls back when it raises."""
    if _pg_url():
        def run(conn):
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (PG_SEED_LOCK,))
            return work(Tx(conn, True))
        return _pg(run)
    with closing(_connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        return work(Tx(conn, False))
