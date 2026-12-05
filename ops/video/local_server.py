"""Start a LOCAL Gawah server on a scratch, freshly seeded data folder, for recording.

    python ops/video/local_server.py --python <venv python with the app requirements> \
        --data-dir <scratch folder> [--port 8799]

It wipes the data folder, starts uvicorn, seeds a believable day through the public
API (ops/tools/demo_seed.py), prints "READY" and then runs until you press Ctrl-C.
Google settings are read from the environment: set the same variables the app
documents (Vertex project and location, model names) before running this.
It never touches the official service.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULTS = {
    "GOOGLE_GENAI_USE_VERTEXAI": "TRUE", "GOOGLE_CLOUD_LOCATION": "global",
    "GAWAH_LIVE_LOCATION": "us-central1", "GAWAH_LIVE_MODEL": "gemini-3.8-live",
    "GAWAH_VISION_MODEL": "gemini-3.8-flash", "GAWAH_LIVE_VIDEO": "1", "PYTHONIOENCODING": "utf-8",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--port", type=int, default=8799)
    a = ap.parse_args()
    data = Path(a.data_dir)
    if data.exists():
        shutil.rmtree(data)
    data.mkdir(parents=True)
    env = {**DEFAULTS, **os.environ, "DATA_DIR": str(data)}
    server = subprocess.Popen([a.python, "-m", "uvicorn", "server.main:app", "--port", str(a.port)], cwd=ROOT, env=env)
    try:
        for _ in range(90):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{a.port}/api/config", timeout=2)
                break
            except OSError:
                time.sleep(1)
        else:
            sys.exit("server did not start")
        subprocess.run([a.python, str(ROOT / "ops/tools/demo_seed.py"), f"http://127.0.0.1:{a.port}"], cwd=ROOT, env=env, check=True)
        print("READY", flush=True)
        server.wait()
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
