#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pygments>=2.17", "pillow>=10"]
# ///
"""Compatibility entry point for tools.writing.posts.render_code_card."""

import importlib
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.writing.posts.render_code_card")
else:
    _implementation = importlib.import_module("tools.writing.posts.render_code_card")

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
