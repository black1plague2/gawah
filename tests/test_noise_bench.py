import math
import numpy as np
import pytest
from tools.noise_bench.audio import mix, active_mask, pcm_bytes, read_audio, write_wav, generate_noise

@pytest.mark.parametrize('snr', [20, 10, 5, 0])
def test_mixer_meets_active_speech_snr_without_clipping(tmp_path, snr):
    speech = np.zeros(48000)
    speech[16000:32000] = 0.8 * np.sin(2 * np.pi * 230 * np.arange(16000) / 16000)
    noise = np.random.default_rng(42).normal(size=17000)
    result = mix(speech, noise, snr)
    mask = active_mask(speech)
    signal = speech * result.speech_gain
    residual = result.samples - signal
    measured = 10 * math.log10(np.mean(signal[mask] ** 2) / np.mean(residual[mask] ** 2))
    assert measured == pytest.approx(snr, abs=0.5)
    assert np.max(np.abs(result.samples)) <= 0.98
    path = tmp_path / 'mix.wav'
    write_wav(path, result.samples)
    decoded = read_audio(path)
    assert len(decoded) == len(speech)
    assert len(pcm_bytes(decoded)) == len(speech) * 2
    quantized_residual = decoded - signal
    measured = 10 * math.log10(np.mean(signal[mask] ** 2) / np.mean(quantized_residual[mask] ** 2))
    assert measured == pytest.approx(snr, abs=0.5)

def test_silent_speech_cannot_define_snr():
    with pytest.raises(ValueError, match='silent'):
        mix(np.zeros(1600), np.ones(1600), 10)

def test_noise_is_repeatable_and_has_four_factory_sources(tmp_path):
    paths = generate_noise(tmp_path)
    assert {p.stem for p in paths} == {'motor', 'fan', 'clatter', 'compressor'}
    before = [p.read_bytes() for p in paths]
    assert before == [p.read_bytes() for p in generate_noise(tmp_path)]
    assert all(len(read_audio(p)) == 32000 for p in paths)

def test_scorer_compares_record_fields_and_word_edits():
    from tools.noise_bench.scoring import score
    clip = {'station': 'oven-line', 'lang': 'hi',
            'transcript': 'batch 14 oven 2 180 degree 3 reject',
            'expected': {'batch_no': 14, 'machine': 'Oven 2', 'temperature_c': 180, 'rejects': 3}}
    result = score('batch 14 oven 2 180 degree 4 reject', clip)
    assert result['fields'] == {'batch_no': True, 'machine': True, 'temperature_c': True, 'rejects': False}
    assert result['all_correct'] is False
    assert result['word_errors'] == 1
    assert result['wer'] == pytest.approx(1/8)

def test_followup_scoring_uses_explicit_prior_without_reference_leakage():
    from tools.noise_bench.scoring import score
    clip = {'station': 'oven-line', 'lang': 'hi', 'transcript': 'ek sau pachattar',
            'prior': {'batch_no': 16, 'machine': 'Oven 2', 'rejects': 4}, 'ask': 'temperature_c',
            'expected': {'batch_no': 16, 'machine': 'Oven 2', 'temperature_c': 175, 'rejects': 4}}
    assert score('ek sau pachattar', clip)['all_correct']
    assert not score('', clip)['all_correct']


def test_runner_resumes_without_repeating_calls_and_reports(tmp_path):
    import json
    from tools.noise_bench.runner import run
    from tools.noise_bench.report import report
    from tools.noise_bench.audio import write_wav
    speech = tmp_path / 'speech.wav'
    noise = tmp_path / 'noise.wav'
    t = np.arange(16000) / 16000
    write_wav(speech, 0.3 * np.sin(2 * np.pi * 200 * t))
    write_wav(noise, np.random.default_rng(5).normal(0, .1, len(t)))
    clip = {'id': 'fixture', 'path': str(speech), 'transcript': 'batch 14 oven 2 180 degree 3 reject',
            'lang': 'hi', 'station': 'oven-line', 'source': 'synthetic',
            'expected': {'batch_no':14, 'machine':'Oven 2', 'temperature_c':180, 'rejects':3}}
    manifest = tmp_path / 'corpus.json'
    manifest.write_text(json.dumps([clip]), encoding='utf-8')
    output = tmp_path / 'results'
    first = run(manifest, [noise], ['fake'], [20, 0], output, max_calls=2)
    assert first == 2
    assert run(manifest, [noise], ['fake'], [20, 0], output, max_calls=2) == 0
    document, chart = tmp_path / 'report.md', tmp_path / 'chart.png'
    report(output, document, chart)
    text = document.read_text(encoding='utf-8')
    assert 'fake' in text and 'synthetic' in text and '0 dB' in text
    assert chart.read_bytes().startswith(b'\x89PNG')
    assert len([json.loads(x) for x in (output/'results.jsonl').read_text(encoding='utf-8').splitlines() if '"status": "reserved"' in x]) == 2

def test_dry_run_and_cap_do_not_call_engine(tmp_path):
    import json
    from tools.noise_bench.runner import run
    from tools.noise_bench.audio import write_wav
    path = tmp_path / 'speech.wav'
    write_wav(path, np.ones(1600)*.1)
    manifest = tmp_path/'corpus.json'
    manifest.write_text(json.dumps([{'id':'x','path':str(path),'transcript':'batch 14', 'lang':'hi', 'station':'oven-line','source':'synthetic','expected':{'batch_no':14}}]), encoding='utf-8')
    out = tmp_path/'results'
    assert run(manifest,[path],['fake'],[0],out,max_calls=1,dry_run=True) == 0
    assert not out.exists()
    with pytest.raises(ValueError, match='cap'):
        run(manifest,[path],['fake'],[0],out,max_calls=201)

def test_cap_counts_reservations_across_resumes_and_new_conditions(tmp_path):
    import json
    from tools.noise_bench.runner import run
    from tools.noise_bench.audio import write_wav
    wav = tmp_path / 'voice.wav'
    write_wav(wav, np.ones(1600) * .1)
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps([{'id': 'x', 'path': str(wav), 'transcript': 'batch 14',
        'lang': 'hi', 'station': 'oven-line', 'source': 'synthetic', 'expected': {'batch_no': 14}}]), encoding='utf-8')
    out = tmp_path / 'results'
    assert run(manifest, [wav], ['fake'], [20, 10, 0], out, max_calls=1) == 1
    assert run(manifest, [wav], ['fake'], [20, 10, 0], out, max_calls=1) == 0
    rows = [json.loads(line) for line in (out / 'results.jsonl').read_text(encoding='utf-8').splitlines()]
    assert sum(row['status'] == 'reserved' for row in rows) == 1

def test_reads_non_pcm_real_noise_wav(tmp_path):
    import struct
    data = struct.pack('<160f', *([0.25] * 160))
    path = tmp_path / 'float.wav'
    # IEEE float mono WAV: real-world recordings need not be PCM16.
    header = struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', 36 + len(data), b'WAVE', b'fmt ', 16,
                         3, 1, 16000, 64000, 4, 32, b'data', len(data))
    path.write_bytes(header + data)
    assert np.mean(read_audio(path)) == pytest.approx(.25, abs=.001)


def test_clean_and_native_noise_conditions_make_single_unmixed_calls(tmp_path):
    import json
    from tools.noise_bench.runner import run
    from tools.noise_bench.report import report
    wav = tmp_path / 'voice.wav'
    noise = tmp_path / 'motor.wav'
    t = np.arange(16000) / 16000
    write_wav(wav, 0.3 * np.sin(2 * np.pi * 200 * t))
    write_wav(noise, np.random.default_rng(3).normal(0, .1, len(t)))
    base = {'path': str(wav), 'transcript': 'batch 14 oven 2 180 degree 3 reject', 'lang': 'hi',
            'station': 'oven-line', 'source': 'real',
            'expected': {'batch_no': 14, 'machine': 'Oven 2', 'temperature_c': 180, 'rejects': 3}}
    manifest = tmp_path / 'corpus.json'
    manifest.write_text(json.dumps([
        dict(base, id='q1'), dict(base, id='n1', native_noise='kitchen mixer grinder')]), encoding='utf-8')
    out = tmp_path / 'results'
    # q1: clean once + 0 dB once per noise (1 noise); n1: once, never mixed, whatever the SNR list says.
    assert run(manifest, [noise], ['fake'], [None, 0.0], out) == 3
    rows = [json.loads(x) for x in (out / 'results.jsonl').read_text(encoding='utf-8').splitlines()]
    done = {(r['clip_id'], r['noise_label'], r['snr']) for r in rows if r['status'] == 'complete'}
    assert done == {('q1', 'clean', None), ('q1', 'motor', 0.0), ('n1', 'real: kitchen mixer grinder', None)}
    assert run(manifest, [noise], ['fake'], [None, 0.0], out) == 0
    document = tmp_path / 'report.md'
    report(out, document, tmp_path / 'chart.png')
    text = document.read_text(encoding='utf-8')
    assert 'Pipeline check only: fake engine' in text and 'Speaker count: 1' in text
