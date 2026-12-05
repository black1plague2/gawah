# Narrated demo production

The NARRATED brief authorizes seven private exports for hackathon judges: four 112-second
main films, a 60-second short, a 25-second vertical teaser and a captioned main backup.
English Kore narration explains a real Hindi worker exchange, independent photo witness,
sealed supervisor review, records-based answer and a separately labeled local tamper test.
The deadline is 6 December, about 18:00 IST. Videos are never uploaded by these tools.

The creative guide is Garv's `creative-studio-skills` repository, specifically
`START_HERE.md`, explainer-video and natural-voiceover and their local references.
Its brief → source ledger → measured timing → build → inspect → handoff contract applies.
The supplied four visual directions are the approved production scope; minor type,
layout and motion decisions are reversible builder choices.

## Evidence and timing

- Product terms follow `docs/GLOSSARY.md`. A draft becomes a record only after Haan.
  A review adds a sealed decision; it does not overwrite the original observation.
- Claim sources are the latest `ops/lanes/STATUS.md`, `FINAL-VERDICT.md` and README
  Measured section. The timecoded script contains the claim and pronunciation ledgers.
- Official smoke: all checks passed, 5 December 2026. `/api/rows` already had 18 records
  for today; seed was skipped. The recording uses the normal operator, dashboard and
  register screens against the official service.
- Actual captured witness: 175°C versus spoken 210°C, flagged, then supervisor reviewed.
  The recorded result replaces the older demonstration's assumed 180°C.
- A separate local server uses app source identical to `gawah-release-2.3` (checked with
  `git diff gawah-release-2.3 -- server web`). Its dedicated scratch database is changed
  by one degree; the real dashboard reports the broken chain. Official data is untouched
  by this tamper operation.
- Read-back chunks retain their original PCM. Network silence is removed between chunks;
  no worker or narrator is accelerated or truncated. Original audio is ducked under
  narration, with the first main exchange clear from 12 to 25 seconds.
- Main beat starts: problem 0, Live 8, Hindi 12, confirmation 25, witness 34, review 47,
  analyst 59, tamper 73, noise 84, architecture 93, tagline 105; end 112 seconds.
- Savings are modeled, never measured. The noise result is 11/12 beside a mixer grinder,
  one speaker, scripted lines; a real factory floor remains unproven.

## Module interfaces

`record.py` remains the single real app recorder. It adds socket audio capture and exact
worker playback timestamps to its existing timeline. `audio.write_live_audio` preserves
streamed chunks; `styles.edit_plan` defines the shared story; `narrated.py` conforms the
recorded marks to that plan and evaluates motion. Its `.edit.json` is also the mixer input.
`audio.mix_audio` preserves native-speed speech and ducks originals only under narration.
`produce.py` renders and muxes one complete named preset in one command.

Narration is generated through Vertex AI with ADC and `genai.Client()`. No key, credential
file or local environment file is opened. See the script for verified SDK fields and
official model documentation. Speech generation and final transcription are explicit
network commands; offline tests use synthetic WAVs and injected Google responses.

## Inspection and delivery

Build A through final inspection first, then B/C/D, short, teaser and backup. Run
`qa_inspect.py` on every export: metadata/duration, complete decode, loudness, extracted
audio, every-two-second frames and beat sheets. Run blind Vertex transcription on each
final audio and reconcile its diff with the script and actual source audio. ASR can
hallucinate in silence: a transcript alone cannot establish speech presence or naturalness.
Record any direct-listening limitation; never label that check passed based on a waveform.

All media, manifests, transcripts and delivery README live outside git under
`gawah-lanes/video/v4-narrated`. Commit only tools, source scripts and documentation.
The standing common/AGENTS rule forbids lane merges and pushes; leave integration to
the integrator despite the contradictory ticket footer.
