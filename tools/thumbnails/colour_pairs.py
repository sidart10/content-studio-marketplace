#!/usr/bin/env python3
"""Compatibility entry point for tools.thumbnails.checks.colour_pairs."""

import importlib
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.thumbnails.checks.colour_pairs")
else:
    _implementation = importlib.import_module("tools.thumbnails.checks.colour_pairs")

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
