# Gawah: submission text

Paste-ready for release 2 (`gawah-release-2`). Only three brackets are left, and only Garv can fill them: the video URL, the repo URL and the savings-card numbers. Do not submit with a bracket left.

## Project title
Gawah: a voice logbook that witnesses itself

## One-line pitch
A Hindi voice production register for small factories: the worker speaks, Gemini reads it back, the camera checks the dial, and every row is sealed so edits show.

Tagline: **Bolo. Dikhao. Gawah hai.** (Say it. Show it. It's witnessed.)

## Links
- Live prototype: https://gawah-508139759160.asia-south1.run.app/demo
- Demo video: [VIDEO URL]
- Code: [REPO URL]

## 150-word description
Small Indian factories still run on paper registers that nobody trusts. Numbers are smudged, copied late, or quietly changed. Gawah ("witness") replaces the register with a voice conversation. A worker holds a button and says, in Hindi or Hinglish, "Machine 3, batch 214, temperature 185, reject 12." Gemini Live reads it back, and the worker says "haan" to save. A photo of the dial is checked by Gemini Flash vision against the spoken number. If they disagree, Gawah says so out loud and the row goes to a supervisor review queue, where the decision is sealed too. Every saved row is chained by hash, so editing the database later breaks the seal and shows which row changed. Downtime is logged by voice. The owner dashboard shows reject and downtime charts and a savings estimate, and owners can ask plain questions ("why were rejects higher today?") that are answered only from the records. Built with Gemini Live, ADK, Vertex AI and Cloud Run.

## 300-word description
In most small factories in India, production is recorded on paper. Operators write temperature, batch and rejects at the end of a shift, supervisors compile it by hand, and owners cannot tell which numbers to believe. Existing factory software is English-first and priced for large plants.

Gawah turns the register into a conversation. The worker holds a talk button and speaks a batch record in Hindi or Hinglish. A Gemini Live native-audio session, run through an ADK agent, understands the turn and calls tools. The proposed values go through a rule parser that checks them against the station's limits, and Gemini speaks that exact read-back. The record is saved only after the worker says "haan"; a callback in the ADK agent refuses to save without it.

The worker can attach a photo of the dial. Gemini Flash vision reads it with structured output, and Gawah compares it with the spoken value. A mismatch or an unreadable dial is spoken aloud and the record goes to a supervisor "Needs review" queue: the human hand-off. Downtime is also logged by voice ("Machine 3 band, mould change, 25 minute") with a reason code.

Every saved record and downtime entry is linked into a hash chain. If anyone edits a row behind the app, verification fails and names the first broken row.

The owner dashboard shows reject and downtime Pareto charts and a savings card (scrap avoided, downtime recovered, logging time, supervisor compiling time). Every input is editable and results show at half and double. We tested speech accuracy with factory noise mixed at 20, 10, 5 and 0 dB, plus real floor recordings: on one speaker, Gemini Live got every field right on 10 of 12 clean lines and 11 of 12 beside a running mixer grinder, held about 71% at 20 and 10 dB, and failed near 0 dB, which is why every record is read back before it is saved.

It runs on Cloud Run using Vertex AI. Savings figures are modelled, not measured; a two-week pilot is the next step.

## How Gemini is used
- **Gemini Live native audio** (`gemini-3.8-live` on Vertex AI, us-central1): one Live session per worker for Hindi speech in and speech out, push-to-talk turns, barge-in, speech hints for machine names and number words.
- **ADK `run_live` agent with tools and a server-held save guard:** tools `propose_record`, `confirm`, `save_record` and `log_downtime`. `save_record` is refused unless the worker confirmed that exact draft with a Haan tap or a plain yes/no answer. The model cannot confirm on its own.
- **Gemini Flash vision with structured output** (`gemini-3.8-flash`): reads the dial photo and returns reading, unit, scale, legible flag and reason as JSON, which is compared with the spoken value.
- **Vertex AI on Cloud Run:** the FastAPI server authenticates to Vertex with Application Default Credentials. No Google keys reach the browser. Cloud Run runs with a long request timeout for the WebSocket.
- **Live video guidance ("Show dial"):** camera frames at 1 per second help the worker frame the gauge ("move closer", "the dial is covered"). In our probe, Live repeated the spoken number when shown a mismatched dial, so it is never allowed to state a reading. The sealed check is always the separate still photo, read without the spoken number.
- **Ask Gawah (Owner Analyst):** an ADK agent on `gemini-3.8-flash` with read-only query tools (rejects by machine, downtime by reason, review flags, period comparison). Any answer whose figures don't match the tool results is rejected. On Cloud Run, its counts matched the records exactly, in 3–14 s.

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
  D --> O[Owner dashboard<br/>charts, savings, review queue, seal verify]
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

### Example 1: bakery (about Rs 27,500 per month)
Inputs:
- Output 2,000 kg/day, 26 days, Rs 60/kg, so output value is Rs 31.2 lakh per month. *(assumption)*
- Baseline loss 1.8%. *(cited: MDPI 2023, bakery production section)*
- 25% of that loss avoided by live flags. *(assumption)*
- 6 operators, 2 shifts; logging time cut from 21 minutes to 5 minutes. *(21 min cited: OFS/Machinery Market; 5 min is an assumption)*
- Line A on these inputs: 31.2 lakh x 1.8% x 25% = about Rs 14,000 (cost factor taken as 1.0 *(assumption)*). The rest comes from C and D using the app's default labour and supervisor rates. [CONFIRM: copy the C and D inputs and the final total from the savings card]

### Example 2: plastic moulding, 10 machines (about Rs 87,000 per month)
Inputs:
- Scrap cut by 1 percentage point at cost factor 0.6. *(assumption; best-practice scrap is 0-1.5% per PlasticsToday, so 5% is a poorly run shop)*
- 8% downtime, 10% of it recovered, Rs 600 contribution per hour. *(assumptions)*
- 8 operators. *(assumption)*
- [CONFIRM: monthly output value, machine hours, and the labour rates used; copy from the savings card so the Rs 87,000 can be reproduced]

These examples show how the model works. They are not measurements from a real factory.

## What is not proven yet
- No real-factory pilot. Savings are modelled from cited benchmarks and stated assumptions.
- Noise accuracy: mixed-noise clips are a proxy. Real-floor results are 12 recordings only, and they were made next to a kitchen mixer grinder, not on a factory floor. 11 of 12 records came out fully right; the one miss was "nau reject" heard as "no reject" (early test, 4 Dec, before integration).
- The dial check shows the spoken value and the dial disagree. It does not prove the record is true.
- The seal detects edits to saved rows. It does not prove an observation was true, and rewriting the whole chain would need an outside anchor.
- Hindi and Hinglish are tested. Marathi, Gujarati and Tamil exist but are beta and not claimed.
- The sealed dial check uses a still photo. Live video only guides the camera, because Live echoes the spoken number when shown a dial.
- Ask Gawah answers only from fixed query tools; it does not search free text or predict.
- Not yet registered on Gemini Enterprise.

## Roadmap
1. **WhatsApp:** log and review over WhatsApp voice notes for factories that will not install anything.
2. **Offline Gemma:** an on-device model so logging works when the floor has no signal.
3. **Shift handover:** a spoken summary of the last shift's flags and downtime for the next supervisor.
4. **Drift predictor:** warn when a machine's temperature readings drift before they go out of limit.
5. **Worker to owner relay:** a worker's spoken note ("die is cracked") reaches the owner with the record attached.
6. **SOP coach:** the agent walks a new operator through the steps for a station by voice.
7. **Gemini Enterprise registration:** host the Owner Analyst on Agent Runtime and register it, which is what Enterprise requires.
