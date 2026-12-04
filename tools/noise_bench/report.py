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


def _label(row):
    if row.get('noise_label'):
        return row['noise_label']
    return 'clean' if not row.get('noise') else Path(row['noise']).stem


def _snr_text(row_label, snr):
    return 'n/a (unmixed)' if snr is None else f'{snr:g} dB'


def _pct(values):
    return f'{100 * sum(values) / len(values):.1f}%' if values else '—'


def _table_row(first, group, engine):
    def field(name):
        return _pct([r['score']['fields'][name] for r in group if name in r['score']['fields']])
    all_ok = sum(r['score']['all_correct'] for r in group)
    wrong_words = sum(r['score']['word_errors'] for r in group)
    words = sum(r['score']['reference_words'] for r in group)
    latency = [r['latency_s'] for r in group if r.get('latency_s') is not None and engine == 'gemini_live']
    lag = f'{median(latency):.3f} s (n={len(latency)})' if latency else '—'
    return (f'| {first} | {len(group)} | {field("batch_no")} | {field("machine")} | {field("temperature_c")} | '
            f'{field("rejects")} | {all_ok}/{len(group)} = {100 * all_ok / len(group):.1f}% | '
            f'{wrong_words / words * 100:.1f}% | {lag} |'), all_ok / len(group) * 100


def report(results_dir, output, chart):
    directory, output, chart = Path(results_dir), Path(output), Path(chart)
    rows = _journal(directory / 'results.jsonl')
    done = [r for r in rows if r.get('status') == 'complete']
    errs = [r for r in rows if r.get('status') == 'error']
    reserved = sum(r.get('status') == 'reserved' for r in rows)
    unfinished = reserved - len(done) - len(errs)
    real = [r for r in done if r['engine'] != 'fake']
    fake = [r for r in done if r['engine'] == 'fake']
    cells = defaultdict(list)
    for r in real:
        cells[(r['source'], r['engine'], _label(r), r['snr'])].append(r)

    def cond_order(key):
        source, engine, label, snr = key
        native = label.startswith('real:')
        return (source, engine, native, label != 'clean', label, -(snr if snr is not None else 0))

    lines = [
        '# Gawah noise measurements', '',
        '## How to read this', '',
        '- **Speaker count: 1.** Every "real" row is a single speaker (Garv) reading the scripted production lines in `bench/RECORDING_SCRIPT.md`; it says nothing about other voices, accents or dialects. The five bundled sample clips (`s1`-`s3b`) are synthetic voices.',
        '- **Synthetic noise** rows mix a recorded quiet voice with a generated noise fixture (`motor`: 50 Hz harmonics plus pink noise; `fan`: modulated pink noise plus a tone) at a stated active-speech SNR. This is a controlled experiment, not a recording of a factory.',
        '- **Real noise** rows are recordings made beside a running kitchen mixer grinder (a stand-in for factory noise). Their SNR is unknown and no synthetic noise was added.',
        '- **N is small.** Each cell is 12 utterances at most (the same 12 production lines, Hindi/Hinglish, oven and machine stations). Cells are not independent speakers; one wrong word moves a cell by about 8 points. Do not read differences of a line or two as real.',
        '- **Scope:** transcription followed by the production parser only. The worker confirmation, witness check and save flow are not exercised. Live latency is not end-to-end latency (see notes).', '',
        f'Results directory: `{_display_path(directory)}`. Reserved attempts: {reserved}; completed: {len(done)}; errors: {len(errs)}; unfinished reservations: {unfinished}. Errors and unfinished attempts are excluded from accuracy.', '',
        '## Model results', '',
        'Field accuracy is exact production-parser agreement over labelled fields; all-correct requires every expected field (batch, machine, temperature, rejects) to match. WER is word edit distance over reference word count after case and punctuation normalization; The references are romanized Hindi while the models return Devanagari script and digits, so WER sits near 100% even when parsed fields are right; **ignore WER here and use the field and all-correct columns.** The s3b follow-up (when present) uses an oracle prior draft.', '',
        '| Speech source | Engine | Noise | SNR | N | Batch | Machine | Temperature | Rejects | All correct | WER | Median Live latency |',
        '|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    points = defaultdict(list)
    for key in sorted(cells, key=cond_order):
        source, engine, label, snr = key
        text, acc = _table_row(f'{source} | {engine} | {label} | {_snr_text(label, snr)}', cells[key], engine)
        lines.append(text)
        points[(source, engine, label)].append((snr, acc))
    if not cells:
        lines.append('| No completed model measurements | — | — | — | 0 | — | — | — | — | — | — | — |')

    pooled = defaultdict(list)
    for r in real:
        if not _label(r).startswith('real:') and _label(r) != 'clean':
            pooled[(r['source'], r['engine'], r['snr'])].append(r)
    if pooled:
        lines += ['', '### Synthetic noise pooled over noise types', '',
                  '| Speech source | Engine | SNR | N | Batch | Machine | Temperature | Rejects | All correct | WER | Median Live latency |',
                  '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        for key in sorted(pooled, key=lambda k: (k[0], k[1], -k[2])):
            text, _ = _table_row(f'{key[0]} | {key[1]} | {key[2]:g} dB', pooled[key], key[1])
            lines.append(text)

    if errs:
        by = defaultdict(int)
        for r in errs:
            by[(r['engine'], r.get('error_type', '?'))] += 1
        lines += ['', '### Failed engine calls (not scored)', ''] + [
            f'- {e}: {t} x {n} (for gemini_flash RuntimeError means the model returned no text at all)' for (e, t), n in sorted(by.items())]

    bad = [r for r in real if not r['score']['all_correct']]
    bad.sort(key=lambda r: (-sum(not v for v in r['score']['fields'].values()), -r['score']['wer'], r['key']))
    if bad:
        lines += ['', '## Worst failures', '',
                  f'{len(bad)} of {len(real)} completed model results had at least one wrong field. The five with the most wrong fields:', '']
        for r in bad[:5]:
            wrong = [k for k, v in r['score']['fields'].items() if not v]
            lines.append(f"- `{r['clip_id']}` / {r['engine']} / {_label(r)} / {_snr_text(None, r['snr'])}: wrong {', '.join(wrong)}; heard \"{r['transcript']}\"; parsed {r['score']['parsed_fields']}")

    easy = [r for r in bad if _label(r) == 'clean' or _label(r).startswith('real:')]
    if easy:
        lines += ['', '### Failures without synthetic noise (clean and real mixer)', '',
                  'These are not noise failures of the model alone; the transcript is shown so the parser can be judged separately.', '']
        for r in sorted(easy, key=lambda r: (r['clip_id'], r['engine'])):
            wrong = [k for k, v in r['score']['fields'].items() if not v]
            lines.append(f"- `{r['clip_id']}` / {r['engine']} / {_label(r)}: wrong {', '.join(wrong)}; heard \"{r['transcript']}\"; parsed {r['score']['parsed_fields']}")
    noise_names = sorted({_display_path(r['noise']) for r in real if r.get('noise')})
    lines += ['', 'Noise files in completed results: ' + (', '.join(f'`{n}`' for n in noise_names) if noise_names else 'none') + '.', '',
              '![All-fields-correct rate by SNR](img/noise_accuracy.png)', '',
              'Each mixed result is one clip/noise/SNR/engine combination. Active speech uses 20 ms frames at least 1% power (10% amplitude, -20 dB) of the peak frame; the mixer scales noise against that active-part RMS and normalizes the combined signal to prevent clipping. "Clean" is the unmixed quiet recording (one call per clip per engine, not per noise).', '',
              'Live latency is elapsed time from sending activity-end to the last input-transcription chunk. The service never set `finished`, so the adapter ends 1.5 s after the first model turn_complete; the clip is streamed at real-time pace first, so this excludes upload and is not end-to-end. The Live adapter discards required audio output. The bench streams audio at real-time pace over a fresh session per clip, so it does not include connection reuse.', '',
              'Model references: [ADK Live model list](https://adk.dev/live/models/) lists gemini-3.8-live and its regional Vertex restriction; [Gemini 3.8 Flash](https://aistudio.google.com/docs/models/gemini-3.8-flash) documents audio input. Installed google-genai 3.7.0 `live.py` and `types.py` were checked for session, realtime input, transcription, WAV part and retry option shapes.', '']
    if fake:
        fg = defaultdict(list)
        for r in fake:
            fg[(r['source'], r['snr'])].append(r)
        lines += ['## Pipeline check only: fake engine (NOT model accuracy)', '',
                  'The fake engine returns one fixed transcript regardless of audio. These rows only prove mixing, parsing, caching and reporting work.', '',
                  '| Speech source | SNR | N | All correct |', '|---|---:|---:|---:|']
        for (source, snr), g in sorted(fg.items(), key=lambda x: (x[0][0], -(x[0][1] or 0))):
            lines.append(f'| {source} | {_snr_text(None, snr)} | {len(g)} | {sum(x["score"]["all_correct"] for x in g)}/{len(g)} |')
        lines.append('')
    lines += ['Live URL verification and the full worker flow remain separate release checks. See [bench instructions](../tools/noise_bench/README.md) and the [legacy prototype measurement](research/legacy-measurements.md).', '']

    chart.parent.mkdir(parents=True, exist_ok=True)
    line_pts = {k: [(s_, a) for s_, a in v if s_ is not None] for k, v in points.items() if not k[2].startswith('real:') and k[2] != 'clean'}
    clean = {k: v for k, v in points.items() if k[2] == 'clean'}
    native = {k: v for k, v in points.items() if k[2].startswith('real:')}
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(10, 4.5), gridspec_kw={'width_ratios': [3, 1.4]})
    for (source, engine, label), vals in sorted(line_pts.items()):
        vals.sort()
        ax.plot([v[0] for v in vals], [v[1] for v in vals], marker='o', label=f'{engine} / {label} ({source})')
    ax.set(xlabel='Synthetic-noise SNR (dB)', ylabel='All fields correct (%)', ylim=(0, 105),
           title='Synthetic noise on Garv\'s voice (N=11-12 per point)')
    if line_pts:
        ax.legend(fontsize=8)
    else:
        ax.text(.5, .5, 'No completed measurements', ha='center', va='center', transform=ax.transAxes)
    ax.grid(alpha=.25)
    bars = [(f'{e.replace("gemini_", "")}\nclean', v[0][1]) for (s_, e, l), v in sorted(clean.items())]
    bars += [(f'{e.replace("gemini_", "")}\nreal mixer\n(SNR n/a)', v[0][1]) for (s_, e, l), v in sorted(native.items())]
    if bars:
        ax2.bar(range(len(bars)), [b[1] for b in bars], color='#888')
        ax2.set_xticks(range(len(bars)), [b[0] for b in bars], fontsize=7)
    ax2.set(ylim=(0, 105), title='Clean and real noise')
    ax2.grid(alpha=.25, axis='y')
    fig.tight_layout()
    fig.savefig(chart, dpi=140)
    plt.close(fig)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('\n'.join(lines), encoding='utf-8')
    print(f'Wrote {output} and {chart}')
