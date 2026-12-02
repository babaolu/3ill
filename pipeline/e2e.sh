#!/bin/bash
# 3ill one-command E2E: session photos -> cover.json (sparse + poses + coverage).
#
# Usage:
#   bash pipeline/e2e.sh data/<session-id> [--concept person]
#
# Steps:
#   1. Segment (optional): SAM person-masks as the routing artifact
#      (skipped with a note when MODEL_API_KEY is unset -- cover.json stays
#      reproducible without it).
#   2. Sparse reconstruction (COLMAP, CPU) -- the overlap check.
#   3. Poses -> cover.json for /cover/.
#
# Reconstruction always runs on the ORIGINAL photos: the masked-verify finding
# (docs/ROADMAP.md) is that background stripping costs views (52/63 vs 56/63),
# so masks are routing + demo artifacts, not reconstruction input.
set -u
cd "$(dirname "$0")/.." || exit 1

SESSION="${1:-}"
CONCEPT="person"
if [ "${2:-}" = "--concept" ]; then CONCEPT="${3:-person}"; fi
if [ -z "$SESSION" ] || [ ! -d "$SESSION" ]; then
  echo "usage: bash pipeline/e2e.sh data/<session-id> [--concept NAME]" >&2
  exit 1
fi

echo "==> 1/3 segment (concept: $CONCEPT)"
if [ -n "${MODEL_API_KEY:-}" ]; then
  python3 pipeline/segment.py --session "$SESSION" \
    --concept "$CONCEPT" --mode remove || exit 1
else
  echo "SKIP: MODEL_API_KEY unset -- continuing without masks (cover.json unaffected)"
fi

echo "==> 2/3 sparse reconstruction"
python3 pipeline/reconstruct.py --session "$SESSION" || exit 1

echo "==> 3/3 poses -> cover.json"
python3 pipeline/poses_to_json.py --session "$SESSION" || exit 1

python3 - "$SESSION" <<'EOF'
import json, os, sys
sdir = sys.argv[1]
cover = json.load(open(sdir + "/cover.json"))
n_photos = sum(1 for f in os.listdir(sdir)
               if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
n_cams = len(cover["cameras"])
print("E2E OK: cameras=%d/%d points=%d -- serve (python3 server/app.py) and open /cover/" % (
    n_cams, n_photos, len(cover["points"])))
if n_cams < 2 * n_photos / 3:
    print("WARNING: low registration -- capture more overlap before cloud dense (see docs/CLOUD_RUN.md step 2)")
EOF
