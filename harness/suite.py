# -*- coding: utf-8 -*-
"""热格观测合取：编译求解、误差对照、内存体检，只产出可展示字段。"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(os.environ.get("HEATGRID_ROOT", "/app"))
FIX = ROOT / "data" / "fixtures"
RUNS = ROOT / "data" / "runs"
SCRIPTS = ROOT / "scripts"
BUILD = ROOT / "build"


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _err_cap() -> float:
    raw = _read_text(FIX / "err_cap.txt").strip() or "0.001"
    return float(raw)


def _ensure_built() -> dict[str, Any]:
    normal = BUILD / "normal" / "heat_solve"
    asan = BUILD / "asan" / "heat_solve"
    if normal.exists() and asan.exists():
        return {"ok": True, "summary": "求解器已就绪", "lines": [str(normal), str(asan)]}
    script = SCRIPTS / "build_solver.sh"
    proc = subprocess.run(
        ["bash", str(script)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=600,
    )
    lines = [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()][-12:]
    ok = proc.returncode == 0 and normal.exists() and asan.exists()
    return {
        "ok": ok,
        "summary": "编译完成" if ok else "编译未通过",
        "lines": lines or ["无编译输出"],
    }


def _parse_solve_stdout(text: str) -> dict[str, Any]:
    ok = None
    max_err = None
    cap = None
    summary = ""
    lines: list[str] = []
    for ln in text.splitlines():
        if ln.startswith("OK="):
            ok = ln.split("=", 1)[1].strip() == "1"
        elif ln.startswith("MAX_ABS_ERR="):
            try:
                max_err = float(ln.split("=", 1)[1].strip())
            except ValueError:
                pass
        elif ln.startswith("ERR_CAP="):
            try:
                cap = float(ln.split("=", 1)[1].strip())
            except ValueError:
                pass
        elif ln.startswith("SUMMARY="):
            summary = ln.split("=", 1)[1].strip()
        elif ln.startswith("LINE="):
            lines.append(ln.split("=", 1)[1].strip())
    return {
        "ok": ok,
        "max_abs_err": max_err,
        "err_cap": cap,
        "summary": summary,
        "lines": lines,
    }


def run_solve(bin_path: Path | None = None) -> dict[str, Any]:
    RUNS.mkdir(parents=True, exist_ok=True)
    build = _ensure_built()
    if not build["ok"]:
        return {
            "title": "截面读数",
            "summary": "求解器未就绪，无法推进",
            "lines": build["lines"],
            "ok": False,
        }
    bin_path = bin_path or (BUILD / "normal" / "heat_solve")
    out_csv = RUNS / "out.csv"
    cap = _err_cap()
    proc = subprocess.run(
        [
            str(bin_path),
            str(FIX / "grid_spec.txt"),
            str(FIX / "boundary.txt"),
            str(FIX / "sources.txt"),
            str(FIX / "reference.csv"),
            str(out_csv),
            str(cap),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    parsed = _parse_solve_stdout(proc.stdout)
    lines = list(parsed["lines"])
    if proc.stderr.strip():
        lines.extend([ln for ln in proc.stderr.splitlines() if ln.strip()][-6:])
    if parsed["ok"] is None:
        ok = proc.returncode == 0
    else:
        ok = bool(parsed["ok"]) and proc.returncode in (0, 1)
    summary = parsed["summary"] or ("推进完成" if ok else "推进失败")
    return {
        "title": "截面读数",
        "summary": summary,
        "lines": lines
        or [
            f"退出码 {proc.returncode}",
            f"输出表 {out_csv.name}" if out_csv.exists() else "未见输出表",
        ],
        "ok": ok,
        "max_abs_err": parsed.get("max_abs_err"),
        "err_cap": parsed.get("err_cap") or cap,
        "table": _profile_table(out_csv),
    }


def _profile_table(csv_path: Path) -> dict[str, Any] | None:
    if not csv_path.exists():
        return None
    rows_raw = [ln.strip() for ln in csv_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not rows_raw:
        return None
    # Mid-row sample for display (not a raw dump of whole field)
    mid = rows_raw[len(rows_raw) // 2].split(",")
    sample = mid[:: max(1, len(mid) // 8)][:8]
    headers = [f"列{i + 1}" for i in range(len(sample))]
    pretty = [f"{float(x):.4f}" for x in sample]
    return {"headers": headers, "rows": [pretty]}


def catalog_view() -> dict[str, Any]:
    names = [ln.strip() for ln in _read_text(FIX / "scenario_names.txt").splitlines() if ln.strip()]
    spec = _read_text(FIX / "grid_spec.txt").strip().splitlines()
    lines = names or ["基准场景"]
    lines.extend(spec[:6])
    return {
        "title": "场次装载",
        "summary": "当前装载基准热斑场次与格网尺寸",
        "lines": lines,
        "ok": True,
        "table": {
            "headers": ["项", "值"],
            "rows": [[k, v] for ln in spec if " " in ln for k, v in [ln.split(None, 1)]],
        },
    }


def error_view() -> dict[str, Any]:
    result = run_solve()
    max_err = result.get("max_abs_err")
    cap = result.get("err_cap") or _err_cap()
    ok = bool(result.get("ok")) and max_err is not None and max_err <= float(cap)
    lines = [
        f"最大绝对误差 {max_err if max_err is not None else '未知'}",
        f"误差帽 {cap}",
    ]
    lines.extend(result.get("lines") or [])
    return {
        "title": "帽内校核",
        "summary": "误差压在帽内" if ok else "误差超帽或求解未完成",
        "lines": lines[:10],
        "ok": ok,
    }


def boundary_view() -> dict[str, Any]:
    rows = []
    for ln in _read_text(FIX / "boundary.txt").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = ln.split()
        if len(parts) >= 2:
            edge, mode = parts[0], parts[1]
            val = parts[2] if len(parts) > 2 else "—"
            edge_cn = {"west": "西", "east": "东", "south": "南", "north": "北"}.get(edge, edge)
            mode_cn = {"fixed": "定值", "insulate": "绝热"}.get(mode, mode)
            rows.append([edge_cn, mode_cn, val])
    return {
        "title": "边壁设定",
        "summary": "四边壁条件已装载",
        "lines": [f"{a}边 · {b} · {c}" for a, b, c in rows],
        "ok": len(rows) >= 4,
        "table": {"headers": ["边", "方式", "值"], "rows": rows},
    }


def sources_view() -> dict[str, Any]:
    rows = []
    for ln in _read_text(FIX / "sources.txt").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = ln.split(None, 3)
        if len(parts) >= 3:
            name = parts[3] if len(parts) > 3 else "热源"
            rows.append([parts[0], parts[1], parts[2], name])
    return {
        "title": "热斑清单",
        "summary": f"已登记 {len(rows)} 处热斑" if rows else "无显式热斑",
        "lines": [f"({r[0]},{r[1]}) 功率 {r[2]} · {r[3]}" for r in rows] or ["本场次无点热斑"],
        "ok": True,
        "table": {"headers": ["列", "行", "功率", "名称"], "rows": rows} if rows else None,
    }


def asan_view() -> dict[str, Any]:
    build = _ensure_built()
    if not build["ok"]:
        return {
            "title": "访存巡检",
            "summary": "求解器未编译，无法巡检",
            "lines": build["lines"],
            "ok": False,
        }
    RUNS.mkdir(parents=True, exist_ok=True)
    log = RUNS / "asan.log"
    script = SCRIPTS / "run_asan.sh"
    proc = subprocess.run(
        ["bash", str(script)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    blob = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if log.exists():
        blob += "\n" + log.read_text(encoding="utf-8", errors="replace")
    dirty = bool(
        re.search(
            r"ERROR: AddressSanitizer|heap-buffer-overflow|use-after-free|LeakSanitizer",
            blob,
            re.I,
        )
    )
    clean_mark = "ASAN_CLEAN=1" in (proc.stdout or "")
    ok = (not dirty) and (proc.returncode == 0 or clean_mark)
    lines = [ln for ln in blob.splitlines() if ln.strip()][-10:]
    if clean_mark:
        lines.append("内存体检标记：干净")
    return {
        "title": "访存巡检",
        "summary": "访存巡检通过" if ok else "访存巡检未通过",
        "lines": lines or ["无巡检输出"],
        "ok": ok,
    }


def dual_slot_view() -> dict[str, Any]:
    """邻签双槽：槽甲/槽乙各跑一圈，供对外不串互证。"""
    try:
        from harness import dual_slot as ds
    except ImportError:
        from . import dual_slot as ds  # type: ignore

    a = FIX / "slot_a_baseline"
    b = FIX / "slot_b_neighbor"
    if not a.exists() or not b.exists():
        return {
            "title": "邻签双槽",
            "summary": "双槽夹具未齐",
            "lines": [str(a), str(b)],
            "ok": False,
        }
    return ds.run_dual(a, b)


def batch_fields_view() -> dict[str, Any]:
    script = SCRIPTS / "run_batch_fields.sh"
    target = FIX / "batch_two_good_one_bad"
    proc = subprocess.run(
        ["bash", str(script), str(target)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=600,
    )
    lines = [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()][-14:]
    return {
        "title": "多场次批跑",
        "summary": "批跑已落摘要" if proc.returncode == 0 else "批跑未完成",
        "lines": lines or ["无批跑输出"],
        "ok": proc.returncode == 0,
    }


def suite_view() -> dict[str, Any]:
    grid = catalog_view()
    profile = run_solve()
    err = error_view()
    bc = boundary_view()
    src = sources_view()
    mem = asan_view()
    checks = [
        ("场次装载", bool(grid.get("ok"))),
        ("截面读数", bool(profile.get("ok"))),
        ("帽内校核", bool(err.get("ok"))),
        ("边壁设定", bool(bc.get("ok"))),
        ("热斑清单", bool(src.get("ok"))),
        ("访存巡检", bool(mem.get("ok"))),
    ]
    ok = all(v for _, v in checks)
    lines = [f"{name} · {'过关' if v else '未过'}" for name, v in checks]
    return {
        "title": "通关并表",
        "summary": "各步并表均过关" if ok else "并表未齐，尚有未过项",
        "lines": lines,
        "ok": ok,
        "table": {
            "headers": ["步骤", "结果"],
            "rows": [[n, "过关" if v else "未过"] for n, v in checks],
        },
        "report": "误差压在帽内且访存巡检干净，边壁与热斑页与并表一致。"
        if ok
        else "帽内校核、访存巡检、边壁与热斑须同时过关，缺一则并表未齐。",
    }


def guide_view() -> dict[str, Any]:
    return {
        "title": "使用须知",
        "summary": "沿顶栏步骤从场次装载走到通关并表；页面只给结论、编号事实与表，不甩原始结构包。",
        "lines": [
            "场次装载确认尺寸与场次名",
            "截面读数看中行抽样",
            "帽内校核确认误差压在帽内",
            "边壁设定与热斑清单对照装载表",
            "访存巡检须干净",
            "通关并表须全部过关",
        ],
        "ok": True,
    }
