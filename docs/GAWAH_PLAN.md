# Gawah: 2-day build plan

Gawah ("witness") is a voice production logbook for small Indian factories. A worker speaks a batch record in Hindi or Hinglish, Gemini reads it back, and the worker says "haan". The phone camera checks the spoken temperature against the dial. Every saved row is sealed into a chain that shows tampering. The owner sees flags, downtime and scrap in rupees, and can ask an agent "why did scrap go up?".

This is a full refactor of the Wispr x Scaler build (bolo-line) for the **Build with Google Gemini** hackathon. Prototype and a 1–2 minute video are due **Sun 6 Dec 2026** (confirm the exact time on the Hack2skill dashboard).

Tagline: **"Bolo. Dikhao. Gawah hai."** (Say it. Show it. It's witnessed.)

## What the judges asked for, and our answer

| Judge feedback | What we build | Proof in the demo |
|---|---|---|
| Gemini Live native audio, not Flash STT/TTS | One Live session per worker: speak, interrupt, read-back, "haan" | Live Hindi conversation on screen |
| ADK agent orchestration | ADK `run_live` voice agent with tools, a dial-witness agent, and a text owner-analyst agent | Agent trace panel on the dashboard |
| Live noisy-floor testing | Noise bench: clips mixed with factory noise at 20/10/5/0 dB, plus real floor recordings | Accuracy-by-noise chart |
| Quantify downtime and scrap savings | Downtime capture by voice, reject Pareto, savings meter with editable inputs | Rupees-per-month card |
| Keep the dial-photo cross-check | Witness check: Gemini vision reads the dial and compares it with the spoken value | Mismatch spoken aloud, row flagged for supervisor |

## Technical decisions (from docs/research/)

1. **Voice:** browser AudioWorklet → 16 kHz PCM over one WebSocket → FastAPI `/ws/live` → ADK `Runner.run_live` → Gemini Live. Audio comes back at 24 kHz, and playback stops on `interrupted`. Model `gemini-3.8-live` by default (GA, ADK-listed). `gemini-4-live` sits behind `GAWAH_LIVE_MODEL` and is tested first. The proxy pattern is used, not ephemeral tokens, so tools and writes stay on the server.
2. **Push-to-talk on loud floors:** manual activity start/end (VAD off) is the default mode. Automatic VAD (silence 600 ms) is a switch.
3. **Speech hints:** `input_audio_transcription.custom_vocabulary` built from station machine names, units and Hindi number words.
4. **Numbers are never trusted to the model's memory.** The agent calls `propose_record(text)`, and the existing rule parser checks it against the limits. The agent reads back the parser's `say` text exactly. Then `save_record()` runs, and a `before_tool_callback` refuses it unless the session has a "haan" confirmation for the same draft. The tool returns the saved row, and the agent speaks those values.
5. **Agents, shallow:** one root live agent with tools: `propose_record`, `save_record`, `log_downtime`, `check_dial`, `shift_status`. `check_dial` is a plain non-live Gemini Flash call (`gemini-3.8-flash`, JSON schema: reading, unit, scale_min, scale_max, legible, reason). Owner Analyst is a separate text ADK agent (`run_async`) with SQL and chart tools. No ParallelAgent or LoopAgent on the live path, and no `transfer_to_agent` in live.
6. **Fallbacks:** if Live fails, typed input and the browser's speech feed the same parser path. The retired speech provider code is deleted.
7. **Deploy:** Cloud Run (`gcloud run deploy --source .`), request timeout 3600 s, min-instances 1 on demo day, SQLite on a volume or Cloud SQL Postgres (`DATABASE_URL` already works).
8. **Gemini Enterprise:** stretch only. Registration needs Agent Runtime hosting, so we would register only the text Owner Analyst, if time allows.

## Scope rule: only what we can test fully

Garv, 4 Dec: working reliably beats a long feature list. A feature ships only if it has automated tests plus a manual check on the live URL. Anything not green by Sat 22:00 IST is cut, not patched.

**Must ship (each one tested end to end):**
1. Live Hinglish logbook: Gemini Live via ADK, push-to-talk, read-back of the parser's text, save only after "haan" (guarded), typed fallback.
2. Witness check: worker attaches a dial **photo** (not live video). Gemini Flash reads it. Match or mismatch is spoken, and a mismatch row goes to "needs review" (the human hand-off).
3. Downtime by voice ("Machine 3 band, mould change, 25 minute"), a reject and downtime Pareto, and a savings card with editable inputs.
4. Witness seal: hash chain over saved rows and downtime, a verify endpoint, and a verify line on the printed register.
5. Noise bench: sample clips mixed at 20/10/5/0 dB, scored per field, published in docs/measurements.md, plus Garv's real recordings.
6. Redesigned operator and dashboard screens (impeccable), Gawah branding, deployed on Cloud Run.

**Stretch (only if all of the above are green):** a text Owner Analyst agent answering "why did scrap go up?".

**Cut:** live camera frames, proactive alerts, Gemini Enterprise registration, WhatsApp, offline mode, affective dialog, Marathi/Gujarati/Tamil polish (they stay as they are, still marked beta). All go on the roadmap slide.

## Who does what

| Role | Who | Does |
|---|---|---|
| Lead and auditor | Claude Opus | Plan, contracts, briefs, audits each lane (ponytail-review format), security pass, final call |
| Main builder | Codex (gpt-6.1-sol; terra for UI) | Heavy lanes: live core, data and seal, UI redesign |
| Builders | Claude Sonnet subagents | Witness check, noise bench, analyst agent, docs, Cloud Run deploy, browser testing |
| Voices and floor | Garv | Real Hindi and English recordings, a phone video of a real dial, floor noise, demo video voice-over |

Skills used: mattpocock `domain-modeling` (GLOSSARY.md and ADRs), `codebase-design` (module seams), `to-tickets` (lane tickets), `tdd` (parser, seal and tools test-first), `writing-for-agents` (AGENTS.md). Also `impeccable` (UI redesign and critique), `ponytail-review` (every lane audit), `ponytail-audit` (final), and `security-audit` (guidance mode on WebSocket, uploads, keys and the seal).

## Target structure

```
server/
  main.py, config.py            app + settings (Vertex ADC, GAWAH_LIVE_MODEL, ...)
  domain/   contracts.py, stations.json, lang/, parser/   pure, no network
  store/    db.py, events.py, seal.py                    rows, downtime, events, hash chain
  agents/   live_agent.py, tools.py, guards.py, analyst.py, witness.py, prompts/
  api/      routes_*.py, ws_live.py                      thin HTTP and WebSocket layer
web/        operator/, dashboard/, record/, shared/       redesigned (impeccable)
tools/      noise_bench/, gen_numbers.py
tests/      unit (domain, store, guards) + api + live (mocked Gemini)
docs/       GAWAH_PLAN.md, GLOSSARY.md, adr/, research/, measurements.md, HANDOFF.md
```

## Frozen contracts (freeze before parallel lanes start)

- **WebSocket `/ws/live?station=&lang=`.** Client → server: binary PCM16 16 kHz frames; JSON `{type: "activity_start" | "activity_end" | "text" | "photo" | "end"}` (photo carries base64 JPEG). Server → client: binary PCM16 24 kHz frames; JSON `{type: "transcript_in" | "transcript_out" | "draft" | "saved" | "flag" | "witness" | "interrupted" | "tool" | "error", ...}`. `draft` and `saved` carry the existing `Fields`/`Row` shapes.
- **Row additions:** `seal_hash`, `prev_hash`, `witness_reading`, `witness_status` (`match|mismatch|unreadable|none`), `photo_url`, `needs_review`. `Source` gains `live` and `photo`; the retired microphone source is removed.
- **New table `downtime`:** id, created_at, station_id, machine, minutes, reason_code, transcript, seal_hash.
- **`GET /api/savings?from&to`** gives each line A/B/C/D with inputs. **`GET /api/seal/verify`** gives `{ok, broken_at}`.

## Codex model routing

| Lane | Model | Effort | Why |
|---|---|---|---|
| L0 Foundation (rename, remove retired speech code, restructure, contracts, docs) | gpt-6.1-sol | high | Touches everything; must be right |
| L1 Live core (ADK run_live, WS proxy, guards, AudioWorklet) | gpt-6-astra | high | New APIs, async, hardest |
| L2 Witness (vision call, photo route, mismatch flow) | gpt-6.1-sol | medium | Ordinary feature work |
| L3 Store: downtime, seal, savings API | gpt-6.1-sol | medium | TDD-friendly |
| L4 UI redesign | gpt-6.1-terra | high | Layout and visual work |
| L5 Noise bench | gpt-6.1-sol | medium | Script plus scoring |
| Fix lists from audits | gpt-6.1-sol | medium | Escalate to astra only after a failed attempt |
| Docs, README, mechanical | gpt-6-luna | medium | Cheap |

Claude: Opus plans, writes briefs and audits diffs. Sonnet subagents run browser tests and live smoke tests, and step in only if Codex is out of usage.

## Timeline (IST)

| When | Lane | Owner | Output |
|---|---|---|---|
| Fri 4 Dec, evening | L0 Foundation | Codex | Rename to Gawah, remove retired speech code, new structure, fresh venv with tests green, GLOSSARY, ADR-001..004, AGENTS.md, tickets |
| Fri night → Sat noon | L1 Live core | Codex (sol, high) | `/ws/live` + ADK agent + tools + guards + AudioWorklet client, mocked-Gemini tests |
| | L2 Witness | Sonnet | `check_dial` + photo route + mismatch flow, tests with 6 dial photos |
| | L3 Data and seal | Codex (sol, medium) | Row additions, downtime, hash chain, savings API, TDD |
| | L5 Noise bench | Sonnet | `tools/noise_bench`, noise files, SNR mixer, scorer, first chart |
| Sat afternoon | L4 UI redesign | Codex (terra) + impeccable | Operator, dashboard (savings, Pareto, agent trace, witness), register with QR |
| | L6 Owner Analyst | Sonnet | Text ADK agent, SQL and chart tools, dashboard ask box |
| Sat evening | Integrate + deploy | Sonnet | Cloud Run live URL; Garv records voices and dial video |
| Sat night | Audit | Opus | ponytail-review per lane, security guidance, fix list to Codex |
| Sun 6 Dec | Measure + polish + submit | All | Real-voice noise run, README, video script, Garv records demo, submit |

Usage rule: Claude stays lean (weekly limit was 51% on 4 Dec). Codex carries the heaviest lanes. Opus reads diffs and writes briefs, not code.

## L0 auth clarification

The common lane brief supersedes earlier key-based wording: Google clients use Vertex AI with ADC, never API keys. See [HANDOFF.md](HANDOFF.md) for verified dependency and model references.
