"""Helpers shared by build_composition.py and every talking-head effect module (one definition, no drift)."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

import html
import json

OUT, IN = '"expo.out"', '"expo.in"'


def esc(s):
    return html.escape(str(s), quote=True)


def js_json(v):
    # JSON inside <script>: escape "</" so scene text like "</script>" cannot close the tag
    return json.dumps(v).replace("</", "<\\/")


def t(v):
    return f"{float(v):.2f}"


def n(v):
    return round(float(v), 3)
