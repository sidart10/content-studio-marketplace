#!/usr/bin/env python3
"""Compatibility re-export for tools.review.cuts.beat_review_data."""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import sys

from tools.review.cuts import beat_review_data as _impl
from tools.review.cuts.beat_review_data import *  # noqa: F401, F403


def __getattr__(name: str):
    return getattr(_impl, name)


if __name__ == "__main__":
    sys.exit(_impl.main())
