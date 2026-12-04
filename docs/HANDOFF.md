# Gawah handoff

## Live state

L0 has built the foundation on `gawah/l0`, created from `gawah/plan` in the main checkout. The branch tip is the L0 handoff commit; the lead must audit it before creating the other lane worktrees. Local verification evidence is recorded below.

Live conversation, photo witness, downtime, sealing, savings and the new UI are later-lane work. Their contracts may exist before their implementations; a contract or stub is not a shipped feature. Keep browser speech and typed input usable throughout integration. There is no supervisor approve/reject endpoint in the foundation: L4 should display a read-only review queue unless an audited endpoint has since landed.

## Lane status

| Lane | Status | Branch / start point | Required result |
|---|---|---|---|
| L0 Foundation | L0FIX complete; awaiting lead re-audit | `gawah/l0` from `gawah/plan` | Frozen contracts/schema, clean base, green suite and typed flow |
| L1 Live core | Implemented locally; awaiting live URL and integrator checks | `gawah/l1`, `../gawah-wt/l1` | Guarded Live conversation and browser audio engine |
| L2 Witness | Blocked by audited L0 | `gawah/l2`, `../gawah-wt/l2` | Tested photo upload, reading and review hand-off |
| L3 Store | In progress; CSV fixture needs coordination | `gawah/l3`, `../gawah-wt/l3` | Downtime, atomic seal, Pareto and savings |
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

- L1 uses `GAWAH_LIVE_LOCATION` (default `us-central1`) only for the ADK Gemini Live client; the shared `GOOGLE_CLOUD_LOCATION` / `GAWAH_GEMINI_LOCATION` continue to serve other Gemini calls. The probe found `gemini-3.8-live` and fallback `gemini-live-2.5-flash-native-audio` reachable in `us-central1`, not `global`; `gemini-4-live` was unavailable in both locations tested. Select the fallback explicitly with `GAWAH_LIVE_MODEL`.
- L1 presents the parser's exact `say.text` in the draft and requests a separate spoken read-back after the tool response. The server confirms and saves from a current displayed draft only after a recognized finished input transcription or Haan tap; model-issued confirmation/save calls are refused. Machine suggestions need a separate read-back and Haan. Spoken confirmation depends on Live producing a finished input transcript; validate it on the real endpoint and factory audio. The tool arguments still depend on the model faithfully passing the worker's words to the parser.
- L1 configures ADK tools as `NON_BLOCKING` with `WHEN_IDLE` scheduling. Installed source and offline declaration checks support those fields; the actual provider behavior and whether the follow-up turn produces speech remain unverified. `tools/live_smoke.py --help` documents the manual ADC and ffmpeg check; it sends no confirmation. Integrate the app mount and operator hooks with L2/L3 and preserve them in L4.

- L3 mounts its downtime, savings and seal routers in `server/main.py`, and updates the two seal-null assertions in `tests/test_foundation.py`; these shared edits were explicitly authorized. The CSV test in `tests/test_export.py` also assumes null hashes and needs an integrator-approved update.
- L1 must connect downtime voice handling to `server.domain.parser.downtime.parse(text, station, draft=None, expect=None, lang="hi")`; L3's direct HTTP route accepts a validated `DowntimeIn`. L4 should preserve the short hashes and global chain verification footer in `web/audit/audit.js`.
- Savings projects observed downtime across the requested period to station working days, unless overridden. The frozen events schema has no duration, and rows lack an output denominator, so record duration and loss percentage remain assumptions; response headers disclose observed rejects and provenance. Bakery and moulding station defaults reproduce Rs 27,560 and Rs 88,053.33.
- Seal verification uses stored photo digests, not the photo file bytes at verification time; L2 must ensure the digest matches saved bytes. Legacy unsealed rows are reported as broken; no trusted external chain anchor exists, so tail deletion or full-chain rewriting is undetectable. ID values are assigned after stamping and are not hashed.
- L2 exposes `check_dial_for_session(session_state)` for L1 to wire in; L2 does not edit L1 tools. HTTP witness upload is independently testable before Live integration.
- L0FIX removes witness, photo and review fields from `RowIn`. L2 calls `db.add_row(station, fields, witness=WitnessResult(...), photo_url=..., photo_sha256=...)`; metadata in `fields` is ignored. Review is derived only from the server witness status (mismatch or unreadable). The digest must cover stored photo bytes.
- L0FIX supplies `seal.stamp(conn, table, values) -> (prev_hash, seal_hash)` inside every seed, record and downtime insert transaction. L3 implements stamping in `server/store/seal.py` only; use `db.add_downtime(DowntimeIn(...))` for downtime writes. `table` is `rows` or `downtime`; SQLite holds its write lock and Postgres the common advisory transaction lock. Verification distinguishes overlapping IDs with `broken_kind`. Mounting routes remains integrator work.
- L0FIX provides station `savings_defaults` matching `SavingsInputs` and `savings_assumptions` explaining source quantities. Bakery output is 2000 x 26 x Rs 60 = Rs 3,120,000; moulding output is 10 x 20 x 26 x Rs 1500 = Rs 7,800,000, downtime 416 h, scrap share avoided 0.2 (one percentage point of 5%). Moulding logging shifts, times, rates and supervisor inputs explicitly reuse bakery assumptions. Formula totals are Rs 27,560 and Rs 88,053.33; research approximate totals are not exact fixtures.
- L3's minimal audit hash/footer edit and all shared route mounting must be integrated before L4 restyles. L4 preserves Live and witness IDs and logic.
- L5 can score production records before L3 lands; downtime scoring is an integration extension after the downtime parser is available. Real-network measurements are separate from offline unit tests.

## L0FIX verification (4 Dec 2026)

- Based on `899827c` on `gawah/l0`. Closed client-authored witness metadata; added read-only photo digest migration and seal break kind; wired atomic stamping for seeds, records and downtime with a null stub for L3.
- Postgres initialization runs once per process under a thread lock and marks ready only after migration/seed commit. Tests reset `_pg_ready` when destroying their schema. Failed initialization retries. The configured database is assumed stable for the process lifetime.
- Compose mounts the gcloud directory read-only with a default and permits startup without ADC. README documents `%APPDATA%\gcloud` and the location override; `.env.example` sets the supplied project and `global` location. Removed the Vercel storage branch and events query wrapper; CSV includes witness/review/photo/seal fields.
- Baseline: **864 passed, 17 skipped in 41.80s**. Final: **869 passed, 17 skipped in 13.92s** (`.venv\Scripts\python -m pytest -q`); `pip check` reported no broken requirements and `git diff --check` passed. A real local Uvicorn HTTP smoke verified startup without ADC, `/operator`, `/dashboard`, `/audit`, typed parse -> haan -> save -> list -> CSV; forged witness/photo/review fields were ignored. Installed genai `_api_client.py` was checked for Vertex flag, project/location defaults and enterprise-variable precedence; `google/auth/_default.py` documents the ADC function shape. No Google calls, credential files or local environment files were opened. Model defaults are unchanged and model access remains unverified.
- Real Postgres, Docker (CLI unavailable), real Gemini/ADC and live URL verification remain skipped release checks. Seal hashes remain null until L3; there is no implemented seal verification yet.
