#!/usr/bin/env python3
"""Compatibility entry point for tools.review.scripts.script_review."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
if __name__ == "__main__":
    from tools.shared.adapters import run_cli
    run_cli("tools.review.scripts.script_review")
else:
    import tools.review.scripts.script_review as _implementation
    def __getattr__(attribute):
        return getattr(_implementation, attribute)
    if __name__ in sys.modules:
        sys.modules[__name__] = _implementation
