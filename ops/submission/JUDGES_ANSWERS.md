# Answers to the judges' feedback

Feedback received: "Practical factory-floor register with a clever dial-photo cross-check. To advance, upgrade from Gemini Flash STT/TTS and rule-based parsing to Gemini Live native audio and ADK agent orchestration, add live noisy-floor testing, and quantify downtime/scrap savings."

Remaining square-bracket screenshot requests need Garv; captured official screenshots are linked below. Do not submit with any bracket left.

---

## 1. "Upgrade from Gemini Flash STT/TTS to Gemini Live native audio"

**What we built:** The old build sent audio to speech-to-text, then text to a parser, then text-to-speech. Now one Gemini Live session per worker handles speech in and speech out directly. Audio goes from the browser (16 kHz) through our FastAPI server to Gemini Live, and the reply comes back as 24 kHz audio. Default model is `gemini-3.8-live`. `gemini-4-live` was probed and is not available on Vertex; the model is set by `GAWAH_LIVE_MODEL`. Hindi is forced with `language_code="hi-IN"`. Station machine names, units and Hindi number words are configured as speech hints (custom vocabulary). We have not tested barge-in.

**Why a server proxy:** Writes to the register must go through our guarded server path. A browser holding Google tokens would bypass that (ADR-0001). Auth is Vertex AI with Application Default Credentials; no keys reach the browser.

**Push-to-talk by default:** On a loud floor, auto voice detection picks the wrong turn (ADR-0003). Hold-to-talk marks exact turn start and end. Auto detect is a switch.

**Evidence to show:**
- Demo video beat 2: a live Hindi turn, spoken read-back, "haan", row saved.
- https://gawah-508139759160.asia-south1.run.app on Cloud Run (asia-south1; Live runs from us-central1).
- Latency: first audio started 2.3 s after the input clip ended in the 5 Dec official smoke; the sealed save passed. In the noise bench, median Live transcription latency is 0.48 s (n=12 per cell).
- Staging gate on the real service, 4 Dec: all 8 items passed (`ops/lanes/FINAL-VERDICT.md`). They cover the Haan save, Nahi not saving, dial mismatch, late photo refused, review, Ask Gawah, page rendering, video guidance and the official service untouched.
- Judge fast path on `/demo` (no mic or Hindi needed): fill a sample shift, log one sample record and tap हाँ ✓, then ask Gawah a question. Sample rows are sealed like any record.

---

## 2. "Upgrade from rule-based parsing to ADK agent orchestration"

**What we built:** A Google ADK agent runs the live conversation (`Runner.run_live`). It has six tools: `propose_record`, `confirm`, `save_record` and `log_downtime`, plus two read-only helpers, `check_dial` and `shift_status`. The agent decides which tool to call and talks the worker through missing fields. A separate text Owner Analyst agent ("Ask Gawah") also shipped and passed the staging gate.

**An honest note on the parser:** We did not throw the rule parser away. ADR-0002: a model can mishear a number and sound sure. So `propose_record` passes the model's proposed values through the rule parser, which checks them against the station's limits and gives the exact read-back text. The agent speaks that text. `save_record` is blocked by a `before_tool_callback` unless the session has a "haan" for the same draft. The agent handles the conversation; the parser guards the numbers. We think this is the right split for a production record, and we say so plainly.

**What we avoided on purpose:** ParallelAgent, LoopAgent and `transfer_to_agent` on the live path. ADK does not support the first two under `run_live`, and transfer drops session resumption. We kept the live agent shallow instead of pretending to a bigger graph.

**Evidence to show:**
- Guard test: try to save without "haan", show the guard refusing: tests `test_model_cannot_confirm_or_save`, `test_save_needs_confirmation_even_for_trusted_caller` and `test_correction_containing_haan_does_not_save`.
- 1,499 passed automated tests (18 Postgres integration checks skipped), all offline with Gemini and ADK mocked. They include property-based tests of the save guard and the seal, and a CI workflow runs them.
- Architecture diagram in the submission text.

---

## 3. "Add live noisy-floor testing"

**What we built:** A noise bench in `tools/noise_bench`. Hindi and Hinglish test clips are mixed with synthetic factory noise at 20, 10, 5 and 0 dB signal-to-noise, then scored per field (batch, machine, temperature, rejects). On top of that, 12 real recordings made beside a kitchen mixer grinder.

**What we do not claim:** Mixed clips are a proxy. Real floors are messier. Only the real-floor recordings count as floor evidence, and we report them separately.

**Evidence to show:**
- Chart of accuracy by noise level: `docs/img/noise_accuracy.png`.
- Accuracy (Gemini Live, all four fields right, one speaker, 12 lines per cell): clean 10/12; motor noise 9/12 at 20 dB, 9/12 at 10 dB, 7/12 at 5 dB, 2/12 at 0 dB; fan noise 8/12, 8/12, 4/12, 0/12. Full table: `docs/measurements.md`.
- Real recordings with a kitchen mixer grinder beside the phone (not a factory floor), final Live bench: 12 recordings, 11 records fully right; the miss was "nau reject" heard as "no reject".
- What failed: near 0 dB the score collapses (motor 2/12, fan 0/12); the clean run missed 2 of 12 lines. Earlier, on the non-Live `gemini-3.8-flash` stand-in (`ops/bench-early/REPORT.md`), "nau" was heard as "no" in 2 of 42 clips and "batch" was lost in 3 of 22 quiet clips. What we did about it: hold-to-talk turns, speech hints (configured, not measured), and a rule parser that checks limits. Because a number can still be misheard, every record is read back and saved only after "haan".
- We did not count how many wrong values the read-back caught, so we make no claim about it.

---

## 4. "Quantify downtime and scrap savings"

**What we built:**
- Downtime captured by voice with a reason code ("Machine teen band, mould change, pachchis minute", on the Moulding Line).
- Reject Pareto and downtime Pareto on the dashboard.
- A savings card: Monthly saving = A scrap avoided + B downtime recovered + C logging time + D supervisor compiling time. Every input is editable and results are shown at 0.5x and 2x.
- Compliance or recall risk is a separate line and never added into the total.
- `GET /api/savings` returns each line with its inputs.

**What is cited and what is assumed:** Cited: 21 minutes per shift on logging (OFS), 1.8% loss in bakery production (MDPI 2023), 0-1.5% best-practice moulding scrap (PlasticsToday), OEE 15-60% in Indian SMEs (EUDL). Assumed: output value, share of scrap avoided, share of downtime recovered, labour rates. The two worked examples (bakery about Rs 27,500/month, moulding about Rs 88,000/month) are models with stated assumptions, not measured results. Full formula and examples are in SUBMISSION_TEXT.md.

**What would prove it:** A 2-week paper baseline versus 2 weeks of Gawah in one factory. The app already records the numbers needed (event time vs entry time, seconds per record, mismatch rate, downtime, rejects per batch). We have not run this pilot yet.

**Evidence to show:**
- Demo video beat 4: downtime logged by voice. The savings card and charts are shown on `/dashboard`, outside the video cut.
- [Official bakery savings card: Rs 27,560, with A–D and sensitivity range](shots/dashboard-savings-1440.png). [SCREENSHOT: moulding savings card with Rs 88,053 defaults]
- Sensitivity at 0.5x and 2x: bakery Rs 13,780 to Rs 55,120 (base Rs 27,560); moulding Rs 44,027 to Rs 1,76,107 (base Rs 88,053). Working is in SUBMISSION_TEXT.md.

---

## 5. "Clever dial-photo cross-check" (keep and strengthen)

**What we built:** Worker attaches a photo of the dial. A Gemini Flash call (structured JSON output: reading, unit, scale min and max, legible, reason) reads it. It is compared with the spoken value with a tolerance. Result is match, mismatch, unreadable or none. On mismatch or unreadable, the warning shows on screen in Hindi and the row goes to **Needs review**. There is one vision call per photo.

**What we do not claim:** The check shows that the spoken value and the dial disagree. It does not prove the record is true (a worker could photograph a different dial). It is a witness, not a judge.

**Evidence to show:**
- Demo video beat 3.
- Dial bench, 5 Dec, 22 real Gemini calls run locally: a clear dial (d10, true 180 °C) with 210 spoken (recording r14) was a mismatch 3/3, read 180 each time, median about 18 s. The same dial with 180 spoken (r01) matched 3/3, median about 19 s. A dial with a thumb over it came back unreadable, as it should. One older photo (d03) is not reliable (read 200 against a true 190, unreadable once), so we do not use it.
- Dial photo checks on the real service (4 Dec): a dial at 190–200 °C with 180 spoken was flagged mismatch and sent to review; a matching dial attached as "match"; a thumb-covered dial came back unreadable (probe, 4 Dec). A photo uploaded before the record closed is refused, so it can never attach to the next record.
- Needs-review queue screenshot with photo, spoken value and dial reading side by side.

---

## 6. Task completion across languages, and human hand-off (from the hackathon summary)

**Languages:** Hindi and Hinglish are tested. Marathi, Gujarati and Tamil are present but marked beta and not claimed. We did not measure accuracy by language, so we give no per-language number.

**Task completion:** A log is complete when machine, batch, temperature and rejects are captured. If the worker leaves something out, the agent asks a follow-up. We have not measured a completion rate. The staging gate saved its test records end to end.

**Human hand-off:** The supervisor Needs review queue. A mismatched or unreadable dial sends the record to a person, who sees the spoken value, the dial reading and the photo. Out-of-limit values are saved with a flag. Impossible values are not saved until corrected.

**Tamper evidence:** Every saved record and downtime entry is chained by hash (ADR-0004), including the photo digest. `GET /api/seal/verify` returns where the chain breaks. The check also catches two swapped records. Demo video beat 5 (filmed on a local server, because the Cloud Run database lives inside the container). Limit: it detects edits, it does not prove a value was true, and rewriting the entire chain would need an outside anchor.

**Evidence to show:** [Official register, 23 observations verified](shots/register-chain-1440.png), demo beats 3 and 5, [Official review queue: spoken 210 °C, dial 180 °C](shots/dashboard-review-1440.png), [SCREENSHOT: chain broken chip]. Supervisor decisions are sealed in the same chain (checked on Cloud Run: review saved, seal verify ok).

---

## 7. How Gawah maps to the judging criteria

Hack2skill weights: Use case and business impact 20%, Gemini Enterprise capability 25%, Product quality and execution 25%, Innovation and presentation 20%, User Generated Content (social posts about the build) 10%.

**Tracks that fit:** PS 02 (voice-driven agentic workflow automation: field logs, compliance checks) and PS 04 (voice AI for micro-enterprises).

**Use case and business impact (20%).** What exists: a Hindi voice register for small factory lines, a needs-review queue, a sealed register, a savings card, and a shift handover for the next supervisor. The handover writes five lines, checked against the records, with a template from the records as the fallback. Evidence: demo beats 2 to 5 and the answers in sections 4 and 5. The savings figures are modelled from stated assumptions, not measured. No pilot has run yet.

**Gemini Enterprise capability (25%).** What exists: Gemini Live native audio through an ADK agent on Vertex AI, Gemini vision for the dial, and an Owner Analyst ADK agent ("Ask Gawah") with read-only tools. On Gemini Enterprise: the Owner Analyst is deployed to Agent Runtime (us-central1) with `adk deploy agent_engine` and registered as "Ask Gawah" in a Gemini Enterprise app. On 5 Dec 2026 it answered "Which records need review today?" with cited figures (0 needing review, 4 out of limit) that matched the official service. It reads Gawah's public read-only API, so it cannot change records. The app is on the free trial.

**Product quality and execution (25%).** What exists: a live service on Cloud Run (release 2.3 content, CRLF-only byte differences; revision gawah-00007-rhr reported in the handoff), 1,499 passed automated tests (18 Postgres integration checks skipped), a post-deploy check (`ops/tools/smoke.py`) that passed on the official service on 5 Dec: real Live save with first audio at 2.3 s, dial upload 35.80 s, analyst 12.73 s, and the noise and dial benches in sections 3 and 5. Release 2.2 added rate limits, a session cap, a write cap and security headers. Release 2.3 adds request size limits, per-IP limits on writes, vision, Ask Gawah and Live sockets, photo store caps, HSTS and Permissions-Policy headers, and a CI workflow. Not proven: other speakers, a real factory floor.

**Innovation and presentation (20%).** What exists: the dial photo is read without the spoken number and compared afterwards, the model cannot save without a "haan", and every record is hash-chained. Presentation: the demo video, the `/tour` guided tour and the deck outline.

**User Generated Content (10%).** Social posts about the build: none are listed here yet. Garv adds the links once the posts are live.
