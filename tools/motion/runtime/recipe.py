"""Motion recipes: what reverse-engineer-motion measured about a creator's effect, in the form a builder reads.

A study writes <study>/motion/<effect>/recipe.json (`motion_re.py recipe`): each move's ease, fitted start and
settle times and levels, each pulse's levels, times and keyframes, the camera's rate, a `manual` block for numbers
measured by hand, and `ready`, which is true only once a rebuild of the effect passed every claim (`compare`).

A graphic cites it as an input, so its builder reads the numbers instead of a person copying them:

    {"id": "effect-a", "role": "motion recipe", "kind": "text",
     "path": "workspace/4-Resources/research/creator-studies/2026-10-johnny-harris/motion/01-badge-connectors/recipe.json",
     "sha256": "<pinned by mmg.py validate --repin>", "source": "...", "verified": true}

mmg.py validate warns when the file no longer matches the pinned sha256 (the study was remeasured: look at what
changed, then `validate --repin`), and when the recipe is not `ready` yet.

    from tools.motion.runtime import recipe
    r = recipe.load(path)                  # the recipe dict, plus r["_sha256"]
    m = recipe.move(r, "line-left.drawn")  # {"ease": "sine.out", "start_s": 0.8967, "settle_s": 3.0239, ...}
    recipe.ease(m)                         # the claimed ease, or its nearest family when the ease is unproven
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import hashlib
import json
from pathlib import Path

ROLE = "motion recipe"


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path) -> dict:
    p = Path(path)
    r = json.loads(p.read_text())
    r["_sha256"] = sha256(p)
    r["_path"] = str(p)
    return r


def move(r: dict, quantity: str) -> dict:
    for m in r.get("moves", []):
        if m["quantity"] == quantity:
            return m
    raise KeyError(f"{r.get('effect')}: no move {quantity!r} (have {[m['quantity'] for m in r.get('moves', [])]})")


def pulse(r: dict, quantity: str) -> dict:
    for m in r.get("pulses", []):
        if m["quantity"] == quantity:
            return m
    raise KeyError(f"{r.get('effect')}: no pulse {quantity!r} (have {[m['quantity'] for m in r.get('pulses', [])]})")


def ease(m: dict) -> str:
    """The GSAP ease to draw with: the claimed one, else the nearest family (unproven, and the card should say so)."""
    return m["ease"] if m.get("ease") not in (None, "unknown") else m["nearest_ease"]


def check(inp: dict, path: Path) -> list:
    """Warnings for one `motion recipe` input: a missing pin, a changed file, or a recipe no rebuild has proved."""
    out = []
    if not path.exists():
        return out
    now = sha256(path)
    if not inp.get("sha256"):
        out.append(("recipe_unpinned", "no sha256 pinned: run mmg.py validate --repin so a later remeasure shows up"))
    elif inp["sha256"] != now:
        out.append(("recipe_changed", f"{path.name} changed since it was pinned ({inp['sha256'][:10]} -> {now[:10]}): "
                                      "the study was remeasured; check the numbers, then validate --repin"))
    try:
        if not json.loads(path.read_text()).get("ready"):
            out.append(("recipe_not_ready", "no rebuild of this effect has passed every claim yet (motion_re.py "
                                            "compare): its numbers are measured but not proven"))
    except ValueError:
        out.append(("recipe_unreadable", f"{path} is not JSON"))
    return out
