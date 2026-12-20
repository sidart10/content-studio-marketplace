#!/usr/bin/env python3
"""Compatibility entry point for tools.assets.audio.audio_asset_pipeline."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.assets.audio.audio_asset_pipeline")
else:
    from importlib import import_module

    _implementation = import_module("tools.assets.audio.audio_asset_pipeline")

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
