# NARRATED lane: re-record the Gawah demo videos with narration

**Branch:** `gawah/narrated`, cut from `gawah/integration` (same commit as `main` on black1plague2/gawah), in worktree `Documents\gawah-wt\narrated`.

**Deadline:** the final video is needed by Sun 6 Dec 2026, about 18:00 IST, leaving Garv time to upload and submit before 23:59.

Garv wants the demo videos **re-recorded, with narration this time**, made with **his creative skills repo**.

## Read first

1. `ops/HANDOFF_FOR_CLAUDE.md` (sections 1, 4 and 6) and `ops/lanes/common.md`. Their rules bind you.
2. `ops/video/README.md`, `record.py`, `compose.py` and `beats.json`. This is the existing scripted recorder: one real recording through the normal app paths, then many cuts. Reuse it; don't rebuild it.
3. **Garv's creative repo**, https://github.com/black1plague2/creative-studio-skills (public).
   - Clone it read-only to `C:\Users\GARV BANSAL\Documents\creative-studio-skills`. If the folder already exists, run `git pull` instead.
   - Read `START_HERE.md`, `AGENTS.md` and `README.md`, then the two skills this job needs:
     - `skills/explainer-video` (primary);
     - `skills/natural-voiceover` (narration), including their `references/`.
   - Follow their production contract: brief, source ledger, timing plan, build, inspect, handoff.
   - Do not load the other skills unless one is a real dependency.
4. The previous cuts, in `gawah-lanes\video\v3-final`. Use them as a reference for shots and pacing, and improve on them.

## Defaults (Garv can override)

- **Narration language:** English, so the judges follow it. The worker's Hindi voice clips and Gawah's Hindi read-back stay audible, ducked under the narration but never removed.
  - Add English captions for every Hindi line.
- **Narration voice:** a natural AI voice generated through **Google Cloud on Vertex AI with ADC**.
  - Options: Gemini TTS, or Cloud Text-to-Speech Chirp 3 HD.
  - Verify the model ID and API shape against the installed package source or the official docs, and cite them.
  - **No API keys**, no third-party voice services, and no cloning of any real person's voice.
  - Pick one voice and keep it in every cut.
- **Facts:** the narration may claim only what is verified in the latest entries of `ops/lanes/FINAL-VERDICT.md` and `ops/lanes/STATUS.md`, and in the README's "Measured" section.
  - Examples of what's allowed: "only a Haan tap or a plain yes or no saves"; "the dial is read without the spoken number"; "a SHA-256 chain"; "the read-back starts in about 2 seconds"; "the savings are modelled, not measured".
  - No invented customers, pilots or numbers.

## Cuts to deliver

Deliver them to `gawah-lanes\video\v4-narrated\`, never into git.

1. **Main, 16:9, 1:45–2:00 (the hard limit is 2:00):**
   - the problem;
   - a Live Hindi log with read-back and Haan;
   - a dial-photo mismatch going to Needs review;
   - a supervisor review, sealed;
   - Ask Gawah answering from the records;
   - the tamper test breaking the seal;
   - the noise result in one line;
   - architecture with Gemini Live, ADK and vision on Vertex AI;
   - the tagline "Bolo. Dikhao. Gawah hai."
1b. **Style versions of the main cut (Garv's request).** Make at least **4** versions of the main video. They share the same recording, story and narration track, but each has its own clearly different visual style, animation language and transitions. **Each version must be rich in motion.** Use plenty of these, matched to the style, not one effect repeated:
   - camera moves: push-ins on the element being discussed, pans across the dashboard, parallax;
   - transitions: whip pans, wipes, masks and shape reveals, match cuts (the phone value becomes the dashboard row), zoom-throughs and light leaks (only where they suit the style);
   - animated graphics: highlight boxes that draw themselves, arrows, callouts, lower thirds, number count-ups (savings, rejects), check marks for the seal, a red break on the tamper beat, and the architecture diagram building node by node;
   - kinetic typography for the key lines ("Haan saves. Nothing else does.", "Bolo. Dikhao. Gawah hai.");
   - captions animated in step with the narration.

   **Suggested styles.** Pick four that differ in layout, type and motion, not just colour:
   - **A. Paper and ink:** the app's own v3 look, with stamps, ruled lines and ink-draw reveals.
   - **B. Kinetic type:** bold typographic storytelling, with fast cuts on the beat.
   - **C. Cinematic product:** a dark stage, device mockups, slow depth-of-field moves and glows.
   - **D. Split and grid:** phone, dashboard and register side by side, with synced highlights and grid-snap transitions.

   **Rules for every version:**
   - Every effect must serve the story, and motion must never hide the thing being explained.
   - Keep text readable: at least 2 s on screen for each caption line.
   - Every version stays within 1:45–2:00.
   - Implement the styles as named presets in `compose.py` (or a new `styles/` module), so any version can be re-rendered with one command.

   **Name the files** `main-A-paper.mp4`, `main-B-kinetic.mp4` and so on. In the folder `README.md`, put a contact sheet (one frame per beat per version) and one line saying what makes each version different. Recommend one, with a reason.
2. **Short, 16:9, about 60 s:** the same story with fewer beats, in the style you recommend.
3. **Vertical teaser, 9:16, 20–30 s,** for social posts.
4. **Main without narration:** a backup with captions only.

Also deliver, next to the videos:
- `narration_script.md`: every line with its timecode;
- the voiceover audio files;
- a `README.md` saying which file is which.

## How to record

- **Record against the official service:** https://gawah-508139759160.asia-south1.run.app.
  - First run `python ops/tools/demo_seed.py <url>`, so the dashboard holds a believable day. **Skip this** if `/api/rows` already shows more than 10 records from today: the WRAPUP lane may have loaded them already.
  - If the official service fails a smoke check (`ops/tools/smoke.py`), record against a local server running `gawah-release-2.3` instead, as `ops/video/README.md` explains. Say so in your report.
- **Media** stays in `gawah-lanes\voice`: `wav\quiet\r01.wav`, `r14.wav` and `dials\d10.jpg`. The dial bench showed d10 is reliable and d03 is not.
- **The dial check takes 9–55 s.** Cut the wait in the edit, and say "a few seconds later" only if it's true in the edit.
- **Write the narration to fit the shots:** time each line against the recorded timeline, and leave the Hindi read-back audible in the clear.

## Inspect before handing off (the creative contract requires it)

- **Watch the frames.** Extract a frame every 2 s from each cut, check that captions and callouts never cover the thing being shown, and fix what's wrong.
- **Listen by machine.** Transcribe the final audio of each cut with Gemini on Vertex (ADC), and diff it against `narration_script.md`. The narration must be complete, with no clipped words, and the Hindi lines present.
- **Check levels.** Measure loudness with ffmpeg `loudnorm`, aiming for about −16 LUFS integrated, with no clipping.
- **Check durations** with ffprobe, against the limits above.
- **Run every inspection on every style version.** Order the work so time can't run out: build the full pipeline and **style A** end to end first, then add B, C and D, then the short, the teaser and the backup.

## Finish

- **Commit only code and docs:** recorder changes in `ops/video/` and the narration script. Never commit video, audio, voice recordings or photos; check `.gitignore`.
- Run the full suite; it must stay green.
- Append a line to `ops/lanes/STATUS.md` (format in handoff §6) and copy it to `gawah-lanes\STATUS.md`.
- Merge `gawah/narrated` into `gawah/integration` with `--no-ff`, provided the suite is green and the diff touches only `ops/`.
- Then `git push gawah gawah/integration:main gawah/narrated`. **Push only to the `gawah` remote, never to `origin`.**
- Report:
  - each cut's path, duration and resolution;
  - the voice used, with the model and API you verified;
  - what you inspected and how;
  - anything you couldn't do.

## Never

- Upload or publish any video.
- Deploy, or change Cloud Run, IAM or billing.
- Use API keys.
- Open any `.env*` file except `.env.example`, or any credential file.
- Change app code. If the app misbehaves during recording, report it with evidence and record locally instead.
