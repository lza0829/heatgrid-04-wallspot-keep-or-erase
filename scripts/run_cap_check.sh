#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FIX="${1:-$ROOT/data/fixtures}"
OUT="${2:-$ROOT/data/runs/cap_out.csv}"
BIN="$ROOT/build/normal/heat_solve"
CAP="$(tr -d '[:space:]' < "$FIX/err_cap.txt")"
"$BIN" "$FIX/grid_spec.txt" "$FIX/boundary.txt" "$FIX/sources.txt" \
  "$FIX/reference.csv" "$OUT" "$CAP"
