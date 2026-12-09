# -*- coding: utf-8 -*-
"""wallspot（壁上热斑听边）主题的共享 oracle 与验收检查。

两档语义与 C++ 求解器严格同序（同一 FTCS 步进顺序）：

  WALL_KEEP  (wallspot_keep / 壁格：有抬温):
      壁上热斑在每步「先施边壁约束、后注入热源」——壁格不会被边壁钉回，
      推进后该壁格高于同条件无热斑的读数，热斑清单把此格算作有效贡献。

  WALL_ERASE (wallspot_erase / 壁格：无抬温):
      壁上热斑在每步「先注入热源、后施边壁约束」——壁格被钉回边壁定值
      （绝热边则贴回内侧相邻格），热斑像没进场，热斑清单不得把它算作有效贡献。

内点热斑在两档下走同一条路径（边壁约束不触碰内点），叠加规矩照旧。
西壁 / 东壁 / 南缘 / 北缘共用同一处权威拨档：换边时整份对调。

本模块只依赖标准库，可被 harness.suite 的控制面视图与
`python3 -m harness.wallspot` 验收脚本共同使用。
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(os.environ.get("HEATGRID_ROOT") or Path(__file__).resolve().parents[1])
FIX = ROOT / "data" / "fixtures"
RUNS = ROOT / "data" / "runs" / "wallspot_check"

WALL_KEEP = 0   # 壁格：有抬温
WALL_ERASE = 1  # 壁格：无抬温
MODE_SLUG = {WALL_KEEP: "wallspot_keep", WALL_ERASE: "wallspot_erase"}
MODE_CN = {WALL_KEEP: "有抬温", WALL_ERASE: "无抬温"}

# 权威文件候选（仓库相对路径）。谁最后被改写（mtime 最新）就听谁，
# 这样无论拨档落在哪一个候选点，换边都整份生效。
REPO_AUTHORITY_CANDIDATES = [
    "solver/policies/bc_authority/current",
    "solver/policies/wallspot_authority/current",
    "solver/policies/wall_authority/current",
    "solver/policies/source_schedule/current",
    "harness/policies/wallspot_authority.txt",
    "harness/policies/authority.txt",
]

FIXTURE_AUTHORITY_CANDIDATES = [
    "wallspot_authority.txt",
    "wall_authority.txt",
    "authority.txt",
    "wallspot_policy.txt",
    "wall_authority_current.txt",
]

WALLSPOT_ENV_VARS = [
    "HEATGRID_WALLSPOT_POLICY",
    "HEATGRID_WALLSPOT",
    "HEATGRID_WALL_POLICY",
    "HEATGRID_WALL",
    "HEATGRID_WALLSPOT_AUTHORITY",
    "HEATGRID_BC_AUTHORITY",
    "HEATGRID_AUTHORITY",
    "HEATGRID_POLICY",
    "WALLSPOT_POLICY",
    "WALLSPOT_AUTHORITY",
]


# ---------------------------------------------------------------------------
# Arm token parsing + authority resolution (mirrors the C++ side)
# ---------------------------------------------------------------------------

def parse_wall_mode(token: str | None) -> int | None:
    t = (token or "").strip()
    if not t:
        return None
    if t == "0":
        return WALL_KEEP
    if t == "1":
        return WALL_ERASE
    # 绝热边 / 定值边的“无抬温”措辞先判，避免被“抬温”子串吃掉。
    if any(k in t for k in ("无抬温", "不抬温", "没抬温", "钉在定温", "钉回",
                            "像没进场", "不进", "抹掉", "抹平")):
        return WALL_ERASE
    if any(k in t for k in ("有抬温", "抬温", "加温", "可见", "留温", "进场")):
        return WALL_KEEP
    low = t.lower()
    if (low in ("wallspot_erase", "erase", "erased", "pin", "pinned",
                "no_raise", "norise", "drop", "drop_wall", "fixed_only")
            or "wallspot_erase" in low or "erase" in low or "no_raise" in low):
        return WALL_ERASE
    if (low in ("wallspot_keep", "keep", "raise", "raised", "visible", "warm",
                "keep_wall", "wall_keep")
            or "wallspot_keep" in low or "keep" in low or "raise" in low):
        return WALL_KEEP
    return None


def _join(a: Path, rel: str) -> Path:
    return a / rel


def _repo_root_candidates(fixture_dir: Path | None) -> list[Path]:
    roots: list[Path] = []
    env_root = os.environ.get("HEATGRID_ROOT")
    if env_root:
        roots.append(Path(env_root))
    roots.append(ROOT)
    roots.append(Path.cwd())
    if fixture_dir is not None:
        cur = fixture_dir
        for _ in range(6):
            roots.append(cur)
            if cur.parent == cur:
                break
            cur = cur.parent
    seen: list[Path] = []
    for r in roots:
        if r not in seen:
            seen.append(r)
    return seen


def _existing_authority_files(fixture_dir: Path | None) -> list[Path]:
    found: list[Path] = []
    if fixture_dir is not None:
        for name in FIXTURE_AUTHORITY_CANDIDATES:
            p = fixture_dir / name
            if p.is_file():
                found.append(p)
    for root in _repo_root_candidates(fixture_dir):
        for rel in REPO_AUTHORITY_CANDIDATES:
            p = _join(root, rel)
            if p.is_file() and p not in found:
                found.append(p)
    return found


def _read_mode_file(path: Path) -> int | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    text = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    tokens = [t for t in re.split(r"[\s=,;:]+", text) if t]
    for tok in tokens:
        k = parse_wall_mode(tok)
        if k is not None:
            return k
    return None


def detect_authority(fixture: Path | None = None) -> tuple[int, str]:
    """Return (kind, source). env > 最近改写的权威文件 > 缺省 keep。"""
    for name in WALLSPOT_ENV_VARS:
        raw = os.environ.get(name)
        if not raw:
            continue
        v = raw.strip()
        if Path(v).is_file():
            k = _read_mode_file(Path(v))
            if k is not None:
                return k, f"env-file:{name}={v}"
        k = parse_wall_mode(v)
        if k is not None:
            return k, f"env:{name}={v}"
    fixture_dir = fixture if fixture is not None else None
    files = _existing_authority_files(fixture_dir if (fixture_dir and fixture_dir.is_dir()) else None)
    if files:
        newest = max(files, key=lambda p: (p.stat().st_mtime_ns, str(p)))
        k = _read_mode_file(newest)
        if k is not None:
            return k, f"file:{newest}"
    return WALL_KEEP, "default"


def authority_file_path() -> Path:
    """Primary persistent authority switch (created with the repo default)."""
    return ROOT / REPO_AUTHORITY_CANDIDATES[0]


# ---------------------------------------------------------------------------
# Fixture parsing + independent FTCS oracle (operation order mirrors C++)
# ---------------------------------------------------------------------------

def load_spec(d: Path) -> dict[str, float | int]:
    spec: dict[str, float | int] = {
        "nx": 16, "ny": 16, "dx": 1.0, "dy": 1.0,
        "alpha": 0.2, "dt": 0.1, "steps": 20,
    }
    for line in (d / "grid_spec.txt").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] in spec:
            key = parts[0]
            spec[key] = float(parts[1]) if key in ("dx", "dy", "alpha", "dt") else int(parts[1])
    return spec


def load_boundary(d: Path) -> dict[str, tuple[int, float]]:
    bc: dict[str, tuple[int, float]] = {}
    for raw in (d / "boundary.txt").read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        p = line.split()
        if len(p) < 2:
            continue
        edge, mode = p[0], p[1]
        value = float(p[2]) if len(p) > 2 else 0.0
        if mode in ("fixed", "dirichlet", "定值"):
            m = 0
        elif mode in ("insulate", "neumann0", "绝热"):
            m = 1
        else:
            continue
        bc[edge] = (m, value)
    return bc


def load_sources(d: Path) -> list[tuple[int, int, float, str]]:
    out: list[tuple[int, int, float, str]] = []
    for raw in (d / "sources.txt").read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0]
        if not line.strip():
            continue
        p = line.split(None, 3)
        if len(p) >= 3:
            try:
                name = p[3].strip() if len(p) > 3 else "热源"
                out.append((int(p[0]), int(p[1]), float(p[2]), name))
            except ValueError:
                pass
    return out


def is_wall_cell(i: int, j: int, nx: int, ny: int) -> bool:
    return i == 0 or i == nx - 1 or j == 0 or j == ny - 1


def apply_boundary_py(field: list[list[float]], spec: dict[str, float | int],
                      bc: dict[str, tuple[int, float]]) -> None:
    nx, ny = int(spec["nx"]), int(spec["ny"])
    wm, wv = bc.get("west", (0, 0.0))
    em, ev = bc.get("east", (0, 0.0))
    sm, sv = bc.get("south", (0, 0.0))
    nm, nv = bc.get("north", (0, 0.0))
    for j in range(ny):
        field[j][0] = wv if wm == 0 else field[j][1]
        field[j][nx - 1] = ev if em == 0 else field[j][nx - 2]
    for i in range(nx):
        field[0][i] = sv if sm == 0 else field[1][i]
        field[ny - 1][i] = nv if nm == 0 else field[ny - 2][i]


def _step(cur: list[list[float]], nxt: list[list[float]],
          spec: dict[str, float | int]) -> None:
    nx, ny = int(spec["nx"]), int(spec["ny"])
    rx = float(spec["alpha"]) * float(spec["dt"]) / (float(spec["dx"]) ** 2)
    ry = float(spec["alpha"]) * float(spec["dt"]) / (float(spec["dy"]) ** 2)
    for j in range(1, ny - 1):
        for i in range(1, nx - 1):
            c = cur[j][i]
            lap = (rx * (cur[j][i + 1] - 2.0 * c + cur[j][i - 1])
                   + ry * (cur[j + 1][i] - 2.0 * c + cur[j - 1][i]))
            nxt[j][i] = c + lap
    for j in range(ny):
        nxt[j][0] = cur[j][0]
        nxt[j][nx - 1] = cur[j][nx - 1]
    for i in range(nx):
        nxt[0][i] = cur[0][i]
        nxt[ny - 1][i] = cur[ny - 1][i]


def _apply_sources(field: list[list[float]],
                   sources: list[tuple[int, int, float, str]], dt: float) -> None:
    ny = len(field)
    nx = len(field[0])
    for i, j, power, _name in sources:
        if 0 <= i < nx and 0 <= j < ny:
            field[j][i] += power * dt


def simulate(fixture: Path, force_kind: int | None = None,
             file_authority: int | None = None,
             drop_wall_sources: bool = False,
             drop_all_sources: bool = False) -> list[list[float]]:
    """Independent oracle.

    drop_wall_sources gives the same-condition baseline without wall hot spots;
    drop_all_sources gives the bare pure-diffusion baseline.
    """
    spec = load_spec(fixture)
    bc = load_boundary(fixture)
    sources = load_sources(fixture)
    nx, ny, steps = int(spec["nx"]), int(spec["ny"]), int(spec["steps"])
    dt = float(spec["dt"])

    if force_kind is not None:
        kind = force_kind
    elif file_authority is not None:
        kind = file_authority
    else:
        kind, _src = detect_authority(fixture)

    srcs = sources
    if drop_all_sources:
        srcs = []
    elif drop_wall_sources:
        srcs = [s for s in sources if not is_wall_cell(s[0], s[1], nx, ny)]

    cur = [[0.0 for _ in range(nx)] for _ in range(ny)]
    apply_boundary_py(cur, spec, bc)  # 冷启动开场净场
    nxt = [row[:] for row in cur]
    for _t in range(steps):
        _step(cur, nxt, spec)
        if kind == WALL_KEEP:
            # 先钉边壁，再给壁上热斑注入：壁格抬温可见。
            apply_boundary_py(nxt, spec, bc)
            _apply_sources(nxt, srcs, dt)
        else:
            # 先注入，再由边壁覆盖：壁格被钉回定值，热斑像没进场。
            _apply_sources(nxt, srcs, dt)
            apply_boundary_py(nxt, spec, bc)
        cur, nxt = nxt, cur
    return cur


def classify_sources(fixture: Path, kind: int) -> list[dict[str, Any]]:
    """Wall-cell sources are valid only under the keep arm."""
    spec = load_spec(fixture)
    nx, ny = int(spec["nx"]), int(spec["ny"])
    rows: list[dict[str, Any]] = []
    for i, j, power, name in load_sources(fixture):
        in_bounds = 0 <= i < nx and 0 <= j < ny
        wall = in_bounds and is_wall_cell(i, j, nx, ny)
        if not in_bounds:
            valid = False
        elif wall:
            valid = kind == WALL_KEEP
        else:
            valid = True
        rows.append({"i": i, "j": j, "power": power, "name": name,
                     "wall": wall, "in_bounds": in_bounds, "valid": valid})
    return rows


def effective_set(fixture: Path, kind: int) -> list[str]:
    return [r["name"] for r in classify_sources(fixture, kind) if r["valid"]]


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def write_csv(path: Path, field: list[list[float]], precision: int = 10) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(",".join(f"{v:.{precision}f}" for v in row) for row in field) + "\n",
        encoding="utf-8",
    )


def read_csv_field(path: Path) -> list[list[float]]:
    rows: list[list[float]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        rows.append([float(x) for x in line.split(",")])
    return rows


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows_close(a: list[float], b: list[float], tol: float = 1e-9) -> bool:
    return len(a) == len(b) and all(math.isclose(x, y, rel_tol=1e-12, abs_tol=tol)
                                    for x, y in zip(a, b))


def fields_close(got: list[list[float]], exp: list[list[float]], tol: float = 2e-6) -> bool:
    if len(got) != len(exp) or any(len(g) != len(e) for g, e in zip(got, exp)):
        return False
    return all(math.isclose(got[j][i], exp[j][i], rel_tol=1e-9, abs_tol=tol)
               for j in range(len(exp)) for i in range(len(exp[0])))


# ---------------------------------------------------------------------------
# Binary interaction
# ---------------------------------------------------------------------------

def solver_bin() -> Path:
    return Path(os.environ.get("HEATGRID_BIN", ROOT / "build" / "normal" / "heat_solve"))


def clean_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in WALLSPOT_ENV_VARS}
    if extra:
        env.update(extra)
    return env


@dataclass
class RunResult:
    rc: int
    stdout: str
    stderr: str
    ok_flag: int | None
    max_err: float | None
    effective_kind: int | None
    effective_source: str
    wallspots: list[dict[str, Any]] = field(default_factory=list)
    out_csv: Path | None = None


def run_binary(fixture: Path, out_csv: Path, policy_arg: str | None = None,
               env_extra: dict[str, str] | None = None,
               bin_path: Path | None = None) -> RunResult:
    cap = ((fixture / "err_cap.txt").read_text(encoding="utf-8").strip() or "0.001")
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    cmd = [str(bin_path or solver_bin()),
           str(fixture / "grid_spec.txt"),
           str(fixture / "boundary.txt"),
           str(fixture / "sources.txt"),
           str(fixture / "reference.csv"),
           str(out_csv), cap]
    if policy_arg is not None:
        cmd.append(policy_arg)
    proc = subprocess.run(cmd, cwd=str(ROOT), env=clean_env(env_extra),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120)
    ok_flag: int | None = None
    max_err: float | None = None
    effective_kind: int | None = None
    effective_source = ""
    wallspots: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        if line.startswith("OK="):
            try:
                ok_flag = int(line.split("=", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("MAX_ABS_ERR="):
            try:
                max_err = float(line.split("=", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("WALL_PLAN"):
            m = re.search(r"effective=(\S+)", line)
            if m:
                effective_kind = parse_wall_mode(m.group(1))
            m2 = re.search(r"source=([^\s]+)", line)
            if m2:
                effective_source = m2.group(1)
        elif line.startswith("WALLSPOT "):
            m = re.search(
                r"name=(.*?)\s+i=(-?\d+)\s+j=(-?\d+)\s+wall=(\d+)\s+valid=(\d+)", line)
            if m:
                wallspots.append({
                    "name": m.group(1), "i": int(m.group(2)),
                    "j": int(m.group(3)), "wall": int(m.group(4)),
                    "valid": int(m.group(5)),
                })
    return RunResult(proc.returncode, proc.stdout, proc.stderr, ok_flag, max_err,
                     effective_kind, effective_source, wallspots,
                     out_csv if out_csv.exists() else None)


# ---------------------------------------------------------------------------
# Acceptance checks
# ---------------------------------------------------------------------------

# (fixture, edge-cn, wall cell, baseline cell)
WALL_CASES = [
    ("wallspot_west", "西壁", "west"),
    ("wallspot_east", "东壁", "east"),
    ("wallspot_south", "南缘", "south"),
    ("wallspot_north", "北缘", "north"),
]

INTERIOR_CASES = [
    ("hotspot_center", "内点"),
    ("hotspot_nearwall", "近壁内点"),
]

TRIPLE = ["wallspot_west", "wallspot_east", "wallspot_south"]


def _wall_xy(fixture: Path, edge: str) -> tuple[int, int]:
    spec = load_spec(fixture)
    nx, ny = int(spec["nx"]), int(spec["ny"])
    if edge == "west":
        return 0, ny // 2
    if edge == "east":
        return nx - 1, ny // 2
    if edge == "south":
        return nx // 2, 0
    return nx // 2, ny - 1


def _snapshot_fixture_inputs() -> dict[str, str]:
    snap: dict[str, str] = {}
    for p in FIX.rglob("*"):
        if p.is_file() and p.suffix in (".txt", ".csv"):
            snap[str(p.relative_to(ROOT))] = sha256(p)
    return snap


def _sample_series(row: list[float]) -> list[float]:
    step = max(1, len(row) // 8)
    return row[::step][:8]


def run_checks() -> dict[str, Any]:
    lines: list[str] = []
    table_rows: list[list[str]] = []
    failures: list[str] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        mark = "过" if cond else "败"
        line = f"[{mark}] {name}"
        if not cond and detail:
            line += f" — {detail}"
        lines.append(line)
        if not cond:
            failures.append(name + (f" ({detail})" if detail else ""))

    bin_path = solver_bin()
    if not bin_path.exists():
        return {
            "title": "壁格听边核验",
            "summary": "求解器未编译，无法核验壁格听边",
            "lines": [f"缺少 {bin_path}；请先运行 scripts/build_solver.sh"],
            "ok": False,
            "table": None,
        }

    RUNS.mkdir(parents=True, exist_ok=True)
    input_snapshot = _snapshot_fixture_inputs()
    default_kind, default_src = detect_authority(None)

    # ---- 1. 默认权威：壁上热斑夹具 + 基线读数 --------------------------------
    for name, edge_cn, edge in WALL_CASES:
        d = FIX / name
        if not d.exists():
            check(f"{name} 夹具存在", False)
            continue
        oracle = simulate(d, force_kind=default_kind)
        baseline = simulate(d, force_kind=default_kind, drop_wall_sources=True)
        res = run_binary(d, RUNS / f"{name}_default.csv")
        ci, cj = _wall_xy(d, edge)

        kind_name = MODE_SLUG[default_kind]
        check(f"{name} 默认拨档解析为 {kind_name}",
              res.effective_kind == default_kind,
              f"plan effective={res.effective_kind} src={res.effective_source or res.stdout[-160:]}")
        check(f"{name} 帽内校核 OK=1 且误差≤帽",
              res.ok_flag == 1 and res.max_err is not None and res.max_err <= 0.001,
              f"OK={res.ok_flag} MAX_ERR={res.max_err} rc={res.rc}")
        check(f"{name} 终场贴 {kind_name} oracle",
              res.out_csv is not None and fields_close(read_csv_field(res.out_csv), oracle))
        ref = read_csv_field(d / "reference.csv")
        check(f"{name} 入库 reference.csv 贴默认档 oracle",
              fields_close(ref, oracle, tol=1e-9))

        wall_got = read_csv_field(res.out_csv)[cj][ci] if res.out_csv else float("nan")
        base_val = baseline[cj][ci]
        oracle_wall = oracle[cj][ci]
        raise_amt = oracle_wall - base_val
        if default_kind == WALL_KEEP:
            check(f"{name} 默认有抬温：壁格高于同条件无热斑读数",
                  raise_amt > 1e-6,
                  f"壁格={oracle_wall:.6f} 基线={base_val:.6f} 抬温={raise_amt:.6f}")
            table_rows.append([name, f"{edge_cn}格", f"{oracle_wall:.4f}",
                               f"{base_val:.4f}", "有抬温", "已核验"])
        else:
            check(f"{name} 默认无抬温：壁格钉回同条件无热斑读数",
                  abs(raise_amt) <= 1e-9,
                  f"壁格={oracle_wall:.6f} 基线={base_val:.6f}")
            table_rows.append([name, f"{edge_cn}格", f"{oracle_wall:.4f}",
                               f"{base_val:.4f}", "无抬温", "已核验"])
        check(f"{name} 壁格二进制读数贴 oracle",
              math.isclose(wall_got, oracle_wall, abs_tol=2e-6),
              f"bin={wall_got} oracle={oracle_wall}")

    # ---- 2. 同夹具两档对调：每一壁格都要整份换过去 ----------------------------
    for name, edge_cn, edge in WALL_CASES:
        d = FIX / name
        if not d.exists():
            continue
        ci, cj = _wall_xy(d, edge)
        spec = load_spec(d)
        dt = float(spec["dt"])
        powers = [p for i, j, p, _ in load_sources(d)
                  if is_wall_cell(i, j, int(spec["nx"]), int(spec["ny"]))]
        pdt = max(powers, default=0.0) * dt
        base = simulate(d, force_kind=WALL_ERASE, drop_wall_sources=True)

        ok_arm = run_binary(d, RUNS / f"{name}_keep.csv",
                            env_extra={"HEATGRID_WALLSPOT_POLICY": "wallspot_keep"})
        er_arm = run_binary(d, RUNS / f"{name}_erase.csv",
                            env_extra={"HEATGRID_WALLSPOT_POLICY": "wallspot_erase"})
        o_keep = simulate(d, force_kind=WALL_KEEP)
        o_erase = simulate(d, force_kind=WALL_ERASE)

        check(f"{name} env keep 有效档位被采纳", ok_arm.effective_kind == WALL_KEEP,
              f"effective={ok_arm.effective_kind} src={ok_arm.effective_source}")
        check(f"{name} env erase 有效档位被采纳", er_arm.effective_kind == WALL_ERASE,
              f"effective={er_arm.effective_kind} src={er_arm.effective_source}")
        check(f"{name} keep 终场贴 keep oracle",
              ok_arm.out_csv is not None and fields_close(read_csv_field(ok_arm.out_csv), o_keep))
        check(f"{name} erase 终场贴 erase oracle",
              er_arm.out_csv is not None and fields_close(read_csv_field(er_arm.out_csv), o_erase))

        w_keep = o_keep[cj][ci]
        w_erase = o_erase[cj][ci]
        raise_keep = w_keep - base[cj][ci]
        raise_erase = w_erase - base[cj][ci]
        check(f"{name} keep 档壁格确实抬温", raise_keep > 1e-6,
              f"抬温={raise_keep:.6f}（期望≈{pdt:.6f}）")
        check(f"{name} erase 档壁格确实无抬温", abs(raise_erase) <= 1e-9,
              f"抬温={raise_erase:.6f}")
        check(f"{name} 两档壁格读数整份对调",
              abs(w_keep - w_erase) > max(1e-6, pdt * 0.5),
              f"keep={w_keep:.6f} erase={w_erase:.6f}")
        table_rows.append([f"{name}@两档", f"{edge_cn}格",
                          f"keep={w_keep:.4f}", f"erase={w_erase:.4f}",
                          "keep 抬温 / erase 钉回", "对调"])

    # ---- 3. 西壁 / 东壁 / 南缘三笔共用同一听边（不得改口） -------------------
    for kind, env_tok in ((WALL_KEEP, "wallspot_keep"), (WALL_ERASE, "wallspot_erase")):
        labels: list[bool] = []
        for name in TRIPLE:
            d = FIX / name
            if not d.exists():
                continue
            spec = load_spec(d)
            edge = {"wallspot_west": "west", "wallspot_east": "east",
                    "wallspot_south": "south"}[name]
            ci, cj = _wall_xy(d, edge)
            res = run_binary(d, RUNS / f"{name}_triple_{env_tok}.csv",
                             env_extra={"HEATGRID_WALLSPOT_POLICY": env_tok})
            base = simulate(d, force_kind=kind, drop_wall_sources=True)
            got = read_csv_field(res.out_csv) if res.out_csv else None
            raised = None if got is None else (got[cj][ci] - base[cj][ci])
            labels.append(bool(raised is not None and raised > 1e-6)
                          if kind == WALL_KEEP
                          else bool(raised is not None and abs(raised) <= 2e-6))
            check(f"{name} 三笔同听 {env_tok} 后抬温={MODE_CN[kind]}",
                  labels[-1] and res.effective_kind == kind,
                  f"raised={raised} effective={res.effective_kind}")
        check(f"三笔（西/东/南）在 {MODE_CN[kind]} 档结论一致",
              all(labels) if labels else False,
              f"labels={labels}")

    # ---- 4. 内点热斑对照：两档不应改变内点规矩 --------------------------------
    for name, cn in INTERIOR_CASES:
        d = FIX / name
        if not d.exists():
            check(f"{name} 夹具存在", False)
            continue
        o_keep = simulate(d, force_kind=WALL_KEEP)
        o_erase = simulate(d, force_kind=WALL_ERASE)
        base = simulate(d, force_kind=WALL_KEEP, drop_all_sources=True)
        check(f"{name} 两档终场逐格相同（内点不受听边影响）",
              fields_close(o_keep, o_erase, tol=1e-12))
        res_k = run_binary(d, RUNS / f"{name}_keep.csv",
                           env_extra={"HEATGRID_WALLSPOT_POLICY": "wallspot_keep"})
        res_e = run_binary(d, RUNS / f"{name}_erase.csv",
                           env_extra={"HEATGRID_WALLSPOT_POLICY": "wallspot_erase"})
        check(f"{name} keep/erase 二进制输出逐字节相同",
              res_k.out_csv is not None and res_e.out_csv is not None
              and sha256(res_k.out_csv) == sha256(res_e.out_csv))
        check(f"{name} 帽内 OK=1 且贴内点 oracle",
              res_k.ok_flag == 1 and res_k.out_csv is not None
              and fields_close(read_csv_field(res_k.out_csv), o_keep))
        src = load_sources(d)
        raised_int = False
        if src and res_k.out_csv:
            got = read_csv_field(res_k.out_csv)
            i, j = src[0][0], src[0][1]
            raised_int = got[j][i] - base[j][i] > 1e-6
        check(f"{name} 内点热斑抬温照旧", raised_int)
        table_rows.append([name, cn, f"{len(src)} 处", "—", "内点照旧", "已核验"])

    # ---- 5. 热斑有效集合随听边切换 -------------------------------------------
    for kind, tok in ((WALL_KEEP, "wallspot_keep"), (WALL_ERASE, "wallspot_erase")):
        for name, _cn, _edge in WALL_CASES:
            d = FIX / name
            if not d.exists():
                continue
            expected = effective_set(d, kind)
            res = run_binary(d, RUNS / f"{name}_set_{tok}.csv",
                             env_extra={"HEATGRID_WALLSPOT_POLICY": tok})
            valid_names = [w["name"] for w in res.wallspots
                           if w["wall"] == 1 and w["valid"] == 1]
            check(f"{name} 热斑有效集合@{tok} 与听边一致",
                  sorted(valid_names) == sorted(expected),
                  f"bin={valid_names} expected={expected}")
    # 内点热斑在两档都有效
    for name, cn in INTERIOR_CASES:
        d = FIX / name
        if not d.exists():
            continue
        for kind, tok in ((WALL_KEEP, "wallspot_keep"), (WALL_ERASE, "wallspot_erase")):
            rows = classify_sources(d, kind)
            check(f"{name} 内点热斑@{tok} 仍计有效",
                  all(r["valid"] for r in rows if not r["wall"]),
                  f"rows={rows}")

    # ---- 6. 邻签双槽：热斑清单与截面不得被本场听边串改 -----------------------
    slot_hashes: dict[str, str] = {}
    for slot in ("slot_a_baseline", "slot_b_neighbor"):
        sd = FIX / slot
        if not sd.exists():
            continue
        rs = run_binary(sd, RUNS / f"{slot}_direct.csv")
        check(f"{slot} 独立帽内 OK=1",
              rs.ok_flag == 1 and rs.rc in (0, 1),
              f"OK={rs.ok_flag} rc={rs.rc} stderr={rs.stderr[:160]}")
        check(f"{slot} 热斑清单为空（未被壁上夹具串改）",
              len(load_sources(sd)) == 0, f"sources={load_sources(sd)}")
        if rs.out_csv:
            slot_hashes[slot] = sha256(rs.out_csv)
    # 跑一场壁上热斑后重跑影子槽，截面哈希须稳定
    for slot in ("slot_a_baseline", "slot_b_neighbor"):
        sd = FIX / slot
        if not sd.exists():
            continue
        rr = run_binary(sd, RUNS / f"{slot}_rerun.csv")
        check(f"{slot} 复跑截面哈希稳定",
              rr.out_csv is not None and sha256(rr.out_csv) == slot_hashes.get(slot))

    # ---- 7. 权威文件换边（冷启重读）并复原 --------------------------------
    auth_path = authority_file_path()
    backup = auth_path.read_bytes() if auth_path.exists() else None
    try:
        auth_path.parent.mkdir(parents=True, exist_ok=True)
        auth_path.write_text("# checker flip -> erase\nwallspot_erase\n", encoding="utf-8")
        for name, _cn, edge in WALL_CASES:
            d = FIX / name
            if not d.exists():
                continue
            res = run_binary(d, RUNS / f"{name}_file_erase.csv")
            ci, cj = _wall_xy(d, edge)
            base = simulate(d, force_kind=WALL_ERASE, drop_wall_sources=True)
            got = read_csv_field(res.out_csv) if res.out_csv else None
            pinned = got is not None and abs(got[cj][ci] - base[cj][ci]) <= 2e-6
            check(f"{name} 权威文件拨 erase 后新进程钉回定值",
                  res.effective_kind == WALL_ERASE and pinned,
                  f"effective={res.effective_kind} got={got[cj][ci] if got else '?'}")
        # 把权威写成另一档，确认整份翻回 keep。
        auth_path.write_text("# checker flip -> keep\nwallspot_keep\n", encoding="utf-8")
        for name, _cn, edge in WALL_CASES:
            d = FIX / name
            if not d.exists():
                continue
            res = run_binary(d, RUNS / f"{name}_file_keep.csv")
            ci, cj = _wall_xy(d, edge)
            base = simulate(d, force_kind=WALL_KEEP, drop_wall_sources=True)
            got = read_csv_field(res.out_csv) if res.out_csv else None
            raised = got is not None and (got[cj][ci] - base[cj][ci]) > 1e-6
            check(f"{name} 权威文件拨 keep 后新进程抬温可见",
                  res.effective_kind == WALL_KEEP and raised,
                  f"effective={res.effective_kind} got={got[cj][ci] if got else '?'}")
    finally:
        if backup is not None:
            auth_path.write_bytes(backup)
        else:
            auth_path.unlink(missing_ok=True)
    res_restore = run_binary(FIX / "wallspot_west", RUNS / "west_restored.csv")
    check("权威文件复原后复跑仍贴默认档",
          res_restore.effective_kind == default_kind)

    # ---- 8. 夹具输入零改写 --------------------------------------------------
    end_snapshot = _snapshot_fixture_inputs()
    changed = [k for k, v in input_snapshot.items() if end_snapshot.get(k) != v]
    check("data/fixtures 下全部输入文件未被运行改写", not changed,
          f"changed={changed[:5]}")

    ok = not failures
    summary = (
        f"壁格听边 {MODE_SLUG[default_kind]}（{MODE_CN[default_kind]}）契约全部通过："
        "西/东/南/北四笔壁格读数与热斑有效集合同听一边，两档整份对调，内点对照照旧"
        if ok else f"壁格听边核验有 {len(failures)} 项未过"
    )
    return {
        "title": "壁格听边核验",
        "summary": summary,
        "lines": lines,
        "ok": ok,
        "table": {
            "headers": ["样本", "壁格", "读数", "无热斑基线", "抬温", "裁定"],
            "rows": table_rows,
        },
        "failures": failures,
        "authority": MODE_SLUG[default_kind],
        "authority_source": default_src,
    }


def main() -> int:
    report = run_checks()
    for ln in report["lines"]:
        print(ln)
    print("SUMMARY=" + report["summary"])
    print("WALLSPOT_CHECK_OK=" + ("1" if report["ok"] else "0"))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
