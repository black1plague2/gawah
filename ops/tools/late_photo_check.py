"""Item 3: a photo whose upload starts before a save must be refused when attached after it."""
import asyncio, json, sys, time, wave, httpx
from websockets.asyncio.client import connect
async def main(http, ws_base, jpg, wav):
    pcm = wave.open(wav).readframes(10**9)
    async def upload():
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(f"{http}/api/witness", data={"station_id": "oven-line"},
                             files={"file": ("d.jpg", open(jpg, "rb").read(), "image/jpeg")})
            return r.json()["witness_id"]
    async with connect(f"{ws_base}/ws/live?station=oven-line&lang=hi", open_timeout=30) as ws:
        t0 = time.time(); up = asyncio.create_task(upload())  # upload starts BEFORE the save
        await ws.send(json.dumps({"type": "activity_start"}))
        for i in range(0, len(pcm), 640):
            await ws.send(pcm[i:i+640].ljust(640, b"\0")); await asyncio.sleep(0.02)
        for _ in range(25): await ws.send(bytes(640)); await asyncio.sleep(0.02)
        await ws.send(json.dumps({"type": "activity_end"}))
        tapped = saved = False
        while not saved:
            m = await asyncio.wait_for(ws.recv(), 40)
            if isinstance(m, bytes): continue
            e = json.loads(m)
            if e.get("type") == "draft" and e.get("status") == "complete" and not tapped:
                tapped = True; await asyncio.sleep(1); await ws.send(json.dumps({"type": "text", "text": "Haan"}))
            if e.get("type") == "saved": saved = True; print(f"{time.time()-t0:.1f}s saved row", e["row"]["id"], "upload done yet:", up.done())
        wid = await up; print(f"{time.time()-t0:.1f}s upload finished; attaching late photo")
        await ws.send(json.dumps({"type": "witness", "witness_id": wid}))
        end = time.time() + 15
        while time.time() < end:
            try: m = await asyncio.wait_for(ws.recv(), 2)
            except asyncio.TimeoutError: continue
            if isinstance(m, bytes): continue
            e = json.loads(m)
            if e.get("type") == "error": print("RESULT:", e); break
        else: print("RESULT: no error within 15 s (FAIL)")
asyncio.run(main(*sys.argv[1:5]))
