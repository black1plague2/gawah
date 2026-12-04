# L0FIX: audit fixes on the foundation (gpt-6.1-sol, medium)

Work in the main checkout on branch `gawah/l0` and commit on top of 899827c. The lead audit found these. Do all of them, test-first where it is logic.

1. **A client must not be able to mark its own witness check.**
   - Remove `witness_status`, `witness_reading`, `photo_url` and `needs_review` from `RowIn`. Keep them in `Row`.
   - `db.add_row` gains a keyword `witness: WitnessResult | None = None` plus `photo_url: str | None = None` and `photo_sha256: str | None = None`, passed only by server code (L2 will call it from the stored photo result).
   - `needs_review` is computed on the server: true when `witness.status` is `mismatch` or `unreadable`.
   - Rewrite `tests/test_foundation.py:83-93` to prove that a client posting those fields cannot set them.
2. **Seal contract.**
   - Add a server-set `photo_sha256 TEXT` column to rows (in `Row` only, read-only), with an additive migration.
   - Add `broken_kind: Literal["row","downtime"] | None` to `SealVerify`.
   - Fix ADR 0004 so the text matches the schema.
3. **Seal hook.** Inside `_insert` and `_pg_insert` (rows and downtime, and the seed path) call `seal.stamp(conn, table, values) -> (prev_hash, seal_hash)` in the same transaction. Give it a stub in `server/store/seal.py` that returns `(None, None)`. L3 will only edit `seal.py`.
4. **Postgres migration once per process.** Add a module-level `_pg_ready` flag so the ALTER statements run only on the first connection.
5. **docker-compose.** Mount the gcloud folder read-only with a default (`${GAWAH_GCLOUD_DIR:-${HOME}/.config/gcloud}:/root/.config/gcloud:ro`) so the app starts without ADC. Document the Windows path (`%APPDATA%\gcloud`) in the README.
6. `.env.example`: set `GOOGLE_CLOUD_PROJECT=project-87422f42-5bfb-4827-875` and `GOOGLE_CLOUD_LOCATION=global`.
7. Small cleanups:
   - Inline `events._query` into `db.query`.
   - Delete the dead Vercel branch in `config.py`, and document the location override.
   - Add the witness, review and seal columns to the CSV export.
8. **stations.json savings defaults** (L3 needs them). For `oven-line`, use the bakery inputs from docs/research/market.md: 2000 kg/day, 26 days, Rs 60/kg, 1.8% loss, 25% avoided, 6 operators × 2 shifts, 21 to 5 minutes, Rs 100/hour, supervisor 1 h/day at Rs 200. For `moulding-line`, use the moulding inputs: 10 machines × 20 h × 26 days, Rs 1500/hour part value, 5% scrap with 1 point cut at cost factor 0.6, 8% downtime with 10% recovered at Rs 600/hour, and 8 operators.

Done when: the suite is green, and HANDOFF and WORK_LOG are updated. Commit message: plain English.
