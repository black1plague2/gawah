# VIDEO lane: show the dial live while you speak

Base: tag `gawah-release-1`. Worktree `Documents\gawah-wt\video`, branch `gawah/video`. The official deployed build must not change. The feature is **off by default** (env `GAWAH_LIVE_VIDEO=1` turns it on), so release behaviour is identical when the flag is unset.

Read first: `C:\Users\GARV BANSAL\Documents\gawah-lanes\probe-video\RESULTS.md` (a real probe on our project, 4 Dec, with working code and installed-source line refs), `server/api/ws_live.py`, `server/agents/live_agent.py`, `server/agents/witness.py`, `web/station/live.js`, `witness.js` and `station.js`. Verify the API shapes against the installed google-genai 3.7.0 and google-adk 2.16.0 source, and cite file:line in your report.

## The one rule that matters

The probe showed that when a worker *speaks* a number while the camera shows the dial, Live repeats the spoken number. It said "180" for a thumb-covered dial, and "180" for a dial at 190. **So Live's own view of the dial is never evidence.**
- The record's dial check stays the existing server-side witness check: one still image sent to the vision model with no spoken number, which read d07 as unreadable and d01 correctly. It is sealed with the photo hash, exactly as today.
- Live uses the video only to *guide*: "show me the dial", "move closer", "the dial is covered".

## What to build

1. **Protocol (additive; approved by the integrator for this lane only).** Add a client message to `server/domain/live_protocol.py`: `Frame {type:"frame", jpeg_b64: str}`.
   - Server checks: the feature flag is on; the decoded size is ≤150 KB; it starts with the JPEG magic bytes FF D8; at most 2 frames per second per connection (drop extras silently).
   - Accept frames at any time in a session, inside or outside a talk activity.
   - Forward with `LiveRequestQueue.send_realtime(types.Blob(data=jpeg, mime_type="image/jpeg"))`.
   - Never store or log frame bytes.
   - With the flag off, keep today's behaviour: "Live photos are not available".
   - Never send activity_start or activity_end without audio: the probe showed it closes the session with 1007.
2. **Session length.**
   - When video is on, set `context_window_compression` (sliding window) and `session_resumption` in the ADK RunConfig. The probe found both fields in `adk/agents/run_config.py`.
   - Handle GoAway by closing cleanly, so the client's existing fallback and reconnect path runs. The held photo survives a reconnect, from the FIX lane.
   - Report whether real resumption worked.
3. **Prompt.** Add to the Live prompt(s) in `server/agents/prompts/`, using the `writing-for-agents` skill: "You may receive camera frames. Use them only to help the worker show the dial clearly (ask them to point the camera at the dial, move closer, or uncover it). Never say a dial number, and never say whether the dial matches; the dial check is done separately." Add a test that this rule is present.
4. **Config.** `/api/config` exposes `engines.live.video: true` only when the flag is set and Live is configured.
5. **Client: a "Show dial" camera view** (new module `web/station/camera.js`; small hooks in station.js and live.js).
   - The button appears in the actions row next to "Dial photo", only when `engines.live.video` is true and the engine is Live.
   - It opens the rear camera (`facingMode: "environment"`) in a preview inside the operator page, about 4:3, under the value boxes.
   - While the preview is open, send 1 frame per second: canvas, longest side 768 px, JPEG quality 0.8, via `live.frame(b64)`.
   - Stop sending when the preview closes. Close it automatically after a save or discard, or after 90 s.
   - **Auto witness:** when a complete draft with a temperature arrives while the preview is open, capture one full-quality still from the stream (longest side 1600 px). Upload it through the existing `POST /api/witness` path, reusing `witness.js`'s upload function, then call `live.witness(id)`. The witness message area shows the result exactly as the manual photo does today.
   - The manual "Dial photo" button keeps working, unchanged.
   - Camera permission denied: show a plain message and keep everything else working.
   - Stop all camera tracks on close.
6. Do not touch the seal, the store, the confirm rules or the save guard: only a Haan tap or a pure yes/no answer confirms.

## Tests (no network; mock ADK and Gemini)

**Server:**
- a frame with the flag off is rejected as today;
- with the flag on: a valid JPEG is forwarded as an image/jpeg Blob;
- non-JPEG is rejected, and over 150 KB is rejected;
- a third frame within one second is dropped;
- RunConfig has compression and resumption only when the flag is on;
- the config flag;
- the prompt rule is present.

**Browser fakes**, following `tests/test_live_browser.py`:
- frames go at about 1 per second only while the preview is open, and stop on close;
- a complete draft with the preview open triggers exactly one still upload, then `live.witness(id)`;
- camera denied leaves the page usable;
- the button is hidden when `engines.live.video` is false.

The full suite is green: `.venv\Scripts\python -m pytest -q`.

## Real check (do it if your environment allows, otherwise say so)

Run the probe's approach through the app server: with the flag on, open a WS session, send frames of `gawah-lanes\voice\dials\d03.jpg`, and send `gawah-lanes\voice\wav\quiet\r01.wav` (which says 180). Confirm:
- Live speaks no dial number;
- the witness upload of the d03 still marks the record `needs_review` with a mismatch (the model reads 190–200);
- the saved row carries photo_sha256 in the seal.

Never commit the voice recordings or dial photos.

## Out of scope

Continuous video for the whole shift, recording or storing video, any decision made by Live from the image, and other pages.

Finish with the common.md report. Note the protocol addition and the flag in HANDOFF, and record "dial view" in docs/GLOSSARY.md.
