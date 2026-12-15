#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sha256sum -c frozen.sha256
python3 -B pilot/check_db.py results/pre-check-1215131456
for d in results/pre-live-1215131529 results/pre-live-1215131819 results/pre-live-1215132051 results/pre-replay-1215132001 results/pre-replay-1215132551 results/pre-fixture-1215131813; do
    python3 -B pilot/audit.py "$d" > /dev/null
    python3 -B pilot/episodes.py "$d"
    if [[ $d != *fixture* ]]; then python3 -B pilot/visibility.py "$d"; fi
done
python3 -B pilot/resources.py results/pre-replay-1215132001
python3 -B pilot/resources.py results/pre-replay-1215132551
python3 -B pilot/summary.py
cat results/pilot-summary.csv
