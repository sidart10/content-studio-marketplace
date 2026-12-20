#!/usr/bin/env python3
"""Compatibility entry point for tools.presenter.likeness.face_restore."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.presenter.likeness.face_restore")
else:
    from importlib import import_module

    _implementation = import_module("tools.presenter.likeness.face_restore")

    def __getattr__(name):
        return getattr(_implementation, name)

    sys.modules[__name__] = _implementation
