import asyncio, os, sys, time, json
os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "TRUE"
os.environ["GOOGLE_CLOUD_PROJECT"] = "project-87422f42-5bfb-4827-875"
from google import genai
from google.genai import types

MODELS = ["gemini-3.8-live", "gemini-4-live", "gemini-live-2.5-flash-native-audio"]
LOCS = ["global", "us-central1"]
TEXT = "Namaste, batch chaudah, oven do, ek sau assi degree, teen reject. Ise dohrao."
SI = "You are a factory logger. Always call propose_record(utterance) with the user's words, then briefly confirm in Hindi."
TOOL = types.Tool(function_declarations=[types.FunctionDeclaration(
    name="propose_record", description="Propose a record from the utterance",
    parameters=types.Schema(type=types.Type.OBJECT,
        properties={"utterance": types.Schema(type=types.Type.STRING)}, required=["utterance"]))])

def cfg(tools=True):
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(language_code="hi-IN"),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)),
        system_instruction=SI,
        tools=[TOOL] if tools else None)

async def collect(session, t0, window=20):
    r = dict(first_audio=None, audio_bytes=0, out_tx="", in_tx="", tool=None)
    async def rx():
        async for m in session.receive():
            if m.tool_call:
                for fc in m.tool_call.function_calls:
                    r["tool"] = (fc.name, dict(fc.args or {}))
                    await session.send_tool_response(function_responses=[types.FunctionResponse(id=fc.id, name=fc.name, response={"ok": True})])
            sc = m.server_content
            if sc:
                if sc.model_turn:
                    for p in sc.model_turn.parts:
                        if p.inline_data and p.inline_data.data:
                            if r["first_audio"] is None: r["first_audio"] = round(time.time()-t0, 2)
                            r["audio_bytes"] += len(p.inline_data.data)
                if sc.output_transcription and sc.output_transcription.text: r["out_tx"] += sc.output_transcription.text
                if sc.input_transcription and sc.input_transcription.text: r["in_tx"] += sc.input_transcription.text
                if sc.turn_complete and (r["tool"] is None or r["audio_bytes"]): return
    try: await asyncio.wait_for(rx(), window)
    except asyncio.TimeoutError: r["timeout"] = True
    return r

async def one(model, loc):
    out = dict(model=model, loc=loc)
    client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location=loc)
    try:
        async with client.aio.live.connect(model=model, config=cfg()) as s:
            out["connected"] = True
            t0 = time.time()
            await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(text=TEXT)]), turn_complete=True)
            out["text"] = await collect(s, t0)
    except Exception as e:
        out["connected"] = out.get("connected", False); out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        return out
    try:
        async with client.aio.live.connect(model=model, config=cfg(tools=False)) as s:
            pcm = b"\x00\x00" * 32000  # 2s silence 16k
            t0 = time.time()
            await s.send_realtime_input(activity_start=types.ActivityStart())
            for i in range(0, len(pcm), 6400):
                await s.send_realtime_input(audio=types.Blob(data=pcm[i:i+6400], mime_type="audio/pcm;rate=16000"))
            await s.send_realtime_input(activity_end=types.ActivityEnd())
            out["audio_path"] = "accepted"
            out["audio"] = await collect(s, t0, 10)
    except Exception as e:
        out["audio_path"] = f"{type(e).__name__}: {str(e)[:200]}"
    return out

async def main():
    res = []
    for m in MODELS:
        for l in LOCS:
            r = await one(m, l); res.append(r); print(json.dumps(r, ensure_ascii=False), flush=True)
    json.dump(res, open(os.path.join(os.path.dirname(__file__), "results.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
asyncio.run(main())
