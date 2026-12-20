#!/usr/bin/env python3
"""Compatibility entry point for tools.audio.catalog.fetch_sound_library."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.audio.catalog.fetch_sound_library")
else:
    from importlib import import_module

    _implementation = import_module("tools.audio.catalog.fetch_sound_library")

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
