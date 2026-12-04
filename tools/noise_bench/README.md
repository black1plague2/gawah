# Gawah noise bench

This bench measures transcription followed by Gawah's production parser as
factory noise rises. It does not write production records or exercise the
worker's confirmation, witness check, or save flow.

Run from the repository root, on the repo virtual environment. Install the
application's development requirements first, then the optional bench packages:

```powershell
.venv\Scripts\python -m pip install -r tools/noise_bench/requirements.txt
.venv\Scripts\python -m tools.noise_bench generate-noise
.venv\Scripts\python -m tools.noise_bench run --engines fake --snr 20,0
```

The fake engine returns one fixed transcript regardless of audio or reference.
Its deliberately imperfect scores validate mixing, parsing, caching and reports;
they are not speech-recognition accuracy. A run writes resumable JSONL journals
under `bench/results/<UTC date>/`, `docs/measurements.md`, and the chart
`docs/img/noise_accuracy.png`.

## Corpus and real recordings

[`bench/corpus.json`](../../bench/corpus.json) is a list of utterances. Each has
an `id`, repository-relative `path`, reference `transcript`, `lang`, `station`,
`source` (`synthetic` or `real`), and `expected` production fields. The five
seed clips come from `web/samples/*.m4a`; their texts match
`server/domain/samples.json`. All five are synthetic voices, not factory-floor
recordings. M4A decoding uses the ffmpeg binary supplied by imageio-ffmpeg.

`s3` intentionally lacks a temperature. `s3b` is its temperature follow-up and
contains an oracle `prior` draft and `ask: "temperature_c"`. Scoring supplies
that draft to the existing parser. This isolates recognition of the follow-up;
it does not measure errors propagated from recognition of the preceding clip.

Garv's [30-line script](../../bench/RECORDING_SCRIPT.md) and
[recordings CSV](../../bench/real/recordings.csv) cover ten Hindi, ten Hinglish,
and ten English utterances. Store each recording as
`bench/real/<speaker>/<id>.wav`. The CSV is a recording checklist; all rows start
as `recorded=false`, so it must not be described as collected data. After
recording, correct the transcript to what was actually said, record conditions,
mark the row recorded, and add its metadata and numeric expected fields to
`bench/corpus.json` with `source: "real"`. CSV rows are not imported automatically.
Use a different ID and path for every recording or recording condition. Keep a
quiet source set to mix with noise; a floor recording already includes its own
background and adding noise cannot establish its original SNR.

Real speech and floor-noise WAVs are gitignored. Do not commit personal or large
recordings. Keep references and metadata under review. No real recordings ship
with this seed corpus.

## Noise and SNR

`generate-noise` creates small deterministic 16 kHz mono PCM WAVs for motor hum
(50 Hz harmonics plus pink noise), extraction fan, impact clatter, and compressor
hiss. Drop additional WAV recordings in `bench/noise/real/` to include them.
The mixer scales noise against the speech's active-part RMS and writes 16 kHz
mono PCM. The default comparison uses 20, 10, 5 and 0 dB SNR. Synthetic noise
and a five-clip corpus are a controlled experiment, not a claim about every
factory or speaker.

## Model runs and call budget

Google engines use Vertex AI with Application Default Credentials only. Configure
the process environment with `GOOGLE_GENAI_USE_VERTEXAI=TRUE`,
`GOOGLE_CLOUD_PROJECT=project-87422f42-5bfb-4827-875`, and
`GOOGLE_CLOUD_LOCATION` for your Vertex region. `GAWAH_GEMINI_LOCATION`, when
set, overrides that location. ADC must load successfully; otherwise engines skip
with a clear message. Do not put credentials in the manifest, command arguments,
or result journals. The CLI does not load local environment files.

Gemini Live requires a regional Vertex endpoint such as `us-central1`; the
foundation's `global` location is not supported for Live. Flash may use global.

```powershell
.venv\Scripts\python -m tools.noise_bench run --engines gemini_live,gemini_flash --snr 20,10,5,0 --limit 5 --max-calls 200 --dry-run
.venv\Scripts\python -m tools.noise_bench run --engines gemini_live,gemini_flash --snr 20,10,5,0 --limit 5 --max-calls 200
```

`--limit` limits utterances. Each selected engine/noise/SNR/utterance combination
uses a separate call. A dry run plans work without making Google calls. The hard
cap counts attempted/reserved calls in the selected result directory across
resumptions, with an absolute ceiling of 200; failed attempts also consume the
budget. The cap is a request limit, not a monetary budget.

The adapters share `transcribe(pcm16_16k, lang) -> text`. Live sends explicit
activity start/end with input transcription enabled and ignores generated audio.
Live was verified to return input transcription as chunks without ever setting
`finished`, so the adapter finishes 1.5 s after the first model `turn_complete`
(or at `finished`, if it ever arrives); latency is measured from sending
activity-end to the last transcript chunk.
Flash supplies a WAV audio part to one `generate_content` request for verbatim
transcription. Neither model's availability or quality is established by fake
engine results. See the generated measurement report for the exact verified SDK
shapes and the integration checks still pending.

## Clean, real-noise and Garv's recordings

`--snr clean,20,0` adds an unmixed condition (one call per clip and engine);
`--noises motor,fan` selects noise stems. A clip with `native_noise` in the
manifest was recorded in real noise: it runs once, as-is, and is never mixed.
[`bench/corpus_garv_quiet.json`](../../bench/corpus_garv_quiet.json) and
[`bench/corpus_garv_mixer.json`](../../bench/corpus_garv_mixer.json) hold Garv's
12 production lines recorded quietly and beside a kitchen mixer grinder; their
WAVs live under the gitignored `bench/real/garv/{quiet,mixer}/`. Live needs
`GAWAH_GEMINI_LOCATION=us-central1`; Flash may use `global`, so run them as
separate commands against the same `--results-dir`.

## Resume, rerun and reports

```powershell
.venv\Scripts\python -m tools.noise_bench run --engines fake --snr 20,0 --manifest bench/corpus.json --results-dir bench/results/local-check
.venv\Scripts\python -m tools.noise_bench report --results-dir bench/results/local-check --output docs/measurements.md --chart docs/img/noise_accuracy.png
```

Repeat the same run with the same result directory to resume cached work. Errors
and crash reservations are terminal cached attempts, preventing accidental paid
retries. Choose a new directory for an intentional rerun. An exclusive `.run.lock`
prevents concurrent writers. If a process crashes, remove a stale lock manually
only after confirming no bench runner is alive. Do not edit journals to reset
budgets. Raw journals and mixed audio stay local under the bench ignore rules.

Reports group results by engine and SNR and label synthetic and real speech.
They include exact field accuracy, all-fields-correct utterances, WER and median
Live latency. WER compares reference text with recognized text; equivalent Hindi
and Latin spellings or spoken words and digits can differ while parsed fields
are correct. Failed engine calls are reported separately from completed scores.
Fake results never establish model or real-floor accuracy.

## Offline checks

```powershell
.venv\Scripts\python -m pytest -q tests/test_noise_bench.py
.venv\Scripts\python -m pytest -q
```

Unit tests use fake or mocked engines with no credentials or network. Real
Gemini calls, real-floor recordings, and live-URL verification are separate
integration/release checks.
