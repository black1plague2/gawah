# Work log

## 2026-12-04 — L0 foundation

- Created the domain glossary, five architecture decisions and coding-agent rules from the approved foundation brief.
- Added L1–L5 acceptance tickets with blocking edges and shared-file integration responsibilities.
- Recorded ADC-only authentication and verification limits; source/documentation evidence is recorded in HANDOFF.
- Documentation work did not claim live model checks; final local verification follows.

- Built the Python 3.12 venv and pinned ADK 2.16.0, genai 3.7.0, compatible FastAPI/Starlette; split runtime and dev dependencies.
- Renamed the app, removed retired speech/marketing code, moved domain/store/API modules, and kept browser/typed entry working.
- Froze witness/downtime/savings/seal and WebSocket contracts; added migrations, reason aliases, cached ADC readiness and server-enforced review flags.
- Full suite: 864 passed, 17 skipped in 12.90s; original-plan baseline: 883 passed, 2 Windows newline failures, 17 skipped. Fixed deterministic LF generation.
- Verified Uvicorn startup, three app pages and typed parse/haan/save/rows over HTTP; JS syntax and pip checks passed. Await lead audit; real Postgres, Docker and Gemini remain unverified.

## 2026-12-04 ? L0FIX audit fixes

- Removed client-owned witness/photo/review inputs; server witness metadata determines review and stores the read-only photo digest through an additive migration.
- Added seal break kind and transactional stamp hooks for seeds, records and downtime; Postgres migrates once per process and retries failed initialization.
- Expanded CSV evidence, removed dead query/config branches, supplied explicit savings defaults/assumptions, and corrected Compose gcloud mounting and configuration docs.
- Baseline: 864 passed, 17 skipped; final: 869 passed, 17 skipped in 13.92s. Red/green regressions cover client forgery and transactional stamping; mocked Postgres checks cover initialization and observation hooks.
- Real local HTTP flow and startup without ADC passed; pip check and diff whitespace check passed. Verified installed genai environment defaults and google.auth.default source; real Postgres, Docker, Gemini/ADC and live URL checks remain unverified.

## 2026-12-04 — L2 witness check

- Added Vertex structured dial reading with per-station hints, comparison, validated photo upload, and server-owned witness IDs for saved records.
- Added operator camera control, supervisor review messages, six synthetic gauges and an offline-capable evaluation tool; L1 session hook and integration edges are in HANDOFF.
- Baseline: 869 passed, 17 skipped; final: 905 passed, 17 skipped in 84.07s. Mocked HTTP and simulated photo control passed; fixture dry-run and JavaScript syntax checks passed.
- Real Gemini/ADC, real Postgres, an actual phone camera and the live URL remain unverified for this branch; early hinted photo evidence is limited and the 5 C threshold needs a real-photo check.
