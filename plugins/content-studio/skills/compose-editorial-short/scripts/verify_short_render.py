#!/usr/bin/env python3
"""Compatibility entry point for tools.editing.editorial.verify_short_render."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.editing.editorial.verify_short_render")
else:
    import tools.editing.editorial.verify_short_render as _implementation

    def __getattr__(attribute):
        return getattr(_implementation, attribute)

    if __name__ in sys.modules:
        legacy_module = sys.modules[__name__]
        if hasattr(legacy_module, "__path__"):
            legacy_module.__path__ = _implementation.__path__
        sys.modules[__name__] = _implementation
