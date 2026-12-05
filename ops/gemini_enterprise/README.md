# Owner Analyst for Gemini Enterprise

`gawah_analyst/` is a read-only ADK agent for rejects, temperature flags, downtime,
reviews and seal status. `deploy.py` prepares an Agent Runtime deployment;
[register.md](register.md) is Garv's ordered runbook. **Prepared only: nothing has
been enabled, deployed, subscribed or registered by WRAPUP.**

The tools call only public Gawah GET endpoints: `/api/stats`, `/api/pareto`,
`/api/rows`, `/api/reviews` and `/api/seal/verify`. Agent Runtime cannot read the
Cloud Run instance's `/tmp` SQLite. Every figure gets a citation ID and a callback
refuses unsupported numbers. This is slimmer than the in-app analyst: no
per-period comparisons, savings or live voice. Its data depends on the current
demo instance, which can lose records after scaling to zero.

**Edition gate.** Use Standard or Plus with a license distributed to the project
and agent creation quota available. Business edition does **not** include externally
built full-code agents or Google Cloud console access; its advertised $21 seat
price/trial is not a valid setup path for this kit. The official edition table also
lists Pay-as-you-go support, but its purchase/credits and registration quota must
be checked before choosing it. See [Google's edition comparison](https://docs.cloud.google.com/gemini/enterprise/docs/editions)
and [registration prerequisites and quotas](https://docs.cloud.google.com/gemini/enterprise/docs/register-and-manage-an-adk-agent).

**Time and cost.** Allow 1.5-3 hours if access and licensing already work; first-time
IAM, trial eligibility or provisioning can take longer. Each step in the runbook
states a planning estimate and its cost. Runtime's published list rates are
$0.085/vCPU-hour and $0.009/GiB-hour, rounded to the nearest second; idle waiting
between turns is not billed. Model tokens, builds, images, storage and the
Enterprise subscription/usage are separate. This is not a fixed-price estimate.
Garv must inspect checkout, regional SKUs and trial/renewal terms before accepting
them. [Official platform pricing](https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing),
[licensing FAQ](https://docs.cloud.google.com/gemini/enterprise/docs/licenses-faqs).

**Verified 5 Dec 2026.** Installed ADK `2.16.0` source confirms
`python -m google.adk.cli deploy agent_engine`, `--project`, `--region`,
`--display_name`, `--description`, deprecated/unused `staging_bucket`,
`agentplatform.Client(...).runtimes`, and the exact success line parsed by
`deploy.py`. ADK accepts the standalone `google-cloud-agentplatform>=2.2`
distribution; its generated image requires the SDK 2.x surface. The Agent
Platform SDK is absent from the shared venv, so its client methods and an actual
deployment remain unverified. The wrapper's offline dry run exits 0; no script
change was needed. See the source references in [register.md](register.md).

**Remaining risks.** Confirm Agent Runtime support for `asia-south1` before using
the script's default; the general machine-learning locations page alone is not
proof of Runtime availability. A `global` Enterprise app accepts any supported
Runtime region. Verify deployment permissions and the actual runtime identity's
Vertex access; a public data API does not make model calls permission-free. Stop
on a permission error and inspect the named principal before Garv changes IAM.

**Cleanup.** Unregister the agent, delete its Runtime, remove unused build images
and artifacts, delete the app if no longer needed, then cancel/disable renewal of
the actual subscription. Deleting an app does not cancel its license. The runbook
has the sequence; only Garv performs it.
