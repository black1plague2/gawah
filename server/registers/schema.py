"""Table definitions for the register engine, written for SQLite. server/store/db.py creates them on both databases
(for Postgres it swaps INTEGER PRIMARY KEY AUTOINCREMENT for BIGSERIAL PRIMARY KEY)."""

REGISTERS = """CREATE TABLE IF NOT EXISTS registers (
    factory_id TEXT NOT NULL,
    id TEXT NOT NULL,
    version INTEGER NOT NULL,
    name_en TEXT NOT NULL,
    name_hi TEXT NOT NULL,
    template_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (factory_id, id, version)
)"""

STATIONS = """CREATE TABLE IF NOT EXISTS stations (
    factory_id TEXT NOT NULL,
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    name_hi TEXT NOT NULL,
    machines_json TEXT NOT NULL,
    register_ids_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (factory_id, id)
)"""

ENTRIES = """CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    factory_id TEXT NOT NULL,
    register_id TEXT NOT NULL,
    register_version INTEGER NOT NULL,
    station_id TEXT NOT NULL,
    worker_id TEXT,
    values_json TEXT NOT NULL,
    flags_json TEXT NOT NULL,
    witness_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('saved', 'needs_review')),
    source TEXT NOT NULL CHECK (source IN ('voice', 'typed', 'manual', 'offline')),
    transcript TEXT NOT NULL,
    idempotency_key TEXT,
    client_created_at TEXT,
    created_at TEXT NOT NULL,
    prev_hash TEXT,
    seal_hash TEXT
)"""

# The key is unique inside one factory and one endpoint. The stored response is what a repeat request gets back.
IDEMPOTENCY = """CREATE TABLE IF NOT EXISTS idempotency (
    factory_id TEXT NOT NULL,
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (factory_id, scope, key)
)"""

INDEXES = (
    "CREATE INDEX IF NOT EXISTS entries_by_factory ON entries (factory_id, register_id, created_at)",
    "CREATE INDEX IF NOT EXISTS entries_by_station ON entries (factory_id, station_id, created_at)",
)

# Every column but id, in a fixed order. The seal hashes all of them except the two hash columns. `values_json` is
# canonical JSON (sorted keys, no spaces), so the same entry always hashes the same on both databases.
ENTRY_COLUMNS = ("factory_id", "register_id", "register_version", "station_id", "worker_id", "values_json",
                 "flags_json", "witness_json", "status", "source", "transcript", "idempotency_key",
                 "client_created_at", "created_at", "prev_hash", "seal_hash")
# A supervisor's decision on an entry that needed review but has no dial photo (a range rule fired).
ENTRY_REVIEWS = """CREATE TABLE IF NOT EXISTS entry_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    factory_id TEXT NOT NULL,
    entry_id INTEGER NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('accept_spoken', 'accept_dial', 'approve', 'reject')),
    note TEXT CHECK (length(note) <= 200),
    reviewer TEXT NOT NULL CHECK (length(reviewer) BETWEEN 1 AND 60),
    created_at TEXT NOT NULL,
    prev_hash TEXT,
    seal_hash TEXT,
    UNIQUE (factory_id, entry_id)
)"""
# Hashed in the seal chain (kind "entry_review"). Older databases get the two hash columns added and filled in by db.py.
ENTRY_REVIEW_COLUMNS = ("factory_id", "entry_id", "decision", "note", "reviewer", "created_at", "prev_hash", "seal_hash")

ENTRY_TABLES = (REGISTERS, STATIONS, ENTRIES, IDEMPOTENCY, ENTRY_REVIEWS)
