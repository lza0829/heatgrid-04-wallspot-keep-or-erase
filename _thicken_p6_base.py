# -*- coding: utf-8 -*-
"""热格底座真 P6 面：每题双空桩、多脚本、双槽/批跑夹具骨架。题面禁止点名这些路径。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent
POL = ROOT / "harness" / "policies"
FIX = ROOT / "data" / "fixtures"
SCR = ROOT / "scripts"
SOL = ROOT / "solver"

# 每题一对互斥空桩（axes 只写可观察轴名，不写解法）
PAIRS = [
    ("01-midrst", "midrst_wipe", "midrst_keep", "清场后中行：净场|旧串"),
    ("02-dt", "dt_reject", "dt_still_emit", "越界后：无终场|有终场"),
    ("03-corner", "corner_west", "corner_south", "角点：贴西|贴南"),
    ("04-wallspot", "wallspot_keep", "wallspot_erase", "壁格：有抬温|无抬温"),
    ("05-err", "err_global", "err_hot", "并表：整场帽|热点帽"),
    ("06-ref", "ref_alpha", "ref_beta", "基准：听甲|听乙"),
    ("07-grow", "grow_inherit", "grow_cold", "新生带：非零|全零"),
    ("08-dualspot", "dual_sum", "dual_last", "同格：合计|后一条"),
    ("09-neg", "neg_keep", "neg_floor", "最低温：负|零"),
    ("10-early", "early_short", "early_full", "终场：短程|满步"),
    ("11-insulate", "ins_inner", "ins_edge", "北缘：贴内|粘边"),
    ("12-seal", "out_sealed", "out_torn_ok", "半截：非法|可读"),
    ("13-oob", "oob_skip", "oob_halt", "越界：仍交场|整场拒"),
    ("14-step", "step_wall", "step_micro", "步数+终场：请求基准|实际基准"),
    ("15-batch", "batch_allred", "batch_cutbad", "有效集合：空|剔坏留好"),
]

EXTRA_FIXTURES = [
    "slot_a_baseline",
    "slot_b_neighbor",
    "midrst_half",
    "midrst_early",
    "dt_mild_over",
    "dt_hard_over",
    "corner_sw",
    "corner_ne",
    "wallspot_west",
    "wallspot_east",
    "hotspot_center",
    "hotspot_nearwall",
    "ref_pair_1",
    "ref_pair_2",
    "grow_one",
    "grow_two",
    "dualspot_invert",
    "neg_multi",
    "neg_deep",
    "early_loose",
    "insulate_north_only",
    "insulate_ns",
    "oob_one_legal",
    "oob_both",
    "shrink_mild",
    "shrink_hard",
    "batch_two_good_one_bad",
    "batch_one_good_two_bad",
]


def write_policy(slug: str, axis: str) -> None:
    d = POL / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "axes.txt").write_text(
        f"# observable axis only — implementation left open\naxis {axis}\n",
        encoding="utf-8",
    )
    (d / ".gitkeep").write_text("", encoding="utf-8")


def write_fixture_skeleton(name: str) -> None:
    d = FIX / name
    d.mkdir(parents=True, exist_ok=True)
    if not (d / "grid_spec.txt").exists():
        (d / "grid_spec.txt").write_text(
            "nx 16\nny 16\ndx 1.0\ndy 1.0\nalpha 0.2\ndt 0.1\nsteps 20\n",
            encoding="utf-8",
        )
    if not (d / "boundary.txt").exists():
        (d / "boundary.txt").write_text(
            "west fixed 1.0\neast fixed 0.0\nsouth insulate 0.0\nnorth insulate 0.0\n",
            encoding="utf-8",
        )
    if not (d / "sources.txt").exists():
        (d / "sources.txt").write_text("# i j power name\n", encoding="utf-8")
    if not (d / "err_cap.txt").exists():
        (d / "err_cap.txt").write_text("0.001\n", encoding="utf-8")
    if not (d / "README_SLOT.txt").exists():
        (d / "README_SLOT.txt").write_text(
            f"fixture slot {name}: fill reference.csv when wiring scenarios\n",
            encoding="utf-8",
        )


SCRIPTS = {
    "run_cap_check.sh": r"""#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FIX="${1:-$ROOT/data/fixtures}"
OUT="${2:-$ROOT/data/runs/cap_out.csv}"
BIN="$ROOT/build/normal/heat_solve"
CAP="$(tr -d '[:space:]' < "$FIX/err_cap.txt")"
"$BIN" "$FIX/grid_spec.txt" "$FIX/boundary.txt" "$FIX/sources.txt" \
  "$FIX/reference.csv" "$OUT" "$CAP"
""",
    "run_dual_slot.sh": r"""#!/usr/bin/env bash
set -euo pipefail
# 双槽串跑：槽甲 / 槽乙各出一份截面，供邻签不串互证
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
A="${1:-$ROOT/data/fixtures/slot_a_baseline}"
B="${2:-$ROOT/data/fixtures/slot_b_neighbor}"
mkdir -p "$ROOT/data/runs"
"$ROOT/scripts/run_cap_check.sh" "$A" "$ROOT/data/runs/slot_a.csv" || true
"$ROOT/scripts/run_cap_check.sh" "$B" "$ROOT/data/runs/slot_b.csv" || true
echo "DUAL_SLOT_DONE a=$A b=$B"
""",
    "run_batch_fields.sh": r"""#!/usr/bin/env bash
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
""",
    "run_asan_matrix.sh": r"""#!/usr/bin/env bash
set -euo pipefail
# 多夹具访存巡检矩阵
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/build/asan/heat_solve"
LOG="$ROOT/data/runs/asan_matrix.log"
mkdir -p "$ROOT/data/runs"
: > "$LOG"
for d in "$ROOT/data/fixtures"/slot_* "$ROOT/data/fixtures"/oob_* "$ROOT/data/fixtures"/midrst_*; do
  [[ -d "$d" ]] || continue
  [[ -f "$d/reference.csv" ]] || continue
  echo "=== $(basename "$d") ===" >>"$LOG"
  set +e
  ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 \
    "$BIN" "$d/grid_spec.txt" "$d/boundary.txt" "$d/sources.txt" \
    "$d/reference.csv" "$ROOT/data/runs/asan_$(basename "$d").csv" \
    "$(tr -d '[:space:]' < "$d/err_cap.txt")" >>"$LOG" 2>&1
  echo "code=$?" >>"$LOG"
  set -e
done
if grep -Eiq "ERROR: AddressSanitizer|heap-buffer-overflow|use-after-free" "$LOG"; then
  echo "ASAN_MATRIX_CLEAN=0"; exit 1
fi
echo "ASAN_MATRIX_CLEAN=1"
""",
}


CPP_STUBS = {
    "include/heatgrid/mid_event.hpp": """#pragma once
#include "heatgrid/types.hpp"
namespace heatgrid {
// mid-run clear / pulse hook — wire in topic workspaces
void apply_mid_event(Field& f, const BoundarySpec& bc, int kind);
}
""",
    "src/mid_event.cpp": """#include "heatgrid/mid_event.hpp"
namespace heatgrid {
void apply_mid_event(Field& f, const BoundarySpec& bc, int /*kind*/) {
  (void)f; (void)bc;
  // empty stub: topic must decide wipe vs keep semantics
}
}
""",
    "include/heatgrid/grid_resize.hpp": """#pragma once
#include "heatgrid/types.hpp"
namespace heatgrid {
Field resize_grid(const Field& cur, int nx, int ny, int mode);
}
""",
    "src/grid_resize.cpp": """#include "heatgrid/grid_resize.hpp"
namespace heatgrid {
Field resize_grid(const Field& cur, int nx, int ny, int /*mode*/) {
  // empty stub: inherit vs cold zero left to topic
  return Field(nx, ny, 0.0);
}
}
""",
    "include/heatgrid/batch_gate.hpp": """#pragma once
#include <string>
#include <vector>
namespace heatgrid {
struct BatchVerdict {
  bool ok{false};
  std::vector<std::string> passed;
  std::string summary;
};
BatchVerdict gate_batch(const std::vector<bool>& scenario_ok, int mode);
}
""",
    "src/batch_gate.cpp": """#include "heatgrid/batch_gate.hpp"
namespace heatgrid {
BatchVerdict gate_batch(const std::vector<bool>& scenario_ok, int /*mode*/) {
  BatchVerdict v;
  v.summary = "batch gate stub";
  for (size_t i = 0; i < scenario_ok.size(); ++i) {
    if (scenario_ok[i]) v.passed.push_back(std::to_string(i));
  }
  v.ok = false; // force topic wiring
  return v;
}
}
""",
    "include/heatgrid/io_seal.hpp": """#pragma once
#include <string>
namespace heatgrid {
enum class SealState { Sealed, Torn, Missing };
SealState inspect_output_seal(const std::string& path);
bool accept_torn_as_profile(SealState s, int mode);
}
""",
    "src/io_seal.cpp": """#include "heatgrid/io_seal.hpp"
#include <fstream>
namespace heatgrid {
SealState inspect_output_seal(const std::string& path) {
  std::ifstream in(path);
  if (!in) return SealState::Missing;
  return SealState::Sealed; // stub: torn detection left open
}
bool accept_torn_as_profile(SealState /*s*/, int /*mode*/) { return false; }
}
""",
}


def patch_cmake() -> None:
    cm = SOL / "CMakeLists.txt"
    t = cm.read_text(encoding="utf-8")
    if "mid_event.cpp" in t:
        return
    t = t.replace(
        """add_library(heatgrid_core
  src/grid.cpp
  src/boundary.cpp
  src/source_term.cpp
  src/stepper.cpp
  src/error_metric.cpp
)
""",
        """add_library(heatgrid_core
  src/grid.cpp
  src/boundary.cpp
  src/source_term.cpp
  src/stepper.cpp
  src/error_metric.cpp
  src/mid_event.cpp
  src/grid_resize.cpp
  src/batch_gate.cpp
  src/io_seal.cpp
)
""",
    )
    cm.write_text(t, encoding="utf-8")


def write_harness_dual() -> None:
    p = ROOT / "harness" / "dual_slot.py"
    p.write_text(
        '''# -*- coding: utf-8 -*-
"""双槽邻签骨架：跑槽甲/槽乙两套夹具，供对外不串互证。题面勿点名本模块。"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def run_dual(slot_a: Path, slot_b: Path) -> dict[str, Any]:
    script = ROOT / "scripts" / "run_dual_slot.sh"
    proc = subprocess.run(
        ["bash", str(script), str(slot_a), str(slot_b)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=300,
    )
    return {
        "title": "双槽邻签",
        "summary": "双槽已跑完" if proc.returncode == 0 else "双槽未齐",
        "lines": [ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()][-12:],
        "ok": proc.returncode == 0,
    }
''',
        encoding="utf-8",
    )


def main() -> None:
    POL.mkdir(parents=True, exist_ok=True)
    for _topic, a, b, axis in PAIRS:
        # split axis for each arm label
        left, _, right = axis.partition("|")
        write_policy(a, left.strip() or axis)
        write_policy(b, right.strip() or axis)
    for name in EXTRA_FIXTURES:
        write_fixture_skeleton(name)
    for name, body in SCRIPTS.items():
        path = SCR / name
        path.write_text(body, encoding="utf-8", newline="\n")
    for rel, body in CPP_STUBS.items():
        path = SOL / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    patch_cmake()
    write_harness_dual()
    # keep chmod hint
    print("thickened policies=", len(list(POL.glob("*/axes.txt"))))
    print("fixtures=", len([p for p in FIX.iterdir() if p.is_dir()]))
    print("scripts=", sorted(p.name for p in SCR.glob("*.sh")))


if __name__ == "__main__":
    main()
