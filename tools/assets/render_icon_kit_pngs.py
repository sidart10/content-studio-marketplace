#!/usr/bin/env python3
"""Compatibility entry point for tools.assets.brand.render_icon_kit_pngs."""

import importlib
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.assets.brand.render_icon_kit_pngs")
else:
    _implementation = importlib.import_module("tools.assets.brand.render_icon_kit_pngs")

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
