"""Decode audio and mix at a speech-active SNR, without clipping."""
from dataclasses import dataclass
from pathlib import Path
import subprocess
import wave

import numpy as np

RATE = 16000


def pcm_bytes(samples):
    return np.rint(np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes()


def write_wav(path, samples):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), 'wb') as out:
        out.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        out.writeframes(pcm_bytes(samples))


def read_audio(path):
    """Decode any FFmpeg-readable clip to mono PCM16 at 16 kHz."""
    path = Path(path)
    if path.suffix.lower() == '.wav':
        try:
            with wave.open(str(path), 'rb') as src:
                if src.getparams()[:3] == (1, 2, RATE):
                    return np.frombuffer(src.readframes(src.getnframes()), '<i2').astype(float) / 32767
        except (wave.Error, EOFError):
            pass  # Other WAV formats are decoded by FFmpeg below.
    import imageio_ffmpeg
    result = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-i', str(path),
         '-f', 's16le', '-ac', '1', '-ar', str(RATE), 'pipe:1'],
        capture_output=True, check=True, timeout=60)
    return np.frombuffer(result.stdout, '<i2').astype(float) / 32767


def active_mask(speech):
    """20 ms frames with RMS >= 10% of peak frame RMS (-20 dB)."""
    speech = np.asarray(speech, dtype=float)
    if not speech.size or not np.all(np.isfinite(speech)):
        raise ValueError('speech must be nonempty and finite')
    frames = np.pad(speech, (0, (-len(speech)) % 320)).reshape(-1, 320)
    power = np.mean(frames ** 2, axis=1)
    if power.max() <= 1e-12:
        raise ValueError('silent speech cannot define SNR')
    return np.repeat(power >= power.max() * 0.01, 320)[:len(speech)]


@dataclass
class Mix:
    samples: np.ndarray
    speech_gain: float
    measured_snr: float


def mix(speech, noise, snr):
    speech = np.asarray(speech, dtype=float)
    noise = np.asarray(noise, dtype=float)
    mask = active_mask(speech)
    if not noise.size or not np.all(np.isfinite(noise)) or not np.isfinite(snr):
        raise ValueError('noise must be nonempty and finite; SNR must be finite')
    noise = np.resize(noise, len(speech))
    nrms = np.sqrt(np.mean(noise[mask] ** 2))
    srms = np.sqrt(np.mean(speech[mask] ** 2))
    if nrms <= 1e-12:
        raise ValueError('silent noise cannot define SNR')
    noise = noise * (srms / (nrms * 10 ** (snr / 20)))
    combined = speech + noise
    gain = min(1.0, 0.98 / max(np.max(np.abs(combined)), 1e-12))
    measured = 20 * np.log10(srms / np.sqrt(np.mean(noise[mask] ** 2)))
    return Mix(combined * gain, gain, float(measured))


def generate_noise(directory):
    """Four deterministic 2 s PCM fixtures; seed and recipe are versioned."""
    rng = np.random.default_rng(20261204)
    n = RATE * 2
    t = np.arange(n) / RATE
    white = rng.normal(size=n)
    freq = np.fft.rfftfreq(n, 1 / RATE)
    pink = np.fft.irfft(np.fft.rfft(white) / np.sqrt(np.maximum(freq, 1)), n=n)
    pink /= np.std(pink)
    motor = sum(np.sin(2 * np.pi * 50 * h * t) / h for h in range(1, 9)) + 0.4 * pink
    fan = (0.6 + 0.2 * np.sin(2 * np.pi * 4 * t)) * pink + np.sin(2 * np.pi * 180 * t) * 0.3
    clatter = np.zeros(n)
    for start in rng.integers(0, n - 2400, 14):
        clatter[start:start + 2400] += rng.normal(size=2400) * np.exp(-np.arange(2400) / 200)
    compressor = np.diff(white, prepend=0) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.8 * t))
    paths = []
    for name, samples in [('motor', motor), ('fan', fan), ('clatter', clatter), ('compressor', compressor)]:
        path = Path(directory) / f'{name}.wav'
        write_wav(path, samples / np.max(np.abs(samples)) * 0.5)
        paths.append(path)
    return paths
