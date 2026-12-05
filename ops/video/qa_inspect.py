"""Inspect exported narrated cuts: ffprobe, complete decode, levels and frame sheets.

    python ops/video/qa_inspect.py main-A-paper.mp4 --cut main --out <external>/inspection
    python ops/video/qa_inspect.py --contact-main <external output folder> --out <external>/inspection

Frame samples and automated checks do not establish a listening or visual approval.
The report leaves those reviews unrun for a reviewer to record after inspection.
"""
import argparse
import json
import math
import shutil
import subprocess
from pathlib import Path


def delivery_issues(metadata, cut):
    limits = {"main": (105, 120), "short": (57, 63), "teaser": (20, 30), "backup": (105, 120)}
    lo, hi = limits[cut]
    duration = float(metadata.get("format", {}).get("duration", 0))
    issues = []
    if not lo <= duration <= hi:
        issues.append(f"duration {duration:.3f}s outside {lo}–{hi}s")
    streams = metadata.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    expected = (1080, 1920) if cut == "teaser" else (1920, 1080)
    actual = (video.get("width"), video.get("height"))
    if actual != expected:
        issues.append(f"resolution {actual} differs from {expected}")
    if video.get("codec_name") != "h264":
        issues.append("video codec is not H.264")
    if not any(s.get("codec_type") == "audio" for s in streams):
        issues.append("audio stream missing")
    return issues


def loudness_issues(measurements):
    issues = []
    integrated, peak = float(measurements["input_i"]), float(measurements["input_tp"])
    if not -17 <= integrated <= -15:
        issues.append(f"integrated loudness {integrated:.1f} LUFS outside -17 to -15")
    if peak >= 0:
        issues.append(f"true peak {peak:.1f} dBTP risks clipping")
    return issues


def run(command):
    result = subprocess.run([str(c) for c in command], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(result.stderr[-3000:])
    return result


def ffprobe_path(explicit=None):
    path = explicit or shutil.which("ffprobe")
    if not path:
        candidate = Path.home() / "Documents/gawah-lanes/video/tools/ffprobe.exe"
        if candidate.is_file():
            path = str(candidate)
    if not path:
        raise RuntimeError("ffprobe is required; pass --ffprobe with its executable path")
    return path


def contact_sheet(paths, labels, destination, columns=4, cell_width=480):
    from PIL import Image, ImageDraw, ImageFont
    if not paths:
        return
    thumbs = []
    for path in paths:
        with Image.open(path) as original:
            frame = original.convert("RGB")
        frame.thumbnail((cell_width, 270))
        thumbs.append(frame)
    cell_height = 302
    canvas = Image.new("RGB", (columns * cell_width, math.ceil(len(thumbs) / columns) * cell_height), "#ece9e1")
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    for i, (frame, label) in enumerate(zip(thumbs, labels)):
        x, y = (i % columns) * cell_width, (i // columns) * cell_height
        canvas.paste(frame, (x + (cell_width - frame.width) // 2, y))
        draw.text((x + 10, y + 275), label, fill="#14171a", font=font)
    canvas.save(destination, quality=92)


def sample_frame(ffmpeg, video, at, path):
    run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{at:.3f}", "-i", video,
         "-frames:v", "1", "-vf", "scale=960:-2", path])


def paginated_sheets(paths, labels, folder, prefix, per_page=12):
    pages = []
    for start in range(0, len(paths), per_page):
        path = folder / f"{prefix}-{start // per_page + 1:02d}.jpg"
        contact_sheet(paths[start:start + per_page], labels[start:start + per_page], path)
        pages.append(str(path))
    return pages


def inspect(video, cut, output, ffprobe=None):
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    video, output = Path(video).resolve(), Path(output).resolve() / Path(video).stem
    output.mkdir(parents=True, exist_ok=True)
    probe = ffprobe_path(ffprobe)
    metadata = json.loads(run([probe, "-v", "error", "-show_format", "-show_streams", "-of", "json", video]).stdout)
    issues = delivery_issues(metadata, cut)
    duration = float(metadata["format"]["duration"])
    decode = run([ffmpeg, "-hide_banner", "-v", "error", "-i", video, "-f", "null", "-"])
    if decode.stderr.strip():
        issues.append("decoder reported errors; inspect decode_errors.txt")
    (output / "decode_errors.txt").write_text(decode.stderr, encoding="utf-8")
    audio_present = any(s.get("codec_type") == "audio" for s in metadata["streams"])
    levels = None
    if audio_present:
        measure = run([ffmpeg, "-hide_banner", "-nostats", "-i", video, "-vn", "-af",
                       "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
        levels = json.loads(measure.stderr[measure.stderr.rfind("{"):measure.stderr.rfind("}") + 1])
        issues.extend(loudness_issues(levels))
        (output / "loudnorm.txt").write_text(measure.stderr, encoding="utf-8")
        run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "24000",
             "-c:a", "pcm_s16le", output / "final-audio.wav"])
    frames_dir = output / "frames-2s"
    frames_dir.mkdir(exist_ok=True)
    run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video,
         "-vf", "fps=1/2:start_time=0,scale=960:-2", frames_dir / "%04d.jpg"])
    frames = sorted(frames_dir.glob("[0-9][0-9][0-9][0-9].jpg"))[:math.ceil(duration / 2)]
    # The endpoint is important: the regular 2 s cadence may miss a clipped final frame.
    endpoint = frames_dir / "last.jpg"
    sample_frame(ffmpeg, video, max(0, duration - 0.08), endpoint)
    all_frames = frames + [endpoint]
    labels = [f"{min(i * 2, duration):05.1f}s" for i in range(len(frames))] + [f"last {duration - .08:.2f}s"]
    contact_sheet(all_frames, labels, output / "frames-2s.jpg")
    sample_pages = paginated_sheets(all_frames, labels, output, "frames-page")
    edit_path = video.with_suffix(".edit.json")
    transition_pages = []
    if edit_path.is_file():
        beats = json.loads(edit_path.read_text(encoding="utf-8")).get("beats", [])
        beat_paths, beat_labels = [], []
        for i, beat in enumerate(beats):
            at = (float(beat["start"]) + float(beat["end"])) / 2
            path = output / f"beat-{i:02d}.jpg"
            sample_frame(ffmpeg, video, min(at, duration - .08), path)
            beat_paths.append(path)
            beat_labels.append(f"{beat['id']} · {at:.1f}s")
        contact_sheet(beat_paths, beat_labels, output / "beats.jpg")
        transition_paths, transition_labels = [], []
        for i, beat in enumerate(beats[1:]):
            for delta in (.2, .6):
                at = min(float(beat["start"]) + delta, duration - .08)
                path = output / f"cut-{i:02d}-{int(delta * 10)}.jpg"
                sample_frame(ffmpeg, video, at, path)
                transition_paths.append(path)
                transition_labels.append(f"{beat['id']} +{delta:.1f}s / {at:.1f}s")
        transition_pages = paginated_sheets(transition_paths, transition_labels, output, "transitions-page")
    report = {"video": str(video), "cut": cut, "duration": duration, "metadata": metadata,
              "tools": {"ffmpeg": run([ffmpeg, "-version"]).stdout.splitlines()[0],
                        "ffprobe": run([probe, "-version"]).stdout.splitlines()[0]},
              "loudness": levels, "issues": issues, "frames_2s": len(frames), "decoded_entire_file": True,
              "sample_pages": sample_pages, "transition_pages": transition_pages,
              "visual_review": "unrun; inspect full-size frames and sheets", "listening_review": "unrun",
              "transcription": "unrun; use narration.py inspect with final-audio.wav"}
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{video.name}: {duration:.3f}s; issues={issues}; inspection={output}", flush=True)
    return report


def main_contact(folder, output, ffprobe=None):
    """One midpoint frame per main beat per style, grouped in rows by beat."""
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    folder, output = Path(folder).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    files = sorted(folder.glob("main-[ABCD]-*.mp4"))
    frames, labels = [], []
    plans = []
    for file in files:
        edit = file.with_suffix(".edit.json")
        if not edit.is_file():
            raise RuntimeError(f"edit manifest missing for {file.name}")
        plans.append(json.loads(edit.read_text(encoding="utf-8")))
    for i in range(max((len(p.get("beats", [])) for p in plans), default=0)):
        for file, plan in zip(files, plans):
            if i >= len(plan["beats"]):
                continue
            beat = plan["beats"][i]
            at = (beat["start"] + beat["end"]) / 2
            path = output / f"contact-{file.stem}-{i:02d}.jpg"
            sample_frame(ffmpeg, file, at, path)
            frames.append(path)
            labels.append(f"{file.stem} · {beat['id']} · {at:.1f}s")
    if not frames:
        raise RuntimeError("no main style videos found")
    contact_sheet(frames, labels, output / "contact-main.jpg", columns=max(1, len(files)))
    print(output / "contact-main.jpg")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", nargs="?")
    parser.add_argument("--cut", choices=("main", "short", "teaser", "backup"), default="main")
    parser.add_argument("--out", required=True)
    parser.add_argument("--ffprobe")
    parser.add_argument("--contact-main", metavar="FOLDER")
    args = parser.parse_args()
    if args.contact_main:
        main_contact(args.contact_main, args.out, args.ffprobe)
    elif args.video:
        report = inspect(args.video, args.cut, args.out, args.ffprobe)
        if report["issues"]:
            raise SystemExit(1)
    else:
        parser.error("video or --contact-main is required")


if __name__ == "__main__":
    main()
