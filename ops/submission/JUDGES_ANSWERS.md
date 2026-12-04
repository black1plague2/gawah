# Answers to the judges' feedback

Feedback received: "Practical factory-floor register with a clever dial-photo cross-check. To advance, upgrade from Gemini Flash STT/TTS and rule-based parsing to Gemini Live native audio and ADK agent orchestration, add live noisy-floor testing, and quantify downtime/scrap savings."

Square brackets are placeholders. Fill them from `docs/measurements.md` and the live app on Sunday. Do not submit with any bracket left.

---

## 1. "Upgrade from Gemini Flash STT/TTS to Gemini Live native audio"

**What we built:** The old build sent audio to speech-to-text, then text to a parser, then text-to-speech. Now one Gemini Live session per worker handles speech in and speech out directly. Audio goes from the browser (16 kHz) through our FastAPI server to Gemini Live, and the reply comes back as 24 kHz audio. The worker can interrupt, and playback stops when Gemini signals `interrupted`. Default model is `gemini-3.8-live`; `gemini-4-live` is behind a setting and tested first. Hindi is forced with `language_code="hi-IN"`. Station machine names, units and Hindi number words are sent as speech hints.

**Why a server proxy:** Writes to the register must go through our guarded server path. A browser holding Google tokens would bypass that (ADR-0001). Auth is Vertex AI with Application Default Credentials; no keys reach the browser.

**Push-to-talk by default:** On a loud floor, auto voice detection picks the wrong turn (ADR-0003). Hold-to-talk marks exact turn start and end. Auto detect is a switch.

**Evidence to show:**
- Demo video beat 2: a live Hindi turn, spoken read-back, "haan", row saved.
- Demo video beat 2 (optional): barge-in.
- https://gawah-508139759160.asia-south1.run.app on Cloud Run (asia-south1; Live runs from us-central1).
- Latency: on Cloud Run, the spoken read-back starts about 2.4 s after the worker stops talking (measured on 4 Dec). In the noise bench, median Live transcription latency is 0.48 s (n=12 per cell).
- Live turns on Cloud Run, 4 Dec end-to-end check: 7 of 7 completed (6 saves after Haan, 1 correctly not saved after Nahi), each sealed.

---

## 2. "Upgrade from rule-based parsing to ADK agent orchestration"

**What we built:** A Google ADK agent runs the live conversation (`Runner.run_live`). It has tools: `propose_record`, `save_record`, `log_downtime`, `check_dial`, `shift_status`. The agent decides which tool to call and talks the worker through missing fields. A separate text Owner Analyst agent is stretch work and is claimed only if it passes its tests.

**An honest note on the parser:** We did not throw the rule parser away. ADR-0002: a model can mishear a number and sound sure. So `propose_record` passes the model's proposed values through the rule parser, which checks them against the station's limits and gives the exact read-back text. The agent speaks that text. `save_record` is blocked by a `before_tool_callback` unless the session has a "haan" for the same draft. The agent handles the conversation; the parser guards the numbers. We think this is the right split for a production record, and we say so plainly.

**What we avoided on purpose:** ParallelAgent, LoopAgent and `transfer_to_agent` on the live path. ADK does not support the first two under `run_live`, and transfer drops session resumption. We kept the live agent shallow instead of pretending to a bigger graph.

**Evidence to show:**
- Guard test: try to save without "haan", show the guard refusing: tests `test_model_cannot_confirm_or_save`, `test_save_needs_confirmation_even_for_trusted_caller` and `test_correction_containing_haan_does_not_save`.
- 1263 automated tests passing (18 skipped integration tests), all offline with Gemini and ADK mocked.
- Architecture diagram in the submission text.

---

## 3. "Add live noisy-floor testing"

**What we built:** A noise bench in `tools/noise_bench`. Hindi and Hinglish test clips are mixed with factory noise at 20, 10, 5 and 0 dB signal-to-noise, then scored per field (machine, batch, temperature, rejects, downtime minutes, reason). On top of that, Garv's real recordings and real floor noise.

**What we do not claim:** Mixed clips are a proxy. Real floors are messier. Only the real-floor recordings count as floor evidence, and we report them separately.

**Evidence to show:**
- Chart of accuracy by noise level: `docs/img/noise_accuracy.png`.
- Accuracy (Gemini Live, all four fields right, one speaker, 12 lines per cell): clean 10/12; motor noise 9/12 at 20 dB, 9/12 at 10 dB, 7/12 at 5 dB, 2/12 at 0 dB; fan noise 8/12, 8/12, 4/12, 0/12. Full table: `docs/measurements.md`.
- Real recordings with a kitchen mixer grinder beside the phone (not a factory floor): 12 recordings, 11 records fully right; the miss was "nau reject" heard as "no reject" (early test, 4 Dec, before integration)
- A list of what failed and what we did about it (push-to-talk, speech hints, parser limit checks): [FAILURE NOTES]
- Where "wrong but caught" matters: how many errors the read-back or the limit check caught before saving: [CAUGHT BY READ-BACK COUNT]

---

## 4. "Quantify downtime and scrap savings"

**What we built:**
- Downtime captured by voice with a reason code ("Machine 3 band, mould change, 25 minute").
- Reject Pareto and downtime Pareto on the dashboard.
- A savings card: Monthly saving = A scrap avoided + B downtime recovered + C logging time + D supervisor compiling time. Every input is editable and results are shown at 0.5x and 2x.
- Compliance or recall risk is a separate line and never added into the total.
- `GET /api/savings` returns each line with its inputs.

**What is cited and what is assumed:** Cited: 21 minutes per shift on logging (OFS), 1.8% loss in bakery production (MDPI 2023), 0-1.5% best-practice moulding scrap (PlasticsToday), OEE 15-60% in Indian SMEs (EUDL). Assumed: output value, share of scrap avoided, share of downtime recovered, labour rates. The two worked examples (bakery about Rs 27,500/month, moulding about Rs 87,000/month) are models with stated assumptions, not measured results. Full formula and examples are in SUBMISSION_TEXT.md.

**What would prove it:** A 2-week paper baseline versus 2 weeks of Gawah in one factory. The app already records the numbers needed (event time vs entry time, seconds per record, mismatch rate, downtime, rejects per batch). We have not run this pilot yet.

**Evidence to show:**
- Demo video beat 4: Pareto and savings card, changing one input.
- [SAVINGS CARD SCREENSHOT with the two example input sets]
- [SENSITIVITY: 0.5x and 2x totals for both examples]

---

## 5. "Clever dial-photo cross-check" (keep and strengthen)

**What we built:** Worker attaches a photo of the dial. A Gemini Flash call (structured JSON output: reading, unit, scale min and max, legible, reason) reads it. It is compared with the spoken value with a tolerance. Result is match, mismatch, unreadable or none. On mismatch or unreadable, Gawah says so out loud and the row goes to **Needs review**. Disagreement between two reads also counts as unreadable.

**What we do not claim:** The check shows that the spoken value and the dial disagree. It does not prove the record is true (a worker could photograph a different dial). It is a witness, not a judge.

**Evidence to show:**
- Demo video beat 3.
- Dial photo checks on the real service: a dial at 190–200 °C with 180 spoken was flagged mismatch and sent to review; a matching dial attached as "match"; a thumb-covered dial came back unreadable (probe, 4 Dec). A photo uploaded before the record closed is refused, so it can never attach to the next record.
- Needs-review queue screenshot with photo, spoken value and dial reading side by side.

---

## 6. Task completion across languages, and human hand-off (from the hackathon summary)

**Languages:** Hindi and Hinglish are tested. Marathi, Gujarati and Tamil are present but marked beta and not claimed. [MULTILINGUAL RESULT: Hindi / Hinglish / English accuracy, if measured]

**Task completion:** A log is complete when machine, batch, temperature and rejects are captured. If the worker leaves something out, the agent asks a follow-up. [COMPLETION RATE: N of N logs completed, N needed a follow-up question]

**Human hand-off:** The supervisor Needs review queue. A mismatched or unreadable dial sends the record to a person, who sees the spoken value, the dial reading and the photo. Out-of-limit values are saved with a flag. Impossible values are not saved until corrected.

**Tamper evidence:** Every saved record and downtime entry is chained by hash (ADR-0004), including the photo digest. `GET /api/seal/verify` returns where the chain breaks. Demo video beat 5. Limit: it detects edits, it does not prove a value was true, and rewriting the entire chain would need an outside anchor.

**Evidence to show:** Demo beats 3 and 5, [REVIEW QUEUE SCREENSHOT], [SEAL BREAK SCREENSHOT]. Supervisor decisions are sealed in the same chain (checked on Cloud Run: review saved, seal verify ok).
