"""Time the dial witness against a running server.
Usage: python dial_bench.py http://127.0.0.1:8797 d10.jpg d10.jpg d07.jpg [--station oven-line] [--spoken 180]
Posts each photo to /api/witness in order and prints status, reading, latency and image bytes,
then the median latency. Photos are read from the paths given; nothing is copied or stored here."""
import argparse, statistics, sys, time
from pathlib import Path

import httpx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("photos", nargs="+")
    ap.add_argument("--station", default="oven-line")
    ap.add_argument("--spoken", type=float, default=None)
    ap.add_argument("--timeout", type=float, default=90)
    args = ap.parse_args()
    times = []
    for path in map(Path, args.photos):
        data = path.read_bytes()
        form = {"station_id": args.station}
        if args.spoken is not None:
            form["spoken_c"] = str(args.spoken)
        start = time.perf_counter()
        try:
            r = httpx.post(args.base.rstrip("/") + "/api/witness", data=form, timeout=args.timeout,
                           files={"file": (path.name, data, "image/jpeg")})
            body = r.json()
            status, reading = r.status_code, body.get("reading", body.get("error"))
            legible = body.get("legible")
        except Exception as e:
            status, reading, legible = type(e).__name__, None, None
        took = time.perf_counter() - start
        if status == 200:
            times.append(took)
        print(f"{path.name}\tbytes={len(data)}\thttp={status}\treading={reading}\tlegible={legible}\t{took:.1f}s")
    if times:
        print(f"median {statistics.median(times):.1f}s over {len(times)} ok calls (min {min(times):.1f}, max {max(times):.1f})")


if __name__ == "__main__":
    sys.exit(main())
