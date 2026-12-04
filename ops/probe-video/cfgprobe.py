import asyncio, json
from vprobe import *
async def main():
    client=genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="us-central1")
    c=cfg("m"); c.context_window_compression=types.ContextWindowCompressionConfig(trigger_tokens=100000, sliding_window=types.SlidingWindow(target_tokens=40000))
    c.session_resumption=types.SessionResumptionConfig()
    r={"updates":[], "goaway":False}
    async with client.aio.live.connect(model="gemini-3.8-live", config=c) as s:
        async def rx():
            async for m in s.receive():
                if m.session_resumption_update: r["updates"].append(bool(m.session_resumption_update.new_handle))
                if m.go_away: r["goaway"]=True
        t=asyncio.create_task(rx()); fr=frame("d01")
        for i in range(8):
            await s.send_realtime_input(video=types.Blob(data=fr,mime_type="image/jpeg")); await asyncio.sleep(1)
        t.cancel()
    # bad mime
    try:
        async with client.aio.live.connect(model="gemini-3.8-live", config=cfg("m")) as s:
            await s.send_realtime_input(video=types.Blob(data=fr,mime_type="image/webp")); await asyncio.sleep(3)
            r["webp"]="accepted (no error in 3s)"
    except Exception as e: r["webp"]=str(e)[:200]
    print(json.dumps(r))
asyncio.run(main())
