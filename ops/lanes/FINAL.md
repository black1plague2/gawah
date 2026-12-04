# FINAL lane: verify staging, pick the submission build, finish docs and the last audit

Base: branch `gawah/next` at 7f003b3. Worktree `Documents\gawah-wt\final`, branch `gawah/final`. Submission deadline: **Sun 6 Dec 2026, 23:59 IST**. You (Codex) do all the remaining work. Claude only reviews your report. Work in the order below, and do not skip the verdict.

## Where things stand (5 Dec, about 01:00 IST)

- **Official:** `gawah` service, https://gawah-508139759160.asia-south1.run.app, running tag `gawah-release-1.1` (integration 39a4c83). Do not change it.
- **Staging:** `gawah-next` service, https://gawah-next-508139759160.asia-south1.run.app, running `gawah/next` 7f003b3 with `GAWAH_LIVE_VIDEO=1`.
  - It is release-1.1 plus four lanes: LAYOUT (calmer pages and dialogs), REVIEW (supervisor review, sealed), ANALYST ("Ask Gawah" on the dashboard) and VIDEO ("Show dial" camera guidance).
- **Tests:** 1263 passed, 18 skipped locally, five full runs in a row.
- **Claude's local real checks on the next build (all passed):**
  - Live save with a mismatched dial photo marks needs_review, with photo_sha256.
  - The seal verifies.
  - A dashboard review clears the flag.
  - Ask Gawah takes about 5 s and agrees with the dashboard.
- **Not yet checked:** the staging URL itself, the browser camera flow on a real phone, and the demo page on the combined build.

## Part A: verify staging (the gate)

> **Update from Claude (latest), which overrides the rest of this brief.**
> - **Done:** Parts A, C and D are finished. All 8 staging checks pass (`FINAL-VERDICT.md`).
> - `gawah/next` was merged into `gawah/integration` (1858cbf, tree identical to next f2d1aeb; 1263 passed, 18 skipped) and tagged **`gawah-release-2`**.
> - It is exported to `deploy\src`, and `deploy.ps1` now sets `GAWAH_LIVE_VIDEO=1`.
> - **Audit result:** no tracked env files or keys; `node --check` is clean; tracked media are only the original `web/samples` clips, the synthetic bench noise and the generated dial fixtures.
>
> **Your only job is Part B (docs), on branch `gawah/final` cut from `gawah-release-2`.**
> - When finished, merge it into `gawah/integration` with `--no-ff`, provided the diff touches only `README.md` and `docs/`. Run the suite, then tag `gawah-release-2.1`.
> - Docs don't change the running app, so no re-export or redeploy is needed. If you do touch app code, stop and report it instead.
> - Also update the submission files in `gawah-lanes\submission\`.

Run every item against the **staging URL**, and write the results in `C:\Users\GARV BANSAL\Documents\gawah-lanes\FINAL-VERDICT.md` as a table: item, result, evidence (one line).

1. **Live voice save.** Run:
   `python "C:\Users\GARV BANSAL\Documents\gawah-lanes\tools\live_e2e.py" <wav> oven-line`
   with `WS_BASE=wss://gawah-next-508139759160.asia-south1.run.app` and `PYTHONIOENCODING=utf-8`, using `gawah-lanes\voice\wav\quiet\r01.wav`.
   - Expect a `saved` row with a seal_hash.
   - Then try it with `--no`, and expect no save.
2. **Dial photo with a mismatch.**
   - `POST /api/witness` with `gawah-lanes\voice\dials\d03.jpg` (multipart `file`, `station_id=oven-line`, no spoken_c).
   - Then step 1 with `WID=<witness_id>`.
   - Expect `needs_review: true`, `witness_status` "mismatch" and photo_sha256 on the row, from `GET /api/rows?limit=1`.
3. **Late photo is refused.** In one WS session: save a record, then attach a witness whose upload began before that save. Expect a non-fatal `invalid_witness` error.
   - If you can't script the timing against the cloud, say so and rely on the unit tests.
4. **Review.**
   - `POST /api/rows/{id}/review` on the row from step 2 (decision `accept_dial`, reviewer "Final Check").
   - Then expect `GET /api/seal/verify` to return `ok: true`, and the row to no longer count as needs review.
5. **Ask Gawah.** `POST /api/analyst` with:
   - "Which records need review today?"
   - "Rejects by machine today?"
   - "Why were rejects higher today than yesterday?"
   Record the latency for each. Every answer must agree with `/api/rows`; latency must be ≤ 40 s each.
6. **Pages render (browser).**
   - Pages: `/`, `/operator`, `/dashboard`, `/register`, `/demo`, at 375×812 and 1440×900.
   - On each page and size: no nested scroll areas, no console errors, "Show dial" visible on the operator page when Live is chosen, and the demo fits one screen at 1440×900.
   - Save screenshots to `gawah-lanes\final-shots\`. If you have no browser, say so.
7. **Video guidance.**
   - Send frames of d03.jpg (the `{type:"frame", jpeg_b64}` client message, 1 per second for 5 s), then r01.wav, in one session.
   - The spoken reply must not state a dial number.
   - Follow `gawah-lanes\probe-video\RESULTS.md`.
8. **Official is untouched.** On https://gawah-508139759160.asia-south1.run.app, `/api/config` shows no `video` key; repeat step 1 there once.

**Verdict.**
- **GREEN** only if items 1, 2, 4, 5, 6 and 8 pass. Item 7 must pass, or the Show dial button must be hidden by turning the flag off (see Part C).
- Write GREEN or RED at the top of FINAL-VERDICT.md, with the reason.
- If a failure is a real bug in the next build, fix it on `gawah/final` test-first (`tdd` skill), keep the suite green, and re-run the failed item against a local server (the staging service only updates when Garv deploys). Say clearly which items were verified locally, not on staging.

## Part B: docs for the chosen build

- **Chosen build:** `gawah/final` if GREEN; `gawah-release-1.1` if RED. If RED, write docs on a branch `gawah/final-docs` cut from `gawah-release-1.1` instead.
1. **`README.md`, rewritten for judges.** It covers:
   - one line on what Gawah is ("Bolo. Dikhao. Gawah hai.");
   - the problem (paper logbooks in Indian factories);
   - what a worker does;
   - what the owner sees;
   - how Gemini is used (Live via ADK for Hindi voice; vision for the dial witness; Ask Gawah if shipped);
   - the trust model: only Haan or a pure yes/no saves; the dial check is a separate still photo with no spoken number; SHA-256 hash chain;
   - an architecture sketch (text);
   - how to run locally (ADC, env vars from `.env.example`, `uvicorn server.main:app`);
   - tests;
   - live URL;
   - limits (Live is us-central1 only; dial check takes 9–55 s; the video is guidance only).
   Claim only features the verdict verified.
2. **Submission files.** Update `gawah-lanes\submission\SUBMISSION_TEXT.md`, `DEMO_VIDEO_SCRIPT.md`, `JUDGES_ANSWERS.md` and `DECK_OUTLINE.md` to match the chosen build.
   - The demo script must be at most 3 minutes, scene by scene, with exact Hindi lines to speak (from `voice\RECORDING_SCRIPT.md`), what to click, and which URL.
   - Include a "what can go wrong while recording, and what to do" box: a slow dial check (start the photo while speaking), a Live reconnect, the browser mic permission.
3. **Repo docs.** Update `docs/HANDOFF.md` (lane status: all done) and `docs/WORK_LOG.md`.

## Part C: release the chosen build (local only; Garv deploys)

**If GREEN:**
1. In `Documents\gawah-wt\integration` (branch `gawah/integration`):
   - `git merge --no-ff gawah/final`, using a short plain-English message;
   - run the full suite;
   - `git tag -a gawah-release-2 -m "Release 2: review, Ask Gawah, calmer layout, dial guidance"`.
   Garv has approved this local merge and tag for this lane only.
2. Export the tag to `gawah-lanes\deploy\src`:
   - first rename the current `src` to `src-r11-<HHMM>`;
   - then run `git archive gawah-release-2 | tar -x -C ...\deploy\src`.
3. Add `GAWAH_LIVE_VIDEO=1` to the env vars in `gawah-lanes\deploy\deploy.ps1` **only if item 7 passed**. Otherwise leave the flag off (the Show dial button stays hidden).

**If RED:**
- Do not merge or tag.
- Merge `gawah/final-docs` into integration only if it is docs-only, then tag `gawah-release-1.2` and export it as above.
- List in the verdict what blocks release-2.

**Never:**
- push;
- touch `main`;
- run `deploy.ps1` or `deploy-next.ps1`;
- change IAM, billing or Cloud Run settings.

## Part D: final audit of the chosen build (short)

- Run the full suite. Run `node --check` on every file in `web/**/*.js`.
- `git ls-files`: no voice recordings (`*.wav`, `*.webm`), no dial photos, no `.env*` file except `.env.example`, no keys.
- `grep` for API-key usage (`api_key`, `GOOGLE_API_KEY`, `GEMINI_API_KEY`): none, except in docs saying they are not used.
- Read `server/api/` and `server/agents/` for one last pass. Fix only real bugs, each with a test. Name anything you leave in the report.

## Rules

Follow `common.md` in full, especially:
- Vertex AI with ADC only;
- never open `.env.txt` or any `.env*` except `.env.example`;
- never print credentials;
- never commit Garv's voice or dial files.

Commit messages: short plain English, ending `Co-Authored-By: Codex <noreply@openai.com>`.

## Report (stdout, and append to `gawah-lanes\STATUS.md`)

- verdict and evidence table;
- chosen build and tag;
- changed files;
- tests before and after;
- what Garv must do next, in order:
  1. run `deploy.ps1` (only if a new tag was exported);
  2. set min-instances 1 during judging (cost decision);
  3. record the demo video with the script;
  4. submit the form.
