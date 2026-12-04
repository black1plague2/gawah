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
