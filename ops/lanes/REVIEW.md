# REVIEW lane: the supervisor clears flagged records

Base: tag `gawah-release-1` (the official build). Worktree `Documents\gawah-wt\review`, branch `gawah/review`. The official deployed build must not change: work only on your branch. Claude merges it later only if every extra feature is green.

## Why

A record is flagged `needs_review` when the dial photo disagrees with the spoken temperature, or the dial was unreadable. The dashboard lists these records (`web/dashboard/dashboard.js`, the `#review` panel), but nobody can act on them, so a flag never clears. Gawah's promise is that a sealed record is never edited. A review must therefore be a **new sealed entry** that refers to the record. The record itself is never changed.

## What to build

1. **Store.** Add a `reviews` table: id, row_id (the record), decision (`accept_spoken` | `accept_dial` | `reject`), temperature_c (the value the supervisor accepts; null for reject), note (≤200 chars, optional), reviewer (free text, ≤60 chars), created_at, plus the seal columns used by rows and downtime.
   - Stamp each review into the **same** hash chain via `server/store/seal.py` `stamp()`.
   - Extend `seal.verify()` so the chain covers rows, downtime and reviews, and a tampered review is detected.
   - The SQLite and Postgres schemas both get the table. This is an approved, additive schema change; do not alter any existing table or column.
2. **Rules** (a small public module, e.g. `server/store/reviews.py`; test-first with the `tdd` skill):
   - Only a record with `needs_review` true can be reviewed. Any other record → 409.
   - One review per record. A second attempt → 409.
   - `accept_dial` needs the photo's reading (`witness_reading`); without it → 422.
   - A record counts as cleared when it has a review. The `/api/rows` output gains `review` (null, or {decision, temperature_c, reviewer, created_at, seal_hash}). The stored `needs_review` value is not changed.
3. **API.** `POST /api/rows/{id}/review` with JSON {decision, temperature_c?, note?, reviewer}, returning the sealed review. Keep the route thin.
4. **Dashboard.** Each item in the review panel gets three buttons: "Keep spoken X °C", "Use dial Y °C" (hidden when there's no reading) and "Reject", plus a short reviewer-name field.
   - After a review, the item moves to a "Cleared" state that shows the decision and short seal hash.
   - The records table's "Needs review" chip becomes "Reviewed".
   - Keep the approved v3 paper-and-ink look: use the tokens and components in `web/shared/`. Copy the existing chip and button styles; invent none.
5. **Register (audit page).** Reviews appear in the chain listing with their hash, so the verify-chain view still shows ok.
6. **Savings.** Leave the savings maths unchanged.

## Tests

- Unit tests cover the rules and seal coverage (tamper with a review row → verify fails).
- Route tests cover 200, 404, 409 and 422.
- Run the full suite green: `.venv\Scripts\python -m pytest -q`. No network.

## Out of scope

Logins and roles (the reviewer is a name field), editing a record, undoing a review, the Owner Analyst and video.

Finish with the common.md report. Note the new table in HANDOFF, and record the new term "review" in docs/GLOSSARY.md.
