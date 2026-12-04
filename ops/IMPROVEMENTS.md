# What would make Gawah better (5 Dec 2026)

Five read-only audits are merged here: product and judging, testing, performance, whole-repo quality, and the earlier UI, accessibility and security audits. They are ranked by score gained per hour of work.

## Already shipped in release 2.2 (official, revision gawah-00006-pc8)

- **Rate limits:** the IP limit now uses the last X-Forwarded-For hop. The first hop could be forged and bypassed the limit.
- **Size caps:** downtime and events are now capped like rows.
- **Parser:**
  - "pata nahi" leaves rejects missing and re-asks; it no longer saves a 0.
  - "sawa sau" = 125 and "paune do sau" = 175.
  - "no reject" = 0.
  - "not ok" counts as a no.
- **Speed:** gzip on, the font MIME type fixed, and the chain check runs every 10 s instead of every 2 s. Dashboard polls pause in a background tab.
- **UI:** Bundle A of UI_AUDIT, Show dial polish, a nav on the operator screen, and emphasis tints.

## Before 6 Dec 23:59 IST: needs Garv, no code

| # | What | Criterion it moves | Time |
|---|---|---|---|
| 1 | **Post on LinkedIn and X with #BuildwithGemini.** Drafts are in `gawah-lanes\submission\SOCIAL_DRAFTS.md`. UGC is 10% of the score and currently scores 0. | UGC 10% | 1 h |
| 2 | **Get one real owner quote.** WhatsApp 5–8 warm contacts (a bakery, namkeen or moulding shop) with the demo link. Ask three things: minutes of paper logging per shift, scrap per week, and whether they would pay Rs X/month. Use only what they say. Even "interviewed N owners, all on paper" beats a purely modelled number. | Impact 20% | 2–24 h |
| 3 | **Set min-instances 1 from recording until 13 Dec.** A cold start costs a judge 4–6 s on a blank page and empties the data. It costs money, so it's your call. | Quality 25% | 2 min |
| 4 | **Seed official just before recording:** `demo_seed.py` + `--dial-mismatch d10.jpg --spoken 210`. | Presentation | 5 min |
| 5 | **Add English captions to the video.** The judges read English. Say "four agents with narrow roles" in the last 10 s, and avoid local-server footage where you can. | Presentation 20% | in the edit |

## Before submission: optional code, low risk (ask before doing)

| # | What | Why | Time | Risk |
|---|---|---|---|---|
| 6 | **Judge "fast path" on /demo:** one button that seeds a sample day and plays a sample record through the existing parser. | Lets a judge who doesn't speak Hindi, or has no mic, see the whole flow. | 3 h | low |
| 7 | **Shift handover summary:** one dashboard button where the analyst writes 5 lines with the honesty check. | Gives the "agentic" story a visible output. | 3 h | low |
| 8 | **Dial-check progress line** ("Gemini is reading the dial, about 15 s") plus vision `thinking LOW`, JPEG quality 0.85. | 9–55 s currently reads as a hang. | 1 h | low (re-bench d10) |
| 9 | **Cache the Ask Gawah snapshot** for 30 s and cap output tokens at 600. | Faster answers. | 30 min | low |
| 10 | **Add `--cpu-boost` to the deploy scripts.** | Shorter cold start. | 5 min | your call (Cloud Run setting) |

## Gemini Enterprise (25% criterion, your biggest gap)

Prep is merged in `ops/gemini_enterprise/`: an agent package, a dry-run `deploy.py`, and `register.md`. Nothing has been deployed.

You must do these steps yourself:
1. Enable `discoveryengine.googleapis.com`.
2. Install `google-cloud-agentplatform` in a separate venv.
3. Start the Gemini Enterprise trial with location global.
4. Run `deploy.py --yes-deploy`.
5. Register the agent from the console.

This takes 1.5–3 h if nothing breaks. The deploy path has never run, and the trial needs a payment method. Agent Runtime alone costs cents. A seat costs about $21/month after the trial, so cancel it in time.

**Recommendation:** try it only after the video is recorded and the submission is in. If it works before evaluation closes on 13 Dec, add it as an update. Otherwise use it at demo day.

## Demo day (18–19 Dec)

1. **Closed-loop agent:** the analyst spots a rejects spike, creates a sealed supervisor task, the supervisor closes it by voice, and the next shift gets a reminder. This answers PS 02 "workflow automation" directly. 10–14 h.
2. **Gemini Enterprise registration** (above) and A2A from the Live agent to the owner agent after save. 8 h.
3. **Read-back audio without a second model turn.** Use the known text (pre-rendered or SpeechSynthesis). Saves about 1 s per record (estimate).
4. **Mic tap-to-toggle** (WCAG 2.5.1), Devanagari-first labels (B3), and the "No mic? Try a sample" link under the mic (B4).
5. **SOP coach** for Schedule M and FSSAI stations.

## Testing (after submission)

1. Add a CI workflow (`.github/workflows/test.yml`) with Python 3.12 and node 20. Add a conftest guard that fails if `GOOGLE_API_KEY` is set. 1 h.
2. Install pytest-cov and read the uncovered lines in `ws_live.py`, `analyst.py` and `limits.py`. 30 min.
3. Extend the seal tamper tests to downtime and reviews, plus delete and swap cases. 1.5 h.
4. Hypothesis tests:
   - a stateful test that a save needs a fresh worker yes, and a late photo never attaches to the next record;
   - property tests for the seal and for analyst numbers. 6 h.
5. A server-side filter that drops any Live transcript stating a dial number. This turns the prompt rule into code. 3 h.
6. A weekly golden set against real Gemini: lines, noise, late photo, video and analyst, with hard-fail thresholds. About $1–3 per run. 8 h.
7. Playwright with axe on the operator, dashboard and register pages. 6 h.

## Efficiency and robustness (after submission)

- **Fewer full-chain reads:** `seal.stamp` reads the whole chain to find its tip. Use a one-row tip table.
- **Lighter SQLite reads:** every read opens SQLite with BEGIN IMMEDIATE and schema DDL. Initialise once per process, enable WAL, and skip the write lock on reads.
- **Font weight:** about 650 KB of fonts. Preload Mukta 400/700, drop unused weights, and subset.
- **Caching:** add Cache-Control for fonts and og.png.
- **Chain-break errors:** a broken chain makes every save a bare 500. Return a clear 503 with "chain broken".
- **Validation:** reject `source: "seed"` from the public API, and clamp extreme dates (`?to=9999-12-31` gives a 500).

## Repo hygiene before making it public

- Judges will see the internal agent chatter. Move or delete:
  - `ops/lanes/`, `docs/tickets/` and `docs/research/legacy-*`;
  - `ops/probe*` and `ops/design/screens` (3.6 MB);
  - `web/shared/kit.html` (a dev page that is served publicly).
- `ops/HANDOFF_FOR_CLAUDE.md` and STATUS are the handoff protocol, so only remove them in a final "public" branch, not on main.
- `ops/deploy/DEPLOY.md` still says "max 2 instances" and "BLOCKED on IAM". Correct both.
- `.env.example` shows the GCP project ID. It is not a secret, but you may prefer a placeholder.
