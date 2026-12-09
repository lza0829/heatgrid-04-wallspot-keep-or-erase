#!/usr/bin/env bash
set -euo pipefail
# 多夹具访存巡检矩阵（含壁上热斑 / 越界 / 冲突 / 双槽 / 清场夹具）。
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/build/asan/heat_solve"
LOG="$ROOT/data/runs/asan_matrix.log"
RUN_DIR="$ROOT/data/runs"
mkdir -p "$RUN_DIR"
: > "$LOG"

# 判负红线：日志中出现任何 ASan 报告即整矩阵失败。
# 对无 ASan 报告的启动级信号死亡按夹具有限重试；重试耗尽仍非正常退出则判该夹具失败。
SAN_RE='ERROR: AddressSanitizer|heap-buffer-overflow|use-after-free'
max_attempts=4
matrix_fail=0

for d in "$ROOT/data/fixtures"/wallspot_* "$ROOT/data/fixtures"/hotspot_* \
         "$ROOT/data/fixtures"/oob_* "$ROOT/data/fixtures"/dualspot_invert \
         "$ROOT/data/fixtures"/slot_* "$ROOT/data/fixtures"/midrst_*; do
  [[ -d "$d" ]] || continue
  [[ -f "$d/reference.csv" ]] || continue
  name="$(basename "$d")"
  cap="$(tr -d '[:space:]' < "$d/err_cap.txt")"
  out="$RUN_DIR/asan_${name}.csv"
  echo "=== $name ===" >>"$LOG"

  code=0
  attempt=0
  reported=0
  while (( attempt < max_attempts )); do
    attempt=$((attempt + 1))
    tmp="$RUN_DIR/asan_matrix_${name}.attempt.log"
    : > "$tmp"
    set +e
    ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 \
      timeout 120 "$BIN" "$d/grid_spec.txt" "$d/boundary.txt" "$d/sources.txt" \
      "$d/reference.csv" "$out" "$cap" >>"$tmp" 2>&1
    code=$?
    set -e
    cat "$tmp" >>"$LOG"
    echo "code=$code attempt=$attempt" >>"$LOG"
    if grep -Eiq "$SAN_RE" "$tmp"; then
      reported=1
      echo "ASAN_MATRIX_FIXTURE=$name SANITIZER_REPORT=1" >>"$LOG"
      break
    fi
    if [[ $code -eq 0 || $code -eq 1 ]]; then
      break
    fi
    echo "[matrix] $name 第 ${attempt}/${max_attempts} 次异常退出 code=$code 且无 ASan 报告，重试…" >&2
    sleep 1
  done

  if [[ $reported -ne 0 ]]; then
    matrix_fail=1
  elif [[ $code -ge 128 ]]; then
    echo "ASAN_MATRIX_FIXTURE=$name SIGNAL_DEATH=code=$code after=$attempt" >>"$LOG"
    matrix_fail=1
  elif [[ $code -ne 0 && $code -ne 1 ]]; then
    echo "ASAN_MATRIX_FIXTURE=$name ABNORMAL_EXIT=code=$code after=$attempt" >>"$LOG"
    matrix_fail=1
  fi
done

if grep -Eiq "$SAN_RE" "$LOG"; then
  echo "ASAN_MATRIX_CLEAN=0"
  exit 1
fi
if [[ $matrix_fail -ne 0 ]]; then
  echo "ASAN_MATRIX_CLEAN=0 (见 $LOG 中 ASAN_MATRIX_FIXTURE 行)"
  exit 1
fi
echo "ASAN_MATRIX_CLEAN=1"
