# Gawah

Gawah is a voice production logbook for small factories. A worker speaks Hindi or Hinglish, checks the read-back, and confirms the record. Owners see saved batches, rejects and values outside the station limits.

This foundation supports typed records, sample sentences and browser speech. Gemini Live, dial-photo witness checks, downtime, seals and savings are defined for the next lanes; they are not active yet.

## Run locally

Use Python 3.12. In PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m uvicorn server.main:app --reload
```

Open [operator](http://localhost:8000/operator), [dashboard](http://localhost:8000/dashboard) or [register](http://localhost:8000/audit). Type a batch sentence, check its read-back, then confirm. Browser speech depends on the browser and installed voices. Hindi and Hinglish are ready; Marathi, Gujarati and Tamil remain beta.

## Google configuration

Google access uses Vertex AI and Application Default Credentials (ADC). Locally run `gcloud auth application-default login`, then set these process environment variables. Cloud Run uses its service account.

| Variable | Value / purpose |
|---|---|
| `GOOGLE_GENAI_USE_VERTEXAI` | `TRUE` |
| `GOOGLE_CLOUD_PROJECT` | `project-87422f42-5bfb-4827-875` |
| `GOOGLE_CLOUD_LOCATION` | `global` by default; must support the selected models |
| `GAWAH_GEMINI_LOCATION` | Overrides `GOOGLE_CLOUD_LOCATION` before the cached startup ADC check |
| `GAWAH_LIVE_MODEL` | `gemini-3.8-live` |
| `GAWAH_VISION_MODEL` | `gemini-3.8-flash` |
| `DATA_DIR` | Optional; defaults to `./.data` |
| `DATABASE_URL` | Optional Postgres connection; otherwise SQLite |

No API key is used. `/api/config` reports Live configured only when the Vertex variables are set and ADC loads successfully. Readiness is cached once per process; restart after changing configuration. This does not prove model access or enable the later Live route. Keep local environment and credential files private.

SQLite keeps the existing `bolo.db` filename and default data directory. Existing databases receive additive columns and an empty downtime table; records are preserved. Legacy source and engine values in stored history are retained as compatibility values, while new requests use the Gawah vocabulary.

## Docker

Runtime dependencies are in `requirements.txt`; test dependencies are in `requirements-dev.txt`.

```powershell
docker compose up --build
```

Compose uses service `gawah` and volume `gawah-data`. It mounts the gcloud directory read-only at `/root/.config/gcloud`. The default host directory is `$HOME/.config/gcloud` on Linux/macOS. On Windows set `GAWAH_GCLOUD_DIR` to `%APPDATA%\gcloud`, for example:

```powershell
$env:GAWAH_GCLOUD_DIR = "$env:APPDATA\gcloud"
```

The directory mount allows startup without ADC; typed records and browser speech remain available. Run `gcloud auth application-default login` to enable Google access, then restart the app. The app does not load environment files itself. If an older Docker deployment has data, attach its existing volume explicitly before starting the renamed service; the new volume name otherwise creates a fresh database.

## Verify and continue

```powershell
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m pip check
```

Tests run offline with mocked Google calls and temporary databases. Postgres integration tests require `GAWAH_TEST_PG_URL` pointing to a throwaway database; they drop test tables. Live deployment and real model checks are separate release work.

Read the [plan](docs/GAWAH_PLAN.md), [handoff](docs/HANDOFF.md), [glossary](docs/GLOSSARY.md), [decisions](docs/adr/) and [lane tickets](docs/tickets/). Contracts and schema are frozen for parallel lanes. Previously named Bolo Line, this project replaces the earlier prototype described in historical research.
