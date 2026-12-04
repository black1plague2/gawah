"""Claude's manual Live end-to-end check: send a real recording, tap Haan, expect a sealed save.
Usage: python live_e2e.py <wav 16k mono> <station> [--no]   (prints events with timings)"""
import asyncio, json, sys, time, wave
from websockets.asyncio.client import connect

FRAME = 640
AUDIO = []  # 20 ms of 16 kHz PCM16


async def main(path, station, answer, base=None):
    """Returns {"draft_complete": bool, "saved": row dict or None}. base overrides WS_BASE."""
    result = {"draft_complete": False, "saved": None}
    pcm = wave.open(path).readframes(10**9)
    t0 = time.perf_counter()
    stamp = lambda: f"{time.perf_counter() - t0:5.1f}s"
    base = base or __import__("os").environ.get("WS_BASE", "ws://127.0.0.1:8765")
    async with connect(f"{base}/ws/live?station={station}&lang=hi", open_timeout=20) as ws:
        wid = __import__("os").environ.get("WID", "").strip()
        if wid:
            await ws.send(json.dumps({"type": "witness", "witness_id": wid})); print(stamp(), "attached photo", wid[:8])
        await ws.send(json.dumps({"type": "activity_start"}))
        for i in range(0, len(pcm), FRAME):
            await ws.send(pcm[i:i + FRAME].ljust(FRAME, b"\0")); await asyncio.sleep(0.02)
        for _ in range(25):
            await ws.send(bytes(FRAME)); await asyncio.sleep(0.02)
        await ws.send(json.dumps({"type": "activity_end"}))
        end = time.perf_counter(); print(stamp(), "audio sent")
        answered = False; audio_bytes = 0; first_audio = None
        deadline = time.perf_counter() + 40
        while time.perf_counter() < deadline:
            try:
                m = await asyncio.wait_for(ws.recv(), 2)
            except asyncio.TimeoutError:
                continue
            if isinstance(m, bytes):
                print(stamp(), "audio", len(m)) if __import__("os").environ.get("AUD") else None
                audio_bytes += len(m); AUDIO.append(m)
                if first_audio is None:
                    first_audio = time.perf_counter() - end; print(stamp(), f"first audio back after {first_audio:.1f}s")
                continue
            e = json.loads(m); k = e.get("type")
            if k == "transcript_out" and not e.get("finished"):
                print(stamp(), "out-part:", e.get("text")); 
                continue
            short = {x: e[x] for x in ("type", "name", "text", "status", "fields", "finished") if x in e}
            if k == "tool": short["result_keys"] = list((e.get("result") or {}).keys())[:8]
            if k == "saved": short = {"type": "saved", "row": {x: e["row"].get(x) for x in ("id", "batch_no", "machine", "temperature_c", "rejects", "seal_hash", "needs_review")}}
            print(stamp(), json.dumps(short, ensure_ascii=False))
            if k == "draft" and e.get("status") == "complete" and not answered:
                answered = True; result["draft_complete"] = True
                await asyncio.sleep(float(__import__("os").environ.get("TAPWAIT","1.5")))
                await ws.send(json.dumps({"type": "text", "text": answer})); print(stamp(), "sent tap:", answer)
            if k == "saved":
                result["saved"] = e.get("row")
            if k == "saved" or (k == "tool" and e.get("name") == "confirm" and (e.get("result") or {}).get("status") == "discarded"):
                await asyncio.sleep(1); break
        print(stamp(), f"audio received {audio_bytes} bytes")
        await ws.send(json.dumps({"type": "end"}))
    out=__import__("os").environ.get("OUTWAV")
    if out:
        w=wave.open(out,"wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"".join(AUDIO)); w.close()
    return result


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], "Nahi" if "--no" in sys.argv else "Haan"))
