"""SQLite/Postgres table definitions for the accuracy loop.

db.py executes these on both SQLite and Postgres (swapping AUTOINCREMENT for BIGSERIAL on Postgres).
"""

CORRECTION_LOGS = """CREATE TABLE IF NOT EXISTS correction_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    factory_id TEXT NOT NULL,
    entry_id INTEGER,
    row_id INTEGER,
    register_id TEXT NOT NULL,
    template_version INTEGER NOT NULL DEFAULT 1,
    prompt_version TEXT NOT NULL DEFAULT '',
    station_id TEXT NOT NULL,
    worker_id TEXT,
    machine TEXT,
    transcript TEXT NOT NULL DEFAULT '',
    proposed_values_json TEXT NOT NULL,
    final_values_json TEXT NOT NULL,
    changed_fields_json TEXT NOT NULL,
    first_try INTEGER NOT NULL DEFAULT 0,
    nahi_count INTEGER NOT NULL DEFAULT 0,
    discarded INTEGER NOT NULL DEFAULT 0,
    review_choice TEXT,
    duration_s REAL,
    audio_path TEXT,
    created_at TEXT NOT NULL
)"""

ACCURACY_CONSENT = """CREATE TABLE IF NOT EXISTS accuracy_consent (
    factory_id TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 0,
    retention_days INTEGER NOT NULL DEFAULT 30,
    agreed_by TEXT NOT NULL DEFAULT '',
    agreed_at TEXT,
    updated_at TEXT NOT NULL
)"""

ACCURACY_AUDIO = """CREATE TABLE IF NOT EXISTS accuracy_audio (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    factory_id TEXT NOT NULL,
    log_id INTEGER,
    entry_id INTEGER,
    row_id INTEGER,
    station_id TEXT NOT NULL DEFAULT '',
    register_id TEXT NOT NULL DEFAULT '',
    transcript TEXT NOT NULL DEFAULT '',
    file_path TEXT NOT NULL,
    mime_type TEXT NOT NULL DEFAULT 'audio/wav',
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
)"""

LEARNED_PHRASES = """CREATE TABLE IF NOT EXISTS learned_phrases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    factory_id TEXT NOT NULL,
    register_id TEXT NOT NULL,
    field_key TEXT NOT NULL,
    phrase TEXT NOT NULL,
    target_value TEXT NOT NULL,
    occurrences INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'candidate' CHECK (status IN ('candidate', 'suggested', 'approved', 'rejected')),
    reviewed_by TEXT,
    reviewed_at TEXT,
    applied_version INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (factory_id, register_id, field_key, phrase, target_value)
)"""

FACTORY_ALIASES = """CREATE TABLE IF NOT EXISTS factory_aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    factory_id TEXT NOT NULL,
    register_id TEXT NOT NULL,
    field_key TEXT NOT NULL,
    choice_value TEXT NOT NULL DEFAULT '',
    phrase TEXT NOT NULL,
    approved_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (factory_id, register_id, field_key, choice_value, phrase)
)"""

DIAL_KNOWLEDGE = """CREATE TABLE IF NOT EXISTS dial_knowledge (
    factory_id TEXT NOT NULL,
    register_id TEXT NOT NULL,
    field_key TEXT NOT NULL,
    gauge_min REAL,
    gauge_max REAL,
    unit TEXT NOT NULL DEFAULT '',
    reference_photo_path TEXT,
    reference_mime TEXT,
    reference_reading INTEGER,
    notes TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (factory_id, register_id, field_key)
)"""

DIAL_EXAMPLES = """CREATE TABLE IF NOT EXISTS dial_examples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    factory_id TEXT NOT NULL,
    register_id TEXT NOT NULL,
    field_key TEXT NOT NULL,
    station_id TEXT NOT NULL,
    machine TEXT NOT NULL DEFAULT '',
    entry_id INTEGER,
    row_id INTEGER,
    spoken_value INTEGER,
    dial_reading INTEGER,
    witness_status TEXT NOT NULL,
    decision TEXT NOT NULL,
    labelled_reading INTEGER,
    photo_url TEXT,
    photo_sha256 TEXT,
    reviewer TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    prev_hash TEXT,
    seal_hash TEXT
)"""
# Only examples tied to a register entry (entry_id set) are sealed (kind "dial_review"); examples of legacy rows are
# already covered by the sealed `reviews` row.
DIAL_REVIEW_COLUMNS = ("factory_id", "register_id", "field_key", "station_id", "machine", "entry_id", "row_id",
                       "spoken_value", "dial_reading", "witness_status", "decision", "labelled_reading",
                       "photo_url", "photo_sha256", "reviewer", "created_at", "prev_hash", "seal_hash")

ACCURACY_TABLES = (
    CORRECTION_LOGS,
    ACCURACY_CONSENT,
    ACCURACY_AUDIO,
    LEARNED_PHRASES,
    FACTORY_ALIASES,
    DIAL_KNOWLEDGE,
    DIAL_EXAMPLES,
)

ACCURACY_INDEXES = (
    "CREATE INDEX IF NOT EXISTS correction_logs_by_factory ON correction_logs (factory_id, created_at)",
    "CREATE INDEX IF NOT EXISTS correction_logs_by_entry ON correction_logs (factory_id, entry_id)",
    "CREATE INDEX IF NOT EXISTS correction_logs_by_row ON correction_logs (factory_id, row_id)",
    "CREATE INDEX IF NOT EXISTS accuracy_audio_by_factory ON accuracy_audio (factory_id, expires_at)",
    "CREATE INDEX IF NOT EXISTS learned_phrases_by_factory ON learned_phrases (factory_id, status)",
    "CREATE INDEX IF NOT EXISTS factory_aliases_by_factory ON factory_aliases (factory_id, register_id)",
    "CREATE INDEX IF NOT EXISTS dial_examples_by_factory ON dial_examples (factory_id, register_id, field_key)",
)
