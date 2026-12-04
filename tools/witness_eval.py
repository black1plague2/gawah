"""Manual dial evaluation; --dry-run reads only fixture metadata, never Google.

Real photos belong in tests/fixtures/dials/real/. Optional same-stem .json
sidecars supply {"reading": 165, "legible": true} ground truth. Without ground
truth a real photo is read and printed, but excluded from accuracy.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIXTURES = ROOT / "tests" / "fixtures" / "dials"
MIMES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def cases():
    for case in json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8")):
        yield FIXTURES / case["file"], case
    real = FIXTURES / "real"
    for path in sorted(real.iterdir()) if real.exists() else []:
        if path.suffix.lower() not in MIMES:
            continue
        truth = path.with_suffix(".json")
        yield path, json.loads(truth.read_text(encoding="utf-8")) if truth.exists() else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="List cases offline without importing Google clients")
    parser.add_argument("--tolerance-c", type=float, default=5, help="Maximum readable error, default 5 C")
    parser.add_argument("--station", help="Use this station's dial hint for every photo")
    args = parser.parse_args(argv)
    if args.tolerance_c < 0:
        parser.error("--tolerance-c must be nonnegative")
    work = list(cases())
    if not args.dry_run:
        from server import config
        from server.agents.witness import read_dial
        station = config.get_station(args.station) if args.station else None
        if args.station and station is None:
            parser.error("unknown station")
        if not config.live_configured():
            print("Gemini is not configured: Vertex settings and ADC are required.", file=sys.stderr)
            return 1
    correct = scored = errors = 0
    for path, truth in work:
        if not path.is_file():
            print(f"MISSING {path.relative_to(FIXTURES)}", file=sys.stderr)
            errors += 1
            continue
        if args.dry_run:
            print(f"DRY RUN {path.relative_to(FIXTURES)} expected={json.dumps(truth)}")
            continue
        try:
            result = read_dial(path.read_bytes(), MIMES[path.suffix.lower()],
                               dial_hint=station.get("dial_hint", "") if station else "")
        except Exception as exc:
            # Print the exception type only: SDK messages may include request details.
            print(f"ERROR {path.name}: {type(exc).__name__}")
            errors += 1
            continue
        print(f"{path.name}: {result.model_dump_json()}")
        if truth is not None:
            scored += 1
            readable = result.legible and result.reading is not None
            expected_readable = truth.get("legible", True) and truth.get("reading") is not None
            correct += (not readable if not expected_readable else
                        readable and result.unit in ("C", "°C") and
                        abs(result.reading - truth["reading"]) <= args.tolerance_c)
    if args.dry_run:
        print(f"{len(work)} cases; accuracy unavailable (--dry-run makes no model calls).")
    else:
        print(f"Accuracy: {correct}/{scored} ({correct / scored:.1%})" if scored else "Accuracy: unavailable (no scored results)")
        print(f"Errors: {errors}; failed calls are excluded from accuracy.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
