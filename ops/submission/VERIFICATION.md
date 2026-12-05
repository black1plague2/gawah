# Official service verification — 5 Dec 2026

Official URL: https://gawah-508139759160.asia-south1.run.app
Judge entry: https://gawah-508139759160.asia-south1.run.app/demo

## Build identity

**Official = release 2.3 content (`gawah-release-2.3`, `ab8c0d7`), with CRLF line endings in the deployment.** Three byte comparisons against `git show gawah-release-2.3:web/...` differ; removing only CRLF carriage returns makes all three exactly equal. This supports content identity, not a claim that the deployed container/image digest was independently verified. Revision `gawah-00007-rhr` is from the incoming handoff, not a new Cloud Run inspection.

| Served path | Tag file | Served bytes | Tag bytes | CRLF pairs served | Result after CRLF → LF |
|---|---|---:|---:|---:|---|
| `/station/station.js` | `web/station/station.js` | 39,692 | 38,674 | 1,018 | Equal |
| `/dashboard/dashboard.js` | `web/dashboard/dashboard.js` | 18,866 | 18,679 | 187 | Equal |
| `/demo` | `web/demo.html` | 10,628 | 10,437 | 191 | Equal |

SHA-256, served / tag respectively:

```text
station.js
2311500a61b476bd07d880de3edf50bb48264afb72406f84752b63cc23dc42a4
b08a8ac7a47a24fcb96bddaaebb78d0cb30961e3745af365be6a137c49e17c86
dashboard.js
111bc9d5240e01ac46ec6ab8ad50acefca6f5902e7702ad6a27f00ca1a62a315
5d860384aa96a8f81933f5e7713d8d7cebc7e1a2226db4ddf7a25e216297df75
demo
7ef7c09267ce2e5dd9a1b869d4760f2080e0fbaf1ba728f34a8ab2807f3e9a00
fe37ae8679cf3f424b27fca78478cf5914cd4024055cff1e8da04d136f207a15
```

## Official smoke

Executed from `gawah/wrapup`, using the shared repo venv through an ignored local `.venv` junction. `PYTHONIOENCODING=utf-8` was set. No deployment or settings change was performed.

```powershell
.venv\Scripts\python ops/tools/smoke.py https://gawah-508139759160.asia-south1.run.app --expect-video --analyst --live 'C:\Users\GARV BANSAL\Documents\gawah-lanes\voice\wav\quiet\r01.wav' --dial 'C:\Users\GARV BANSAL\Documents\gawah-lanes\voice\dials\d10.jpg'
```

Final check lines (all twelve checks passed; process exit 0):

```text
PASS  health  (0.08s)  HTTP 200
PASS  config  (0.04s)  live={'configured': True, 'video': True}
PASS  seal  (0.05s)  ok=True checked=5
PASS  page /  (0.13s)  HTTP 200 text/html
PASS  page /demo  (0.14s)  HTTP 200 text/html
PASS  page /operator  (0.23s)  HTTP 200 text/html
PASS  page /dashboard  (0.31s)  HTTP 200 text/html
PASS  page /audit  (0.21s)  HTTP 200 text/html
PASS  page /tour  (0.24s)  HTTP 200 text/html
PASS  live save  (15.22s)  seal_hash=a29a34ed77ca checked 5 -> 6
PASS  dial witness  (35.80s)  HTTP 200 status=unreadable reading=180
PASS  analyst  (12.73s)  HTTP 200
ALL PASS
```

Live captured batch 14, Oven 2, 180 °C, 3 rejects. A Haan tap saved record 6 with a seal; first returned audio was 2.3 s after the clip ended. The smoke's upload has no spoken temperature and is not a mismatch-path assertion. These are single-run timings, not percentiles or guarantees. Today's analyst smoke checks HTTP success and a nonempty answer, not an independent figure audit.

## Seed and screenshot flow

Ran `ops/tools/demo_seed.py <official URL>` **once**: `Created 16, skipped 0.` Seal immediately afterwards: `{"ok":true,"checked":22,"broken_at":null,"broken_kind":null}`. Garv must re-run before recording/judging because `/tmp` data disappears after scale-to-zero.

To capture a populated review queue, a separate real d10 upload took 11.02 s and returned reading 180, legible true. Saving a typed demonstration record (batch 22, Oven 1, spoken 210, rejects 2) with its server-issued witness ID produced **mismatch, needs_review=true**, record 18. Seal then verified **23 observations, no breaks**. No supervisor decision was submitted; the item remains available for the filmed hand-off. This is screenshot preparation, not another voice benchmark.

Headless Chrome via isolated temporary Playwright tooling captured actual official pages at **1440×900**, scale factor 1. All four PNGs were visually inspected:

- [Review queue](shots/dashboard-review-1440.png): spoken 210 °C versus dial 180 °C and supervisor choices.
- [Bakery savings](shots/dashboard-savings-1440.png): Rs 27,560, A–D and Rs 13,780–55,120 range; dashboard Chain intact badge.
- [Register](shots/register-chain-1440.png): 23 observations verified, no breaks.
- [Demo split view](shots/demo-1440.png): captured before the additional mismatch record; its empty queue/counts reflect that earlier moment.

The standard dashboard is explicitly Oven Line and does not expose a moulding station selector. A moulding screenshot would need an honestly labelled separate presentation/local setup. No UI data was fabricated. A chain-broken screenshot requires a disposable local database; the official database was not tampered with.

## Defaults and source checks

`server/domain/stations.json` plus the public `server/store/savings.py:calculate` interface reproduce the examples without a database or Google call:

| Station defaults | A | B | C | D | Monthly total | 0.5× | 2× |
|---|---:|---:|---:|---:|---:|---:|---:|
| Bakery | 14,040 | 0 | 8,320 | 5,200 | 27,560 | 13,780 | 55,120 |
| Moulding | 46,800 | 24,960 | 11,093.33 | 5,200 | 88,053.33 | 44,026.67 | 176,106.67 |

All amounts are INR, modelled assumptions, not measured factory savings. Observed downtime can replace the default downtime input; post-seed API results need not equal the moulding default example. Existing measurement tables were used without rerunning the noise bench.

Enterprise SDK/API verification is recorded in [register.md](../gemini_enterprise/register.md#verification-evidence-and-limitations). The installed ADK 2.16.0 deploy CLI matches `deploy.py`; its dry run exits 0. Agent Platform SDK is absent, and deployment/registration are unverified. No app model or agent prompt changed.

The [official Hack2skill page](https://hack2skill.com/event/buildwithgemini/) was checked for the 1–2 minute video rule, judging weights and social tags. It does not expose the signed-in submission form's labels/limits. The checklist covers the available submission content; exact form completeness and the account-specific deadline remain Garv's checks. The brief records 6 Dec 2026, 23:59 IST; the public timeline confirms the development phase ends 6 Dec but does not specify that time.

## Local suite

Before edits, `.venv\Scripts\python -m pytest -q` exited 0:

```text
1499 passed, 18 skipped in 174.46s (0:02:54)
```

After preparation, the same command exited 0:

```text
1499 passed, 18 skipped in 135.54s (0:02:15)
```

`git diff --check` and local Markdown target checks passed. The two descriptions contain 150 and 288 whitespace-delimited words. No new tests were needed for these documentation/image changes; the existing smoke, seed and Enterprise unit tests ran in the full suite.

The 18 skipped checks require a throwaway Postgres URL. Real Postgres, a new factory-floor trial, phone-camera use, barge-in and Enterprise deployment/registration were not exercised. No environment or credential files were opened. No app code changed. The catalog did not include the common brief's named Superpowers verification skill; completion was checked with the actual suite, official HTTP/WebSocket flow, source inspection and inspected screenshots recorded above.
