#!/usr/bin/env bash
set -euo pipefail
# 多场次批跑入口：逐个夹具跑帽内，汇总到 batch_summary.txt
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LIST="${1:-$ROOT/data/fixtures/batch_two_good_one_bad}"
OUTDIR="$ROOT/data/runs/batch"
mkdir -p "$OUTDIR"
: > "$OUTDIR/batch_summary.txt"
if [[ -d "$LIST" ]]; then
  for d in "$LIST"/*; do
    [[ -d "$d" ]] || continue
    name="$(basename "$d")"
    set +e
    "$ROOT/scripts/run_cap_check.sh" "$d" "$OUTDIR/${name}.csv" >>"$OUTDIR/batch_summary.txt" 2>&1
    echo "EXIT_$name=$?" >>"$OUTDIR/batch_summary.txt"
    set -e
  done
fi
echo "BATCH_DONE"
