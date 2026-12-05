# Demo video recorder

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
