# Register the Owner Analyst in Gemini Enterprise

## Done on 5 Dec 2026

- Deployed by Garv with `gawah-lanes\deploy\deploy-enterprise-agent.ps1` to project `project-f0c9aa74-b63d-4c34-887` (the Enterprise trial project), region `us-central1`.
  Resource: `projects/953612891345/locations/us-central1/reasoningEngines/2144257955762012160` (see `deployed.json`).
- Registered as "Ask gawah" (state ENABLED) in app `gemini-enterprise-17964503_1796450337081`; chat at
  https://vertexaisearch.cloud.google.com/home/cid/f95f7379-38b9-4fc0-91a4-0d407ad5a08e
- Chat check, 12:15 IST: "Which records need review today?" gave 0 needing review and 4 out-of-limit records, with figure citations.
  The official `/api/rows` at the same time had 16 rows, 0 needing review, 2 temperature and 2 rejects out of limit.
- Cleanup before the trial ends on 4 Jan 2027: remove the agent, delete the Agent Runtime instance, and cancel the trial or turn off renewal.

The runbook below is kept as the record of how it was prepared.

## Garv's runbook - preparation only, 5 Dec 2026

These are instructions for Garv to run deliberately. WRAPUP has not enabled APIs,
created a trial, changed IAM/billing, deployed or registered an agent. Times are
planning estimates, not measured deployment times. Stop if an edition, quota,
region or permission gate cannot be satisfied; describe Enterprise as prepared,
not implemented, in the submission until the final chat check succeeds.

1. **Check edition, price, quota and region first - 10-20 min; $0 to inspect.**
   Open the [edition comparison](https://docs.cloud.google.com/gemini/enterprise/docs/editions)
   and [registration guide](https://docs.cloud.google.com/gemini/enterprise/docs/register-and-manage-an-adk-agent).
   Use Standard or Plus with at least one license distributed to this project and
   available daily agent creation quota. **Business edition cannot register this
   full-code ADK agent.** If offered an eligible Standard/Plus trial, review its
   actual terms, expiry, renewal and cost before accepting. Pay-as-you-go is also
   listed for full-code agents; check its credits/checkout and quota separately.
   Confirm Runtime supports `asia-south1` in its own current location selector/docs.
   If not, choose a supported region offered there and pass it as `--region` below.
   Choose a **global** Enterprise app so it can use any supported Runtime region.
   Completion: edition, price, quota and Runtime region are known before spending.

2. **Prepare isolated local tools and access - 10-20 min; no package-install fee.**
   Open PowerShell in the wrapup checkout and paste:

   ```powershell
   Set-Location 'C:\Users\GARV BANSAL\Documents\gawah-wt\wrapup'
   $gawahEnterpriseEnv = Join-Path $env:TEMP 'gawah-enterprise-venv'
   & 'C:\Users\GARV BANSAL\Documents\bolo-gemini\.venv\Scripts\python.exe' -m venv $gawahEnterpriseEnv
   $gawahEnterprisePython = Join-Path $gawahEnterpriseEnv 'Scripts\python.exe'
   & $gawahEnterprisePython -m pip install 'google-adk==2.16.0' 'google-genai==3.7.0' 'google-cloud-agentplatform>=2.2,<3'
   & $gawahEnterprisePython -m pip check
   & $gawahEnterprisePython -m google.adk.cli deploy agent_engine --help
   gcloud auth application-default login
   $env:GOOGLE_GENAI_USE_VERTEXAI = 'TRUE'
   $env:GOOGLE_CLOUD_PROJECT = 'project-87422f42-5bfb-4827-875'
   $env:GOOGLE_CLOUD_LOCATION = 'global'
   $env:PYTHONIOENCODING = 'utf-8'
   ```

   ADC login is interactive; keep credentials in gcloud's normal credential store.
   Never inspect credential files or local `.env*` files. Use ADC throughout.
   Completion: dependencies resolve and CLI help shows the deploy flags. This
   isolated environment keeps the application's shared venv unchanged.

3. **Enable the required API and create/license the app - 15-30 min.**
   API enablement has no direct fee; use of enabled services and any accepted
   license/trial/credits can be billable. Garv performs this step after step 1:

   ```powershell
   gcloud services enable discoveryengine.googleapis.com --project project-87422f42-5bfb-4827-875
   ```

   In Google Cloud console select project `project-87422f42-5bfb-4827-875`
   (number `508139759160`), open Gemini Enterprise and create an app in **global**.
   Record its App ID. Distribute/assign the eligible license and check available
   `discoveryengine.googleapis.com/agents_tier_enterprise_regional` quota.
   Registration requires Gemini Enterprise Admin; deployment also needs Runtime
   creation and build permissions. Have the project administrator verify the
   narrow permissions rather than granting Project Owner by default. Previously
   recorded API state is not a current check: also confirm Vertex AI, Cloud Build
   and Artifact Registry prerequisites in this project.
   Completion: app exists, correct project/location and quota, required access.

4. **Dry run, then deploy once - under 1 min dry; allow 10-30 min real build.**
   Dry run costs $0 and creates no cloud resources:

   ```powershell
   & $gawahEnterprisePython ops/gemini_enterprise/deploy.py
   ```

   Inspect its project, region and agent path. Real deployment creates billable
   Runtime/build/image resources; execute only after the gates above:

   ```powershell
   & $gawahEnterprisePython ops/gemini_enterprise/deploy.py --yes-deploy --region asia-south1
   Get-Content -LiteralPath ops/gemini_enterprise/deployed.json
   ```

   Replace `asia-south1` if step 1 selected another supported region. Each wrapper
   invocation creates a new instance: don't retry blindly after a timeout. In
   Runtime console check whether an instance was already created, and use the
   resource name `projects/.../locations/.../reasoningEngines/...` from
   `deployed.json` for registration. `deployed.json` is output metadata, not a key.
   If the wrapper exits without that file, inspect console and deployment output.
   A model permission error requires checking the **actual runtime identity**;
   don't assume the service agent named in an older note is the calling identity.
   Runtime list rates are $0.085/vCPU-hour + $0.009/GiB-hour of active resources;
   model tokens, images, build and storage are additional. For illustration only,
   1 vCPU plus 3 GiB for one active hour is $0.112 before those extras, not a
   promise about this deployment's allocation or free-tier eligibility.

5. **Register and verify the human-facing chat - 15-25 min.**
   Registration consumes one daily creation quota unit; chat incurs model/Runtime
   usage and may use licensed/usage quotas. Console: Gemini Enterprise > your app
   > Agents > Add agent > Custom agent via Agent Runtime. Skip user-delegated
   authorizations: this agent reads a public API and uses its runtime identity for
   Vertex. Paste:

   ```text
   Agent name: Gawah Owner Analyst
   Description: Read-only owner analytics for Gawah rejects, temperature flags, downtime, reviews and the tamper-evident seal. Cites saved figures and cannot change records.
   Resource path: paste the reasoning_engine value from deployed.json
   ```

   Create, share with Garv and the intended judges using the app's supported
   identity/sharing configuration. Seed the official demo immediately before the
   check (see the submission checklist); ask "How many rejects did Oven 2 have
   today?" and the same question in Hindi. Compare answers with the dashboard and
   check figure citations and date periods. Ask it to change a record and verify
   refusal. Save real evidence of the registered agent and chat before claiming
   Enterprise integration in the submission. `429` means quota is insufficient;
   repeated registration attempts do not fix it.

6. **Schedule cleanup now, perform it after judging - 10-20 min.**
   Cleanup calls have no separate quoted fee, but accrued usage and contractual
   subscription charges remain. Remove this registration in the app's Agents
   page, delete the associated Runtime instance, and remove unused build images
   and artifacts. Delete the demo app if no longer needed. Separately cancel the
   actual subscription or disable renewal under its applicable terms, and verify
   the effective date in Billing. Deleting the app/Runtime does not cancel seats.
   Set a reminder before any trial/renewal deadline; don't assume free access,
   automatic cancellation, an immediate refund, or that all costs disappear.

## Verification evidence and limitations

Verified offline against shared `.venv/Lib/site-packages/google/adk/`, ADK
`2.16.0`, on 5 Dec 2026:

- `cli/__main__.py`: module entry point invokes the Click CLI.
- `cli/cli_tools_click.py:2960-3340`: `agent_engine` command, project/region,
  display/description flags and positional agent folder.
- `cli/cli_deploy.py:63-74, 1677-1760, 1836-1841`: SDK 2.x requirements and
  deprecated unused staging bucket.
- `cli/cli_deploy.py:2055-2096, 2269-2290`: `agentplatform.Client`,
  `Client.runtimes.create/update`, and `Deployed to Agent Platform: RESOURCE`;
  this matches the wrapper's exact resource extractor.
- `deploy.py` dry run exited 0. `importlib.util.find_spec('agentplatform')` returned
  absent, so a Runtime SDK call/deployment was not exercised or certified.

Official references checked:

- [Register ADK agents](https://docs.cloud.google.com/gemini/enterprise/docs/register-and-manage-an-adk-agent):
  prerequisites, console flow, quota and app/Runtime region compatibility.
- [Edition comparison](https://docs.cloud.google.com/gemini/enterprise/docs/editions):
  Business excludes full-code agents and Google Cloud console access.
- [Platform pricing](https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing):
  active compute/RAM list rates and idle-turn billing treatment.
- [Subscription and licensing FAQ](https://docs.cloud.google.com/gemini/enterprise/docs/licenses-faqs):
  licensing is separate from project configuration; trial/quota conditions vary.

Actual subscription eligibility/price, license distribution, IAM, Runtime regional
availability and a real registered chat remain Garv's checks. This preparation is
not evidence of Enterprise task completion or a guaranteed judging score.
