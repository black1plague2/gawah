You are taking over Gawah, my hackathon project, from another Claude session. The submission deadline is **Sun 6 Dec 2026, 23:59 IST**. You have full access to my Windows machine: files, PowerShell and Git Bash, the gcloud ADC login, and the `gh` CLI signed in as black1plague2.

**Start here, in this order:**
1. Read `C:\Users\GARV BANSAL\Documents\gawah-wt\integration\ops\HANDOFF_FOR_CLAUDE.md` in full. It has every location, the release state, the rules, the remaining tasks (§3) and the pickup protocol (§6).
2. Read the newest entries at the bottom of `ops\lanes\STATUS.md`, then `ops\lanes\FINAL-VERDICT.md`.
3. Read `AGENTS.md` in the repo root. Its rules are mine and they bind you.

**Where things are:**
- **GitHub (source of truth):** https://github.com/black1plague2/gawah (private).
  - `main` is release 2.1 plus `ops/`.
  - The local git remote for it is named `gawah`.
  - **Never push to `origin` (vj-io/bolo-line).**
- **Working checkout:** `C:\Users\GARV BANSAL\Documents\gawah-wt\integration` (branch `gawah/integration`, which tracks `main`). Run `git pull gawah main` before you start.
- **Python env:** `C:\Users\GARV BANSAL\Documents\bolo-gemini\.venv\Scripts\python.exe`. Run the tests with `-m pytest -q`; expect 1263 passed, 18 skipped.
- **Media that is not in git:** `C:\Users\GARV BANSAL\Documents\gawah-lanes` holds the voice recordings (`voice\wav\...`), the dial photos (`voice\dials\d01–d07.jpg`) and the deploy folders (`deploy\src` is what the official deploy uploads).
- **Live services:**
  - official https://gawah-508139759160.asia-south1.run.app;
  - staging https://gawah-next-508139759160.asia-south1.run.app.

**Your job:** work through §3 of the handoff, in order.
- Right now I'm deploying release 2 with `deploy.ps1`. Once I say it's deployed, run the post-deploy smoke check (§3, item 2) on the official URL and report.
- Then help me fill the remaining brackets in `ops\submission\*.md` and get ready to record and submit.
- Don't start new features. Working reliably beats lavish features.

**Hard rules (also in the handoff, §4):**
- Vertex AI with ADC only, never API keys.
- Never open, read or print `.env.txt`, any `.env*` file (except `.env.example`) or credential files.
- Never commit my voice recordings or dial photos.
- Deploys, billing, IAM and Cloud Run setting changes are mine: ask, don't do.
- Never launch Codex yourself.
- Commits are short plain-English sentences.

**So another Claude can pick up after you, at any point:**
- After every piece of work, append a line to `ops\lanes\STATUS.md`: IST time, what changed, commit, test count, next step, blockers.
- Copy that line into `C:\Users\GARV BANSAL\Documents\gawah-lanes\STATUS.md` too.
- Keep §3 of `ops\HANDOFF_FOR_CLAUDE.md` current: tick items done, add new ones.
- Commit, then `git push gawah gawah/integration:main`.
- Code changes go on a `claude/<task>` branch, merged into `gawah/integration` only with the full suite green. Push the branch too.
- Before you stop, or if you run low on usage, push everything. The next session should need nothing but the repo and this machine.
