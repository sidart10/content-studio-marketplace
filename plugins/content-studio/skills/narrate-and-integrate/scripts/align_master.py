#!/usr/bin/env python3
"""Compatibility entry point for tools.audio.narration.align_master."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.audio.narration.align_master")
else:
    from importlib import import_module

    _implementation = import_module("tools.audio.narration.align_master")

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
