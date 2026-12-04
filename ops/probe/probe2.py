import asyncio, os, time, json, sys
os.environ["GOOGLE_GENAI_USE_VERTEXAI"]="TRUE"; os.environ["GOOGLE_CLOUD_PROJECT"]="project-87422f42-5bfb-4827-875"; os.environ["GOOGLE_CLOUD_LOCATION"]="us-central1"
sys.argv=["x"]
exec(open("probe_live.py").read().split("async def collect")[0])
async def deep(model):
    client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="us-central1")
    ev=[]; t0=time.time(); aud=0; first=None; ot=""
    async with client.aio.live.connect(model=model, config=cfg()) as s:
        await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(text=TEXT)]), turn_complete=True)
        async def rx():
            nonlocal aud, first, ot
            async for m in s.receive():
                if m.tool_call:
                    for fc in m.tool_call.function_calls:
                        ev.append(("tool_call", round(time.time()-t0,2), fc.name, dict(fc.args)))
                        await s.send_tool_response(function_responses=[types.FunctionResponse(id=fc.id,name=fc.name,response={"ok":True})])
                sc=m.server_content
                if sc:
                    if sc.model_turn:
                        for p in sc.model_turn.parts:
                            if p.inline_data and p.inline_data.data:
                                first = first or round(time.time()-t0,2); aud+=len(p.inline_data.data)
                    if sc.output_transcription and sc.output_transcription.text: ot+=sc.output_transcription.text
                    if sc.turn_complete: ev.append(("turn_complete", round(time.time()-t0,2)))
        try: await asyncio.wait_for(rx(), 25)
        except asyncio.TimeoutError: pass
    return dict(model=model, events=ev, first_audio=first, audio_bytes=aud, out_tx=ot)
async def adk():
    from google.adk.agents import LlmAgent
    from google.adk.agents.run_config import RunConfig, StreamingMode
    from google.adk.live import LiveRequestQueue
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    ag = LlmAgent(name="a", model="gemini-3.8-live", instruction=SI)
    ss = InMemorySessionService(); await ss.create_session(app_name="p", user_id="u", session_id="s")
    r = Runner(app_name="p", agent=ag, session_service=ss)
    q = LiveRequestQueue()
    rc = RunConfig(streaming_mode=StreamingMode.BIDI, response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(language_code="hi-IN"),
        input_audio_transcription=types.AudioTranscriptionConfig(), output_audio_transcription=types.AudioTranscriptionConfig())
    q.send_content(types.Content(role="user", parts=[types.Part(text=TEXT)]))
    n=0; aud=0; ot=""; kinds=[]
    async def rx():
        nonlocal n, aud, ot
        async for e in r.run_live(user_id="u", session_id="s", live_request_queue=q, run_config=rc):
            n+=1
            if e.content and e.content.parts:
                for p in e.content.parts:
                    if p.inline_data: aud+=len(p.inline_data.data); kinds.append("audio")
                    elif p.text: kinds.append("text")
            if e.output_transcription and e.output_transcription.text: ot+=e.output_transcription.text
            if e.turn_complete: break
    try: await asyncio.wait_for(rx(), 30)
    except Exception as ex: kinds.append(f"ERR {type(ex).__name__}: {str(ex)[:300]}")
    q.close()
    return dict(events=n, audio_bytes=aud, out_tx=ot, kinds=sorted(set(kinds)))
async def main():
    for m in ["gemini-3.8-live","gemini-live-2.5-flash-native-audio"]:
        try: print(json.dumps(await deep(m), ensure_ascii=False), flush=True)
        except Exception as e: print(m, "ERR", e)
    print("ADK", json.dumps(await adk(), ensure_ascii=False), flush=True)
    client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="global")
    try:
        async with client.aio.live.connect(model="gemini-3.8-live", config=cfg()): pass
    except Exception as e: print("FULL ERR 3.8 global:", str(e)[:600])
asyncio.run(main())
