#!/usr/bin/env python3
"""Compatibility entry point for tools.pipeline.plan_reconciliation."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.pipeline.plan_reconciliation")
else:
    import tools.pipeline.plan_reconciliation as _implementation

    def __getattr__(name):
        return getattr(_implementation, name)

    if __name__ in sys.modules:
        sys.modules[__name__] = _implementation
