#!/usr/bin/env python3
"""Compatibility entry point for tools.assets.broll.validate_screen_evidence_scene."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.assets.broll.validate_screen_evidence_scene")
else:
    from importlib import import_module

    _implementation = import_module("tools.assets.broll.validate_screen_evidence_scene")

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
