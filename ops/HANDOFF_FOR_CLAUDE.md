# Gawah: handoff for the next Claude (read this first)

Last updated by Claude Opus 5.5, 5 Dec 2026, about 02:30 IST. **Submission deadline: Sun 6 Dec 2026, 23:59 IST** (Build with Google Gemini hackathon, Hack2skill).

Gawah ("Bolo. Dikhao. Gawah hai.") is a Hindi voice production logbook for factory lines:
- Gemini Live via ADK for voice;
- a dial-photo witness checked by Gemini vision;
- a SHA-256 seal chain over every record;
- supervisor review;
- the "Ask Gawah" owner analyst.

Read the root [README.md](../README.md) for the product.

## 1. Where everything is

| What | Where |
|---|---|
| **This repo (source of truth)** | `https://github.com/black1plague2/gawah` (private). `main` = release 2.1 plus this `ops/` folder. |
| Old upstream (do NOT push there) | `vj-io/bolo-line`, the `origin` remote of the local checkout |
| Local main checkout | `C:\Users\GARV BANSAL\Documents\bolo-gemini` (remote `gawah` = this repo). Its `.venv` is the shared Python env for every worktree. |
| Local worktrees | `C:\Users\GARV BANSAL\Documents\gawah-wt\<lane>`. **`integration`** = the release line, and is what `main` here tracks. `next` = the staging build (identical code to release 2). `final` = the docs branch. The others are finished lanes. |
| Local orchestration folder | `C:\Users\GARV BANSAL\Documents\gawah-lanes`: lane briefs, STATUS log, deploy scripts and **media that is not in git** (`voice\wav\…` Garv's recordings, `voice\dials\d01–d07.jpg` dial photos, `dial-sources\`). `ops/` in this repo mirrors everything here except the media, the raw Codex logs and the deploy snapshots. |
| Official service | `gawah` on Cloud Run: https://gawah-508139759160.asia-south1.run.app (asia-south1, max-instances 1, min 0) |
| Staging service | `gawah-next`: https://gawah-next-508139759160.asia-south1.run.app |
| GCP project | `project-87422f42-5bfb-4827-875` (not secret). Service account `gawah-run@project-87422f42-5bfb-4827-875.iam.gserviceaccount.com` |
| Deploy scripts | `ops/deploy/deploy.ps1` (official; deploys `gawah-lanes\deploy\src`), `deploy-next.ps1` (staging; deploys `deploy\src-next`). **Garv runs these himself.** |
| Codex launcher | `ops/lanes/run-lane.ps1 <LANE>`; briefs `ops/lanes/<LANE>.md`; shared rules `ops/lanes/common.md`. Garv launches Codex; Claude never does. |
| Running log | `ops/lanes/STATUS.md`. Append to it after every piece of work (see §6). |
| Claude memory (copy) | `ops/memory/` |

## 2. Release history and current state

| Tag | Commit | What | Where deployed |
|---|---|---|---|
| `gawah-release-1` | 89d96da | Foundation, Live, witness, seal, downtime, savings, layout v3 | was official |
| `gawah-release-1.1` | 39a4c83 | + a late dial photo can never attach to the next record | **official now** |
| `gawah-release-2` | 1858cbf | + LAYOUT (calmer pages and dialogs), REVIEW (sealed supervisor decisions), ANALYST (Ask Gawah), VIDEO (Show dial guidance; flag `GAWAH_LIVE_VIDEO=1`), phone overflow fix | staging has the same code minus one CSS fix; exported to `deploy\src`, **not yet deployed to official** |
| `gawah-release-2.1` | bc050ce | release 2 + a judge-facing README (docs only) | not deployed; no runtime change |

- **Tests:** `1263 passed, 18 skipped` (`.venv\Scripts\python -m pytest -q`, about 35 s, offline).
- **Staging gate:** all 8 checks passed against the real Cloud Run staging service on 4 Dec (Live save, Nahi, dial mismatch, late photo refused, review and seal, Ask Gawah, pages at 375/1440, video never states a number, official untouched). Evidence: `ops/lanes/FINAL-VERDICT.md`.
- `ops/deploy/deploy.ps1` already sets `GAWAH_LIVE_VIDEO=1` for release 2.

## 3. What is left (in order) and who does it

WRAPUP verified the official service on 5 Dec, about 10:53–10:58 IST. [Evidence](submission/VERIFICATION.md), [paste-ready checklist](submission/SUBMIT_CHECKLIST.md), [video pick](submission/VIDEO_PICK.md).

1. [x] **Official content confirmed as release 2.3 (`ab8c0d7`).** `/station/station.js`, `/dashboard/dashboard.js` and `/demo` equal the tag after CRLF-only normalization; raw bytes differ. Incoming handoff reports revision `gawah-00007-rhr`. No WRAPUP deployment occurred.
2. [x] **Official smoke ALL PASS:** health, configured Live/video, seal, six pages/assets, real Live Haan save (first audio 2.3 s), dial upload (35.80 s), analyst (12.73 s). Seed ran once: 16 created, seal 22; separate typed screenshot mismatch (spoken 210, dial 180) left Needs review and seal 23 intact.
3. [x] **Submission preparation:** exact test count and default savings numbers, current latencies/official URL, four inspected 1440×900 screenshots, video inventory/picks and Enterprise preparation runbook. The longer description now fits 300 words (288). Final local suite result is recorded in the verification report.
4. [ ] **Garv: min-instances 1 decision and setup for judging (billable), then re-run demo_seed just before recording/judging.** Temporary data is lost on scale-to-zero or instance replacement. WRAPUP made no Cloud Run, IAM or billing change.
5. [ ] **Garv: finish/watch narration and upload video.** Classic 109.36 s is the main visual pick, story 92.92 s the backup. All six `v3-final` cuts have zero audio streams; coordinate with the separate narrated lane, then verify the final export. Fill `[VIDEO URL]`.
6. [ ] **Garv: repo judge access, social posts and any requested attachments.** Confirm visibility/access for `black1plague2/gawah`, fill `[REPO URL]`, post from `gawah-lanes/submission/SOCIAL_DRAFTS.md`, add actual post links. Optional unresolved assets: moulding-default savings image, local-only chain-broken screenshot and exported architecture diagram. Prepared official review/savings/intact-register/demo images are in `ops/submission/shots/`.
7. [ ] **Garv: submit on Hack2skill before the account deadline.** Brief says 6 Dec, 23:59 IST; confirm account time and every required signed-in form field/limit (not exposed on public page), team/contact details, accessible links and save the receipt.
8. [x] **Gemini Enterprise prepared only.** Installed ADK deploy CLI checked, wrapper dry run exit 0; no script fix needed. Business edition cannot register this full-code ADK agent. [Runbook](gemini_enterprise/register.md) starts with edition/quota/region/cost checks; Agent Platform SDK, actual deployment and registration remain unverified. No API enablement, trial, IAM, billing or Runtime action taken.

### 3b. Added 5 Dec ~02:20 IST by Claude Opus (session 2): release 2.2 = reliability, no features
Garv asked for full testing and hardening with parallel Sonnet agents. Each runs in its own worktree on a `claude/*` branch, merged into integration only with the suite green.
- [x] `claude/smoke` (`gawah-wt\claude-smoke`): `ops/tools/smoke.py <base> [--live wav] [--dial jpg] [--analyst] [--expect-video]`. This replaces the manual §3 item 2 checklist.
- [x] `claude/demo-seed` (`gawah-wt\claude-demo-seed`): `ops/tools/demo_seed.py <base>`. It rebuilds a believable day over HTTP after a cold start, because only 5 seed rows come back.
- [x] `claude/hardening` (`gawah-wt\claude-hardening`):
  - witness photo cleanup and cap (memory-backed `/tmp`, 1 GiB);
  - `/api/witness` rate limit;
  - analyst budget errors retried, and a short wait instead of an instant 503 busy;
  - a cap on concurrent Live sockets.
- [x] Submission docs corrected against the code. The fact-check found:
  - "a mismatch is spoken aloud" is false in Live mode (`witness.js:72`);
  - no "Verify seal" button exists;
  - "two dial reads" and "gemini-4-live tested first" are wrong;
  - the example lines don't fit the stations;
  - the moulding savings example is Rs 88,053, not ~87,000;
  - the video ran ~2:30, so it is re-cut to ~100 s.
- [x] Find a reliable dial-mismatch combo. **d03 came back `unreadable` (not mismatch) on 5 Dec, 02:11.** d07 was correctly unreadable (thumb). **Use d10 + spoken 210 (r14): mismatch 3/3.**
- [x] Read-only security and quality audit (XSS, CSV injection, prompt injection, headers).
- [x] Then: tag `gawah-release-2.2`, export it to `gawah-lanes\deploy\src` (rename the old one to `src-r2-<time>`), and deploy. **DONE 5 Dec ~02:45 IST: official = gawah-release-2.2 (7f97ad9), revision gawah-00006-pc8, smoke ALL PASS (live save 2.3 s first audio, analyst). Garv authorised this deploy in chat.**
- [x] Also merged into 2.2: UI Bundle A (`claude/ui-polish`, `claude/ui-polish-2`), Show dial polish (`claude/video-polish`), forged-IP limit fix, downtime/events caps, gzip, font MIME, slower chain poll (`claude/hardening-2`), parser safety (`claude/parser-safety`), and Gemini Enterprise prep with no deploy (`claude/gemini-enterprise`, `ops/gemini_enterprise/`). Suite: 1347 passed, 18 skipped.
- [ ] **Next: read `ops/IMPROVEMENTS.md`**, the ranked list from 5 audits. Garv's own items come first (posts, owner quote, min-instances, seed official, record, submit). Code items 6–10 need his go-ahead.
- [x] WRAPUP captured official review queue, bakery savings, intact register and demo screenshots. Local chain-broken and moulding-default presentation images remain optional Garv assets; see submission checklist.
- [x] Overnight 5 Dec (02:55–09:30 IST): release 2.3 built on claude/* branches, merged with suite green. Tag gawah-release-2.3 (ab8c0d7) passes staging smoke. deploy\src holds 2.3.
- [x] WRAPUP confirmed official release 2.3 content with three static-file comparisons (CRLF-only differences). Official smoke with Live, d10, analyst and video passed on 5 Dec. No new deployment required or performed.
- [x] WRAPUP inventoried six `gawah-lanes/video/v3-final` cuts. Classic/story are the main/backup visual picks; all are silent. Narration/upload remain Garv and the separate narrated lane's work.
- [ ] Known gaps (not fixed): mic tap-to-toggle; samples played through Live save as source "live" (needs a live.js hint); an unreadable dial creating a review item is untested with a real photo; Gemini Enterprise not registered.
- Seal-break screenshot: possible only on a local server, since the Cloud Run DB is inside the container. Local server for screenshots: port 8790, data in the scratchpad.

## 4. Hard rules (Garv's, non-negotiable)

- **No API keys.** Vertex AI with ADC only (`genai.Client()` or ADK defaults; env `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`). Live works only in `us-central1` (`GAWAH_LIVE_LOCATION`); vision runs at `global`.
- **Never open, read, print or log `.env.txt` or any `.env*` file** (except `.env.example`), or any credential file.
- **Never commit Garv's voice recordings or dial photos.** They stay in `gawah-lanes\voice` and `dial-sources`.
- **Billing, IAM, Cloud Run settings and deploys need Garv's OK.** Garv runs the deploy scripts himself.
- **Never launch Codex** with danger-full-access yourself, and never work around an auto-mode or permission block. Garv launches Codex lanes.
- **Never push to `vj-io/bolo-line`.** Push only to `black1plague2/gawah` (remote `gawah`).
- **Release strategy:** the official service only ever gets a fully tested, tagged build. Feature work goes to staging (`gawah-next`) first.
- **Commits:** short plain-English sentences, no prefixes. End with your own attribution, e.g. `Co-Authored-By: Claude <noreply@anthropic.com>`; Codex lanes use `Co-Authored-By: Codex <noreply@openai.com>`.
- Follow `AGENTS.md` (also loaded via `CLAUDE.md`).

## 5. How to work locally

```powershell
cd "C:\Users\GARV BANSAL\Documents\gawah-wt\integration"
git pull gawah main   # first pull what the other Claude pushed
& "C:\Users\GARV BANSAL\Documents\bolo-gemini\.venv\Scripts\python.exe" -m pytest -q
```

**Run a local server** (ADC is already logged in on this machine). In Git Bash:

```bash
cd "/c/Users/GARV BANSAL/Documents/gawah-wt/integration"
export GOOGLE_GENAI_USE_VERTEXAI=TRUE GOOGLE_CLOUD_PROJECT=project-87422f42-5bfb-4827-875 GOOGLE_CLOUD_LOCATION=global \
  GAWAH_LIVE_LOCATION=us-central1 GAWAH_LIVE_MODEL=gemini-3.8-live GAWAH_VISION_MODEL=gemini-3.8-flash GAWAH_LIVE_VIDEO=1 \
  DATA_DIR="<a scratch dir>"
"/c/Users/GARV BANSAL/Documents/bolo-gemini/.venv/Scripts/python.exe" -m uvicorn server.main:app --host 127.0.0.1 --port 8765
```

- Python changes need a server restart; static files don't.
- Check pages in the built-in browser pane with `preview_start` and a URL. Plain navigation to localhost may be denied.

**Real checks** (they call Gemini, so keep them few). Scripts are in `ops/tools/`; media is in `gawah-lanes\voice`.
- **`live_e2e.py <wav> <station> [--no]`:** env `WS_BASE`, plus optional `WID`, a witness id to attach first.
- **`video_check.py <wss base> <jpg> <wav>`:** shrink the jpg to 768 px / q80 first, because raw dial photos exceed the 150 KB frame cap.
- **`late_photo_check.py <https base> <wss base> <jpg> <wav>`.**
- **Dial witness:** `POST /api/witness` (multipart `file`, `station_id`; optional `spoken_c`).
- **Review:** `POST /api/rows/{id}/review` with `{"decision": "accept_dial"|"accept_spoken"|"reject", "reviewer": "..."}`.
- **Analyst:** `POST /api/analyst` with `{"question": "..."}`.

**Known behaviour, not bugs:**
- The dial check takes 9–55 s; start it while the worker speaks.
- Analyst latency varies, about 3–30 s.
- An occasional Live test failed only under heavy parallel load; fixed by the `no_leftover_sessions` fixture.

## 6. Pickup protocol (so either Claude can continue the other's work)

1. **Start:** `git pull gawah main`, read this file, then the newest entries at the bottom of `ops/lanes/STATUS.md`.
2. **While working:**
   - Code goes on a branch `claude/<task>`, cut from `main`, in a worktree under `gawah-wt`.
   - Merge into `gawah/integration` only with the full suite green, then push both `gawah/integration:main` and the branch.
   - Docs and ops-only changes can go straight to integration and main.
3. **After each piece of work**, append to `ops/lanes/STATUS.md`: time (IST), what changed, commit, test count, what's next and what's blocked. Then commit and push. Also copy the line into the local `gawah-lanes\STATUS.md`.
4. **Tag** every build meant for the official service (`gawah-release-2.2`, …), export it to `gawah-lanes\deploy\src`, and ask Garv to deploy.
5. **Leave the task list in this file (§3) current:** tick items done, add new ones.

## 7. Map of `ops/`

- `lanes/`
  - `STATUS.md`: running log.
  - `FINAL-VERDICT.md`: the staging gate.
  - `FINAL.md`: the last Codex brief; Parts A, C and D are done by Claude, B as well.
  - All lane briefs: L0–L5, FIX, REVIEW, ANALYST, VIDEO, LAYOUT, PARSERFIX, DOCS.
  - `out-*.md`: Codex lane reports.
  - `common.md`: rules for Codex.
  - The `*.ps1` launchers.
- `deploy/`: the deploy scripts and `DEPLOY.md`.
- `submission/`: submission text, demo script, judges' answers, deck outline.
- `testplan/E2E_CHECKLIST.md`: the manual browser checklist.
- `tools/`: real E2E scripts.
- `probe/` and `probe-video/`: the Live and video API probes, with results. The video probe is why Live never states a dial number.
- `bench-early/`: the first voice and dial bench.
- `design/`: approved v3 design direction, components and screens.
- `memory/`: Claude's saved project memory (release strategy).
- `voice/RECORDING_SCRIPT.md`: the lines Garv recorded (audio not in git).
