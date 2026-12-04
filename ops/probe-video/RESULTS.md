# Gemini Live video probe (Vertex AI, ADC, us-central1, gemini-3.8-live)
Scripts: vprobe.py (direct / adk / vision / long modes), cfgprobe.py. Raw runs: runs.jsonl, long.json. google-genai 3.7.0, google-adk 2.16.0.

## Verdict: GO, with constraints
Live accepts image/jpeg frames at 1 fps alongside push-to-talk audio, both directly and through ADK Runner.run_live. The model reads a clear dial correctly (180 for d01), and says "unreadable" for the thumb-covered dial (d07) when it has no speech to copy from.

Design constraints:
1. Do NOT trust the model's spoken dial value as the record. Ground truth for the record must stay the witness photo path (or a separate vision call). In the voice+frame runs the model echoed the number the user spoke ("180") even for d07 (unreadable) and d03 (true 190). It is a sycophancy risk: when speech and image are both present, speech wins.
2. Use the live video only for assistance, such as "show the dial", or a mismatch prompt. For a reliable check, run a vision-only question (frames + text, no spoken number), which read d01=180, d03=200 (true 190, parallax), d07=unreadable.
3. Send JPEG frames at most 1 fps, 768 px long side, quality 80 (about 69 KB per frame; d01 source was 429 KB). Send frames only while the camera view is open, not for the whole shift.
4. Enable context_window_compression (SlidingWindow) and session_resumption in RunConfig for any session over 2 minutes (docs cap audio+video at 2 min without compression). Handle GoAway (sent 60 s before close).
5. Frames and audio can be sent at any time. Do not send activity_start/activity_end without audio: it closes the session with 1007 "No audio present in the turn".
6. ADK emits output transcription twice per turn (partial plus aggregated), so de-duplicate, as the existing ws_live.py should already do via `finished`.

## 1. API shape (installed source)
- google-genai `live.py:251`:
  `async def send_realtime_input(self, *, media: Optional[types.BlobImageUnionDict]=None, audio: Optional[types.BlobOrDict]=None, audio_stream_end: Optional[bool]=None, video: Optional[types.BlobImageUnionDict]=None, text: Optional[str]=None, activity_start=None, activity_end=None)`. Exactly one argument per call (raises ValueError otherwise). The docstring says audio and video tokens are added "when they become available", so ordering is not deterministic.
- Frame: `await s.send_realtime_input(video=types.Blob(data=jpeg_bytes, mime_type="image/jpeg"))`. `media=PIL.Image` also works per docstring.
- ADK `live/live_request_queue.py:100`: `def send_realtime(self, blob: types.Blob) -> None`. So `queue.send_realtime(types.Blob(data=jpeg, mime_type="image/jpeg"))`.
- ADK `models/gemini_llm_connection.py:168-189`: for Gemini 3.x Live, blobs with mime `audio/*` go to `send_realtime_input(audio=...)`, `image/*` go to `send_realtime_input(video=...)`, anything else is dropped with a warning ("Blob not sent. Unknown or empty mime type"). Other models use `media=`.
- RunConfig (`adk/agents/run_config.py`) has `session_resumption` (:184) and `context_window_compression` (:190).
- Docs: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/live-api lists input "images/video (JPEG 1 FPS)". gemini-3.8-live is GA and recommended.

## 2. Does it accept frames with audio? YES
Direct google-genai and ADK run_live both ran with 3 s of 1 fps frames, then activity_start, 6.66 s of 16 kHz PCM in 40 ms chunks (one more frame mid-speech), then activity_end. No errors, normal audio reply and transcripts. Input transcription was correct: "batch 14 oven do 180 teen reject".
ADK note: `Root node a was cancelled by an external cancellation` printed at shutdown (harmless, from my q.close and task cancel).
image/webp was also accepted without error in 3 s (not checked for use), so there was no strict mime rejection. Stick with JPEG.

## 3. Quality (r01 audio plus frames, one run each unless stated)
| path | dial (true) | model said | first audio after activity_end | turn_complete |
|---|---|---|---|---|
| direct | d01 (180) | "The dial is set to 180 degrees." | 1.47 s | 9.95 s |
| direct | d03 (190) | "180 degrees" | 1.45 s | 10.27 s |
| direct | d07 (covered) | "180 degrees" (WRONG, copied from speech) | 1.62 s | 9.29 s |
| ADK | d01 | "180 degrees" | 1.23 s | 7.81 s |
| ADK | d07 | "180 degrees" (WRONG) | 1.32 s | 10.2 s |

Vision-only control (3 frames, then text "What is the dial reading?" via `send_realtime_input(text=...)`, no activity markers; instruction: read only from image):
| dial | answer | first response |
|---|---|---|
| d01 (180) | "Reading: 180 C" | 0.89 s |
| d03 (190) | "Reading: 200 C" (parallax, off by 10) | 0.83 s |
| d07 (covered) | "Reading: unreadable" | 0.90 s |

Latency end-of-audio to first audio is about 1.2 to 1.6 s with video present. This is similar to the earlier audio-only probe (about 1.5 s). The 7 to 10 s turn_complete is the length of the spoken reply, not latency.
Only n=1 to 3 runs per case. This is a sanity check, not accuracy statistics.

## 4. Session limits
Official docs (https://docs.cloud.google.com/vertex-ai/generative-ai/docs/live-api/start-manage-session):
- Without compression: audio-only 15 min, audio+video 2 min (token limits). Connection about 10 min.
- 128k token context. Context window compression (sliding window; trigger_tokens 5,000 to 128,000) makes sessions effectively unlimited. Session resumption works across connections (handle valid up to 24 h, reconnect window about 10 min). GoAway is sent 60 s before close. Best-practices page: `SessionResumptionConfig(transparent=True)`; compression loses history.
- Not stated for 3.8 specifically, but the doc applies to Live API models generally.

Measured: one session with 1 fps JPEG frames only (no audio), no compression: stayed open for the full 192 s (185 frames sent, no GoAway, no error) and I closed it myself. So the 2-minute audio+video cap was NOT hit at 1 fps (the cap is token-based and about 258 tokens per frame is small). A session with continuous audio plus frames would hit it sooner, so still configure compression.
Config check (cfgprobe.py): connect with `ContextWindowCompressionConfig(trigger_tokens=100000, sliding_window=SlidingWindow(target_tokens=40000))` plus `SessionResumptionConfig()` plus 8 frames: accepted, no errors. No resumption handle arrived in 8 s (handles probably follow turns), so resume itself is NOT verified.

## 5. Blockers
- Nothing blocking. Only issues: speech-over-image bias (above), `activity_start/end` with no audio gives 1007, ADK duplicate transcript text, and resumption not exercised.
- ws_live.py currently rejects binary/JSON photo frames ("Live photos are not available"). Needs a new protocol message or a binary frame type, and live_protocol.py is frozen, so it requires an integrator decision.

## Working snippets
```python
# direct
await s.send_realtime_input(video=types.Blob(data=jpeg, mime_type="image/jpeg"))
await s.send_realtime_input(activity_start=types.ActivityStart())
await s.send_realtime_input(audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))
await s.send_realtime_input(activity_end=types.ActivityEnd())
# ADK
queue.send_realtime(types.Blob(data=jpeg, mime_type="image/jpeg"))
rc = RunConfig(..., context_window_compression=types.ContextWindowCompressionConfig(
        trigger_tokens=100000, sliding_window=types.SlidingWindow(target_tokens=40000)),
    session_resumption=types.SessionResumptionConfig())
# frame prep: PIL im.thumbnail((768,768)); im.save(buf,"JPEG",quality=80)
```
