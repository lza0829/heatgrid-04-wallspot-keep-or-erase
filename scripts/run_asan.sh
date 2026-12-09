#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/build/asan/heat_solve"
OUT="$ROOT/data/runs/out_asan.csv"
LOG="$ROOT/data/runs/asan.log"
mkdir -p "$ROOT/data/runs"
set +e
ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 \
  "$ROOT/scripts/run_solve.sh" "$BIN" "$OUT" >"$LOG" 2>&1
code=$?
set -e
if grep -Eiq "ERROR: AddressSanitizer|heap-buffer-overflow|use-after-free|LeakSanitizer" "$LOG"; then
  echo "ASAN_CLEAN=0"
  exit 1
fi
if [[ $code -ne 0 && $code -ne 1 ]]; then
  echo "ASAN_CLEAN=0"
  exit $code
fi
echo "ASAN_CLEAN=1"
exit 0
