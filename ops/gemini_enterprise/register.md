# Register the Owner Analyst in Gemini Enterprise

Garv does every step here. Claude has not deployed or registered anything.
Docs: https://docs.cloud.google.com/gemini/enterprise/docs/register-and-manage-an-adk-agent

## 0. Prerequisites

| Item | Detail |
|---|---|
| Project | `project-87422f42-5bfb-4827-875` (number `508139759160`), billing already on |
| APIs to enable | `discoveryengine.googleapis.com` (missing today). Already on: `aiplatform`, `cloudbuild`, `artifactregistry`, `storage`, `iam`, `logging`, `cloudtrace`. |
| Your role | Registering needs Gemini Enterprise Admin (`roles/discoveryengine.agentspaceAdmin`). Deploying needs permission to create Agent Runtime instances and run Cloud Build; project Owner covers both. The ADK docs do not list a narrower deploy role, so this is unverified. |
| Gemini Enterprise app | Must already exist (step 2). This is the paid/licensed part. |
| Region rule | Agent Runtime location must match the app: app `global` allows any supported region; `us` needs `us-*`; `eu` needs `europe-*`. This kit deploys to `asia-south1`, so create the app with location **global**. |
| Staging bucket | Not needed. ADK 2.16 `adk deploy agent_engine` builds a container with Cloud Build; `--staging_bucket` is deprecated. |

## 1. Enable APIs and install the SDK (commands you run)

```
gcloud services enable discoveryengine.googleapis.com --project project-87422f42-5bfb-4827-875
gcloud auth application-default login
"C:\Users\GARV BANSAL\Documents\bolo-gemini\.venv\Scripts\python.exe" -m pip install "google-cloud-agentplatform>=2.2"
```
(Installing into the existing venv may move shared packages; a throwaway venv with `google-adk` plus that package is safer.)

## 2. Create the Gemini Enterprise app

Console: Gemini Enterprise page > Create app > location **global** > pick an edition. Business has a trial
(see README for the cost warning). Note the **App ID**.

## 3. Deploy the agent

```
python ops/gemini_enterprise/deploy.py                 # dry run
python ops/gemini_enterprise/deploy.py --yes-deploy    # real deploy, writes deployed.json
```
Expect roughly 5 to 15 minutes. The output ends with the resource name
`projects/PROJECT/locations/asia-south1/reasoningEngines/ID`. The agent's runtime identity needs no extra roles:
its only network call is a public HTTPS GET, and its model call uses the runtime's Vertex AI access.
If the model call fails with a permission error, grant `roles/aiplatform.user` to
`service-508139759160@gcp-sa-aiplatform-re.iam.gserviceaccount.com`.

Check it: console > Vertex AI > Agent Engine > the instance > Playground, ask "How many rejects did Oven 2 have today?"

## 4. Register (console)

1. Google Cloud console > **Gemini Enterprise** > click your app.
2. **Agents** > **Add agent** > **Add** under *Custom agent via Agent Runtime*.
3. Skip Authorizations (not needed: no user-delegated access) > **Next**.
4. Agent name: `Gawah Owner Analyst`. Description: read-only owner analytics for Gawah rejects, temperature, downtime, reviews and seal. Resource path: the `reasoning_engine` value from `deployed.json`.
5. **Create**, then share the agent with yourself and the judges (Gemini Enterprise docs, "Share an agent").

## 4b. Register (REST alternative)

```
curl -X POST \
  -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: project-87422f42-5bfb-4827-875" \
  "https://global-discoveryengine.googleapis.com/v1alpha/projects/project-87422f42-5bfb-4827-875/locations/global/collections/default_collection/engines/APP_ID/assistants/default_assistant/agents" \
  -d '{"displayName":"Gawah Owner Analyst",
       "description":"Read-only owner analytics for Gawah: rejects, temperature flags, downtime, reviews and the tamper-evident seal.",
       "adkAgentDefinition":{"provisionedReasoningEngine":{"reasoningEngine":"RESOURCE_NAME_FROM_deployed.json"}}}'
```
Each registration uses 1 unit of the daily `agents_tier_enterprise_regional` quota (429 when exceeded).

## 5. Remove afterwards (stops all charges except the licence)

```
# unregister from Gemini Enterprise
curl -X DELETE -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  "https://global-discoveryengine.googleapis.com/v1alpha/projects/project-87422f42-5bfb-4827-875/locations/global/collections/default_collection/engines/APP_ID/assistants/default_assistant/agents/AGENT_ID"
```
Then delete the Agent Runtime instance (console > Vertex AI > Agent Engine > delete, or REST
`DELETE https://asia-south1-aiplatform.googleapis.com/v1/RESOURCE_NAME?force=true`), delete the Gemini Enterprise
app, and cancel the subscription (Billing > Manage plan > Cancel plan). Cancelling during a trial keeps access to the
trial end and charges nothing (Google support page "Cancel your subscription plan - Gemini Enterprise").
