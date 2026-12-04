# Owner Analyst for Gemini Enterprise

**What.** `gawah_analyst/` is an ADK agent that answers owner questions (rejects, temperature flags, downtime,
reviews, seal status) through five read-only tools. `deploy.py` puts it on Agent Runtime (Vertex AI Agent Engine);
`register.md` adds it to a Gemini Enterprise app. Nothing has been deployed or registered.

**Why this shape.** On Agent Runtime the agent cannot read the Cloud Run instance's `/tmp` SQLite. So the tools
call the public Gawah API with GET only (`/api/stats`, `/api/pareto`, `/api/rows`, `/api/reviews`,
`/api/seal/verify`) and nothing else. Honesty rule kept: each figure gets an ID, the answer must cite `[F1]`, and an
`after_model_callback` replaces any answer with a number that is not a cited figure's value. Trade-off: it is a
slimmer analyst than the in-app one (no per-period comparisons or savings; those need DB-side queries), the log is
whatever the live demo holds, and it cannot do the live voice agent.

**Time.** About 1.5 to 3 hours with no surprises: APIs and SDK 15 min, app creation 15 min, deploy 15 min, register
and test 20 min, plus buffer for the first Cloud Build or permission snag.

**Cost.** Agent Runtime compute is reported at about $0.085 per vCPU-hour and $0.009 per GiB-hour with a monthly
free tier, billed while serving; a demo costs cents (third-party figures, verify on the pricing page). Gemini calls
are normal token costs. Gemini Enterprise itself is the real cost: Business is reported at about $21 per seat per
month with a 30-day trial. Cancelling during a trial charges nothing, but the signup may need a payment method or
a temporary authorization hold, and you must cancel yourself before the trial ends (set a reminder). Do not
assume it stops on its own.

**Risks.** (1) Agent SDK is in flux: `agent_engines` became `runtimes` (SDK 2.x), and the new package is not
installed here, so deploy.py was never run; expect small CLI or SDK surprises. (2) Cloud Build first-use
permissions. (3) Region support for Agent Runtime (asia-south1 reported but not verified from Google's own list;
change `--region`). (4) The agent shows live demo data, which can be empty. (5) Model `gemini-3.8-flash` on the
`global` endpoint, same as the in-app analyst.

**Rollback.** See `register.md`, step 5: delete the registered agent, the Agent Runtime instance, the app, and
cancel the subscription. The repo change is additive; `git revert` removes it.
