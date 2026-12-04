# Gemini Live and ADK facts (checked 4 Dec 2026)

Docs moved: ai.google.dev/gemini-api/docs/* now goes to aistudio.google.com/docs/*, and google.github.io/adk-docs goes to adk.dev. Check model IDs against these pages before coding.

## Live models
- `gemini-3.8-live`: stable on AI Studio and Vertex, listed by ADK. **Default.**
- `gemini-4-live`: newest, "Stable" on its model page. It is not on ADK's model list, so test it before using it. VAD is tuned for noisy lines, and it has 2000+ voices.
- `gemini-2.5-flash-native-audio-preview-12-2025`: the only model with affective dialog.
- Proactive audio is always on for 3.8 and 4. Setting it false errors. The prompt must say to always acknowledge a log request.
- `speech_config.language_code="hi-IN"` works on 4-live and 3.8-live. Without it, voices default to en-US.

## Audio and sessions
- Input: PCM16 LE, 16 kHz (`audio/pcm;rate=16000`), sent in 20–40 ms chunks. Output: PCM16 at 24 kHz.
- Images: JPEG or PNG, at most 1 fps, `send_realtime_input(video=Blob(...))`.
- Limits: audio-only sessions last 15 minutes and audio+video 2 minutes without compression, about 10 minutes per connection. Use `context_window_compression=SlidingWindow()` and `session_resumption` (handle valid 2 hours). The server sends GoAway before disconnecting.
- VAD: `realtime_input_config.automatic_activity_detection` (`disabled`, `start/end_of_speech_sensitivity`, `prefix_padding_ms`, `silence_duration_ms` 500–800). Push-to-talk: `disabled=True` plus `ActivityStart`/`ActivityEnd`.
- Barge-in: the server sends `server_content.interrupted`. Flush playback and drop pending tool calls.
- Transcription: `input_audio_transcription={"custom_vocabulary":[...]}` (about 100 terms works best) and `output_audio_transcription={}`.
- Tools: `function_declarations`. `behavior` can be BLOCKING or NON_BLOCKING; NON_BLOCKING is the default on 3.8 and 4. Google Search can be combined with them. No structured output and no code execution on 4-live.

## ADK (v2.16.0, 3 Dec 2026)
- `runner.run_live(user_id, session_id, live_request_queue, run_config)` uses bidirectional streaming on its own. `RunConfig`: `response_modalities=["AUDIO"]`, `speech_config`, transcription, `realtime_input_config`, `session_resumption`, `context_window_compression`.
- FastAPI sample: https://adk.dev/live/custom-server/index.md. Upstream it uses `live_request_queue.send_content` and `send_realtime(Blob)` (check the method name); downstream it loops over `run_live` events.
- `run_live` runs tools as background tasks (v2.15). `before_tool_callback` returning a dict skips the tool; use it as the save guard. In live mode, edits that `before_model_callback` makes in place are discarded (v2.16).
- ParallelAgent and LoopAgent raise NotImplementedError under `run_live`. `transfer_to_agent` reconnects and loses resumption. `AgentTool` under live is not documented. Multi-step live flows go through a `Workflow` with node `mode='task'|'chat'`.
- Deploy: `gcloud run deploy --source .` on our own FastAPI, with a long request timeout for WebSockets.

## Vision (dial)
- A separate non-live call on `gemini-3.8-flash`, with structured JSON output. Check the `generate_content` `response_schema` parameter names. Box coordinates are 0–1000. There is no official confidence score, so we use our own `legible` flag, run 2 reads on disagreement, and apply a tolerance against the spoken value.

## Pricing (paid tier)
- Live (3.8 and 4): audio in $0.005/min, audio out $0.018/min, text in $0.75/M, text out $4.50/M. One log with 15 s in and 5 s out is about $0.003 of audio; budget $0.005–0.01 per log with context.
- Flash 3.8: $0.75/M in and $3.75/M out until 31 Dec 2026.

## Gemini Enterprise
- To register an ADK agent, it must be hosted on Agent Runtime (formerly Agent Engine): https://docs.cloud.google.com/gemini/enterprise/docs/register-and-manage-an-adk-agent. A Cloud Run service cannot be registered. Stretch goal: register only the text Owner Analyst.
- The hackathon summary asks for task completion, multilingual use and **a human hand-off**. Our hand-off is the supervisor review queue.
