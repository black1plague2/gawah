<div align="center">

# गवाह · Gawah

### बोलो। दिखाओ। गवाह है।
**Say it. Show it. Gawah is your witness.**

A Hindi voice logbook for small factories, where every record is spoken, checked and sealed.

[**▶ Try it live**](https://gawah-508139759160.asia-south1.run.app/demo) · [Guided tour](https://gawah-508139759160.asia-south1.run.app/tour) · [What we measured](docs/measurements.md)

![Gemini Live](https://img.shields.io/badge/Gemini_Live-Hindi_voice-27346b) ![Gemini vision](https://img.shields.io/badge/Gemini_vision-dial_check-27346b) ![ADK](https://img.shields.io/badge/Google_ADK-agents-27346b) ![Gemini Enterprise](https://img.shields.io/badge/Gemini_Enterprise-Ask_Gawah-2d6a4c) ![Cloud Run](https://img.shields.io/badge/Cloud_Run-asia--south1-555) ![Tests](https://img.shields.io/badge/tests-1%2C515_passed-2d6a4c)

<img src="docs/img/ui/demo-1440.png" alt="The worker's phone and the owner's dashboard side by side" width="860" />

</div>

---

## 📒 The problem

In most small Indian factories, the shift register is paper. Numbers are written late, copied by hand, and nobody can tell which ones to trust. Factory software is English-first and built for big plants.

**Gawah lets the worker simply say the record, in Hindi, at the machine.** It is then checked, confirmed and sealed.

## 🎙️ How it works, in four steps

```mermaid
flowchart LR
    A["🗣️ <b>Bolo</b><br/>Worker says:<br/><i>batch 14, oven 2,<br/>180 degree, 3 reject</i>"]
    B["🔁 <b>Read-back</b><br/>Gawah repeats it<br/>in Hindi:<br/><i>sahi hai?</i>"]
    C["✅ <b>Haan</b><br/>Only the worker's<br/>yes saves it"]
    D["📷 <b>Dikhao</b><br/>A dial photo is<br/>checked on its own"]
    E["🔒 <b>Gawah hai</b><br/>Sealed in the<br/>register"]
    A --> B --> C --> D --> E
    style A fill:#e8ecf7,stroke:#27346b
    style B fill:#e8ecf7,stroke:#27346b
    style C fill:#e3f0e8,stroke:#2d6a4c
    style D fill:#fbf1e2,stroke:#d58a22
    style E fill:#e3f0e8,stroke:#2d6a4c
```

**Three promises:**

| | Promise | How |
|---|---|---|
| 🙋 | **The AI never saves on its own.** | Only a Haan tap or a plain spoken yes confirms. Silence or the model's own words can't. |
| 👁️ | **The dial can't be talked into agreeing.** | Gemini reads the dial photo *without* hearing the spoken number, then the two are compared. |
| 🔗 | **Nobody can quietly change a number later.** | Every record joins a SHA-256 chain. Edit one row behind the app and the register shows where the chain broke. |

## 🚦 When the voice and the dial disagree

```mermaid
sequenceDiagram
    autonumber
    actor W as 👷 Worker
    participant G as 🤖 Gawah
    participant V as 📷 Gemini vision
    actor S as 🧑‍💼 Supervisor
    W->>G: "Batch 25, oven 2, 210 degree"
    G-->>W: "बैच 25, ओवन 2, 210 डिग्री। सही है?"
    W->>V: Dial photo (no number given)
    V-->>G: Dial reads 175 °C
    G-->>W: "Dial 175 dikha raha hai, aapne 210 bola"
    W->>G: Haan ✓
    Note over G: Saved, marked Needs review (210 ≠ 175)
    G->>S: Shows the photo and both numbers
    S->>G: "Use the dial: 175 °C"
    Note over G: The decision is sealed as a new entry.<br/>The original record stays as it was.
```

## 👀 What each person sees

<table>
<tr>
<td width="50%" valign="top">

**👷 Worker** · `/operator`
- Hindi first, with English under each label
- Hold to speak, hear the read-back, tap **हाँ ✓**
- **No mic?** One tap plays a sample instead
- Log machine downtime by voice

</td>
<td width="50%" valign="top">

**🧑‍💼 Owner and supervisor** · `/dashboard`, `/audit`
- Today's batches, rejects, out-of-limit readings
- A **Needs review** queue with the dial photo
- **Ask Gawah:** "Why were rejects higher today?"
- A printable register with a **Chain intact** badge

</td>
</tr>
<tr>
<td><img src="ops/submission/shots/dashboard-review-1440.png" alt="Needs review queue" /></td>
<td><img src="ops/submission/shots/register-chain-1440.png" alt="Sealed register, chain intact" /></td>
</tr>
</table>

> 💡 **Judges without a mic or Hindi:** on [`/demo`](https://gawah-508139759160.asia-south1.run.app/demo), press **Fill a sample shift**, then **Log one record by sample**, then **Ask Gawah a question**. Three taps, under a minute.

## 🧠 Where Gemini does the work

```mermaid
flowchart LR
    P["📱 Worker phone<br/>voice · dial photo"]
    O["🧑‍💼 Owner"]
    subgraph GC["☁️ Google Cloud · Vertex AI · no API keys"]
        R["⚙️ Gawah on Cloud Run<br/>guards: no AI can save"]
        L["🎙️ Gemini Live<br/>through Google ADK<br/>Hindi read-back"]
        V["👁️ Gemini vision<br/>reads the dial blind"]
        A["💬 Ask Gawah<br/>read-only analyst"]
        E["🏢 Gemini Enterprise<br/>Ask Gawah agent"]
        S[("🔒 Sealed register<br/>SHA-256 chain")]
    end
    P --> R
    R <--> L
    R --> V
    R --> S
    O --> A --> S
    O --> E --> A
    style GC fill:#f6f3ec,stroke:#27346b,stroke-dasharray: 5 5
    style S fill:#e3f0e8,stroke:#2d6a4c
    style E fill:#e3f0e8,stroke:#2d6a4c
```

| Gemini piece | What it does in Gawah |
|---|---|
| **Gemini Live** (`gemini-3.8-live`, via ADK `Runner.run_live`) | Hears the worker in Hindi or Hinglish and speaks the read-back. It can only *propose* a record; server code decides what is saved. |
| **Gemini vision** (`gemini-3.8-flash`) | Reads the dial photo on its own. It also guides the camera ("move closer"), but never says a number. |
| **Ask Gawah** (ADK agent, `gemini-3.8-flash`) | Answers owners' questions from fixed, read-only queries. Any answer whose numbers don't match the records is thrown away. |
| **Gemini Enterprise** | The same agent, deployed to Agent Runtime and registered as **Ask Gawah**, so owners can chat with it inside Gemini Enterprise. Checked against the live service on 5 Dec 2026. |

All Gemini calls go through Vertex AI with Google Application Default Credentials. There are no API keys anywhere.

## 📏 What we measured (and what we didn't)

```mermaid
pie showData title Hindi lines fully correct, beside a running mixer grinder
    "Correct" : 11
    "Not fully correct" : 1
```

| Check | Result |
|---|---|
| Quiet room, 12 lines, one speaker | **10 of 12** fully correct |
| Beside a mixer grinder | **11 of 12** fully correct |
| Read-back starts after you stop speaking | about **2.3 s** (live service, 5 Dec) |
| Automated tests | **1,515 passed**, 18 Postgres checks skipped |

**Not proven yet:** other speakers and accents, a real factory floor, and the savings figures. The savings card is a **model built from the owner's own assumptions, not a measured result**. A two-week factory pilot is next. Full numbers: [docs/measurements.md](docs/measurements.md).

## 🛠️ Run it yourself

<details>
<summary><b>Local setup</b> (Python 3.12 and a Google Cloud project with Vertex AI)</summary>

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
$env:GAWAH_LIVE_VIDEO = "1"   # optional: camera guidance for the dial
.venv\Scripts\python -m uvicorn server.main:app --reload
```

Open http://localhost:8000/demo. Without credentials, the app still runs with browser speech and typed input. `.env.example` lists every setting; the app never loads env files itself.

**Docker:** `docker compose up --build` mounts your gcloud folder read-only. On Windows, set `GAWAH_GCLOUD_DIR` to `%APPDATA%\gcloud`.

**Tests:** `.venv\Scripts\python -m pytest -q`. They need no network or credentials. The Postgres tests run only when `GAWAH_TEST_PG_URL` points to a throwaway database.

</details>

<details>
<summary><b>Code map</b></summary>

| Folder | What's inside |
|---|---|
| `server/domain` | Rules: the record format, the Hindi number parser, station limits |
| `server/store` | Storage and the SHA-256 seal |
| `server/agents` | Gemini Live, the dial witness, Ask Gawah |
| `server/api` | Thin web routes |
| `web/` | Plain HTML, CSS and JavaScript |
| `ops/` | Deploy, smoke test, demo data, video and Gemini Enterprise tools |

</details>

<details>
<summary><b>Known limits</b></summary>

- Gemini Live runs from `us-central1` only.
- The demo service keeps data in temporary storage, so records reset when it scales to zero. Run `ops/tools/demo_seed.py` to refill it.
- Hindi and Hinglish are ready. Marathi, Gujarati and Tamil are beta.

</details>

---

<div align="center">

[Plan](docs/GAWAH_PLAN.md) · [Decisions](docs/adr/) · [Glossary](docs/GLOSSARY.md) · [Design](docs/design.md) · [Measurements](docs/measurements.md) · [Releases](docs/RELEASES.md) · [Verification](ops/submission/VERIFICATION.md)

**बोलो। दिखाओ। गवाह है।**

</div>
