# Seal observations with a hash chain

The register needs detectable tampering, rather than a distributed consensus system. A single hash chain covers records and downtime, includes the photo digest, and is advanced in the insert transaction; it is simpler to operate than a blockchain, but verification alone cannot establish the truth of an observation or detect an attacker rewriting the entire chain without an external trusted anchor.


Both `rows` and `downtime` store `prev_hash` and `seal_hash`. Only `rows` stores `photo_sha256` (nullable TEXT), the server-computed SHA-256 digest of the stored photo bytes; photo URLs alone do not bind image contents. These columns are additive migrations. Clients cannot supply witness results, review state, photo metadata or seals through `RowIn`.

All observation inserts, including seeds, call `seal.stamp(conn, table, values)` inside the insert transaction, returning `(prev_hash, seal_hash)`. SQLite takes a write lock and Postgres takes the shared advisory transaction lock before stamping. L0 supplies a null-returning stub; L3 implements the chain in `seal.py`. Verification returns `ok`, `checked`, `broken_at` and `broken_kind` (`row` or `downtime`, or null when no break is identified), since IDs can overlap between the two tables.
