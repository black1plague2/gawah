Implemented and committed as `5a3bb93` on `gawah/review`. Working tree clean; nothing pushed or merged.

Reviews now append sealed decisions, preserve original records, clear dashboard items, and appear in the audit register. Savings remain unchanged.

- **Tests before:** 1,138 passed, 17 skipped.
- **Final output:** `1166 passed, 18 skipped in 39.42s`
- **Verified:** local HTTP flow for all decisions, tamper detection, concurrent writes, simulated UI interactions, JS syntax, and whitespace checks.
- **Source checked:** existing store/seal implementation and ADR-0004. No Gemini/ADK changes.
- **Remaining risks:** Postgres integration, rendered/mobile/print checks, and live URL verification remain pending. Browser host was unavailable. No implementation questions remain.

Changed 17 files: store `db.py`, `seal.py`, new `reviews.py`; three API adapters; four test files; dashboard/audit HTML and JS; and `GLOSSARY.md`, `HANDOFF.md`, `WORK_LOG.md`.