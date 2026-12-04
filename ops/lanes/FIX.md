# FIX lane: operator screen bugs found in the live test (4 Dec)

Base: `gawah/integration` at 704bdd5 (all lanes plus the L4 restyle merged; 1119 passed, 17 skipped). Worktree: `Documents\gawah-wt\fix`, branch `gawah/fix`.

Files you may change: `web/station/live.js`, `web/station/station.js`, `web/station/witness.js`, `web/station/speech.js`, `web/station/station.css` (only for item 5), `tests/test_live_browser.py` and new tests under `tests/`. Do not change `server/`, `server/domain/live_protocol.py`, `contracts.py` or any other page. Keep every id and hook that L4 kept (mic, yes, no, yesno, typed, engine, prompt, error, dial-photo, dial-file, witness-message, downtime).

Read `web/station/live.js`, `station.js` and `witness.js` in full first. The browser tests in `tests/test_live_browser.py` run these modules in Node with fakes: extend them test-first for every item below.

## 1. Only one voice at a time (the bug Garv heard)

What was measured: the server sends one Live read-back in one voice (checked on 3 recordings). In the browser, though, a second voice can play at the same time:
- a sample clip (`playClip` in `runSample`, a computer-voice recording) is not stopped when Live audio starts;
- Live audio is not stopped when a sample clip starts;
- `witness.js` reads mismatch and unreadable warnings aloud with `speech.speak` even in Live mode.

Rule: the operator page plays at most one sound.
- Starting a sample clip flushes Live playback (`live.flush()`).
- The first Live audio frame stops any sample clip that is still playing and calls `speech.stopSpeaking()`.
- In Live mode the witness warning is shown on screen only, never spoken by the browser. In browser mode, keep the current spoken warning.
Test it: a sample clip, then Live audio arriving, leaves only the Live audio playing; Live audio, then a sample tap, leaves only the clip.

## 2. Samples must work with Live

Today, in Live mode, `runSample` plays the clip and then sends only its text (`live.text(s.text)`). Live gave no reply to that in the browser on both builds.

Make a Live-mode sample behave like a real voice:
1. Fetch the clip and decode it with `AudioContext.decodeAudioData`.
2. Downmix it to mono and resample it to 16 kHz PCM16.
3. Send it in 640-byte (20 ms) frames, paced in real time, between `activity_start` and `activity_end`, followed by the same 25 frames of silence that `listen()` sends.

Put this in live.js as a small exported function, for example `live.speakClip(url)` that returns a promise, reusing the same send and tail code as `listen()`. Show the sample's words as before while it streams. If decoding fails, fall back to `live.text(s.text)`. Browser mode is unchanged.

Test it with fakes: a decoded buffer at 44.1 kHz and one at 48 kHz both produce 640-byte frames with the right frame count, then `activity_start`, then the frames, then 25 silent frames, then `activity_end`.

## 3. A rejected photo must not end the Live session

The server sends `{"type":"error","error":"invalid_witness",...}` when a photo id is reused or forged (see `server/api/ws_live.py` around line 132). live.js treats every `error` message as fatal (`fail()`), which drops the user into browser mode.

Change: for `invalid_witness`, keep the session open. Pass the message to `onMessage`. station.js then shows a plain message in `#witness-message` ("This photo was already used or has expired. Take a new photo."), clears the held photo and stays in Live. Every other error stays fatal.

## 4. Reconnect keeps the held photo

`witness(id)` sends the id once, or holds it until the socket connects. If the socket drops and reconnects before the record is saved or discarded, the server no longer has the photo.

Keep the last photo id in live.js and send it again on every new connection, until a `saved` message or a discard (`tool` with `result.status === "discarded"`) arrives, or an `invalid_witness` error is received. Then forget it.

## 5. Small polish (only after 1–4 are green)

- witness.js: replace the hard-coded `#b42318` (two places) with `var(--danger)`.
- At 375 px the sample buttons are cramped. Let them wrap or stack in station.css without changing the v3 look.

## Not in scope

No server changes; no protocol changes; no new features. Do not change how a record is confirmed: only a Haan tap or a pure yes/no answer confirms.

## Done when

- The full suite is green (`.venv\Scripts\python -m pytest -q`), with the new tests for items 1–4.
- `node --check` passes on every changed JS file.
- WORK_LOG and HANDOFF are updated.
- Your report lists each item as done or not done, with the tests that prove it. Claude will verify in a real browser against Gemini Live after you finish.
