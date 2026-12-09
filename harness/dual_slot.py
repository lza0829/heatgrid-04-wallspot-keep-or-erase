# -*- coding: utf-8 -*-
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
