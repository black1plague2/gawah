# Demo video recorder

## Narrated exports

The NARRATED pipeline reuses this recorder and its real page videos. It adds native-speed
Hindi audio capture, Vertex ADC narration, four named motion presets and final-file QA.
See [production decisions](PRODUCTION.md) and the [timecoded script](narration_script.md).
The older `compose.py`/`beats.json` route below remains available for the silent v3 cuts.

Install `ops/video/requirements.txt` in a separate media venv and install its Chromium
with `python -m playwright install chromium`. Use the app's shared Python for the
pinned Google SDK. Set the documented Vertex project/location variables in the process;
these tools do not read local environment or credential files.

1. Smoke the official service with `ops/tools/smoke.py <base> --expect-video`.
   Count today's `/api/rows` records; run `demo_seed.py` only when there are at most ten.
2. Run `record.py <official-base> --out <external>/recording-official --clip1 <r01.wav>
   --clip2 <r14.wav> --dial <d10.jpg>`. It captures real Live PCM and worker timestamps
   alongside the three page videos. The recorder saves two records and one review.
3. For the isolated tamper proof, start a dedicated local release-2.3 server with a fresh
   scratch `DATA_DIR`, seed it, then run `record_tamper.py http://127.0.0.1:<port>
   --data-dir <scratch> --out <external>/recording-tamper`. This command changes one
   local database value, waits for the real broken-chain badge and records that evidence.
4. With ADC and the app Python, run `narration.py generate --out <external>/voiceover`.
   It reuses matching cached segments, measures every generated WAV and refuses to clip
   an overlong sentence. `manifest.json` records the exact voice, copy and timings.
5. Render one complete preset with the media Python:

   ```text
   python ops/video/produce.py <external>/recording-official \
     --tamper-run <external>/recording-tamper --style A-paper --cut main \
     --voice-manifest <external>/voiceover/manifest.json \
     --clip1 <r01.wav> --clip2 <r14.wav> --out <external>/main-A-paper.mp4 --inspect
   ```

   Styles: `A-paper`, `B-kinetic`, `C-cinematic`, `D-grid`. Cuts: `main` (112 s),
   `short` (60 s), `teaser` (25 s, vertical), `backup` (112 s, captions without narration).
   Use A for the three companion cuts. All main presets share the same audio conform.
   A rerender needs the same source folders and voice manifest; no new Gemini calls.
6. `qa_inspect.py <final.mp4> --cut main --out <external>/inspection` checks ffprobe
   metadata, complete-file decoding, every-two-second frames and loudness, and extracts
   `final-audio.wav`. Pass `--ffprobe <exe>` if it is not on PATH. Inspect the real frames.
7. With the app Python and ADC, run `narration.py inspect <final-audio.wav> --cut main
   --out <external>/inspection/<name>/transcription.json`. Run this for every final cut;
   use `main` to compare the backup's caption-only narration and document its intentional
   absence. Reconcile the diff against the script, Hindi sources and actual audio energy.
   Machine transcription is a listening aid; it does not establish perceptual naturalness.
8. `qa_inspect.py --contact-main <external> --out <external>/inspection` builds the
   one-frame-per-beat/per-style sheet for the delivery README. Keep all output media,
   transcripts and source manifests outside git.

Focused offline tool checks: `python -m pytest ops/video -q`. Run the full app suite
before handing off. Media dependencies are optional for ordinary app-only development.

A scripted, repeatable way to make the Gawah demo video. One recording, many cuts.

```mermaid
flowchart LR
  A[record.py<br/>drives 3 browser pages] --> B[timeline.json<br/>marks and element boxes]
  A --> C[3 page videos]
  B --> D[compose.py]
  C --> D
  E[beats.json<br/>shots, captions, callouts] --> D
  D --> F[MP4 variants]
```

Nobody speaks and nobody films a phone. `record.py` opens three Chromium pages at once (the operator
phone, the dashboard, the register), plays a real Hindi voice clip into the operator page's normal
hold-to-speak path, picks the dial photo through the normal "Dial photo" button, and clicks through the
whole story. While it runs it writes down the time of each moment and where on screen each thing is.
`compose.py` then lays the pages out on paper, moves a slow camera over them, and draws captions,
callouts, the title card and the end card on top.

## What you need

- Python 3.12 and a separate venv (do not use the app's venv):
  `pip install playwright imageio-ffmpeg` then `python -m playwright install chromium`.
  `imageio-ffmpeg` carries its own ffmpeg, so nothing else is installed.
- A Python that has the app's `requirements.txt`, only to run the local server.
- Three files that are never committed: a voice clip for the first batch (`r01.wav`, "Batch 14, oven 2,
  180 degrees, 3 rejects"), a voice clip for the second (`r14.wav`, 210 degrees), and the dial photo
  (`d10.jpg`). They stay where they are; you pass their paths on the command line.

Everything the scripts write goes to `ops/video/out/`, which git ignores. Video, voice and photos are never
committed.

## Record against a local server (recommended, and required for the tamper beat)

The Cloud Run copy keeps its database inside the container, so the tamper beat only works locally.

1. Start a fresh, seeded local server (set the Google variables the app needs first: Vertex project,
   location, live and vision model names):

   ```
   python ops/video/local_server.py --python <app venv python> --data-dir <scratch folder> --port 8799
   ```

   It wipes the folder, seeds a believable day, prints `READY`, and keeps running.
2. Record (about 3 minutes; the dial check alone takes 10 to 45 s):

   ```
   python ops/video/record.py http://127.0.0.1:8799 --out ops/video/out/run1 \
       --clip1 <r01.wav> --clip2 <r14.wav> --dial <d10.jpg> --tamper --data-dir <scratch folder>
   ```

   Always start from a fresh server: batch 14 is saved during the run.
3. Cut the videos:

   ```
   python ops/video/compose.py ops/video/out/run1 --all --outdir <where the MP4s go>
   python ops/video/compose.py ops/video/out/run1 --variant classic --out classic.mp4   # just one
   ```

## Record against the official service later

`record.py` can point at the official URL, but think first:

- It writes real rows (batch 14 and a dial-mismatch batch) and a review, and it calls Gemini Live and Gemini
  vision on the official project. Run `ops/tools/demo_seed.py <url>` first if the day is empty, and expect the
  rows to stay on the page afterwards.
- `--tamper` needs the database file, so leave it off. The tamper beat then has no footage: either use a
  separate local recording for it (record locally, with `--tamper`, and compose from that run), or drop the
  `tamper_*` shots from `beats.json`.
- The operator page must be in Gemini Live mode (the recorder waits for it). On Cloud Run the first request
  can be slow while the service wakes up; the recorder waits up to 30 s for the page.

```
python ops/video/record.py https://gawah-508139759160.asia-south1.run.app --out ops/video/out/official \
    --clip1 <r01.wav> --clip2 <r14.wav> --dial <d10.jpg>
```

## How the voice reaches Gemini Live

Chromium's fake-microphone flags can only play one file per browser, and the second beat needs a different
clip, so the recorder replaces `getUserMedia` in the operator page with a stream that plays the chosen WAV
(`MIC_JS` in `record.py`). The page's own code does the rest (the audio worklet, the Live socket, the
tool calls), so it is the real path. It plays the clip 0.6 s after the mic opens so the first word is not
clipped, and the mouse is held until the clip ends.

## Changing the edit

Everything editorial is in `beats.json`:

- `shots`: which stretch of the recording (marks like `b2_readback-0.9`), which layout, how fast.
  `fit: 2.2` plays a long wait back in 2.2 seconds. A stretch that is skipped is simply not listed.
- `camera`: eased moves onto a named box (`focus`) with a limit on how far to zoom.
- `captions`: English with a Hindi line under it. `callouts`: a blue line that draws in around a named box
  with a short label. `tags`: small notes such as "sped up". `cover`: the panel that slides across the right pane
  when the dashboard changes to the register.
- `variants`: each output. A variant can be `from` another one with a different layout or a few shots
  dropped or retimed. `_nocap` on a variant name (for example `classic_nocap`) gives the same cut with no
  captions, for a voice-over.

The look is paper and ink: paper `#F5F3EC`, ink `#14171A`, one ink-blue `#2B3F8F`, Mukta from
`web/shared/fonts`. All motion is eased out over 300 to 600 ms.

## Files

| File | What it does |
| --- | --- |
| `record.py` | Plays the story in three pages, writes `timeline.json` and the raw videos |
| `compose.py` | Builds the layouts, camera moves, overlays and the final MP4s |
| `overlay.html` | The graphics (captions, callouts, cards, seal stamp), drawn from a frame time |
| `beats.json` | Shots, captions, callouts and the list of outputs |
| `local_server.py` | Starts a fresh seeded local server for recording |
| `fresh.sh` | Developer helper that restarts that server (Git Bash) |
