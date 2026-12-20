#!/usr/bin/env python3
"""Compatibility entry point for tools.pipeline.validate_human_review."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.pipeline.validate_human_review")
else:
    import tools.pipeline.validate_human_review as _implementation

    def __getattr__(name):
        return getattr(_implementation, name)

    if __name__ in sys.modules:
        sys.modules[__name__] = _implementation
