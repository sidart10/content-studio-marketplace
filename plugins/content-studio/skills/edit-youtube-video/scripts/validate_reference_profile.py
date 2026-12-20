#!/usr/bin/env python3
"""Compatibility entry point for tools.editing.longform.validate_reference_profile."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

if __name__ == "__main__":
    from tools.shared.adapters import run_cli

    run_cli("tools.editing.longform.validate_reference_profile")
else:
    import tools.editing.longform.validate_reference_profile as _implementation

    def __getattr__(attribute):
        return getattr(_implementation, attribute)

    if __name__ in sys.modules:
        legacy_module = sys.modules[__name__]
        if hasattr(legacy_module, "__path__"):
            legacy_module.__path__ = _implementation.__path__
        sys.modules[__name__] = _implementation
