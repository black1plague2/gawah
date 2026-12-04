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

## 2026-12-04 — PARSERFIX

- Added Hindi half-hundred/thousand modifiers, measured spelling variants and pack-driven phonetic English numbers; reject unknown hundred tails before degree rather than accepting a partial temperature.
- Reproduced each reported defect with failing public-parser tests before fixing it; baseline 869 passed, 17 skipped; final 941 passed, 17 skipped in 10.19s.
- Rescored cached transcripts offline: quiet script 22/22, Devanagari/Roman 18/22; noisy transcripts remain 11/12. Quiet r02/r15/r20/r22 pass in all forms; no cache files or Google clients used.
- Local HTTP adapter follow-up/read-back/haan/save passed with temporary SQLite and mocked Live readiness; parser, pack-loader and CLDR source consistency verified. No contracts, routes, generated tables or Marathi pack changed.
- Real Postgres, Gemini/ADC, browser audio and live URL remain unchecked; accepted measured एटी spelling and retained safe follow-ups for transcription errors. See HANDOFF for details.

## 2026-12-04 — PARSERFIX revalidation

- Found the completed lane implementation at `3c2a87f`; reviewed the parser, Hindi pack and public-interface regression tests against the brief. No code changes needed.
- Fresh full suite: 941 passed, 17 skipped in 99.73s; cached bench reconfirmed quiet script 22/22 and both transcript scripts 18/22, including all requested records.
- Local HTTP temperature question -> corrected 175 -> read-back -> haan -> save passed with temporary SQLite and mocked Live readiness. Updated lane status; external release checks remain open.
