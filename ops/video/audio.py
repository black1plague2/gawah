"""Keep PCM received through the app's Live socket on the recording clock."""
import wave
import json
from pathlib import Path



def write_live_audio(path, packets, rate=24000):
    pcm = bytearray()
    segments = []
    end = 0
    for at, data in packets:
        # Stream chunks may be delivered in a burst. Queue them just as the player does.
        sample = max(end, round(max(0, at) * rate))
        if sample - end <= round(rate * 0.15) and segments:
            sample = end
        if not segments or sample > end:
            segments.append({"at": sample / rate, "duration": 0})
        if sample * 2 > len(pcm):
            pcm.extend(bytes(sample * 2 - len(pcm)))
        pcm.extend(data)
        end = sample + len(data) // 2
        segments[-1]["duration"] = round(end / rate - segments[-1]["at"], 5)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm)
    return segments


def read_wav(path, rate=24000):
    import numpy as np
    with wave.open(str(path)) as wav:
        if wav.getsampwidth() != 2:
            raise ValueError("Expected PCM16 WAV")
        source_rate = wav.getframerate()
        data = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
        data = data.reshape(-1, wav.getnchannels()).mean(axis=1)
    if source_rate != rate:
        data = np.interp(np.arange(round(len(data) * rate / source_rate)) * source_rate / rate,
                         np.arange(len(data)), data).astype(np.float32)
    return data


def mix_audio(events, duration, rate=24000):
    """Mix complete native-speed speech, ducking originals while narration is present."""
    import numpy as np
    mixed = np.zeros(round(duration * rate), dtype=np.float32)
    narrator = np.zeros(len(mixed), dtype=bool)
    tracks = []
    for event in events:
        data = read_wav(event["file"], rate)
        a = round(event.get("source_start", 0) * rate)
        b = round(event.get("source_end", len(data)/rate) * rate)
        data = data[a:b] * event.get("gain", 1)
        start = round(event["start"] * rate)
        if start < 0 or start + len(data) > len(mixed) + 1:
            raise ValueError(f"Speech would be clipped at {event['start']}s: {event['file']}")
        data = data[:len(mixed)-start]
        if event.get("role") == "narrator":
            narrator[start:start+len(data)] = True
        tracks.append((event, start, data))
    for event, start, data in tracks:
        if event.get("role") != "narrator":
            data = data * np.where(narrator[start:start+len(data)], 0.22, 1)
        mixed[start:start+len(data)] += data
    # Preserve headroom before final loudness normalization.
    peak = float(np.max(np.abs(mixed), initial=0))
    if peak > 0.94:
        mixed *= 0.94 / peak
    return mixed


def write_mix(path, events, duration, rate=24000):
    mixed = mix_audio(events, duration, rate)
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes((mixed * 32767).astype("<i2").tobytes())


def main():
    import argparse
    import subprocess
    import imageio_ffmpeg
    ap = argparse.ArgumentParser(description="Mix recorded Hindi and narration, then normalize and mux.")
    ap.add_argument("visual")
    ap.add_argument("--edit", required=True)
    ap.add_argument("--voice-manifest", required=True)
    ap.add_argument("--cut", choices=("main", "short", "teaser", "backup"), default="main")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    edit = json.loads(Path(args.edit).read_text(encoding="utf-8"))
    voice_path = Path(args.voice_manifest)
    manifest = json.loads(voice_path.read_text(encoding="utf-8"))
    events = [dict(e, role="original") for e in edit["audio_events"]]
    if args.cut != "backup":
        for line in manifest["cuts"][args.cut]:
            events.append(dict(file=str(voice_path.parent / line["file"]), start=line["start"], role="narrator"))
    out = Path(args.out)
    mix = out.with_suffix(".mix.wav")
    write_mix(mix, events, edit["duration"])
    # Two-pass normalization controls integrated loudness and true peak on the final mix.
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    measure = subprocess.run([ffmpeg,"-hide_banner","-i",str(mix),"-af",
        "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json","-f","null","-"],
        capture_output=True, text=True, check=True)
    stats = json.loads(measure.stderr[measure.stderr.rfind("{"):measure.stderr.rfind("}")+1])
    filt = ("loudnorm=I=-16:TP=-1.5:LRA=11:linear=true:"
            f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:offset={stats['target_offset']}")
    subprocess.run([ffmpeg,"-y","-v","error","-i",args.visual,"-i",str(mix),
        "-map","0:v:0","-map","1:a:0","-c:v","copy","-af",filt,
        "-c:a","aac","-b:a","192k","-ar","48000","-t",str(edit["duration"]),
        "-movflags","+faststart",str(out)], check=True)
    out.with_suffix(".audio.json").write_text(json.dumps(dict(events=events,loudnorm_input=stats),indent=2),encoding="utf-8")
    print("wrote",out)


if __name__ == "__main__":
    main()
