# Gawah releases

Moved from the README on 5 Dec 2026, unchanged.

## Release 2.3

What changed for users:
- Judges have a fast path on `/demo` that needs no mic and no Hindi (see the top of this page).
- The operator screen is Devanagari-first, with Roman or English glosses, a "No mic? Try a sample" link, a Gemini Live status badge and a dial-check progress line.
- Shift handover on the dashboard (see the owner section above).
- Record detail is a printed card. Register and dashboard rows are tinted by state.

What changed for reliability and security:
- Request size limits.
- Per-IP limits on writes, vision, Ask Gawah and Live sockets.
- Caps on the photo store.
- HSTS and Permissions-Policy headers.
- The seal check now also catches two swapped records.
- 1,499 passed automated tests, with 18 Postgres integration checks skipped, including property-based tests of the save guard and the seal, and a CI workflow.

## Release 2.2

What changed for users:
- Pages link to each other. The operator page has a nav (Operator, Dashboard, Register, Tour). `/demo` has a link row (Home, Guided tour, Full dashboard and Ask Gawah, Sealed register, What is measured). The dashboard tour steps 6 and 7 now work.
- Colour now means something. Blue is voice and read-back. Green is saved, sealed or savings. Amber is needs review or waiting. Brick red is out of limit or an error. A tile only takes a colour when its count is above 0.

What changed for reliability:
- Unclaimed dial photos are deleted after 30 minutes (at most 200 are kept). Dial checks are limited to 1 per client, 4 at once and 20 a minute. Ask Gawah waits up to 20 s for a busy slot instead of failing. At most 6 Live sessions run at once. Writes are limited to 30 a minute per IP, with a 5000-record cap. Security headers are on, and the Live socket refuses pages from other sites.

Official release 2.3 content was verified on 5 Dec by comparing three served files with the release tag. The only byte differences were CRLF line endings in the deployment. See [verification evidence](ops/submission/VERIFICATION.md), [screenshots](ops/submission/shots/) and the [submission checklist](ops/submission/SUBMIT_CHECKLIST.md).

Tools:
- `ops/tools/smoke.py` is the post-deploy check. It ran ALL PASS on the official release 2 service, including a real Live save (first audio 2.3 s).
- `ops/tools/demo_seed.py` rebuilds a believable day after a cold start (oven batches 1-8, moulding 31-33, and an optional dial record, batch 22).
