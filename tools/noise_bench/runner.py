"""Run an experiment with a durable, bounded journal."""
import hashlib
import itertools
import json
import os
from pathlib import Path

from tools.noise_bench.audio import Mix, mix, pcm_bytes, read_audio
from tools.noise_bench.scoring import score

ROOT = Path(__file__).resolve().parents[2]
HARD_CAP = 200


class Fake:
    name = 'fake'
    model = 'fixed-fixture-v1'
    latency_s = None
    def transcribe(self, pcm16_16k, lang):
        return 'batch 14 oven 2 180 degree 3 reject'


def _engine(name):
    if name == 'fake':
        return Fake()
    from tools.noise_bench.engines import GeminiLive, GeminiFlash
    return {'gemini_live': GeminiLive, 'gemini_flash': GeminiFlash}[name]()


def _file(path):
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def _digest(path):
    return hashlib.sha256(_file(path).read_bytes()).hexdigest()


def _key(clip, noise, engine, snr):
    # noise is None for the clean and native-noise conditions (nothing is mixed).
    value = {'version': 1, 'clip': clip, 'clip_sha256': _digest(clip['path']),
             'noise_path': None if noise is None else str(noise),
             'noise_sha256': None if noise is None else _digest(noise),
             'engine': engine, 'snr': snr}
    if noise is None:
        value['version'] = 2
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def _journal(path):
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.strip():
            rows.append(json.loads(line))  # Corruption must fail closed, never reset budget.
    return rows


def _append(path, row):
    with path.open('a', encoding='utf-8', newline='\n') as out:
        out.write(json.dumps(row, ensure_ascii=False) + '\n')
        out.flush()
        os.fsync(out.fileno())


def _tasks(clips, noises, engines, snrs):
    """Conditions per clip. SNR None is clean: one task, nothing mixed. A clip with
    `native_noise` already carries real background; it is run once as-is, never mixed."""
    tasks = []
    for clip, engine in itertools.product(clips, engines):
        if clip.get('native_noise'):
            tasks.append((clip, None, engine, None))
            continue
        for snr in snrs:
            if snr is None:
                tasks.append((clip, None, engine, None))
            else:
                tasks.extend((clip, Path(noise), engine, snr) for noise in noises)
    return _dedupe(tasks)


def _dedupe(tasks):
    seen, out = set(), []
    for clip, noise, engine, snr in tasks:
        marker = (clip['id'], None if noise is None else str(noise), engine, snr)
        if marker not in seen:
            seen.add(marker)
            out.append((clip, noise, engine, snr))
    return out


def _noise_label(noise, clip):
    if clip.get('native_noise'):
        return 'real: ' + clip['native_noise']
    return 'clean' if noise is None else Path(noise).stem


def run(manifest, noises, engines, snrs, results_dir, max_calls=200, limit=None, dry_run=False):
    if not 0 <= max_calls <= HARD_CAP:
        raise ValueError('call cap must be between 0 and 200')
    if limit is not None and limit < 1:
        raise ValueError('limit must be positive')
    if not engines or any(e not in ('fake', 'gemini_live', 'gemini_flash') for e in engines):
        raise ValueError('unknown or empty engines')
    if not snrs:
        raise ValueError('at least one noise and SNR required')
    if not noises and any(s is not None for s in snrs):
        raise ValueError('at least one noise and SNR required')
    clips = json.loads(Path(manifest).read_text(encoding='utf-8'))
    if limit is not None:
        clips = clips[:limit]
    tasks = _tasks(clips, noises, engines, snrs)
    directory = Path(results_dir)
    journal = directory / 'results.jsonl'
    if dry_run:
        rows = _journal(journal)
        keys = {r['key'] for r in rows if r.get('status') == 'reserved'}
        pending = sum(_key(*task) not in keys for task in tasks)
        print(f'Dry run: {pending} pending combinations; {len(keys)} reserved; cap {max_calls}. No calls made.')
        return 0
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / '.run.lock'
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError('results directory is locked; check for a live runner before removing stale lock') from None
    try:
        os.close(fd)
        rows = _journal(journal)
        reserved = {r['key'] for r in rows if r.get('status') == 'reserved'}
        # Count rows, not unique keys, so corrupted duplicate reservations cannot increase budget.
        count = sum(r.get('status') == 'reserved' for r in rows)
        adapters, unavailable = {}, set()
        calls = 0
        for clip, noise, engine, snr in tasks:
            key = _key(clip, noise, engine, snr)
            if key in reserved or engine in unavailable:
                continue
            if count >= max_calls:
                print(f'Call cap reached ({count}/{max_calls}); resume with same cap or choose a new results directory.')
                break
            if engine not in adapters:
                try:
                    adapters[engine] = _engine(engine)
                except Exception as exc:
                    from tools.noise_bench.engines import EngineUnavailable
                    if isinstance(exc, EngineUnavailable):
                        print(f'Skipping {engine}: {exc}')
                        unavailable.add(engine)
                        continue
                    raise
            speech = read_audio(_file(clip['path']))
            if noise is None:
                mixed = Mix(speech, 1.0, None)
            else:
                mixed = mix(speech, read_audio(_file(noise)), snr)
            # Reserve and fsync before an external request; crash cannot trigger a repeat.
            _append(journal, {'status': 'reserved', 'key': key})
            reserved.add(key)
            count += 1
            calls += 1
            adapter = adapters[engine]
            base = {'key': key, 'engine': engine, 'model': adapter.model, 'snr': snr,
                    'noise': None if noise is None else str(noise),
                    'noise_label': _noise_label(noise, clip), 'clip_id': clip['id'], 'source': clip['source'],
                    'measured_snr': mixed.measured_snr}
            try:
                transcript = adapter.transcribe(pcm_bytes(mixed.samples), clip['lang'])
                result = dict(base, status='complete', transcript=transcript,
                              latency_s=adapter.latency_s, score=score(transcript, clip))
            except Exception as exc:
                # Provider exception messages may contain request or auth details.
                result = dict(base, status='error', error_type=type(exc).__name__)
                print(f"{engine} call failed ({type(exc).__name__}); attempt retained.")
            _append(journal, result)
        print(f'{calls} new calls; {count}/{max_calls} reservations in {directory}')
        return calls
    finally:
        lock.unlink()
