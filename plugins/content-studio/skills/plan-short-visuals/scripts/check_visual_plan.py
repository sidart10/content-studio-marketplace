#!/usr/bin/env python3
"""Compatibility entry point for tools.planning.visuals.check_visual_plan."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    import os
    from tools.shared.adapters import run_cli

    checkout = sys.path[0]
    previous = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = os.pathsep.join([checkout, previous] if previous else [checkout])
    run_cli("tools.planning.visuals.check_visual_plan")
else:
    from tools.planning.visuals import check_visual_plan as _implementation

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
