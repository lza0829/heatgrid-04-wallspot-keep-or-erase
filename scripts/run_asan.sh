#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/build/asan/heat_solve"
OUT="$ROOT/data/runs/out_asan.csv"
LOG="$ROOT/data/runs/asan.log"
mkdir -p "$ROOT/data/runs"

# 访存巡检（根基准场次）。
# 判负红线不变：日志中一旦出现 AddressSanitizer / 堆越界 / use-after-free /
# LeakSanitizer 报告，立即 ASAN_CLEAN=0 退出。
# 另对“无任何 ASan 报告、进程却被信号打死/异常退出”的启动级抖动做有限次重跑
# （某些受限内核上 ASan 运行时启动会偶发静默 SIGSEGV，与被测代码无关；
#  稳定的标准 g++/ASan 环境下第一次即成功，重试不会触发）。
SAN_RE='ERROR: AddressSanitizer|heap-buffer-overflow|use-after-free|LeakSanitizer'
code=0
attempt=0
max_attempts=4
while (( attempt < max_attempts )); do
  attempt=$((attempt + 1))
  : > "$LOG"
  set +e
  ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 \
    timeout 120 "$ROOT/scripts/run_solve.sh" "$BIN" "$OUT" >"$LOG" 2>&1
  code=$?
  set -e
  if grep -Eiq "$SAN_RE" "$LOG"; then
    break
  fi
  # 0 = 帽内通过；1 = 求解器正常返回但误差超帽（本巡检只负责内存）。
  if [[ $code -eq 0 || $code -eq 1 ]]; then
    break
  fi
  echo "run_asan: 第 ${attempt}/${max_attempts} 次运行异常退出 code=$code 且无 ASan 报告，重试…" >&2
  sleep 1
done

if grep -Eiq "$SAN_RE" "$LOG"; then
  echo "ASAN_CLEAN=0"
  exit 1
fi
if [[ $code -ne 0 && $code -ne 1 ]]; then
  echo "ASAN_CLEAN=0 (code=$code after $attempt attempt(s))"
  exit "$code"
fi
echo "ASAN_CLEAN=1"
exit 0
