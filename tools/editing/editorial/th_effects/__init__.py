"""Talking-head effects: one graphic per spoken line, one module per family of kinds.

build_composition.py's `talking-head` form owns the layers (the take, behind effects, the presenter cut-out, front
effects, captions), the head track, punch-ins and every effect's exit. A module only draws its kinds. Library, rules
and status: make-motion-graphics/references/effects/README.md (and one spec per kind beside it).

A module (any .py here not starting with "_") exports:
  KINDS      tuple of kind names it renders
  CSS        its style rules (only classes it owns; prefix them th-<kind>)
  render(ctx, e) -> [(layer, html)]   layer "front" or "behind"; queue tweens with ctx.js(), hide late parts with
             ctx.hide() before the timeline starts, use ctx.enter() for a standard entrance
  lint(e, i) -> [messages]            problems with this effect's fields (the scene name is prefixed by the caller)
  EXAMPLE    {kind: effect dict}      a valid example per kind; the builder's self-test renders and lints every one
optional:
  BEHIND     kinds that sit under the cut-out (the lint then requires a cutout)
  PERSISTENT kinds that stay up while other effects come and go (the "in this video" tracker); they may overlap
             other effects, default to holding until the scene ends, and while one is up every other effect's
             ctx.safe_top drops below it
  OWN_LABEL  kinds that place their own label (otherwise the builder enters the label on the effect's cue)
  NEEDS_CUT  kinds that need the presenter cut-out mounted even with nothing in the behind layer (they move or
             re-stage the presenter: frame-break, green-screen); the lint then requires a cutout
  ctx.runtime("pixi") loads a canvas runtime; ctx.setup(js) adds async init (push a promise onto window.__fxInit),
             and the timeline is built after it resolves. Drive canvases frame-exactly from the timeline (lib/motion/
             vendor/README.md, "Driving a canvas runtime frame-exactly")
  RESTAGE    kinds that move, scale or blur the take itself: auto punch-ins skip their lines (a punch there
             snaps the take out of its window); read the holding punch with _head.punch_before
  BACKDROP   kinds that shrink the take: the builder mounts a blurred, darkened copy of it under everything (#<sid>-bd)
render() may also return ("video", {"id", "src", "at", "dur", "style", "level": "behind"|"front"}): a clip the
effect plays (green-screen's card). The builder mounts it at the top level in a box with that id and style (a
<video> may not sit inside a timed layer); the effect hides, moves and removes the box itself. A behind clip sits
over the behind layer and under the cut-out; a front clip sits under the front layer, so the effect's tags and
chrome stay on top of it.

Placement contract (Sid's rules, 2026-10-18): centred, inside the editorial safe box (x 96-984, y 220-1580), never on
the face. `ctx.top` is where the head top really is while this line plays and `ctx.band` the bottom of the headroom
band (from head_track.py), so a card sits at max(ctx.safe_top, ctx.band - its height). `ctx.safe_top` is 236, or lower
when a persistent tracker holds the top of the frame. `ctx.sid` names the scene's layers (#<sid>-base is the take,
#<sid>-cut the cut-out) for the few effects that move the footage itself. Ease out with expo or power3; no bounce,
elastic or back eases. One effect at a time; the builder's exit removes `#<eid>` at `out`, so wrap everything in a
`<div id="{ctx.eid}">`.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

import importlib
import pkgutil

from ._common import IN, OUT, esc, js_json, n, t  # noqa: F401  (re-exported for modules)

REGISTRY = {}   # kind -> module
_MODULES = []

for _info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
    if _info.name.startswith("_"):
        continue
    _mod = importlib.import_module(f"{__name__}.{_info.name}")
    _MODULES.append(_mod)
    for _k in _mod.KINDS:
        if _k in REGISTRY:
            raise RuntimeError(f"effect kind {_k!r} is defined in both {REGISTRY[_k].__name__} and {_mod.__name__}")
        REGISTRY[_k] = _mod


def kinds():
    return tuple(REGISTRY)


def behind(kind):
    return kind in getattr(REGISTRY[kind], "BEHIND", ())


def persistent(kind):
    return kind in getattr(REGISTRY[kind], "PERSISTENT", ())


def needs_cut(kind):
    return kind in getattr(REGISTRY[kind], "NEEDS_CUT", ())


def restage(kind):
    return kind in getattr(REGISTRY[kind], "RESTAGE", ())


def backdrop(kind, e=None):
    """Kinds that shrink the take; a module may also decide per effect (backdrop_for(e), e.g. a list panel's mid-shot)."""
    m = REGISTRY[kind]
    if e is not None and hasattr(m, "backdrop_for"):
        return m.backdrop_for(e) or False  # "soft" (a mid-shot) or True (a card) stays as given
    return kind in getattr(m, "BACKDROP", ())


def own_label(kind):
    return kind in getattr(REGISTRY[kind], "OWN_LABEL", ())


def css():
    return "\n".join(m.CSS.strip() for m in _MODULES if getattr(m, "CSS", "").strip())


def examples():
    out = {}
    for m in _MODULES:
        out.update(getattr(m, "EXAMPLE", {}))
    return out


class Ctx:
    """What an effect module gets: its timing, where the head is, its label, and the builder's timeline queues."""

    def __init__(self, build, scene, index, effect, eid, at, out, top, band, label, safe_top=236):
        self.build, self.scene, self.i, self.e = build, scene, index, effect
        self.eid, self.at, self.out, self.top, self.band, self.label = eid, at, out, top, band, label
        self.end, self.sid, self.safe_top = scene["end"], eid.rsplit("-e", 1)[0], safe_top
        self.panel = None  # set by the builder while a list panel holds the right third (its geometry and mid-shot)

    def js(self, line):
        self.build.js.append(line)

    def hide(self, sel):
        self.build.hidden.append(sel)

    def enter(self, sel, at, frm, dur=0.4):
        self.build.enter(sel, at, frm, dur)

    def place(self, record):
        self.build.placements.append(record)

    def runtime(self, name):
        """Load a canvas runtime from lib/motion/vendor (versions.RUNTIMES: "pixi", "orbs") into the page."""
        if name not in self.build.runtimes:
            self.build.runtimes.append(name)

    def setup(self, js):
        """Async setup code run before the timeline is built: push a promise onto window.__fxInit (PixiJS app.init).
        The builder then builds and registers the timeline once every promise resolves."""
        self.build.setup.append(js)

    def holds_to_end(self):
        return self.out >= self.end - 0.01
