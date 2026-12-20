"""Compatibility package for tools.editing.editorial.th_effects."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from tools.editing.editorial import th_effects as _implementation


def __getattr__(attribute):
    return getattr(_implementation, attribute)
