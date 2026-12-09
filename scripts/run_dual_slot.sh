#!/usr/bin/env bash
set -euo pipefail
# 双槽串跑：槽甲 / 槽乙各出一份截面，供邻签不串互证
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
A="${1:-$ROOT/data/fixtures/slot_a_baseline}"
B="${2:-$ROOT/data/fixtures/slot_b_neighbor}"
mkdir -p "$ROOT/data/runs"
"$ROOT/scripts/run_cap_check.sh" "$A" "$ROOT/data/runs/slot_a.csv" || true
"$ROOT/scripts/run_cap_check.sh" "$B" "$ROOT/data/runs/slot_b.csv" || true
echo "DUAL_SLOT_DONE a=$A b=$B"
