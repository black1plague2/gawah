"""Manual smoke test of the local Gawah Live WebSocket; never confirms a draft."""
import argparse
import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

SAMPLE = Path(__file__).resolve().parents[1] / "web" / "samples" / "s1.m4a"
FRAME_BYTES = 640  # 20 ms, 16 kHz, mono, signed 16-bit little endian


def decode_sample() -> bytes:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg was not found on PATH; install it before running the Live smoke test")
    result = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(SAMPLE), "-f", "s16le", "-acodec", "pcm_s16le",
         "-ac", "1", "-ar", "16000", "pipe:1"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode or not result.stdout:
        raise RuntimeError("ffmpeg could not decode web/samples/s1.m4a")
    return result.stdout


async def receive(socket):
    async for message in socket:
        if isinstance(message, bytes):
            continue  # output is audio PCM; no playback is required for this smoke test
        event = json.loads(message)
        kind = event.get("type")
        if kind in {"transcript_in", "transcript_out", "tool", "draft", "saved", "error"}:
            print(json.dumps(event, ensure_ascii=False), flush=True)
        if kind == "error":
            raise RuntimeError("Live server reported an error")


async def smoke(url: str, station: str, lang: str, timeout: float, pcm: bytes):
    endpoint = url.rstrip("/") + "/ws/live?" + urlencode({"station": station, "lang": lang})
    async with connect(endpoint, open_timeout=10) as socket:
        receiver = asyncio.create_task(receive(socket))
        try:
            await socket.send(json.dumps({"type": "activity_start"}))
            for offset in range(0, len(pcm), FRAME_BYTES):
                if receiver.done():
                    receiver.result()
                    raise RuntimeError("Live server closed before the sample finished")
                await socket.send(pcm[offset:offset + FRAME_BYTES].ljust(FRAME_BYTES, b"\0"))
                await asyncio.sleep(0.02)
            for _ in range(25):
                await socket.send(bytes(FRAME_BYTES))
                await asyncio.sleep(0.02)
            await socket.send(json.dumps({"type": "activity_end"}))
            print(f"Sample sent; listening for {timeout:g} seconds. No confirmation will be sent.", flush=True)
            try:
                await asyncio.wait_for(asyncio.shield(receiver), timeout)
            except asyncio.TimeoutError:
                pass
            await socket.send(json.dumps({"type": "end"}))
        finally:
            receiver.cancel()
            await asyncio.gather(receiver, return_exceptions=True)


def main():
    parser = argparse.ArgumentParser(
        description="Send the bundled sample to a running Gawah Live server and print transcripts and tool events.",
        epilog=(
            "Manual use only. Install ffmpeg on PATH and start the Gawah server with Vertex AI ADC "
            "configured (gcloud auth application-default login locally), GOOGLE_GENAI_USE_VERTEXAI=TRUE, "
            "GOOGLE_CLOUD_PROJECT, and GOOGLE_CLOUD_LOCATION. Live defaults to us-central1 via "
            "GAWAH_LIVE_LOCATION. The script sends no haan and will not confirm a draft. "
            "Example: .venv\\Scripts\\python tools/live_smoke.py"
        ),
    )
    parser.add_argument("--url", default="ws://127.0.0.1:8000", help="running Gawah WebSocket origin")
    parser.add_argument("--station", default="oven-line", help="station ID (default: oven-line)")
    parser.add_argument("--lang", default="hi", help="language pack code (default: hi)")
    parser.add_argument("--timeout", type=float, default=30, help="seconds to listen after audio (default: 30)")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    try:
        asyncio.run(smoke(args.url, args.station, args.lang, args.timeout, decode_sample()))
    except (RuntimeError, OSError, ConnectionClosed, asyncio.TimeoutError, ValueError) as exc:
        print(f"Live smoke failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
