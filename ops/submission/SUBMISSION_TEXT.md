# Gawah: submission text

Paste-ready for release 2 (`gawah-release-2`), updated for release 2.3. Only two brackets are left, and only Garv can fill them: [VIDEO URL] and [REPO URL]. Do not submit with a bracket left.

## Project title
Gawah: a voice logbook that witnesses itself

## One-line pitch
A Hindi voice production register for small factories: the worker speaks, Gemini reads it back, the camera checks the dial, and every row is sealed so edits show.

Tagline: **Bolo. Dikhao. Gawah hai.** (Say it. Show it. It's witnessed.)

## Links
- Live prototype: https://gawah-508139759160.asia-south1.run.app/demo
- Judge fast path (no mic or Hindi needed): the 3 steps at the top of `/demo`
- Demo video: [VIDEO URL]
- Code: [REPO URL]

## 150-word description
Small Indian factories still run on paper registers that nobody trusts. Numbers get smudged, copied late or changed. Gawah ("witness") replaces the register with a voice conversation. A worker holds a button and says, in Hindi or Hinglish, "Batch 14, oven 2, 180 degrees, 3 rejects." Gemini Live reads it back, and the worker says "haan" to save. A photo of the dial is checked by Gemini Flash vision against the spoken number. If they disagree, or the dial is unreadable, a Hindi warning shows on screen and the row goes to a supervisor review queue. Every saved row is chained by hash, so a later edit breaks the seal and shows which row changed. Downtime is logged by voice. The owner dashboard shows reject and downtime charts and a savings estimate, and owners can ask plain questions ("why were rejects higher today?") that are answered only from the records.

## 300-word description
In most small factories in India, production is recorded on paper. Operators write temperature, batch and rejects at the end of a shift, supervisors compile it by hand, and owners cannot tell which numbers to believe. Existing factory software is English-first and priced for large plants.

Gawah turns the register into a conversation. The worker holds a talk button and speaks a batch record in Hindi or Hinglish. A Gemini Live native-audio session, run through an ADK agent, understands the turn and calls tools. The proposed values go through a rule parser that checks them against the station's limits, and Gemini speaks that exact read-back. The record is saved only after the worker says "haan"; a callback in the ADK agent refuses to save without it.

The worker can attach a photo of the dial. Gemini Flash vision reads it with structured output, and Gawah compares it with the spoken value. A mismatch or an unreadable dial is shown on screen in Hindi and the record goes to a supervisor "Needs review" queue: the human hand-off. Downtime is also logged by voice ("Machine 3 band, mould change, 25 minute" on the Moulding Line) with a reason code.

Every saved record and downtime entry is linked into a hash chain. If anyone edits a row behind the app, verification fails and names the first broken row.

The owner dashboard shows reject and downtime Pareto charts and a savings card (scrap avoided, downtime recovered, logging time, supervisor compiling time). Every input is editable and results show at half and double. We tested speech accuracy with factory noise mixed at 20, 10, 5 and 0 dB, plus real floor recordings: on one speaker, Gemini Live got every field right on 10 of 12 clean lines and 11 of 12 beside a running mixer grinder, held about 71% at 20 and 10 dB, and failed near 0 dB, which is why every record is read back before it is saved.

It runs on Cloud Run using Vertex AI. Savings figures are modelled, not measured; a two-week pilot is the next step.

## How Gemini is used
- **Gemini Live native audio** (`gemini-3.8-live` on Vertex AI, us-central1): one Live session per worker for Hindi speech in and speech out, push-to-talk turns, and speech hints (custom vocabulary) configured for machine names and number words. Barge-in is not tested.
- **ADK `run_live` agent with tools and a server-held save guard:** six tools: `propose_record`, `confirm`, `save_record` and `log_downtime`, plus two read-only helpers, `check_dial` and `shift_status`. `save_record` is refused unless the worker confirmed that exact draft with a Haan tap or a plain yes/no answer. The model cannot confirm on its own.
- **Gemini Flash vision with structured output** (`gemini-3.8-flash`): reads the dial photo and returns reading, unit, scale, legible flag and reason as JSON, which is compared with the spoken value.
- **Vertex AI on Cloud Run:** the FastAPI server authenticates to Vertex with Application Default Credentials. No Google keys reach the browser. Cloud Run runs with a long request timeout for the WebSocket.
- **Shift handover (Owner Analyst):** a "Write shift handover" button on the dashboard writes five lines for the next supervisor, in English or Hindi. Every number is checked against the records. If the model's answer fails the check or is slow, a template built from the records is shown instead.
- **Live video guidance ("Show dial"):** camera frames at 1 per second help the worker frame the gauge ("move closer", "the dial is covered"). In our probe, Live repeated the spoken number when shown a mismatched dial, so it is never allowed to state a reading. The sealed check is always the separate still photo, read without the spoken number.
- **Ask Gawah (Owner Analyst):** an ADK agent on `gemini-3.8-flash` with read-only query tools (rejects by machine, downtime by reason, review flags, period comparison). Any answer whose figures don't match the tool results is rejected. On Cloud Run, its counts matched the records exactly, in about 3–14 s (measured 2.6, 5.3, 7.9 and 14.1 s).

## Architecture

```mermaid
flowchart LR
  W[Worker phone<br/>hold to talk + dial photo] -->|PCM audio, photo| S[FastAPI server on Cloud Run]
  S <-->|run_live| A[ADK agent]
  A <-->|native audio| G[Gemini Live on Vertex AI]
  A -->|propose_record| P[Rule parser<br/>limits + read-back text]
  A -->|save_record after haan| D[(Database<br/>hash-chained rows)]
  S -->|dial photo| V[Gemini Flash vision<br/>reads dial without spoken value]
  V -->|photo hash + status| D
  D --> O[Owner dashboard<br/>charts, savings, review queue, chain check]
  O <-->|questions| N[Ask Gawah<br/>ADK agent + query tools]
```

## Savings model

Monthly saving = **A + B + C + D**

- **A, scrap avoided** = output value x baseline loss % x share avoided by live flags x cost factor
- **B, downtime recovered** = downtime hours x share recovered via reason Pareto x contribution per hour
- **C, logging time** = operators x shifts x days x (paper minutes - Gawah minutes) / 60 x labour rate
- **D, supervisor compiling** = hours/day x days x supervisor rate
- Compliance penalties and recall risk are shown on a separate line and are never added to the total.

All inputs are editable in the app. Results are shown at 0.5x and 2x.

### Example 1: bakery, Oven Line (about Rs 27,500 per month)
Defaults from the app. Inputs:
- Output 2,000 kg/day, 26 days, Rs 60/kg, so output value is Rs 31,20,000 per month. *(assumption)*
- Baseline loss 1.8%. *(cited: MDPI 2023, bakery production section)*
- 25% of that loss avoided by live flags, cost factor 1.0. *(assumptions)*
- 6 operators, 2 shifts, 26 days; logging time cut from 21 minutes to 5 minutes; labour Rs 100/h. *(21 min cited: OFS/Machinery Market; 5 min and the rate are assumptions)*
- Supervisor compiling 1 h/day at Rs 200/h. *(assumption)*

Working:
- A = 31,20,000 x 1.8% x 25% x 1.0 = Rs 14,040
- B = Rs 0 (no downtime input for this example)
- C = 6 x 2 x 26 x (21 - 5) / 60 x Rs 100 = Rs 8,320
- D = 1 h x 26 x Rs 200 = Rs 5,200
- Total = **Rs 27,560**. At 0.5x and 2x: Rs 13,780 to Rs 55,120.

### Example 2: plastic moulding, 10 machines, Moulding Line (about Rs 88,000 per month)
Defaults from the app. Inputs:
- Output value Rs 78,00,000 per month (10 machines x 20 h x 26 days x Rs 1,500/h). *(assumption)*
- Baseline scrap 5%, cut by 1 percentage point (20% of it avoided), cost factor 0.6. *(assumptions; best-practice scrap is 0-1.5% per PlasticsToday, so 5% is a poorly run shop)*
- 416 downtime hours, 10% of it recovered, Rs 600 contribution per hour. *(assumptions)*
- 8 operators, 2 shifts, 26 days, 21 to 5 minutes, labour Rs 100/h; supervisor 1 h/day at Rs 200/h. *(assumptions)*

Working:
- A = 78,00,000 x 5% x 20% x 0.6 = Rs 46,800
- B = 416 h x 10% x Rs 600 = Rs 24,960
- C = 8 x 2 x 26 x 16 / 60 x Rs 100 = Rs 11,093
- D = Rs 5,200
- Total = **Rs 88,053**. At 0.5x and 2x: Rs 44,027 to Rs 1,76,107.

These examples show how the model works. They are not measurements from a real factory.

## What is not proven yet
- No real-factory pilot. Savings are modelled from cited benchmarks and stated assumptions.
- Noise accuracy: mixed-noise clips are a proxy. Real-floor results are 12 recordings only, and they were made next to a kitchen mixer grinder, not on a factory floor. 11 of 12 records came out fully right in the final Live bench; the one miss was "nau reject" heard as "no reject".
- The dial check shows the spoken value and the dial disagree. It does not prove the record is true.
- The seal detects edits to saved rows. It does not prove an observation was true, and rewriting the whole chain would need an outside anchor.
- Hindi and Hinglish are tested. Marathi, Gujarati and Tamil exist but are beta and not claimed.
- The sealed dial check uses a still photo. Live video only guides the camera, because Live echoes the spoken number when shown a dial.
- Ask Gawah answers only from fixed query tools; it does not search free text or predict.
- Not yet registered on Gemini Enterprise.

## Release 2.3
- **Judge fast path on `/demo`:** three steps (sample shift, one sample record, one Ask Gawah question) for judges without a mic or Hindi. Sample rows are sealed like any record.
- **Operator screen:** Devanagari-first labels with English glosses, a "No mic? Try a sample" link, a Gemini Live status badge, and a dial-check progress line.
- **Reliability and security:** request size limits, per-IP limits on writes, vision, Ask Gawah and Live sockets, photo store caps, HSTS and Permissions-Policy headers.
- **Seal:** the check now also catches two swapped records.
- **Tests:** about 1,490 automated tests, including property-based tests of the save guard and the seal, and a CI workflow.

## Roadmap
1. **WhatsApp:** log and review over WhatsApp voice notes for factories that will not install anything.
2. **Offline Gemma:** an on-device model so logging works when the floor has no signal.
3. **Drift predictor:** warn when a machine's temperature readings drift before they go out of limit.
4. **Worker to owner relay:** a worker's spoken note ("die is cracked") reaches the owner with the record attached.
5. **SOP coach:** the agent walks a new operator through the steps for a station by voice.
6. **Gemini Enterprise registration:** host the Owner Analyst on Agent Runtime and register it, which is what Enterprise requires.
