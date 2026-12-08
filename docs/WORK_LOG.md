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

## 2026-12-04 — L1 Live core

- Added the ADK Live socket, parser tools, guarded server-owned confirmation, regional client and exact on-screen read-back with a best-effort spoken follow-up.
- Added push-to-talk audio capture, interruption-aware playback, Gemini Live engine selection, typed/browser fallback and an ADC manual smoke script.
- Baseline: 869 passed, 17 skipped. Full suite after L1: 921 passed, 17 skipped (see final verification output).
- The external probe confirmed Live at us-central1, but actual tool scheduling, finished speech transcription, model read-back, microphone and live URL checks remain open.
## 2026-12-04 — L3 store work

- Implemented the shared observation seal, voice-text downtime parser, downtime and Pareto APIs, savings model and print-register seal display.
- Mounted the L3 routers and updated two foundation seal assertions with explicit user authorization; Live-agent and photo integration remain cross-lane work.
- Baseline: 869 passed, 17 skipped. Latest full run: 913 passed, 1 failed, 17 skipped; the CSV fixture still expects empty seal fields. Focused L3 tests: 45 passed.
- Verified parser/store/API flow and tampering locally; real Postgres, photo-file verification, browser print rendering and live URL checks remain unverified.
## 2026-12-04 — PARSERFIX

- Added Hindi half-hundred/thousand modifiers, measured spelling variants and pack-driven phonetic English numbers; reject unknown hundred tails before degree rather than accepting a partial temperature.
- Reproduced each reported defect with failing public-parser tests before fixing it; baseline 869 passed, 17 skipped; final 941 passed, 17 skipped in 10.19s.
- Rescored cached transcripts offline: quiet script 22/22, Devanagari/Roman 18/22; noisy transcripts remain 11/12. Quiet r02/r15/r20/r22 pass in all forms; no cache files or Google clients used.
- Local HTTP adapter follow-up/read-back/haan/save passed with temporary SQLite and mocked Live readiness; parser, pack-loader and CLDR source consistency verified. No contracts, routes, generated tables or Marathi pack changed.
- Real Postgres, Gemini/ADC, browser audio and live URL remain unchecked; accepted measured एटी spelling and retained safe follow-ups for transcription errors. See HANDOFF for details.
## 2026-12-04 — L2 witness check

- Added Vertex structured dial reading with per-station hints, comparison, validated photo upload, and server-owned witness IDs for saved records.
- Added operator camera control, supervisor review messages, six synthetic gauges and an offline-capable evaluation tool; L1 session hook and integration edges are in HANDOFF.
- Baseline: 869 passed, 17 skipped; final: 905 passed, 17 skipped in 84.07s. Mocked HTTP and simulated photo control passed; fixture dry-run and JavaScript syntax checks passed.
- Real Gemini/ADC, real Postgres, an actual phone camera and the live URL remain unverified for this branch; early hinted photo evidence is limited and the 5 C threshold needs a real-photo check.

## Integration joins (4 Dec 2026)
- Witness photos are single-use: `witness_store.consume` makes an exclusive `witness/<id>.used` marker after all validation, `release` frees it if the row insert fails; a second attach returns the unknown-ID 422.
- Live `check_dial` now calls `witness.check_dial_for_session` with the server-owned `witness_id` and the current draft temperature; no ID or failed lookup gives `not_available`.
- Live `log_downtime` parses with the L3 downtime parser into a server-owned draft (`draft_kind="downtime"`); the existing trusted `answer()` -> `confirm` -> `save_record` path saves it with `db.add_downtime` only after Haan.
- Baseline 1074 passed, 17 skipped; final 1088 passed, 17 skipped. Nothing here touched Gemini, ADC or the network.
## 2026-12-04 - L5 noise bench

- Built a reproducible four-noise SNR mixer, five-clip corpus, 30-line real-voice script and recording checklist.
- Added Vertex ADC Live and Flash adapters, production-parser scoring, bounded resumable journals, report and chart; fake results are labelled pipeline checks.
- Baseline: 869 passed, 17 skipped; final: 889 passed, 17 skipped in 61.49s. Offline fake run completed 40 combinations and resumed without calls.
- Checked genai 3.7.0 source and official model docs; Live needs a regional Vertex location. Real Gemini/ADC, floor recordings and live URL remain unverified.

- Added the additive `WitnessAttach` client message so a Live session learns which uploaded dial photo belongs to its draft; `check_dial` and Live `save_record` now use it.
- Factored resolve+consume into `witness_store.claim`, shared by `POST /api/rows` and the Live save; a failed insert releases the marker, and save or discard clears the session witness.
- The browser sends the message after an upload when Live is active (`witness.js` onUploaded hook, `live.js` witness()). Tests: 1108 passed, 17 skipped before; 1117 passed, 17 skipped after.

## 2026-12-04 - L4 UI

- Implemented the paper-and-ink operator, dashboard, register, home and demo; preserved Live and witness engines.
- Added real dashboard estimates, charts and seal status; the review queue remains read-only.
- Full suite: baseline 1117 passed, 17 skipped; final 1117 passed, 17 skipped in 25.79s.
- Screenshot captures predate the last mobile overflow fix; browser interaction, live URL, microphone and camera verification remain open.

## 2026-12-04 - FIX operator screen

- Coordinated Live, sample and browser speech; streamed decoded sample audio as paced PCM with a shared silence tail.
- Made rejected photo IDs nonfatal and retained the latest ID for new connections until save, discard or rejection; polished warning color and mobile samples.
- Full suite: 1117 passed, 17 skipped before; 1136 passed, 17 skipped in 30.94s after. Changed JS syntax checks and 27 focused browser-fake checks passed.
- Socket drops fall back to browser mode and clear the draft; the held photo is reattached when Live is reselected. Gemini, real browser/audio and 375 px checks remain unverified.


## 2026-12-04 - LAYOUT

- Reordered the operator, dashboard and demo; moved secondary controls into disclosures and dialogs and aligned register navigation.
- Baseline: 1138 passed, 17 skipped. Latest full run: 1 failed, 1137 passed, 17 skipped; isolated Live witness tests: 9 passed.
- Browser host unavailable: viewport captures, scrolling, focus, keyboard and live user flows remain unverified. Records are limited to the newest 200 by the existing API.
## 2026-12-04 — REVIEW lane

- Added immutable supervisor reviews, additive SQLite/Postgres schema and shared-chain stamping/verification.
- Added review POST/list routes, nullable summaries, dashboard decisions and sealed review register; savings unchanged.
- Baseline: 1138 passed, 17 skipped. Final: 1166 passed, 18 skipped in 39.42s; JS syntax and diff checks pass.
- Local HTTP and simulated DOM flows pass. Postgres, rendered/mobile/print and live URL checks remain unverified; browser host unavailable.
## 2026-12-04 - ANALYST Owner Analyst

- Added `POST /api/analyst` (ADK LlmAgent on gemini-3.8-flash, Vertex global, ADC), five read-only tools, a prompt, a 20 s timeout with a one-at-a-time lock, and the "Ask Gawah" dashboard panel with three example questions.
- Answers fail closed with 503 unless every number and date range comes from this request's tool figures; markdown-fenced JSON from the model is now accepted.
- Real Vertex check on a seeded temporary store: reject totals and periods matched the data; one Hindi and one "why" question needed no invented numbers. A single call occasionally fails validation and returns 503.
- Full suite: 1183 passed, 17 skipped before; 1184 passed, 17 skipped after. `node --check` passes on analyst.js.

## 2026-12-04 - ANALYST explains changes and retries once

- Added the read-only `compare_periods` tool and prompt rules so "why did scrap go up" compares today with yesterday and names contributors from tool figures only.
- Validation failures are logged by reason and retried once with the reason told to the model; root cause of most 503s was `max_output_tokens=1200` truncating the JSON (thinking tokens count), now 4096 with thinking level LOW. Numbers compare sign-insensitively; change figures need both date ranges.
- Timeout raised from 20 s to 40 s: live "why" answers took 11-20 s and sometimes longer. Full suite 1191 passed, 17 skipped.

## 2026-12-04 - ANALYST one-turn answers

- Added `analyst_tools.snapshot`: today/yesterday and this/last week by machine for rejects, out-of-limit and downtime, plus today's review flags and downtime reasons. It is read once per request and sent with the question as compact figure lines (date ranges listed once); validation and the one retry are unchanged.
- The prompt answers from the snapshot first and calls a tool only for uncovered questions. The panel aborts at 45 s so it never hangs.
- Real run (8 calls, 4 questions twice): 8/8 answered in 5, 5, 5, 6, 6, 10, 12 and 17 s (median 6 s). Full suite 1194 passed, 17 skipped.
## 2026-12-04 - VIDEO dial view

- Added the opt-in `GAWAH_LIVE_VIDEO=1` flag, the additive `frame` WebSocket message (JPEG, at most 150 KB, 2 per second, forwarded as image/jpeg), compression plus resumption in RunConfig only when on, and a clean close on GoAway.
- Added `web/station/camera.js` (rear camera, 1 fps at 768 px, closes after save, discard or 90 s) with a 1600 px still that goes through the existing witness upload and then `live.witness(id)`; the Live prompt gains a guidance-only camera rule.
- Full suite: 1136 passed, 17 skipped before; 1159 passed, 17 skipped after. Real Live check through the app server passed; Live never read the dial, the sealed still check marked the record mismatch. Session resumption was not exercised.

## 2026-12-04 - VIDEO early dial check

- The dial check now starts while the worker speaks: the dial view takes its single 1600 px still 1.5 s after opening (and again after each record if the preview stays open), and in Live mode the manual Dial photo is allowed before speaking. The server already recomputes the status from the draft temperature at save (`witness_store.resolve`).
- While a check is in flight the page shows "Checking dial…" and keeps Haan disabled (Live only) for at most 45 s, then "Still reading… Gemini is slow right now.". Nahi stays available.
- A bad Frame with the flag on is dropped with a non-fatal `invalid_frame` error instead of closing the socket. Full suite 1167 passed, 17 skipped.
- FIX2: A late dial photo is never attached to the next record. witness.js drops an upload still in flight when the record is saved or discarded and says so; the server stamps each upload's receive time and rejects a WitnessAttach older than the session's last save or discard (invalid_witness).
- The draft reset already cleared witness_id; it now also stamps last_closed_at. Tests added: browser-fake save and discard during upload, server stale/fresh attach after save and discard, reset clears witness.

- 5 Dec, Claude (release 2): merged review, Ask Gawah, layout and dial guidance; all 8 Cloud Run staging checks passed; fixed operator phone overflow; rewrote README for judges. 1263 passed, 18 skipped.

## 2026-12-05 - WRAPUP official verification and submission preparation

- Confirmed official release 2.3 content in three static files (raw bytes differ only by CRLF); official smoke ALL PASS, Live first audio 2.3 s, dial 35.80 s, analyst 12.73 s. Seeded 16 items once; screenshot mismatch gave 23 verified observations.
- Updated submission text/checklist, exact savings defaults and four inspected 1440×900 official screenshots. Classic 109.36 s is the visual pick, story 92.92 s backup; all six cuts are silent and require narration/upload.
- Verified Enterprise wrapper against installed ADK 2.16.0 source; corrected edition/prerequisite docs and added timed/costed runbook. SDK/deployment/registration remain unverified; no cloud settings, IAM, billing or deployment changed.
- Full suite before: 1499 passed, 18 skipped in 174.46 s; after: 1499 passed, 18 skipped in 135.54 s. Postgres skips remain; Markdown targets and diff checks pass. Remaining Garv steps and honest limitations are in ops/submission/SUBMIT_CHECKLIST.md.

## 2026-12-07 pilot-core: the register engine
- Added `server/registers/` (templates, rules, voice parser, entries), `server/tenancy.py`, and the routes `/api/registers`, `/api/stations`, `/api/entries` with `Idempotency-Key` on entries and rows.
- Rows, downtime, reviews and events carry `factory_id`; each factory has its own seal chain, now covering entries too.
- Live tools and the dial photo check are register-driven for stations that are not the original production ones.
- Suite: 1515 passed before; the new register tests are in `tests/test_registers_*.py` (see the final report for the count).

## 2026-12-08 pilot: UI audit fixes (merged into claude/pilot-merge)
- UI audit of every pilot page at 375 and 1280 px: contrast all passing, no sideways scroll; six fixes made.
- Fixes: language switch 44 px tall; owner dashboard shows "Waiting for review" first on phones; owner tabs wrap
  instead of hiding Team; 44 px upload buttons on /team and /studio and a 44 px import link on /setup; Studio rule
  headings are h3; values like "M-12" no longer split across lines.
- Server: every page, script and style is sent with `Cache-Control: no-cache` when a route sets none, so phones
  re-check files after an update instead of mixing new pages with old styles.
- Suite: 2009 passed, 18 skipped.

## 2026-12-08 pilot: new look, direction C2 (branch claude/pilot-ui-c, paused)
- Garv compared three directions on a design canvas (A Formal Ledger, B Control Room, C Quiet Panels) and chose C,
  sharpened into C2, then softened: rounded panels without outlines, soft shadows, sentence-case group labels.
- Spec: docs/design-c2.md (with status table); page-agent brief: docs/restyle-wave2.md; mockups: docs/design-c2/.
- Done: shared tokens, buttons, panels, chips, forms and the sidebar shell; owner dashboard; Plus Jakarta Sans
  (OFL, self-hosted) for English with Mukta for Hindi; offline cache bumped to v6.
- Not done (Garv paused the work): studio/setup/import/QR, team/sign-in/audit/accuracy, worker station screen.
  These pages still work and pick up the new colours, but keep their old layout.
- Suite after the foundation commit: 2008 passed, 1 fixed test (nav markup match loosened), 18 skipped.
