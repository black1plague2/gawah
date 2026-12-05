# WRAPUP lane: verify the official build and get the submission ready

**Branch:** `gawah/wrapup`, cut from `gawah/integration` (same commit as `main` on black1plague2/gawah), in worktree `Documents\gawah-wt\wrapup`.

**Deadline:** Sun 6 Dec 2026, 23:59 IST.

**Read first:**
- `ops/HANDOFF_FOR_CLAUDE.md` (sections 1, 3, 4 and 6);
- the last 8 entries of `ops/lanes/STATUS.md`;
- `ops/lanes/common.md`.

Their rules bind you. No features: this lane only verifies, documents and prepares.

## State when this was written (5 Dec, about 11:00 IST)

- **Official:** `gawah` is on revision `gawah-00007-rhr`, deployed 05:16 UTC (10:46 IST). Nobody has logged this deploy. `deploy\src` held **gawah-release-2.3** (ab8c0d7), so this is most likely 2.3. `/api/config` shows Live and video on, and the seal verifies.
- **Staging:** `gawah-next` is on an older 2.2 candidate. Ignore it.
- **Suite:** 1499 passed, 18 skipped.
- **Videos:** six finished cuts in `gawah-lanes\video\v3-final`.

## Tasks, in order

1. **Confirm which build is live.**
   - Compare 2–3 static files served by the official URL (for example `/station/station.js`, `/dashboard/dashboard.js` and `/demo`) byte for byte against `git show gawah-release-2.3:web/...`.
   - Record the result: "official = 2.3" or what it is instead.
2. **Smoke the official service.** Run:
   `python ops/tools/smoke.py https://gawah-508139759160.asia-south1.run.app --expect-video --analyst --live "C:\Users\GARV BANSAL\Documents\gawah-lanes\voice\wav\quiet\r01.wav" --dial "C:\Users\GARV BANSAL\Documents\gawah-lanes\voice\dials\d10.jpg"`
   - Set `PYTHONIOENCODING=utf-8`.
   - Every line must PASS. If anything fails, stop, diagnose it and report. Do not deploy anything.
3. **Seed believable data.** Run `python ops/tools/demo_seed.py https://gawah-508139759160.asia-south1.run.app` once, then check that `/api/seal/verify` returns `ok: true`.
   - Note in the checklist (task 6) that Garv must re-run it just before recording or judging, because records vanish when the service scales to zero.
4. **Close what the docs can close.**
   - Find every remaining `[...]` placeholder in `ops/submission/*.md` and the README.
   - Fill the ones the code or live service can answer:
     - savings numbers from the app's defaults;
     - test counts;
     - latencies from today's smoke;
     - the official URL.
   - For each one only Garv can fill (video URL, repo URL or visibility, screenshots), leave the bracket and list it in task 6.
   - **Screenshots:** if you have a headless browser, capture the dashboard review queue, the savings card and the register's Chain intact badge from the official URL at 1440×900. Save them to `ops/submission/shots/`. If you can't, say so.
5. **Video pick.**
   - Read the Hack2skill video rule in `ops/submission/DEMO_VIDEO_SCRIPT.md` (1–2 minutes).
   - Use `ffprobe` to list each file in `gawah-lanes\video\v3-final` with its duration and resolution.
   - Recommend one main cut and one backup in `ops/submission/VIDEO_PICK.md`, with one-line reasons. Do not upload anything.
6. **Submission checklist.** Write `ops/submission/SUBMIT_CHECKLIST.md`:
   - every Hack2skill form field, with its paste-ready value from `SUBMISSION_TEXT.md`;
   - then Garv's remaining steps, in order:
     1. min-instances 1 during judging (cost);
     2. run demo_seed;
     3. upload the video and paste its URL;
     4. make the repo public or share it with judges, and paste its URL;
     5. post on social from `gawah-lanes\submission\SOCIAL_DRAFTS.md`;
     6. submit.
7. **Gemini Enterprise (25% of judging): prepare only.**
   - Re-read `ops/gemini_enterprise/README.md` and `register.md`. Verify `deploy.py` against the installed SDK, or the official docs if the package isn't installed, and fix only what is wrong in the docs or script.
   - Write a numbered, copy-paste runbook for Garv at the top of `register.md`, with the time and cost of each step.
   - **Do not** enable APIs, deploy to Agent Runtime, start a trial, or change IAM or billing.
8. **Finish.**
   - Run the full suite.
   - Append a line to `ops/lanes/STATUS.md` (format in handoff §6) and copy it to `gawah-lanes\STATUS.md`.
   - Update handoff §3: tick what's done and add what's left.
   - Commit (short plain-English messages, ending `Co-Authored-By: Codex <noreply@openai.com>`).
   - Merge `gawah/wrapup` into `gawah/integration` with `--no-ff`, provided the suite is green and the diff touches only `ops/`, `docs/` or `README.md`.
   - Then `git push gawah gawah/integration:main gawah/wrapup`.
   - **Push only to the `gawah` remote (black1plague2/gawah). Never push to `origin`.**

## Never

- Deploy, or run `deploy.ps1` or `deploy-next.ps1`.
- Change Cloud Run settings (including min-instances), IAM or billing.
- Open any `.env*` file except `.env.example`, or any credential file.
- Commit the voice recordings, dial photos or video files.
- Use API keys.
- Change app code. If you find a real bug, report it with evidence and stop that task.

## Report (stdout)

- which build is live;
- the smoke results;
- the placeholders you filled and the ones left;
- the video pick;
- the Enterprise runbook summary;
- the final test count;
- the commits pushed.
