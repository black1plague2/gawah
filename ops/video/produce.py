"""Re-render a complete narrated preset with one command; outputs stay outside git.

    python ops/video/produce.py RUN --tamper-run LOCAL_RUN --style A-paper \
      --voice-manifest EXTERNAL/voiceover/manifest.json --clip1 r01.wav --clip2 r14.wav \
      --cut main --out EXTERNAL/main-A-paper.mp4
"""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run")
    ap.add_argument("--tamper-run", required=True)
    ap.add_argument("--style", choices=("A-paper", "B-kinetic", "C-cinematic", "D-grid"), default="A-paper")
    ap.add_argument("--cut", choices=("main", "short", "teaser", "backup"), default="main")
    ap.add_argument("--voice-manifest", required=True)
    ap.add_argument("--clip1", required=True)
    ap.add_argument("--clip2", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reuse-visual", action="store_true", help="Use an already rendered silent visual")
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()
    output = Path(args.out).resolve()
    work = output.parent / "visuals"
    work.mkdir(parents=True, exist_ok=True)
    visual = work / output.name
    if not args.reuse_visual:
        subprocess.run([sys.executable,str(HERE / "narrated.py"), args.run,
            "--tamper-run",args.tamper_run,"--style",args.style,"--cut",args.cut,
            "--voice-manifest",args.voice_manifest,"--clip1",args.clip1,"--clip2",args.clip2,
            "--out",str(visual)], check=True)
    edit = visual.with_suffix(".edit.json")
    if not visual.is_file() or not edit.is_file():
        ap.error("The silent visual and its edit manifest are both required")
    subprocess.run([sys.executable,str(HERE / "audio.py"),str(visual),"--edit",str(edit),
        "--voice-manifest",args.voice_manifest,"--cut",args.cut,"--out",str(output)],check=True)
    output.with_suffix(".edit.json").write_bytes(edit.read_bytes())
    if args.inspect:
        subprocess.run([sys.executable,str(HERE / "qa_inspect.py"),str(output),"--cut",args.cut,
            "--out",str(output.parent / "inspection")],check=True)


if __name__ == "__main__":
    main()
