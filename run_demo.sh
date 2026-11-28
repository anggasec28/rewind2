#!/usr/bin/env bash
# Run the full REWIND2 Timeline Race locally, end-to-end, offline.
set -euo pipefail
cd "$(dirname "$0")"

echo "== REWIND2 demo: 3 timelines race the demo task (LocalBackend + FakeLLM) =="
python3 -m rewind2.cli --out runs/latest

echo
echo "== Core single-timeline REWIND loop (fail -> rewind -> pass) =="
python3 -m rewind2.cli --rewind-only --out runs/rewind-only

echo
echo "== Dashboard state =="
cp runs/latest/race_state.json dashboard/race_state.json
echo "race_state.json copied to dashboard/. Serve it with:"
echo "  cd dashboard && python3 -m http.server 8000   # then open http://localhost:8000"
