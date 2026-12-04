# Gemini Live probe (Vertex AI, ADC, project project-87422f42-5bfb-4827-875)
google-genai 3.7.0, google-adk 2.16.0. Scripts: probe_live.py (matrix), probe2.py (deep + ADK). Raw: results.json.

| model | location | connect | text turn: tool propose_record called | text turn: audio reply | silence PCM + activity_start/end | notes |
|---|---|---|---|---|---|---|
| gemini-3.8-live | global | NO | - | - | - | 1008 "Publisher model .../locations/global/publishers/google/models/gemini-3.8-live was not found" |
| gemini-3.8-live | us-central1 | YES | YES (~3.3 s, utterance arg correct) | none after tool response (25 s wait) | accepted, no reply (silence) | works |
| gemini-4-live | global | NO | - | - | - | 1008 publisher model not found |
| gemini-4-live | us-central1 | NO | - | - | - | 1008 publisher model not found |
| gemini-live-2.5-flash-native-audio | global | NO | - | - | - | 1008 not found |
| gemini-live-2.5-flash-native-audio | us-central1 | YES | YES (~3.1 s) | none after tool response | accepted; 82 KB audio, first byte 2.59 s | works |

- ADK (LlmAgent model=gemini-3.8-live, no tools, location us-central1): 53 events, 313,922 bytes audio, output transcription: "Namaste. Batch chaudah, oven do, ek sau assi degree, aur teen reject darj kar liye gaye hain." -> WORKS.
- Output/input transcription text: output transcription arrived in ADK run; in raw runs with the tool forced, model went straight to tool call with no audio/transcript (turn_complete fired together with the tool call).
- Caveat: in raw API with the "always call tool" instruction, after send_tool_response no follow-up audio came within 25 s for either model. Not proven that a post-tool spoken confirmation arrives; the Codex lane should not depend on it (or test with a FunctionResponse scheduling/`will_continue` variant).
- Input transcription was empty in all runs (text input, silence audio).

## Recommendation
GAWAH_LIVE_MODEL=gemini-3.8-live, GOOGLE_CLOUD_LOCATION=us-central1 (Live is NOT available on global for this project; gemini-4-live does not exist/enabled anywhere tested). Fallback: gemini-live-2.5-flash-native-audio on us-central1.
Note: keep a separate GOOGLE_CLOUD_LOCATION=global for gemini-3.8-flash generateContent; Live needs us-central1 (pass location explicitly to genai.Client).

## Working connect code
```python
import os
from google import genai
from google.genai import types
client = genai.Client(vertexai=True, project="project-87422f42-5bfb-4827-875", location="us-central1")
cfg = types.LiveConnectConfig(
    response_modalities=[types.Modality.AUDIO],
    speech_config=types.SpeechConfig(language_code="hi-IN"),
    input_audio_transcription=types.AudioTranscriptionConfig(),
    output_audio_transcription=types.AudioTranscriptionConfig(),
    realtime_input_config=types.RealtimeInputConfig(
        automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)),
    system_instruction="...", tools=[types.Tool(function_declarations=[...])])
async with client.aio.live.connect(model="gemini-3.8-live", config=cfg) as s:
    await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(text=T)]), turn_complete=True)
    # audio: send_realtime_input(activity_start=types.ActivityStart()); send_realtime_input(audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000")); send_realtime_input(activity_end=types.ActivityEnd())
    async for m in s.receive(): ...  # m.tool_call.function_calls, m.server_content.model_turn.parts[].inline_data, .output_transcription
    # reply to tools: await s.send_tool_response(function_responses=[types.FunctionResponse(id=fc.id, name=fc.name, response={...})])
```

## ADK working snippet
```python
from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.live import LiveRequestQueue
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
# env: GOOGLE_GENAI_USE_VERTEXAI=TRUE GOOGLE_CLOUD_PROJECT=... GOOGLE_CLOUD_LOCATION=us-central1
rc = RunConfig(streaming_mode=StreamingMode.BIDI, response_modalities=["AUDIO"], speech_config=types.SpeechConfig(language_code="hi-IN"),
               input_audio_transcription=types.AudioTranscriptionConfig(), output_audio_transcription=types.AudioTranscriptionConfig())
q = LiveRequestQueue(); q.send_content(types.Content(role="user", parts=[types.Part(text=T)]))
async for e in runner.run_live(user_id="u", session_id="s", live_request_queue=q, run_config=rc): ...  # e.content.parts[].inline_data, e.output_transcription, e.turn_complete
```
Must create the session first (session_service.create_session). Note ADK location comes from env GOOGLE_CLOUD_LOCATION, so set it to us-central1 for the live process.

## API references (installed source, .venv/Lib/site-packages/google)
- genai/types.py: AudioTranscriptionConfig :6832, ActivityStart :22065, AutomaticActivityDetection :22371, RealtimeInputConfig :22420, LiveConnectConfig :22467
- genai/live.py: send_client_content :161, send_realtime_input :251 (one argument per call), receive :507, connect :976
- adk/runners.py: Runner.run_live :1697 (kwargs user_id, session_id, live_request_queue, run_config)
- adk/live/live_request_queue.py: LiveRequestQueue :78 (send_content :97, send_realtime :100, send_activity_start :103, send_activity_end :111, close :93); import via google.adk.live (also google.adk.agents)
- adk/agents/run_config.py: RunConfig :83, streaming_mode :152, input/output_audio_transcription :155/:160, realtime_input_config :165
