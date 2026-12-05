# Gawah — बोलो। दिखाओ। गवाह है।

**Bolo. Dikhao. Gawah hai.** (Say it. Show it. It's witnessed.)

Gawah is a Hindi voice production logbook for small factory lines.
- A worker speaks the batch record and confirms the read-back with "haan".
- A photo of the dial is checked separately.
- Every saved row is sealed in a hash chain, so later edits show.

**Live:** https://gawah-508139759160.asia-south1.run.app

**Try it:** start at `/demo` (side-by-side view) or `/tour` (guided tour of the dashboard).

**No mic or no Hindi?** Use the 3-step fast path on `/demo`:
1. **Fill a sample shift** adds a sample day to an empty log (`POST /api/demo/seed`).
2. **Log one record by sample** plays a Hindi sample on the operator's phone. Tap **हाँ ✓** to save it.
3. **Ask Gawah a question** puts "Why were rejects higher today?" in the Ask Gawah box.

Sample rows are sealed like any other record.

![Operator and dashboard side by side](docs/img/ui/demo-1440.png)

## The problem

Most small factories in India record production on paper.
- Operators write the temperature, batch and rejects late, often at the end of the shift.
- Supervisors copy the numbers up by hand.
- Owners cannot tell which numbers to trust.

Factory software is English-first and priced for large plants. Gawah lets the worker speak the record in their own language, at the machine, and makes each record hard to fake.

## What the worker does (`/operator`)

The screen is Devanagari-first, with the Roman or English word under each label. A small badge shows whether Gemini Live is on, connecting or offline. If there is no mic, the **No mic? Try a sample** link sits under the mic button.

1. Hold **बोलने के लिए दबाएँ** and say: *"Batch chaudah, oven do, ek sau assi degree, teen reject."*
2. Gemini Live reads it back in Hindi: *"बैच 14, ओवन 2, 180 डिग्री, 3 रिजेक्ट। सही है?"*
3. Tap **हाँ ✓** (Haan) or say "haan" to save, or **नहीं ✗** (Nahi) or "nahi" to change it.
   - Only a Haan tap or a plain yes/no answer can confirm. The model cannot save on its own.
4. Optionally take a **Dial photo**. Gemini vision reads the gauge without being told the spoken number.
   - While the dial is read, the screen shows "Gemini is reading the dial… usually 15–45 s", with a seconds counter.
   - If the two differ by more than 5 °C, or the dial is unreadable, the record is saved marked **Needs review**.
5. **Show dial** (optional camera view): Live sees the gauge and only helps frame it ("move closer", "the dial is covered").
   - It never says a number. The decisive check is always the separate still photo.
6. **Machine band** logs downtime by voice, with a reason.

## What the owner sees (`/dashboard`, `/audit`)

- **Headline tiles:** estimated monthly savings, batches today, out-of-limit temperatures, rejects above the limit and records needing review.
- **Charts:** rejects by machine and downtime by reason.
- **Needs review:** a supervisor sees the photo, the dial reading and the spoken value. They accept the dial value, accept the spoken value, or reject the record. The decision is sealed in its own entry, and the original record never changes.
- **Ask Gawah:** plain-language questions such as "Which records need review today?" or "Why were rejects higher today than yesterday?".
  - The answer is built from fixed database queries, so every number comes from the records, not from the model.
- **Register** (`/audit`): a printable sealed register. **Chain intact** verifies every row, downtime entry and review. If a row is edited behind the app, verification names the first broken entry.
- **Record detail** is a printed card. Register and dashboard rows are tinted by state: out of limit, needs review, or reviewed.
- **Shift handover:** the **Write shift handover** button on the dashboard writes five lines: records, out-of-limit batches, records needing review, the top downtime reason, and one suggested check. It writes in English or Hindi.
  - Every number is checked against the records. If the model's answer fails that check or is slow, a template built directly from the records is shown instead. The button always gives an answer.
- **Savings card:** scrap avoided, downtime recovered, logging time and compiling time, all from inputs the owner can edit. Station defaults model Rs 27,560/month for a bakery and Rs 88,053.33/month for moulding; these are assumptions, not measured returns.

## How Gemini is used

| Part | Model and API | What it does |
|---|---|---|
| Voice logging | `gemini-3.8-live` native audio via **ADK** `Runner.run_live` on Vertex AI (us-central1) | Hindi or Hinglish speech in and out, push-to-talk turns, and tool calls: `propose_record`, `confirm`, `save_record`, `log_downtime`, plus two read-only helpers, `check_dial` and `shift_status`. Server-side session state refuses any save the worker has not confirmed. |
| Dial witness | `gemini-3.8-flash` vision with structured JSON output | Reads the dial (reading, unit, legible) **without** the spoken number, so it can't be swayed by it. The server compares the two values and seals the photo's SHA-256 with the row. |
| Dial guidance | Live video frames (1 per second, 768 px) | Helps the worker point the camera. Guidance only. |
| Ask Gawah | `gemini-3.8-flash` through an ADK agent with read-only query tools | Answers owner questions; the answer is rejected unless its figures match the tool results. |
| Ask Gawah in Gemini Enterprise | The same Owner Analyst ADK agent deployed to **Agent Runtime** and registered in a **Gemini Enterprise** app | Owners chat with it inside Gemini Enterprise; it reads Gawah's public read-only API and cites figures. Checked on 5 Dec 2026 against the official service. |

No API keys are used anywhere. The server reaches Vertex AI with Application Default Credentials; on Cloud Run, that is the service account.

## Architecture

```
Worker phone (mic, dial photo, camera)
   │  PCM16 audio + JSON over WebSocket /ws/live      photo → POST /api/witness
   ▼
FastAPI on Cloud Run ──run_live──► ADK agent ◄──► Gemini Live (Vertex AI)
   │                                   │ tools: propose → confirm guard → save
   │                                   ▼
   │                       Rule parser (station limits, read-back text)
   ▼
Store: SQLite or Postgres, one SHA-256 chain over rows, downtime and reviews
   ▼
Owner dashboard · Register · Ask Gawah · Seal verify
```

`server/domain` holds the pure contracts, parser and station data. `server/store` holds storage and the seal. `server/agents` holds Live, the witness and the analyst. `server/api` holds thin routes. `web/` is plain HTML, CSS and ES modules.

## Measured

- **Noise bench:** one speaker, 12 scripted lines per cell (full table in [docs/measurements.md](docs/measurements.md)).
  - Live gets every field right on 10/12 clean lines, and 11/12 beside a running mixer grinder.
  - With synthetic noise mixed in, it scores 71% at 20 dB and 10 dB, and collapses near 0 dB.
  - Median Live transcription latency is about 0.48 s.
- **End-to-end on Cloud Run:** first audio started 2.3 s after the input clip ended in the 5 Dec 2026 official smoke; the sealed Live save passed.
  - Today's dial upload took 35.80 s; Ask Gawah answered in 12.73 s. These are single runs, not latency guarantees.
  - A separate screenshot check saved spoken 210 °C against dial 180 °C as a mismatch needing review; the 23-entry chain verified intact.
- **Tests:** 1,499 passed automated tests, with 18 Postgres integration checks skipped, offline, with Gemini and ADK mocked. They include property-based tests of the save guard and the seal. A GitHub Actions workflow (`.github/workflows/test.yml`) runs pytest with coverage.

Not yet proven: other speakers and accents, a real factory floor, and the savings figures, which are modelled, not measured. A two-week pilot is the next step.

## Release 2.3

What changed for users:
- Judges have a fast path on `/demo` that needs no mic and no Hindi (see the top of this page).
- The operator screen is Devanagari-first, with Roman or English glosses, a "No mic? Try a sample" link, a Gemini Live status badge and a dial-check progress line.
- Shift handover on the dashboard (see the owner section above).
- Record detail is a printed card. Register and dashboard rows are tinted by state.

What changed for reliability and security:
- Request size limits.
- Per-IP limits on writes, vision, Ask Gawah and Live sockets.
- Caps on the photo store.
- HSTS and Permissions-Policy headers.
- The seal check now also catches two swapped records.
- 1,499 passed automated tests, with 18 Postgres integration checks skipped, including property-based tests of the save guard and the seal, and a CI workflow.

## Release 2.2

What changed for users:
- Pages link to each other. The operator page has a nav (Operator, Dashboard, Register, Tour). `/demo` has a link row (Home, Guided tour, Full dashboard and Ask Gawah, Sealed register, What is measured). The dashboard tour steps 6 and 7 now work.
- Colour now means something. Blue is voice and read-back. Green is saved, sealed or savings. Amber is needs review or waiting. Brick red is out of limit or an error. A tile only takes a colour when its count is above 0.

What changed for reliability:
- Unclaimed dial photos are deleted after 30 minutes (at most 200 are kept). Dial checks are limited to 1 per client, 4 at once and 20 a minute. Ask Gawah waits up to 20 s for a busy slot instead of failing. At most 6 Live sessions run at once. Writes are limited to 30 a minute per IP, with a 5000-record cap. Security headers are on, and the Live socket refuses pages from other sites.

Official release 2.3 content was verified on 5 Dec by comparing three served files with the release tag. The only byte differences were CRLF line endings in the deployment. See [verification evidence](ops/submission/VERIFICATION.md), [screenshots](ops/submission/shots/) and the [submission checklist](ops/submission/SUBMIT_CHECKLIST.md).

Tools:
- `ops/tools/smoke.py` is the post-deploy check. It ran ALL PASS on the official release 2 service, including a real Live save (first audio 2.3 s).
- `ops/tools/demo_seed.py` rebuilds a believable day after a cold start (oven batches 1-8, moulding 31-33, and an optional dial record, batch 22).

## Run locally

Use Python 3.12 and a Google Cloud project with Vertex AI.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
gcloud auth application-default login
$env:GOOGLE_GENAI_USE_VERTEXAI = "TRUE"
$env:GOOGLE_CLOUD_PROJECT = "<your-project>"
$env:GOOGLE_CLOUD_LOCATION = "global"
$env:GAWAH_LIVE_LOCATION = "us-central1"
$env:GAWAH_LIVE_MODEL = "gemini-3.8-live"
$env:GAWAH_VISION_MODEL = "gemini-3.8-flash"
$env:GAWAH_LIVE_VIDEO = "1"   # optional: the Show dial camera guidance
.venv\Scripts\python -m uvicorn server.main:app --reload
```

Open http://localhost:8000/demo. Without credentials, the app still runs with browser speech and typed input. `.env.example` lists every setting; the app never loads env files itself.

**Docker:** `docker compose up --build`. It mounts your gcloud directory read-only; on Windows, set `GAWAH_GCLOUD_DIR` to `%APPDATA%\gcloud`.

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

The tests need no network or credentials. The Postgres tests run only when `GAWAH_TEST_PG_URL` points to a throwaway database.

## Limits

- Gemini Live is used from `us-central1` only.
- The demo service keeps data in temporary storage, so records reset when it scales to zero.
- Hindi and Hinglish are ready; Marathi, Gujarati and Tamil are beta.

## More

[Plan](docs/GAWAH_PLAN.md) · [Decisions](docs/adr/) · [Glossary](docs/GLOSSARY.md) · [Handoff](docs/HANDOFF.md) · [Design](docs/design.md) · [Measurements](docs/measurements.md)
