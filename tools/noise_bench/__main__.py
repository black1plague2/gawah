"""CLI for repeatable factory noise experiments."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

from tools.noise_bench.audio import generate_noise
from tools.noise_bench.runner import ROOT, run
from tools.noise_bench.report import report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('generate-noise', help='recreate deterministic noise WAVs')
    current = ROOT / 'bench' / 'results' / datetime.now(timezone.utc).strftime('%Y-%m-%d')
    run_cmd = sub.add_parser('run')
    run_cmd.add_argument('--engines', default='gemini_live,gemini_flash')
    run_cmd.add_argument('--snr', default='20,10,5,0')
    run_cmd.add_argument('--limit', type=int)
    run_cmd.add_argument('--max-calls', type=int, default=200)
    run_cmd.add_argument('--dry-run', action='store_true')
    run_cmd.add_argument('--manifest', type=Path, default=ROOT / 'bench/corpus.json')
    run_cmd.add_argument('--results-dir', type=Path, default=current)
    report_cmd = sub.add_parser('report')
    report_cmd.add_argument('--results-dir', type=Path, default=current)
    report_cmd.add_argument('--output', type=Path, default=ROOT / 'docs/measurements.md')
    report_cmd.add_argument('--chart', type=Path, default=ROOT / 'docs/img/noise_accuracy.png')
    args = parser.parse_args(argv)
    try:
        if args.command == 'generate-noise':
            paths = generate_noise(ROOT / 'bench/noise')
            print(f'Generated {len(paths)} deterministic noise files.')
        elif args.command == 'report':
            report(args.results_dir, args.output, args.chart)
        else:
            engines = [x.strip() for x in args.engines.split(',') if x.strip()]
            snrs = [float(x.strip()) for x in args.snr.split(',') if x.strip()]
            if not all(__import__('math').isfinite(x) for x in snrs):
                raise ValueError('SNR values must be finite')
            noise_dir = ROOT / 'bench/noise'
            noises = sorted(noise_dir.glob('*.wav')) + sorted((noise_dir / 'real').glob('*.wav'))
            if not noises:
                raise ValueError('no noise WAVs found; run generate-noise first')
            run(args.manifest, noises, engines, snrs, args.results_dir,
                max_calls=args.max_calls, limit=args.limit, dry_run=args.dry_run)
            if not args.dry_run:
                report(args.results_dir, ROOT / 'docs/measurements.md', ROOT / 'docs/img/noise_accuracy.png')
    except (ValueError, OSError, RuntimeError) as exc:
        print(f'Noise bench: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
