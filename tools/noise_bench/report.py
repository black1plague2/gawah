"""Summarize completed attempts; never represent fake calls as model measurements."""
from collections import defaultdict
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from tools.noise_bench.runner import ROOT, _journal


def _display_path(path):
    path = Path(path)
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def report(results_dir, output, chart):
    directory, output, chart = Path(results_dir), Path(output), Path(chart)
    rows = _journal(directory / 'results.jsonl')
    groups = defaultdict(list)
    for row in rows:
        if row.get('status') == 'complete':
            groups[(row['source'], row['engine'], row['snr'])].append(row)
    errors = sum(r.get('status') == 'error' for r in rows)
    reserved = sum(r.get('status') == 'reserved' for r in rows)
    completed = sum(r.get('status') == 'complete' for r in rows)
    unfinished = reserved - completed - errors
    lines = [
        '# Gawah noise measurements', '',
        'The five bundled sample clips use synthetic voices. Real-recording rows, when present, are explicitly labelled real; no real recording is implied by a blank table.', '',
        '**Fake engine rows are offline pipeline checks, not recognition accuracy or model results.** No Gemini model accuracy is established unless its own rows appear below.', '',
        f'Results directory: `{_display_path(directory)}`. Reserved attempts: {reserved}; completed: {completed}; errors: {errors}; unfinished reservations: {unfinished}. Errors and unfinished attempts are excluded from accuracy.', '',
        'Each utterance is mixed with each selected noise at the requested SNR. Active speech uses 20 ms frames at least 10% of the peak frame RMS. The mixer normalizes the combined signal to prevent clipping. Each result is one clip/noise/SNR/engine combination; repeated noise conditions are not independent speakers.', '',
        'Field accuracy is exact production-parser agreement over labelled fields; all-correct requires all expected fields to match. WER is word edit distance divided by reference word count after case and punctuation normalization. Latin/Devanagari and word/digit differences can increase WER despite matching fields. The s3b follow-up uses an oracle prior draft, so its carried fields do not measure prior recognition errors. Downtime scoring awaits the L3 parser.', '',
        '| Speech source | Engine | SNR | N | Batch | Machine | Temperature | Rejects | All correct | WER | Median Live latency |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    points = defaultdict(list)
    for (source, engine, snr), group in sorted(groups.items()):
        def field(name):
            values = [r['score']['fields'][name] for r in group if name in r['score']['fields']]
            return f'{100 * sum(values) / len(values):.1f}%' if values else '—'
        accuracy = sum(r['score']['all_correct'] for r in group) / len(group)
        errors_sum = sum(r['score']['word_errors'] for r in group)
        words = sum(r['score']['reference_words'] for r in group)
        latency = [r['latency_s'] for r in group if r.get('latency_s') is not None and engine == 'gemini_live']
        lag = f'{median(latency):.3f} s' if latency else '—'
        lines.append(f'| {source} | {engine} | {snr:g} dB | {len(group)} | {field("batch_no")} | {field("machine")} | {field("temperature_c")} | {field("rejects")} | {accuracy * 100:.1f}% | {errors_sum / words * 100:.1f}% | {lag} |')
        points[(source, engine)].append((snr, accuracy * 100))
    if not groups:
        lines.append('| No completed measurements | — | — | 0 | — | — | — | — | — | — | — |')
    noise_names = sorted({_display_path(r['noise']) for r in rows if r.get('status') == 'complete'})
    lines += ['', 'Noise files in completed results: ' + (', '.join(f'`{n}`' for n in noise_names) if noise_names else 'none') + '.', '',
              '![All-fields-correct rate by SNR](img/noise_accuracy.png)', '',
              'Live latency is elapsed time from sending activity-end to receipt of the final input transcription; it excludes clip upload and is unavailable if the final marker arrives before activity-end. The Live adapter discards required audio output.', '',
              'Model references: [ADK Live model list](https://adk.dev/live/models/) lists gemini-3.8-live and its regional Vertex restriction; [Gemini 3.8 Flash](https://aistudio.google.com/docs/models/gemini-3.8-flash) documents audio input. Installed google-genai 3.7.0 `live.py` and `types.py` were checked for session, realtime input, transcription, WAV part and retry option shapes. Actual account/model access is not verified by an offline run.', '',
              'Real Gemini/ADC, real factory-floor recordings, and live URL verification remain separate release checks. See [bench instructions](../tools/noise_bench/README.md) and the [legacy prototype measurement](research/legacy-measurements.md).', '']
    chart.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for (source, engine), vals in sorted(points.items()):
        vals.sort()
        ax.plot([v[0] for v in vals], [v[1] for v in vals], marker='o', label=f'{engine} / {source}')
    if points:
        ax.legend()
    else:
        ax.text(.5, .5, 'No completed measurements', ha='center', va='center', transform=ax.transAxes)
    ax.set(xlabel='Target SNR (dB)', ylabel='All fields correct (%)', ylim=(0, 105), title='Noise bench (fake = pipeline check)')
    ax.grid(alpha=.25)
    fig.tight_layout()
    fig.savefig(chart, dpi=140)
    plt.close(fig)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('\n'.join(lines), encoding='utf-8')
    print(f'Wrote {output} and {chart}')
