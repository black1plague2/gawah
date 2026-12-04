# Gawah handoff

## Live state

L0 has built the foundation on `gawah/l0`, created from `gawah/plan` in the main checkout. The branch tip is the L0 handoff commit; the lead must audit it before creating the other lane worktrees. Local verification evidence is recorded below.

Live conversation, photo witness, downtime, sealing, savings and the new UI are later-lane work. Their contracts may exist before their implementations; a contract or stub is not a shipped feature. Keep browser speech and typed input usable throughout integration. There is no supervisor approve/reject endpoint in the foundation: L4 should display a read-only review queue unless an audited endpoint has since landed.

## Lane status

| Lane | Status | Branch / start point | Required result |
|---|---|---|---|
| L0 Foundation | Built; awaiting lead audit | `gawah/l0` from `gawah/plan` | Frozen contracts/schema, clean base, green suite and typed flow |
| L1 Live core | Blocked by audited L0 | `gawah/l1`, `../gawah-wt/l1` | Guarded Live conversation and browser audio engine |
| L2 Witness | Blocked by audited L0 | `gawah/l2`, `../gawah-wt/l2` | Tested photo upload, reading and review hand-off |
| L3 Store | Blocked by audited L0 | `gawah/l3`, `../gawah-wt/l3` | Downtime, atomic seal, Pareto and savings |
| L4 UI | Blocked by integrated L1–L3 | `gawah/l4`, `../gawah-wt/l4` | Accessible operator, dashboard and printable register |
| L5 Noise bench | Blocked by audited L0 | `gawah/l5`, `../gawah-wt/l5` | Repeatable SNR measurements and recording script |

See [lane tickets](tickets/) for acceptance checks and coordination edges. L1, L2, L3 and L5 can build independently from the audited L0 head. The integrator resolves shared app mounting, operator hook-up and store insert edits; L4 begins on their integrated result. No lane may change frozen contracts or schema without asking the integrator.

## Configuration and verification

Vertex AI with Application Default Credentials is the sole Google authentication path. Local setup uses `gcloud auth application-default login`; Cloud Run uses its service account. The common lane rule supersedes the plan's older API-key wording. Credentials and local environment files remain unopened and unlogged.

The research documents record planning claims, not proof of model availability or installed API compatibility. L0 must record actual package resolution and checks; L1, L2 and L5 must cite the installed source or official docs for every Gemini/ADK shape they use. Model defaults in a template do not certify that a live call succeeds.

L0 verification (4 Dec 2026):

- Python 3.12 fresh `.venv`; runtime/development requirements split. PyPI latest resolved as `google-adk==2.16.0` and `google-genai==3.7.0`. FastAPI `0.165.0`, Starlette `1.10.0`; `pip check`: no broken requirements. Installed ADK metadata requires FastAPI `>=0.133,<1`, Starlette `>=1.3.1,<2`, genai `>=2.34,<4`; FastAPI requires Starlette `>=1.6.0`.
- Official model references: [ADK supported Live models](https://adk.dev/live/models/) lists `gemini-3.8-live` on both platforms; [Flash model](https://aistudio.google.com/docs/models/gemini-3.8-flash) documents `gemini-3.8-flash` and structured outputs. [ADK PyPI](https://pypi.org/project/google-adk/2.16.0/) and [genai PyPI](https://pypi.org/project/google-genai/3.7.0/) corroborate pins.
- Installed `.venv/Lib/site-packages/google/genai/_api_client.py:1134-1160` accepts the requested Vertex environment flag (deprecated alias) and location/project defaults near line 1193. A conflicting `GOOGLE_GENAI_USE_ENTERPRISE` takes precedence in this SDK; later lanes must account for this if their environment sets it. No client/network call was needed to verify this source.
- ADK source entry points checked for future lanes: `google/adk/runners.py:1697` (`run_live`), `agents/run_config.py:83` (`RunConfig`), `live/live_request_queue.py:100` (`send_realtime`). L1 must still verify every API it uses; L0 does not implement Live.
- Original `gawah/plan` source, copied without environment files and tested in the fresh venv: **883 passed, 2 failed, 17 skipped**. Both failures compare generator bytes on Windows. L0 pins LF for vendored CLDR and generated tables and makes the generator write LF; upstream fixture content and recorded hashes are unchanged.
- Final full suite: **864 passed, 17 skipped in 12.90s** (`.venv\Scripts\python -m pytest -q`). ADC readiness is mocked in unit tests, including startup, success, failure, cache and location override. SQLite legacy migration, historical provenance, review enforcement and JSON protocol validation are covered.
- A real `uvicorn server.main:app` process started; `/operator`, `/dashboard`, `/audit` and health returned 200. HTTP typed parse -> haan -> save returned 201 and the saved batch appeared in `/api/rows`. Every web JS file passed `node --check`; independent focused code review found no blocking issue.
- Deleted test files: `tests/test_stt.py`, `tests/test_tts.py`, `tests/test_budget.py`. Removed retired-engine tests from limits/smoke, the language voice test and station key-term test; event/export fixtures now use Live labels. Test counts are parametrized cases, so the original suite is larger than the brief's historical 144 count.
- Row responses retain historical source strings; new `RowIn` requests enforce `Source`. Seal hashes are output-only and remain null until L3. Photo URLs accept app-local JPEG/PNG/WebP names. Savings percentages are fractions, and station `downtime_reasons` holds code, label and Hindi/Hinglish/English aliases.
- Frozen JSON protocol: client photo uses `data` (raw base64 JPEG) and optional `mime_type=image/jpeg`; `Draft` extends `ParseResponse` plus `draft_id`, `Saved` wraps `row`, `Witness` wraps `result` and `photo_url`, and `Tool` carries `name`/`result`. See `server/domain/live_protocol.py` before implementing either endpoint.
- Real Postgres (17 integration checks), Docker/Compose execution and actual Gemini/ADC access were not available/attempted. Live URL/manual checks and real floor recordings remain release work. The ignored `.data-l0-baseline` source copy remains because automatic approval review rejected its deletion as blocked by policy; Docker ignores `.data*`.


## Coordination edges

- L2 exposes `check_dial_for_session(session_state)` for L1 to wire in; L2 does not edit L1 tools. HTTP witness upload is independently testable before Live integration.
- L0 supplied server-side `needs_review` enforcement in the store write interface: mismatch and unreadable always require review, regardless of client input. L2 can reuse it without editing the shared store.
- L3 needs a public transaction interface that seals inserts atomically, including seeds, without changing the frozen schema. If L0 lacks that interface, coordinate a store edit with the integrator; do not add a parallel write path.
- L3 savings defaults need station configuration while station data is frozen with L0. Confirm the foundation defaults or request an integrator-owned change. Research worked totals omit some inputs; reconcile the explicit assumptions before asserting exact fixtures.
- L3's minimal audit hash/footer edit and all shared route mounting must be integrated before L4 restyles. L4 preserves Live and witness IDs and logic.
- L5 can score production records before L3 lands; downtime scoring is an integration extension after the downtime parser is available. Real-network measurements are separate from offline unit tests.
