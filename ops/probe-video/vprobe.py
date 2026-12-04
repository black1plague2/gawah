import asyncio, os, io, sys, time, json, wave
os.environ["GOOGLE_GENAI_USE_VERTEXAI"]="TRUE"; os.environ["GOOGLE_CLOUD_PROJECT"]="project-87422f42-5bfb-4827-875"; os.environ["GOOGLE_CLOUD_LOCATION"]="us-central1"
from google import genai
from google.genai import types
from PIL import Image
D=r"C:\Users\GARV BANSAL\Documents\gawah-lanes\voice"
WAV=D+r"\wav\quiet\r01.wav"
SI=("You are a factory station assistant. A camera is pointed at an oven temperature dial: a rotating drum seen through a window, "
    "labels every 40 degrees (80 120 160 200) with a dot halfway between labels; a fixed triangle marker below the window shows the setting. "
    "When the user finishes speaking, first state in English, in one sentence, the dial value you see (or say 'unreadable' if it is not visible), "
    "then briefly confirm in Hindi what the user said.")
def frame(name, q=80, side=768):
    im=Image.open(f"{D}\\dials\\{name}.jpg").convert("RGB"); im.thumbnail((side,side))
    b=io.BytesIO(); im.save(b,"JPEG",quality=q); return b.getvalue()
def pcm():
    w=wave.open(WAV); assert w.getframerate()==16000; return w.readframes(w.getnframes())
def chunks(p,n=1280):
    return [p[i:i+n] for i in range(0,len(p),n)]
def cfg(model):
    return types.LiveConnectConfig(response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(language_code="hi-IN"),
        input_audio_transcription=types.AudioTranscriptionConfig(), output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)),
        system_instruction=SI)
async def direct(model, dial, pre=3):
    fr=frame(dial); a=pcm(); print("frame bytes",len(fr),"audio s",len(a)/32000)
    client=genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="us-central1")
    r=dict(model=model,dial=dial,out="",inp="",first=None,aud=0,end=None,closed=None)
    async with client.aio.live.connect(model=model, config=cfg(model)) as s:
        t0=time.time()
        async def rx():
            async for m in s.receive():
                sc=m.server_content
                if sc:
                    if sc.model_turn:
                        for p in sc.model_turn.parts:
                            if p.inline_data and p.inline_data.data:
                                if r["first"] is None and r["end"]: r["first"]=round(time.time()-r["end"],2)
                                r["aud"]+=len(p.inline_data.data)
                    if sc.output_transcription and sc.output_transcription.text: r["out"]+=sc.output_transcription.text
                    if sc.input_transcription and sc.input_transcription.text: r["inp"]+=sc.input_transcription.text
                    if sc.turn_complete: r["tc"]=round(time.time()-r["end"],2); return
        rt=asyncio.create_task(rx())
        for i in range(pre):
            await s.send_realtime_input(video=types.Blob(data=fr,mime_type="image/jpeg")); await asyncio.sleep(1)
        await s.send_realtime_input(activity_start=types.ActivityStart())
        for c in chunks(a):
            await s.send_realtime_input(audio=types.Blob(data=c,mime_type="audio/pcm;rate=16000")); await asyncio.sleep(0.04)
        await s.send_realtime_input(video=types.Blob(data=fr,mime_type="image/jpeg"))
        await s.send_realtime_input(activity_end=types.ActivityEnd()); r["end"]=time.time()
        try: await asyncio.wait_for(rt,30)
        except asyncio.TimeoutError: r["timeout"]=True
    r.pop("end"); return r
async def adk(model, dial, pre=3):
    from google.adk.agents import LlmAgent
    from google.adk.agents.run_config import RunConfig, StreamingMode
    from google.adk.live import LiveRequestQueue
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    fr=frame(dial); a=pcm()
    ag=LlmAgent(name="a",model=model,instruction=SI); ss=InMemorySessionService(); await ss.create_session(app_name="p",user_id="u",session_id="s")
    run=Runner(app_name="p",agent=ag,session_service=ss); q=LiveRequestQueue()
    rc=RunConfig(streaming_mode=StreamingMode.BIDI,response_modalities=["AUDIO"],speech_config=types.SpeechConfig(language_code="hi-IN"),
        realtime_input_config=types.RealtimeInputConfig(automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)),
        input_audio_transcription=types.AudioTranscriptionConfig(),output_audio_transcription=types.AudioTranscriptionConfig())
    r=dict(model=model,dial=dial,out="",inp="",first=None,aud=0); st={}
    async def rx():
        async for e in run.run_live(user_id="u",session_id="s",live_request_queue=q,run_config=rc):
            if e.error_code: r["err"]=f"{e.error_code} {e.error_message}"
            if e.content and e.content.parts:
                for p in e.content.parts:
                    if p.inline_data and p.inline_data.data:
                        if r["first"] is None and "end" in st: r["first"]=round(time.time()-st["end"],2)
                        r["aud"]+=len(p.inline_data.data)
            if e.output_transcription and e.output_transcription.text: r["out"]+=e.output_transcription.text
            if e.input_transcription and e.input_transcription.text: r["inp"]+=e.input_transcription.text
            if e.turn_complete and "end" in st: r["tc"]=round(time.time()-st["end"],2); return
    rt=asyncio.create_task(rx())
    for i in range(pre):
        q.send_realtime(types.Blob(data=fr,mime_type="image/jpeg")); await asyncio.sleep(1)
    q.send_activity_start()
    for c in chunks(a):
        q.send_realtime(types.Blob(data=c,mime_type="audio/pcm;rate=16000")); await asyncio.sleep(0.04)
    q.send_realtime(types.Blob(data=fr,mime_type="image/jpeg"))
    q.send_activity_end(); st["end"]=time.time()
    try: await asyncio.wait_for(rt,30)
    except Exception as ex: r["exc"]=f"{type(ex).__name__}: {str(ex)[:300]}"
    q.close(); return r
async def longrun(model, minutes=3.2):
    """keep session open, 1 fps frames, no audio; record close time"""
    fr=frame("d01"); client=genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="us-central1")
    r=dict(model=model,events=[]); t0=time.time()
    c=cfg(model)
    async with client.aio.live.connect(model=model, config=c) as s:
        async def rx():
            try:
                async for m in s.receive():
                    if m.go_away: r["events"].append(("go_away",round(time.time()-t0,1),str(m.go_away)))
                    if m.session_resumption_update: r["events"].append(("resume_update",round(time.time()-t0,1)))
            except Exception as ex: r["events"].append(("rx_exc",round(time.time()-t0,1),f"{type(ex).__name__}: {str(ex)[:200]}"))
        rt=asyncio.create_task(rx()); n=0
        try:
            while time.time()-t0<minutes*60 and not rt.done():
                await s.send_realtime_input(video=types.Blob(data=fr,mime_type="image/jpeg")); n+=1; await asyncio.sleep(1)
        except Exception as ex: r["events"].append(("tx_exc",round(time.time()-t0,1),f"{type(ex).__name__}: {str(ex)[:200]}"))
        r["frames_sent"]=n; r["elapsed"]=round(time.time()-t0,1); r["rx_done"]=rt.done()
    return r
def _main():
    mode,model,dial=sys.argv[1],sys.argv[2],(sys.argv[3] if len(sys.argv)>3 else "d01")
    f={"direct":direct,"adk":adk,"vision":vision}.get(mode)
    res=asyncio.run(f(model,dial) if f else longrun(model))
    print(json.dumps(res,ensure_ascii=True))

# ---- vision-only control: frames + text question (no speech to copy the number from)
SI2=("A camera is pointed at an airfryer dial: a rotating drum seen through a window, labels every 40 degrees (80 120 160 200) with a dot halfway "
     "between labels; a fixed triangle marker below the window shows the setting. Read ONLY from the image. Answer in English: 'Reading: <number> C' "
     "with your best estimate to the nearest 5, or 'Reading: unreadable' if the window is covered or not visible.")
async def vision(model, dial):
    global SI
    SI=SI2; fr=frame(dial)
    client=genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="us-central1")
    r=dict(model=model,dial=dial,out="",first=None); t={}
    async with client.aio.live.connect(model=model, config=cfg(model)) as s:
        async def rx():
            async for m in s.receive():
                sc=m.server_content
                if sc:
                    if sc.model_turn and "e" in t and r["first"] is None: r["first"]=round(time.time()-t["e"],2)
                    if sc.output_transcription and sc.output_transcription.text: r["out"]+=sc.output_transcription.text
                    if sc.turn_complete: return
        rt=asyncio.create_task(rx())
        for i in range(3):
            await s.send_realtime_input(video=types.Blob(data=fr,mime_type="image/jpeg")); await asyncio.sleep(1)
        await s.send_realtime_activity if False else None
        t["e"]=time.time(); await s.send_realtime_input(text="What is the dial reading?")
        try: await asyncio.wait_for(rt,25)
        except asyncio.TimeoutError: r["timeout"]=True
    return r
if __name__=="__main__": _main()
