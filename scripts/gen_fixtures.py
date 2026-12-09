# -*- coding: utf-8 -*-
"""Generate baseline fixtures with the same FTCS order as C++ main_solve."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data" / "fixtures"
FIX.mkdir(parents=True, exist_ok=True)


def step_explicit(cur, nxt, nx, ny, alpha, dx, dy, dt):
    rx = alpha * dt / (dx * dx)
    ry = alpha * dt / (dy * dy)
    for j in range(1, ny - 1):
        for i in range(1, nx - 1):
            c = cur[j][i]
            lap = rx * (cur[j][i + 1] - 2 * c + cur[j][i - 1]) + ry * (
                cur[j + 1][i] - 2 * c + cur[j - 1][i]
            )
            nxt[j][i] = c + lap
    for j in range(ny):
        nxt[j][0] = cur[j][0]
        nxt[j][nx - 1] = cur[j][nx - 1]
    for i in range(nx):
        nxt[0][i] = cur[0][i]
        nxt[ny - 1][i] = cur[ny - 1][i]


def apply_sources(field, sources, dt):
    for i, j, power in sources:
        field[j][i] += power * dt


def apply_boundary(field, nx, ny):
    # west fixed 1, east fixed 0, south/north insulated
    for j in range(ny):
        field[j][0] = 1.0
        field[j][nx - 1] = 0.0
    for i in range(nx):
        field[0][i] = field[1][i]
        field[ny - 1][i] = field[ny - 2][i]


def run_case(nx, ny, dx, dy, alpha, dt, steps, sources):
    cur = [[0.0 for _ in range(nx)] for _ in range(ny)]
    apply_boundary(cur, nx, ny)
    nxt = [row[:] for row in cur]
    for _ in range(steps):
        step_explicit(cur, nxt, nx, ny, alpha, dx, dy, dt)
        apply_sources(nxt, sources, dt)
        apply_boundary(nxt, nx, ny)
        cur, nxt = nxt, cur
    return cur


def write_csv(path: Path, field):
    lines = [",".join(f"{v:.10f}" for v in row) for row in field]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    nx, ny = 24, 24
    dx = dy = 1.0
    alpha = 0.2
    dt = 0.15
    steps = 30
    sources = [(8, 12, 0.35)]

    (FIX / "grid_spec.txt").write_text(
        f"nx {nx}\nny {ny}\ndx {dx}\ndy {dy}\nalpha {alpha}\ndt {dt}\nsteps {steps}\n",
        encoding="utf-8",
    )
    (FIX / "boundary.txt").write_text(
        "# edge mode value\n"
        "west fixed 1.0\n"
        "east fixed 0.0\n"
        "south insulate 0.0\n"
        "north insulate 0.0\n",
        encoding="utf-8",
    )
    (FIX / "sources.txt").write_text(
        "# i j power name\n8 12 0.35 中心偏西热斑\n",
        encoding="utf-8",
    )
    field = run_case(nx, ny, dx, dy, alpha, dt, steps, sources)
    write_csv(FIX / "reference.csv", field)
    (FIX / "err_cap.txt").write_text("0.001\n", encoding="utf-8")
    (FIX / "scenario_names.txt").write_text(
        "基准热斑\n西壁定温东壁归零\n南北绝热\n",
        encoding="utf-8",
    )

    # Alternate smaller grid for later prompts (same BC pattern)
    nx2, ny2, steps2 = 16, 16, 20
    sources2 = [(4, 8, 0.25), (11, 8, 0.18)]
    alt = FIX / "alt_dual_spot"
    alt.mkdir(exist_ok=True)
    (alt / "grid_spec.txt").write_text(
        f"nx {nx2}\nny {ny2}\ndx 1.0\ndy 1.0\nalpha 0.18\ndt 0.12\nsteps {steps2}\n",
        encoding="utf-8",
    )
    (alt / "boundary.txt").write_text(
        "west fixed 1.0\neast fixed 0.0\nsouth insulate 0.0\nnorth insulate 0.0\n",
        encoding="utf-8",
    )
    (alt / "sources.txt").write_text(
        "4 8 0.25 左热斑\n11 8 0.18 右热斑\n",
        encoding="utf-8",
    )
    field2 = run_case(nx2, ny2, 1.0, 1.0, 0.18, 0.12, steps2, sources2)
    write_csv(alt / "reference.csv", field2)
    (alt / "err_cap.txt").write_text("0.002\n", encoding="utf-8")

    # Cold start (no sources) — should stay near west=1 diffusion
    cold = FIX / "cold_west"
    cold.mkdir(exist_ok=True)
    (cold / "grid_spec.txt").write_text(
        "nx 20\nny 20\ndx 1.0\ndy 1.0\nalpha 0.22\ndt 0.1\nsteps 25\n",
        encoding="utf-8",
    )
    (cold / "boundary.txt").write_text(
        "west fixed 1.0\neast fixed 0.0\nsouth insulate 0.0\nnorth insulate 0.0\n",
        encoding="utf-8",
    )
    (cold / "sources.txt").write_text("# none\n", encoding="utf-8")
    field3 = run_case(20, 20, 1.0, 1.0, 0.22, 0.1, 25, [])
    write_csv(cold / "reference.csv", field3)
    (cold / "err_cap.txt").write_text("0.001\n", encoding="utf-8")

    print("wrote fixtures to", FIX)


if __name__ == "__main__":
    main()
