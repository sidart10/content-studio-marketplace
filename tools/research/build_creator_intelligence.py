#!/usr/bin/env python3
"""Compatibility entry point for tools.research.creators.build_creator_intelligence."""

import importlib
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.research.creators.build_creator_intelligence")
else:
    _implementation = importlib.import_module("tools.research.creators.build_creator_intelligence")

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
