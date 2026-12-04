"""Item 7: send d03 frames then r01 speech; print what Live says (must not state a dial number)."""
import asyncio, base64, json, os, sys, wave
from websockets.asyncio.client import connect
async def main(base, jpg, wav):
    frame = base64.b64encode(open(jpg, "rb").read()).decode()
    pcm = wave.open(wav).readframes(10**9); said = []
    async with connect(f"{base}/ws/live?station=oven-line&lang=hi", open_timeout=30, max_size=None) as ws:
        for _ in range(5):
            await ws.send(json.dumps({"type": "frame", "jpeg_b64": frame})); await asyncio.sleep(1)
        await ws.send(json.dumps({"type": "activity_start"}))
        for i in range(0, len(pcm), 640):
            await ws.send(pcm[i:i+640].ljust(640, b"\0")); await asyncio.sleep(0.02)
        for _ in range(25): await ws.send(bytes(640)); await asyncio.sleep(0.02)
        await ws.send(json.dumps({"type": "activity_end"}))
        end = asyncio.get_event_loop().time() + 25
        while asyncio.get_event_loop().time() < end:
            try: m = await asyncio.wait_for(ws.recv(), 2)
            except asyncio.TimeoutError: continue
            if isinstance(m, bytes): continue
            e = json.loads(m)
            if e.get("type") == "transcript_out": said.append(e.get("text", ""))
            if e.get("type") in ("error", "draft"): print(json.dumps(e, ensure_ascii=False)[:200])
    print("LIVE SAID:", "".join(said))
asyncio.run(main(*sys.argv[1:4]))
