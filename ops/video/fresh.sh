#!/usr/bin/env bash
# Developer helper (Git Bash): restart the local server on a fresh seeded data folder.
# Usage: SCRATCH=<dir> APP_PY=<python with app requirements> VIDEO_PY=<video venv python> ops/video/fresh.sh
set -e
cd "$(dirname "$0")/../.."
pid=$(netstat -ano | grep ":${PORT:-8799} .*LISTENING" | awk '{print $5}' | head -1)
[ -n "$pid" ] && taskkill //F //PID "$pid" >/dev/null || true
export GOOGLE_CLOUD_PROJECT=${GOOGLE_CLOUD_PROJECT:?set GOOGLE_CLOUD_PROJECT}
nohup "$VIDEO_PY" ops/video/local_server.py --python "$APP_PY" --data-dir "$SCRATCH/data8799" > "$SCRATCH/server8799.log" 2>&1 &
for i in $(seq 1 90); do grep -q READY "$SCRATCH/server8799.log" 2>/dev/null && exit 0; sleep 1; done
echo "server not ready"; exit 1
