#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成壁格听边（wallspot）主题夹具的 sources.txt / reference.csv。

默认权威取仓库权威文件的档位（wallspot_keep，壁格有抬温）。
壁上热斑夹具（wallspot_*）与内点对照夹具（hotspot_*）按所选听边计算参考终场；
oob_*（越界）/ dualspot_invert（同格冲突）/ slot_*（邻签双槽）一并补齐参考表，
供访存矩阵复跑使用。

两档行为的完整对调核验由 `python3 -m harness.wallspot` 完成，不依赖本脚本。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harness import wallspot as w  # noqa: E402

SOURCES = {
    "wallspot_west": [(0, 8, 0.30, "西壁热斑")],
    "wallspot_east": [(15, 8, 0.30, "东壁热斑")],
    "wallspot_south": [(8, 0, 0.30, "南缘热斑")],
    "wallspot_north": [(8, 15, 0.30, "北缘热斑")],
    "hotspot_center": [(8, 8, 0.30, "中心热斑")],
    "hotspot_nearwall": [(1, 8, 0.30, "近壁内点热斑")],
    # 同格冲突：两条热斑落在同一格，复跑不得爆内存。
    "dualspot_invert": [(4, 8, 0.20, "左热斑"), (4, 8, 0.15, "叠加热斑")],
    # 越界：一条合法 + 一条越界 / 两条都越界；求解器须跳过越界项。
    "oob_one_legal": [(-1, 8, 0.20, "越界西热斑"), (8, 8, 0.20, "内点热斑")],
    "oob_both": [(-3, 8, 0.20, "越界左热斑"), (20, 20, 0.20, "越界右热斑")],
    "slot_a_baseline": [],
    "slot_b_neighbor": [],
}

# 需写参考表的夹具（其余保持原状）。
REF_TARGETS = [
    "wallspot_west", "wallspot_east", "wallspot_south", "wallspot_north",
    "hotspot_center", "hotspot_nearwall",
    "dualspot_invert", "oob_one_legal", "oob_both",
    "slot_a_baseline", "slot_b_neighbor",
]


def write_sources(d: Path, rows: list[tuple[int, int, float, str]]) -> None:
    text = ["# i j power name"]
    for i, j, p, name in rows:
        text.append(f"{i} {j} {p} {name}")
    (d / "sources.txt").write_text("\n".join(text) + "\n", encoding="utf-8")


def main() -> int:
    kind, src = w.detect_authority(None)
    print(f"authority={w.MODE_SLUG[kind]} source={src}")
    for name, rows in SOURCES.items():
        d = w.FIX / name
        d.mkdir(parents=True, exist_ok=True)
        write_sources(d, rows)
    for name in REF_TARGETS:
        d = w.FIX / name
        field = w.simulate(d)
        w.write_csv(d / "reference.csv", field, precision=10)
        # 壁格 / 内点观测摘要
        spec = w.load_spec(d)
        nx, ny = int(spec["nx"]), int(spec["ny"])
        inner = [r for r in w.classify_sources(d, kind) if not r["wall"]]
        wall = [r for r in w.classify_sources(d, kind) if r["wall"]]
        summary = ""
        if wall:
            i, j = wall[0]["i"], wall[0]["j"]
            base = w.simulate(d, force_kind=kind, drop_wall_sources=True)
            summary = (f" wall=({i},{j}) val={field[j][i]:.4f} "
                       f"base={base[j][i]:.4f} raise={field[j][i] - base[j][i]:.4f}")
        if inner:
            i, j = inner[0]["i"], inner[0]["j"]
            summary += f" inner=({i},{j}) val={field[j][i]:.4f}"
        print(f"wrote {name}/reference.csv{summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
