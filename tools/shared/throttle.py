"""Be gentle with the laptop during long analysis runs (macOS; stdlib only).

Heavy local models have hung Sid's Mac before (ACE-Step, 2026-10-12), so footage runs check the
machine before each asset and wait while it is under pressure. Everything here fails open: if a
probe command is missing, the check passes.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from typing import Callable, Optional, Tuple


def _run(cmd: list) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def memory_free_percent() -> Optional[int]:
    """System-wide free memory percentage from `memory_pressure -Q`, or None if unknown."""
    match = re.search(r"free percentage:\s*(\d+)%", _run(["memory_pressure", "-Q"]))
    return int(match.group(1)) if match else None


def thermal_limited() -> bool:
    """True when `pmset -g therm` reports a CPU speed limit below 100."""
    match = re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", _run(["pmset", "-g", "therm"]))
    return bool(match) and int(match.group(1)) < 100


def on_battery() -> bool:
    return "Battery Power" in _run(["pmset", "-g", "batt"])


def check(min_free_percent: int = 15, allow_battery: bool = False) -> Tuple[bool, str]:
    """(ok, reason). Not ok while free memory is low, the CPU is thermally limited, or on battery."""
    free = memory_free_percent()
    if free is not None and free < min_free_percent:
        return False, f"memory free {free}% < {min_free_percent}%"
    if thermal_limited():
        return False, "CPU thermally limited"
    if not allow_battery and on_battery():
        return False, "on battery power"
    return True, "ok"


def wait_until_ok(log: Callable[[str], None] = print, poll_s: int = 30, max_wait_s: int = 3600,
                  min_free_percent: int = 15, allow_battery: bool = False) -> bool:
    """Block until `check` passes (logging why it waits); False if `max_wait_s` passes first."""
    waited = 0
    while True:
        ok, reason = check(min_free_percent, allow_battery)
        if ok:
            return True
        if waited >= max_wait_s:
            return False
        if waited == 0:
            log(f"pausing: {reason}")
        time.sleep(poll_s)
        waited += poll_s


def be_background() -> None:
    """Lower this process's priority (nice 10) and cap math-library threads at 2."""
    try:
        os.nice(10)
    except OSError:
        pass
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ.setdefault(var, "2")
