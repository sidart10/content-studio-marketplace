#!/usr/bin/env python3
"""Compatibility entry point for tools.pipeline.verify_restore."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.pipeline.verify_restore")
else:
    import tools.pipeline.verify_restore as _implementation

    def __getattr__(name):
        return getattr(_implementation, name)

    if __name__ in sys.modules:
        sys.modules[__name__] = _implementation
