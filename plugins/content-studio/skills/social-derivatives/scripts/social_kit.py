"""Compatibility entry point for tools.packaging.social.social_kit."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from tools.packaging.social import social_kit as _implementation


def __getattr__(name):
    return getattr(_implementation, name)


sys.modules[__name__] = _implementation
