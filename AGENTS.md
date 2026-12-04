# Gawah agent rules

Before editing, read `docs/HANDOFF.md`, your lane ticket in `docs/tickets/`, and `docs/GLOSSARY.md`. For an architectural change, read the relevant decisions in `docs/adr/`; for Gemini or ADK work, read `docs/research/` and verify model IDs and API shapes against installed source or official documentation.

Work in the assigned lane branch and worktree, within the lane's file ownership. L0 runs in the main checkout; L1–L5 start from the audited L0 head, with L4 starting after integration of L1–L3. Never push or merge. Resolve overlapping hook-up edits with the integrator before changing another lane's files.

## Layout and ownership

| Area | Purpose / owner |
|---|---|
| `server/domain/` | Pure contracts, parser, language packs and station data |
| `server/store/` | Storage and transactions; L3 adds downtime, seal and savings |
| `server/agents/` | L1 Live agent and guards; L2 witness agent |
| `server/api/` | Thin HTTP and WebSocket adapters for the domain and store |
| `server/main.py`, `server/config.py` | App wiring and runtime configuration; coordinate shared edits |
| `web/station/live.js`, `pcm-worklet.js` | L1 audio engine; preserve its hooks during L4 styling |
| `web/station/witness.js` | L2 photo engine; preserve its hooks during L4 styling |
| Other `web/`, `docs/design.md` | L4 after L1–L3 integration |
| `tools/noise_bench/`, `bench/`, `docs/measurements.md` | L5 repeatable measurements |

`server/domain/contracts.py`, `server/domain/live_protocol.py` and the database schema are frozen after L0. Ask the integrator before changing them. Lane tickets identify exact ownership and blocking edges; a dependency does not grant permission to edit its files.

## Implementation and checks

Use the `tdd` skill for parser, guards, seal, savings and tools, `codebase-design` for module interfaces, `domain-modeling` for terminology and decisions, and `writing-for-agents` for agent prompts. Keep business rules behind small public module interfaces and keep routes thin. Unit tests mock Gemini and ADK; they need no network or credentials.

Run `.venv\Scripts\python -m pytest -q` before completion, then verify the changed user flow. Report the final test output and any skipped integration checks. A red suite leaves the lane unfinished. Live URL verification is an additional release gate, not implied by a local test pass.

Use Vertex AI with ADC exclusively: `genai.Client()` or ADK defaults, driven by `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION`; `GAWAH_GEMINI_LOCATION` overrides location. Live is configured only when these settings exist and `google.auth.default()` succeeds, checked once at startup and cached. This rule supersedes the plan's earlier API-key wording. Never open `.env.txt`, any `.env*` file, or credentials; `.env.example` is the sole template exception. Never print or log credentials.

Keep changes within the brief. If a requested API or feature is unavailable, report the verified limitation instead of guessing. Finish by appending 3–6 lines to `docs/WORK_LOG.md` with changes and test count, updating the `Lane status` table in `docs/HANDOFF.md`, and reporting changed files, tests before/after, verified documentation/source, open questions and risks.

Commit messages are short plain-English sentences with no prefixes. End every commit message with:

`Co-Authored-By: Codex <noreply@openai.com>`
