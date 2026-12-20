#!/usr/bin/env python3
"""L2 measured layout and L3 motion assertions for a HyperFrames project: one headless-Chrome seek pass, free, local.

    probe.py PROJECT_DIR [--spec SPEC.json] [--tokens TOKENS.json] [--out flags.json] [--step 0.2]
    probe.py --self-test
    from tools.motion.runtime.probe import probe; report = probe(build_dir, spec=..., tokens=...)

probe.js opens PROJECT_DIR/index.html in headless Chrome (HyperFrames' cached chrome-headless-shell first, the one that
renders; then system Chrome), seeks window.__timelines.main every --step seconds plus every tween start and end, and
reads every element with a data-role (title | label | number | sub | credit | caption) by its real rendered text box.
This file turns the measurements into flags. Writes JSON in the cut_qa / picture-qa shape:
{"schema": "motion-probe.v1", ..., "flags": [{check, at, severity: block|review|info, detail}]}; default --out is
PROJECT_DIR/probe-flags.json. Exits 1 on any block flag.

Layout checks (visible = opacity 0.6 or more; overlaps and sizes must hold for 2 samples, so a seam does not fail;
boxes are the glyphs' ink, the line boxes trimmed by the font's metrics, because line boxes overhang the letters):
  text-overlap     two text roles intersect                                            block
  text-crowded     closer than 24 px (6 px inside one unit: title+sub or number+sub with the same parent, or the
                   same data-group); data-allow-overlap opts an element out             block
  text-over-line   a drawn line ([data-geometry] path, e.g. a route) runs through visible text (Sid N007: the
                   route crossed a map label); data-allow-overlap opts a text element out                 block
  text-too-small   rendered font px under the role's min_px, or glyph height under min_pct of frame height   block
  text-too-big     glyph height (font metrics x on-screen scale, as picture QA measures it) over max_pct      block
                   (an element whose visible text runs differ in size is its smallest run for text-too-small and
                   minTextPx, its tallest glyphs for text-too-big and maxTextPct)
  safe-zone        text outside the safe box: at the landing (last frame) block; held while still review;
                   carried by a moving camera info. 16:9 x 96-1824, y 54-1026; 9:16 x 96-984, y 220-1580
  caption-band     9:16: non-caption text in the caption band y 1380-1580; block when the spec's placement has
                   captions "band", skipped for "none", review otherwise
  right-rail       9:16: text at x > 930 between y 900 and 1580 (Reels/TikTok buttons)  review
  off-centre       9:16: a title, sub, number or caption more than 8 px off the vertical centre line (Sid
                   2026-10-13: "all the visuals need to be properly centered")         review
  label-halo       text-shadow, -webkit-text-stroke, SVG text stroke or drop-shadow on text. Pack policy
                   label_halo "forbidden": block on every role but caption (captions: light halos only);
                   "no_light": block light ones; unset: light halos are info. vlog-family-v1-16x9's tokens forbid
                   them (Sid 2026-10-18, N007: "remove that white shading around the fonts and everything")
  frame0-empty     the frame at 0 s is blank or one flat colour (under 0.4 % of pixels differ from the modal
                   colour); Sid: full frame at 0 s                                     block (review for overlays)
  static-stretch   nothing on screen changes for more than 2.5 s                       review
  fonts-unloaded, page-error, asset-missing                                            block
  visual-hit-without-sound, sound-cue-without-visual-hit, hit-sound-input              review
                   compare GSAP sfx-hit:<id>:<sound> labels to sfx-cues.json within one frame plus 1 ms
  loop-seam-jump, loop-seam-velocity, loop-length-mismatch (a spec with `loop`): the state at L must equal the state
                   at 0 and move at the same speed across the join (lib/motion/seam.py compare_states)   block
Every flag carries a `fix` line (FIX below) telling the builder what to change.

Spec assertions (spec["assertions"], plus any *.motion.json sidecar entry in PROJECT_DIR that the spec does not
already hold). Field names are the motion-spec.v1 schema's (make-motion-graphics/assets/motion-spec.v1.schema.json,
$defs/assertion_<kind>); the older probe names in brackets still work. Times are composition seconds, so a card's
times arrive here with handles.head already added (mmg.py writes them that way into build/spec.resolved.json).
Each failure is flagged "assert-<kind>". Severity: the schema's "error" is block and "warn" is review (block, review
and info are taken as they are; default block). A selector, or a role list, that matches nothing is
assert-selector-missing. A selector that matches several elements: appearsBy, before, staysInFrame, keepsMoving and
the type checks test every match (HyperFrames checks its four kinds only for a one-element selector, so mmg.py's L1
leaves the many-element ones to this probe); landsOnCue, reaches, noOvershoot, monotonic and finalHoldBreathes test
the first match in document order (title-card's quote-first-word-on-cue relies on that: `.q span` is every word);
labelTrailsTip pairs labels[i] with anchors[i].
  appearsBy        {selector, bySec [by]}                  every match visible (opacity 0.5) by that time
  before           {a, b}                                  every match of a first appears before any match of b
                                                           (a match of a that never appears fails; b may never appear)
  staysInFrame     {selector, marginPx? [tolerance_px=1]}  every match, once inside, stays on the canvas (inside
                                                           marginPx of every edge when it is given); a match visible
                                                           (opacity 0.5) in 2 or more samples but never inside, or
                                                           visible outside at the last sample, fails too
  keepsMoving      {withinSelector? [selector], maxStaticSec=2}  no static window longer than that, under every match
  reaches          {selector [element], bySec [by], target + tolerancePx=12 [tolerance_px] | value}
                   from bySec to the end the element's centre stays on the target (a selector's centre, or [x, y]),
                   or its displayed number equals value
  labelTrailsTip   {tip, labels=[data-role=label], anchors, minLagSec=0, maxLagSec=1.2 [max_lag_s], radius_px=80}
                   each label appears between minLagSec and maxLagSec after the tip comes within radius_px of its
                   anchor (anchors[i] pairs with labels[i]; without anchors the label's own box); anchors the tip
                   starts on are skipped
  landsOnCue       {selector, at [t], toleranceSec=0.1 [tolerance_s], event=appear|settle}  first visible, or settled
                   (box within 1 px and opacity within 0.02 for 0.5 s), within tolerance of at
  noOvershoot      {selector, value [target]?, scaleMax?, tolerance?}  a number never passes value (default: its final
                   value) and never renders larger than scaleMax x its final size; an element without a number never
                   travels past where it lands (3 px) or grows past it (scaleMax, default 1.03)
  monotonic        {selector, direction=up|down|auto}      the number only moves one way (auto: the first change's)
  finalHoldBreathes {withinSelector? [selector], fromSec? [last_s=1.0 before the end], minPx?, maxPx [max_move_px=40]}
                   the hold, up to the graphic's end (handles.head + duration_s; a tail handle is not part of
                   it), still changes (drift, zoom): the scope's box moves at least minPx when given, else anything
                   under it changes; and no text moves more than maxPx in it
  minTextPx        {roles[] [role] | selector, px}         rendered font px at least px
  maxTextPct       {roles[] [role] | selector, pct, measure=ink|font-size}  glyph height (or font size) at most pct
                   of frame height
  noHalo           {roles[] [role] | selector, forbid=[text-stroke, svg-stroke, light-shadow, glow], allowDarkShadow}
                   none of forbid around the glyphs; a dark shadow passes only with allowDarkShadow true
Kinds without a predicate here (followsGeometry for now) are flagged review "not checked", never passed silently.

Tokens: --tokens, else the spec's style.pack under <brand>/styles/<pack>/.
Read keys: limits.roles.<role>.{min_px,min_pct,max_pct} (explicit, wins); limits.title_height_pct_max (title max);
limits.subtitle_height_pct (caption, min x 0.8 as picture QA); limits.min_text_px, else type.minimum_px, else the
smallest *_px in graphics.type or type (a range counts its low end), as every role's min_px floor (credits exempt); zones.{safe, caption_band, right_rail};
policies.label_halo (also graphics.policies), policies.label_halo_roles. The pack's tokens are the only source of
these values; the probe holds no per-pack defaults.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout
from tools.motion.runtime.project import WATCH_WEBGL


import argparse
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict, deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = engine_root() / "studio-plugin"


def _styles_dir() -> Path:
    return resolve_layout().brand_dir / "styles"
JS = HERE / "probe.js"
SCHEMA = "motion-probe.v1"
ROLES = ("title", "label", "number", "sub", "credit", "caption")
VIS = 0.6            # layout checks skip text still fading in or out (check_layout.py)
APPEAR = 0.5         # HyperFrames' visibility threshold for appearsBy
GAP_PX, UNIT_GAP_PX = 24, 6
UNIT_PAIRS = {frozenset({"title", "sub"}), frozenset({"number", "sub"})}
STATIC_S = 2.5
EDGE_TOL = 4
SEVERITY = {"error": "block", "warn": "review", "block": "block", "review": "review", "info": "info"}
META = {"id", "level", "severity", "when", "why", "from"}   # assertion fields that are not part of what it tests
HALO_FORBID = ("text-stroke", "svg-stroke", "light-shadow", "glow")


class ProbeError(RuntimeError):
    pass


# The repair each check asks for, written for the agent that reads the report (2026-10-22, after the @N01ennn study:
# a check's message should tell an LLM how to fix it). Flags.add uses it unless the caller passes fix=.
FIX = {
    "text-overlap": "move one of the two text blocks or shorten its text; never shrink type under the pack minimum",
    "text-crowded": "open the gap to 24 px or more (6 px inside one unit), or group the two with data-group",
    "text-over-line": "move the label off the drawn line (other side of the route, or a leader line to it)",
    "text-too-small": "raise the font size to the role's min_px from the pack tokens",
    "text-too-big": "lower the font size under the role's max share of frame height",
    "text-reading-entry": "bring the whole text into the frame before it becomes visible",
    "text-reading-hold": "keep the text fully visible for the required time, or shorten its copy",
    "text-reading-not-checked": "expose window.TEXTS(t) on the canvas engine page (the words it draws at t, with their "
                                "boxes; tools/motion/runtime/assets/canvas-page.js) so the probe can time them",
    "safe-zone": "bring the text inside the safe box for the aspect (16:9 x 96-1824, y 54-1026; 9:16 x 96-984, "
                 "y 220-1580)",
    "caption-band": "keep non-caption text out of y 1380-1580 on 9:16",
    "right-rail": "keep text left of x 930 between y 900 and 1580 (the Reels and TikTok buttons)",
    "off-centre": "centre the element horizontally (left 50 % with translate -50 %, or text-align centre on a full-width box)",
    "label-halo": "remove the text-shadow, text stroke or drop-shadow; get contrast from the ground instead",
    "frame0-empty": "put the opening state on screen at 0 s (tl.set or a from-tween that starts visible)",
    "static-stretch": "keep a slow change on screen (a drift or a 1-2 % zoom) through any hold over 2.5 s",
    "fonts-unloaded": "embed the font in build/assets with @font-face (lib/motion/versions.py fonts)",
    "page-error": "fix the script error the page threw; a throwing page renders whatever state it stopped in",
    "asset-missing": "copy the file into build/assets or fix its relative path; nothing loads from outside the build",
    "webgl-context-lost": "reduce concurrent WebGL canvases or render on a host with reliable WebGL support",
    "hit-sound-input": "repair the timeline hit label or the build's sfx-cues.json entry",
    "visual-hit-without-sound": "add the named sound cue at this landing, or remove the hit label if it should be silent",
    "sound-cue-without-visual-hit": "line up the cue with a labelled visual hit using the same sound name, or remove the cue",
    "nondeterministic-seek": "make every frame a pure function of time: no onUpdate that adds up, no counter or state "
                             "kept between seeks, absolute tween values",
    "loop-length-mismatch": "make the timeline exactly loop.length_s long (no head or tail handle on a loop)",
    "loop-seam-jump": "every repeating motion's period must divide loop.length_s (repeat = L/period - 1, or "
                      "phase = 2*pi*k*t/L); anything one-shot must be back at its frame-0 state by L",
    "loop-seam-velocity": "no power*.out/in across the seam: sine.inOut or ease none on periodic tweens, or bring "
                          "every element to rest at the seam (a cycle loop)",
}


class Flags:
    def __init__(self):
        self.items = []

    def add(self, check, at, severity, detail, **extra):
        fix = extra.pop("fix", None) or FIX.get(check) or (FIX_ASSERT if check.startswith("assert-") else "")
        self.items.append({"check": check, "at": round(float(at or 0), 2), "severity": severity, "detail": detail,
                           **extra, **({"fix": fix} if fix else {})})


FIX_ASSERT = "change the build until the spec's assertion holds; never loosen the assertion or the duration to pass"


# ---------------------------------------------------------------- inputs

def _load_json(p):
    return json.loads(Path(p).read_text())


def load_spec(project: Path, spec):
    """(spec dict or None, path string or None), with *.motion.json sidecar assertions merged in."""
    path = None
    if isinstance(spec, (str, Path)):
        path, spec = str(spec), _load_json(spec)
    elif spec is None:
        # mmg.py build writes spec.resolved.json beside index.html: the merged pack, form and card assertions with every
        # time and token a number. The raw card (../spec.json) is the fallback for a hand-made build.
        for c in (project / "spec.resolved.json", project / "spec.json", project.parent / "spec.json"):
            if c.exists():
                path, spec = str(c), _load_json(c)
                break
    spec = dict(spec or {})
    asserts = list(spec.get("assertions") or [])
    for side in sorted(project.glob("*.motion.json")):
        if side.name.startswith("._"):      # macOS AppleDouble sidecars on exFAT drives (the SSD work folder)
            continue
        for a in _load_json(side).get("assertions") or []:
            # mmg.py writes the sidecar from the same card: an entry the spec already holds (every field of the
            # sidecar entry equal) is measured once, with the spec's severity
            if not any(all(b.get(k) == v for k, v in a.items()) for b in asserts):
                asserts.append(a)
    spec["assertions"] = asserts
    return spec, path


def load_tokens(tokens, spec):
    path = None
    if isinstance(tokens, (str, Path)):
        path, tokens = str(tokens), _load_json(tokens)
    elif tokens is None:
        pack = ((spec or {}).get("style") or {}).get("pack")
        cand = _styles_dir() / str(pack) / "tokens.json" if pack else None
        if cand and cand.exists():
            path, tokens = str(cand), _load_json(cand)
    return tokens or {}, path


def policies(tok):
    p = dict((tok.get("graphics") or {}).get("policies") or {})
    p.update(tok.get("policies") or {})
    return p


def role_limits(tok):
    lim = tok.get("limits") or {}
    out = {r: {} for r in ROLES}
    floor = lim.get("min_text_px") or (tok.get("type") or {}).get("minimum_px")
    if not floor:  # the smallest size the pack designs with (vlog graphics.type, editorial type; ranges count low end)
        sizes = []
        for block in ((tok.get("graphics") or {}).get("type") or {}, tok.get("type") or {}):
            for k, v in block.items():
                if k.endswith("_px"):
                    sizes += [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, (int, float))]
        floor = min(sizes) if sizes else None
    if floor:
        for r in ROLES:
            if r != "credit":
                out[r]["min_px"] = float(floor)
    if "title_height_pct_max" in lim:
        out["title"]["max_pct"] = float(lim["title_height_pct_max"])
    if isinstance(lim.get("subtitle_height_pct"), list):
        lo, hi = lim["subtitle_height_pct"]
        out["caption"].update(min_pct=lo * 0.8, max_pct=float(hi))
    for r, v in (lim.get("roles") or {}).items():
        out.setdefault(r, {}).update(v)
    return out


def zones(W, H, tok):
    z = tok.get("zones") or {}
    if W >= H:
        safe = [round(W * 0.05), round(H * 0.05), W - round(W * 0.05), H - round(H * 0.05)]  # 96, 54, 1824, 1026
        band = rail = None
    else:
        sx, sy = W / 1080, H / 1920
        safe = [96 * sx, 220 * sy, 984 * sx, 1580 * sy]
        band = [150 * sx, 1380 * sy, 930 * sx, 1580 * sy]
        rail = [930 * sx, 900 * sy, W, 1580 * sy]
    return {"safe": z.get("safe", safe), "caption_band": z.get("caption_band", band), "right_rail": z.get("right_rail", rail)}


def canvas_size(index: Path, spec):
    html = index.read_text(errors="replace")
    m = re.search(r'<[^>]*data-composition-id="main"[^>]*>', html) or re.search(r"<[^>]*data-composition-id=[^>]*>", html)
    tag = m.group(0) if m else ""
    w, h = re.search(r'data-width="(\d+)"', tag), re.search(r'data-height="(\d+)"', tag)
    c = (spec or {}).get("canvas") or {}
    return (int(w.group(1)) if w else int(c.get("w", 1920)), int(h.group(1)) if h else int(c.get("h", 1080)))


# ---------------------------------------------------------------- browser

def node_path() -> str:
    cands = sorted(glob.glob(os.path.expanduser("~/.npm/_npx/*/node_modules/puppeteer-core")), key=os.path.getmtime,
                   reverse=True)
    for c in cands:
        if (Path(c) / "package.json").exists():
            return str(Path(c).parent)
    try:
        g = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        g = ""
    for c in (Path(g) / "hyperframes/node_modules/puppeteer-core", Path(g) / "puppeteer-core") if g else ():
        if (c / "package.json").exists():
            return str(c.parent)
    raise ProbeError("puppeteer-core not found (npx cache or global hyperframes); run `npx --yes hyperframes check` once")


def chromes() -> list:
    out = []
    env = os.environ.get("MOTION_PROBE_CHROME")
    if env:
        out.append({"path": env, "headless": "shell" if "headless-shell" in env else True})
    shells = []
    for base in ("~/.cache/hyperframes/chrome", "~/.hyperframes/chrome", "~/.cache/puppeteer"):
        shells += glob.glob(os.path.expanduser(base + "/chrome-headless-shell/*/*/chrome-headless-shell"))
    for s in sorted(shells, key=os.path.getmtime, reverse=True):
        if os.access(s, os.X_OK):
            out.append({"path": s, "headless": "shell"})
    for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome") or "",
              shutil.which("chromium") or ""):
        if c and Path(c).exists():
            out.append({"path": c, "headless": True})
    if not out:
        raise ProbeError("no Chrome found: install Google Chrome or run `npx hyperframes doctor` once")
    return out


def measure(project: Path, W, H, step, track, scopes, extra_times, seam=None, reading=False) -> dict:
    index = project / "index.html"
    if not index.exists():
        raise ProbeError(f"{index} not found")
    cfg = {"index": str(index.resolve()), "width": W, "height": H, "step": step, "extra_times": sorted(set(extra_times)),
           "roles": list(ROLES), "track": track, "scopes": scopes, "chromes": chromes(), "reading": reading,
           "watch_webgl": WATCH_WEBGL}
    if seam:
        cfg["seam"] = seam
    with tempfile.TemporaryDirectory() as td:
        conf = Path(td) / "cfg.json"
        conf.write_text(json.dumps(cfg))
        r = subprocess.run(["node", str(JS), str(conf)], capture_output=True, text=True, timeout=600,
                           env={**os.environ, "NODE_PATH": node_path()})
    if r.returncode:
        raise ProbeError(f"probe.js failed ({r.returncode}): {(r.stderr or r.stdout)[-1200:]}")
    return json.loads(r.stdout)


# ---------------------------------------------------------------- geometry helpers

def centre(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def on_canvas(b, W, H):
    return b[2] > 0 and b[0] < W and b[3] > 0 and b[1] < H and b[2] - b[0] > 0.5 and b[3] - b[1] > 0.5


def inside(b, box, tol=EDGE_TOL):
    return b[0] >= box[0] - tol and b[1] >= box[1] - tol and b[2] <= box[2] + tol and b[3] <= box[3] + tol


def intersects(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def held_runs(ks, times, min_len=2, min_span=0.05):
    """Runs of consecutive sample indices that count as held: at least min_len samples spanning min_span seconds."""
    ks = sorted(set(ks))
    runs, cur = [], []
    for k in ks:
        if cur and k == cur[-1] + 1:
            cur.append(k)
        else:
            if cur:
                runs.append(cur)
            cur = [k]
    if cur:
        runs.append(cur)
    return [r for r in runs if len(r) >= min_len and times[r[-1]] - times[r[0]] >= min_span - 1e-9]


def name(m):
    s = f'{m.get("role", "element")} "{m.get("text", "")[:32]}"'
    return s + (f' #{m["id"]}' if m.get("id") else "")


def text_box(m):
    """What the eye sees of a text element: its glyph ink box, else its line boxes, else the element box."""
    return m.get("k") or m.get("r") or m["b"]


def visible(m, W, H, thr=VIS):
    return m and m.get("op", 0) >= thr and on_canvas(text_box(m) if m.get("text") else m["b"], W, H)


# ---------------------------------------------------------------- checks

def check_page(raw, F):
    bad = [f'{f["family"]}:{f["status"]}' for f in raw.get("fonts") or [] if f.get("status") != "loaded"]
    if bad:
        F.add("fonts-unloaded", 0, "block", f"font faces not loaded when measured: {', '.join(bad)} (boxes would be "
                                            "measured in a fallback font)")
    for e in raw.get("errors") or []:
        F.add("page-error", 0, "block", e)
    for u in raw.get("failed") or []:
        F.add("asset-missing", 0, "block", f"failed to load {u}")
    for loss in (raw.get("webgl_losses") or [])[:1]:
        F.add("webgl-context-lost", loss["at"], "block", f"{loss['name']} lost its WebGL context")


def check_reading(entries, F):
    measured = []
    for m in entries:
        if m.get("reveal"):
            continue
        text, hold = m["text"], m["hold"]
        by_words = 1.0 + 0.3 * len(text.split())
        by_chars = 1.5 + sum(not c.isspace() for c in text) / 15
        if not m["full"]:
            F.add("text-reading-entry", m["at"], "block", f"{name(m)} is clipped on its first visible frame")
        elif hold + 1e-6 < by_words:
            F.add("text-reading-hold", m["at"], "block",
                  f"{name(m)} stays fully visible for {hold:.2f} s, needs {by_words:.2f} s",
                  value=round(hold, 3), limit=round(by_words, 3))
        measured.append({**m, "needs_words_s": round(by_words, 3), "needs_chars_s": round(by_chars, 3),
                         "passes_words": m["full"] and hold + 1e-6 >= by_words,
                         "passes_chars": m["full"] and hold + 1e-6 >= by_chars})
    return measured


def _finite_number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def check_hit_sound(project: Path, raw: dict, F: Flags) -> dict:
    cue_file = project / "sfx-cues.json"
    has_cues = cue_file.is_file()
    visuals = raw.get("visual_hits", [])
    fps = raw.get("fps") or 30
    duration = raw.get("duration")
    # One picture frame, plus up to 1 ms when both timestamps are rounded to milliseconds.
    tolerance = 1 / fps + 0.001
    report = {"status": "unavailable", "tolerance_s": round(tolerance, 6),
              "cue_file": cue_file.name if has_cues else None, "visual_hits": 0, "sound_cues": 0, "pairs": []}
    if not visuals and not has_cues:
        return report
    start = len(F.items)
    try:
        cues = _load_json(cue_file) if has_cues else []
        if not isinstance(cues, list):
            raise ValueError("expected an array of [sound, time, gain, optional reason] rows")
    except (OSError, ValueError) as exc:
        F.add("hit-sound-input", 0, "review", f"{cue_file.name}: {exc}")
        cues = []

    def valid_time(at):
        return _finite_number(at) and 0 <= at and (duration is None or at < duration)

    hits, sounds = [], []
    for hit in visuals:
        if not hit.get("id") or not hit.get("sfx") or not valid_time(hit.get("t")):
            F.add("hit-sound-input", 0, "review", f"invalid sfx-hit label or time: {hit!r}")
        else:
            hits.append(hit)
    for i, row in enumerate(cues, 1):
        if (not isinstance(row, list) or len(row) not in (3, 4) or not isinstance(row[0], str) or not row[0].strip()
                or not valid_time(row[1]) or not _finite_number(row[2])):
            F.add("hit-sound-input", 0, "review", f"{cue_file.name} row {i}: expected a sound, in-build time and finite gain")
        else:
            sounds.append((row[1], row[0]))

    # Earliest eligible pairing for each sound maximizes the number of pairs without reusing a cue.
    pending = defaultdict(deque)
    for at, sfx in sorted(sounds):
        pending[sfx].append(at)
    unpaired = []
    for hit in sorted(hits, key=lambda row: row["t"]):
        at, sfx = hit["t"], hit["sfx"]
        queue = pending[sfx]
        while queue and queue[0] < at - tolerance:
            unpaired.append((queue.popleft(), sfx))
        if queue and queue[0] <= at + tolerance:
            cue = queue.popleft()
            report["pairs"].append({"id": hit["id"], "sfx": sfx, "visual_s": at, "cue_s": cue,
                                    "offset_s": round(cue - at, 6)})
        else:
            F.add("visual-hit-without-sound", at, "review",
                  f"{hit['id']} expects {sfx} within {1000 * tolerance:.1f} ms of {at:.3f} s")
    unpaired.extend((at, sfx) for sfx, queue in pending.items() for at in queue)
    for at, sfx in unpaired:
        F.add("sound-cue-without-visual-hit", at, "review",
              f"{sfx} at {at:.3f} s has no matching timeline hit within {1000 * tolerance:.1f} ms")
    report.update(visual_hits=len(hits), sound_cues=len(sounds),
                  status="review" if len(F.items) > start else ("paired" if hits else "silent"))
    return report


def check_text(samples, times, W, H, tok, spec, F):
    lim = role_limits(tok)
    z = zones(W, H, tok)
    portrait = H > W
    captions = ((spec or {}).get("placement") or {}).get("captions")
    pair_hits, size_hits, zone_hits, centre_hits, info = {}, {}, {}, {}, {}
    for k, s in enumerate(samples):
        vis = [m for m in s["roles"] if visible(m, W, H)]
        for m in s["roles"]:
            info.setdefault(m["i"], m)
        for x in range(len(vis)):
            p = vis[x]
            for q in vis[x + 1:]:
                if p.get("allow") or q.get("allow") or p["i"] in (q.get("anc") or []) or q["i"] in (p.get("anc") or []):
                    continue
                a, b = text_box(p), text_box(q)
                unit = (p.get("group") and p.get("group") == q.get("group")) or (
                    p.get("parent") == q.get("parent") and frozenset({p["role"], q["role"]}) in UNIT_PAIRS)
                need = UNIT_GAP_PX if unit else GAP_PX
                hx, vy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
                key = None
                if hx > 0 and vy > 0:
                    key, d = "text-overlap", f"overlap by {hx:.0f} x {vy:.0f} px"
                elif hx > 0 and -vy < need:
                    key, d = "text-crowded", f"{-vy:.0f} px apart one above the other (min {need})"
                elif vy > 0 and -hx < need:
                    key, d = "text-crowded", f"{-hx:.0f} px apart side by side (min {need})"
                if key:
                    pair_hits.setdefault((key, min(p["i"], q["i"]), max(p["i"], q["i"])), []).append((k, d))
        for m in vis:
            L = lim.get(m["role"], {})
            pct = 100 * m.get("ink", 0) / H
            if L.get("min_px") and m.get("fpx", 1e9) < L["min_px"] - 0.5:
                size_hits.setdefault(("text-too-small", m["i"], "px"), []).append((k, m["fpx"]))
            if L.get("min_pct") and pct < L["min_pct"]:
                size_hits.setdefault(("text-too-small", m["i"], "pct"), []).append((k, pct))
            if L.get("max_pct") and pct > L["max_pct"]:
                size_hits.setdefault(("text-too-big", m["i"], "pct"), []).append((k, pct))
            r = text_box(m)
            if not inside(r, z["safe"]):
                zone_hits.setdefault(("safe-zone", m["i"]), []).append((k, r))
            if portrait and z["caption_band"] and m["role"] != "caption" and captions != "none" and intersects(r, z["caption_band"]):
                zone_hits.setdefault(("caption-band", m["i"]), []).append((k, r))
            if portrait and z["right_rail"] and intersects(r, z["right_rail"]):
                zone_hits.setdefault(("right-rail", m["i"]), []).append((k, r))
            if portrait and m["role"] in ("title", "sub", "number", "caption") and abs(centre(r)[0] - W / 2) > 8:
                centre_hits.setdefault(m["i"], []).append((k, centre(r)[0] - W / 2))

    for (check, i, j), hits in pair_hits.items():
        runs = held_runs([k for k, _ in hits], times)
        if runs:
            d = dict(hits)[runs[0][0]]
            span = "; ".join(f"{times[r[0]]:.2f}-{times[r[-1]]:.2f} s" for r in runs[:3])
            F.add(check, times[runs[0][0]], "block", f"{name(info[i])} and {name(info[j])}: {d}, held {span}",
                  elements=[info[i].get("id") or info[i].get("text"), info[j].get("id") or info[j].get("text")])
    for (check, i, unit), hits in size_hits.items():
        runs = held_runs([k for k, _ in hits], times)
        if not runs:
            continue
        L = lim.get(info[i]["role"], {})
        if unit == "px":
            worst = min(v for _, v in hits)
            d = f"{name(info[i])} renders at {worst:.0f} px font, under the {L['min_px']:g} px minimum"
        elif check == "text-too-big":
            worst = max(v for _, v in hits)
            d = (f"{name(info[i])} glyphs are {worst:.1f} % of frame height, over the {L['max_pct']:g} % maximum "
                 f"({100 * (worst / L['max_pct'] - 1):.0f} % too big)")
        else:
            worst = min(v for _, v in hits)
            d = f"{name(info[i])} glyphs are {worst:.1f} % of frame height, under the {L['min_pct']:g} % minimum"
        F.add(check, times[runs[0][0]], "block", d, value=round(worst, 2))
    last = len(samples) - 1
    for (check, i), hits in zone_hits.items():
        ks = [k for k, _ in hits]
        boxes = dict(hits)
        box = {"safe-zone": z["safe"], "caption-band": z["caption_band"], "right-rail": z["right_rail"]}[check]
        where = f"[{', '.join(f'{v:.0f}' for v in boxes[ks[-1]])}] vs {check} [{', '.join(f'{v:.0f}' for v in box)}]"
        if check == "safe-zone" and last in ks:
            r = boxes[last]
            cut = " and is cut by the frame edge" if (r[0] < 0 or r[1] < 0 or r[2] > W or r[3] > H) else ""
            F.add(check, times[last], "block", f"{name(info[i])} ends outside the safe box{cut}: {where}")
            continue
        runs = held_runs(ks, times)
        if not runs:
            continue
        t0 = times[runs[0][0]]
        if check == "caption-band":
            sev = "block" if captions == "band" else "review"
            F.add(check, t0, sev, f"{name(info[i])} sits in the caption band: {where}")
        elif check == "right-rail":
            F.add(check, t0, "review", f"{name(info[i])} reaches under the right-rail buttons: {where}")
        else:
            r0, r1 = boxes[runs[0][0]], boxes[runs[0][-1]]
            moving = math.dist(centre(r0), centre(r1)) > 2
            F.add(check, t0, "info" if moving else "review",
                  f"{name(info[i])} outside the safe box {times[runs[0][0]]:.2f}-{times[runs[0][-1]]:.2f} s"
                  f"{' while the camera carries it' if moving else ''}: {where}")
    for i, hits in centre_hits.items():
        ks = [k for k, _ in hits]
        if last in ks or held_runs(ks, times):
            k = last if last in ks else held_runs(ks, times)[0][0]
            F.add("off-centre", times[k], "review", f"{name(info[i])} is {dict(hits)[k]:+.0f} px off the centre line")


def check_lines(samples, times, W, H, F):
    """text-over-line: a drawn path's visible points inside a visible text box (padded by half the stroke + 4 px)."""
    hits, info = {}, {}
    for k, s in enumerate(samples):
        lines = s.get("lines") or []
        if not lines:
            continue
        for m in s["roles"]:
            if not visible(m, W, H) or m.get("allow"):
                continue
            info[m["i"]] = m
            x0, y0, x1, y1 = text_box(m)
            for ln in lines:
                pad = ln.get("w", 2) / 2 + 4
                n = sum(1 for x, y in ln["pts"] if x0 - pad <= x <= x1 + pad and y0 - pad <= y <= y1 + pad)
                if n:
                    hits.setdefault((ln["id"], m["i"]), []).append((k, n))
    for (lid, i), hs in hits.items():
        runs = held_runs([k for k, _ in hs], times)
        if runs:
            span = "; ".join(f"{times[r[0]]:.2f}-{times[r[-1]]:.2f} s" for r in runs[:3])
            F.add("text-over-line", times[runs[0][0]], "block",
                  f"the line {lid!r} runs through {name(info[i])}, held {span}",
                  elements=[info[i].get("id") or info[i].get("text"), lid])


def check_halo(samples, times, W, H, tok, F):
    pol = policies(tok)
    rule = pol.get("label_halo")
    governed = set(pol.get("label_halo_roles") or [r for r in ROLES if r != "caption"])
    done = set()
    for k, s in enumerate(samples):
        for m in s["roles"]:
            if m["i"] in done or not visible(m, W, H) or not m.get("halo"):
                continue
            light = any(h["light"] for h in m["halo"])
            what = "; ".join(f'{h["kind"]} {h["value"]}' for h in m["halo"][:2])
            kind = "white/light halo" if light else "dark shadow or stroke"
            if rule == "forbidden" and (m["role"] in governed or light):
                sev = "block"
            elif rule in ("no_light", "no_white") and light:
                sev = "block"
            elif rule in (None, "") and light:
                sev = "info"
            else:
                continue
            why = f' (pack {tok.get("style", "?")}: label_halo {rule})' if rule else ""
            F.add("label-halo", times[k], sev, f"{name(m)} has a {kind}: {what}{why}")
            done.add(m["i"])


def _scope_sig(s, scope, idx):
    if idx is None:
        return s["sig"].get(scope)
    per = (s.get("sigs") or {}).get(scope) or []
    return per[idx] if idx < len(per) else None


def static_runs(samples, times, scope, idx=None):
    """Windows in which nothing under the scope changes: its first match, or match idx (probe.js sigs) when given."""
    sig = [_scope_sig(s, scope, idx) for s in samples]
    runs, start = [], 0
    for k in range(1, len(sig) + 1):
        if k == len(sig) or sig[k] != sig[start]:
            if sig[start] not in (None, "hidden"):
                runs.append((times[start], times[k - 1]))
            start = k
    return runs


def check_static(samples, times, F):
    for t0, t1 in static_runs(samples, times, "@root"):
        if t1 - t0 > STATIC_S:
            F.add("static-stretch", t0, "review", f"nothing on screen changes from {t0:.2f} s to {t1:.2f} s "
                                                  f"({t1 - t0:.1f} s; over {STATIC_S:g} s reads as a frozen frame)")


def check_determinism(raw, F):
    """The same moments seeked in three orders (forward, reverse, interleaved) must fingerprint the same; a frame that
    depends on seek order renders differently from the preview and between render workers."""
    runs = raw.get("determinism") or {}
    if len(runs) < 2:
        return
    base_name, base = next(iter(runs.items()))
    for t in sorted(base, key=float):
        got = {name: r.get(t) for name, r in runs.items()}
        if len(set(got.values())) > 1:
            odd = [n for n, v in got.items() if v != base.get(t)]
            F.add("nondeterministic-seek", float(t), "block",
                  f"the frame at {float(t):.2f} s differs when seeked {', '.join(odd)} vs {base_name}: something carries "
                  "state between seeks (an onUpdate that adds up, a counter, Math.random); every frame must be a pure "
                  "function of time (craft-canon §9)")


def loop_cfg(spec):
    """{L, fps} for a spec with `loop` (make-motion-graphics loop graphics), else None."""
    lp = (spec or {}).get("loop") or {}
    L = lp.get("length_s")
    if not isinstance(L, (int, float)) or L <= 0:
        return None
    fps = ((spec.get("canvas") or {}).get("fps")) or 30
    return {"L": float(L) + float(((spec.get("handles") or {}).get("head")) or 0), "fps": fps}


def check_seam(raw, spec, F):
    """A loop's last frame must flow into its first: the state at L equals the state at 0, at the same speed
    (lib/motion/seam.py compare_states). Runs only for a spec with `loop`."""
    lc = loop_cfg(spec)
    if not lc:
        return
    st = raw.get("seam")
    dur = raw.get("duration")
    if isinstance(dur, (int, float)) and abs(dur - lc["L"]) > 0.5 / lc["fps"]:
        F.add("loop-length-mismatch", 0, "block", f"the piece is {dur:.3f} s but the loop is {lc['L']:.3f} s")
    if not st:
        F.add("loop-seam-jump", lc["L"], "review", "the loop seam was not measured (probe.js returned no states)")
        return
    sys.path.insert(0, str(PLUGIN))
    from tools.motion.runtime.seam import compare_states
    for f in compare_states(st.get("s0") or {}, st.get("s1") or {}, st.get("sLm1") or {}, st.get("sL") or {},
                            st.get("fps") or lc["fps"], st.get("s2"), st.get("sLm2")):
        F.add(f["check"], lc["L"], f["severity"], f["detail"], fix=f.get("fix"),
              **({"element": f["element"]} if f.get("element") else {}))


def check_frame0(raw, samples, W, H, spec, F):
    f0 = raw.get("frame0")
    overlay = ((spec or {}).get("placement") or {}).get("kind") == "overlay"
    roles0 = sum(1 for m in samples[0]["roles"] if visible(m, W, H, APPEAR)) if samples else 0
    if f0 is None:
        F.add("frame0-empty", 0, "review", f"frame-0 pixel check unavailable; {roles0} text elements visible at 0 s")
    elif f0["content_pct"] < 0.4:
        F.add("frame0-empty", 0, "review" if overlay else "block",
              f"frame 0 is blank: {f0['content_pct']:.2f} % of pixels differ from its main colour, {roles0} text "
              f"elements visible (Sid: full frame at 0 s)")


# ---------------------------------------------------------------- assertions

def _sel(a, *keys):
    for k in keys:
        if a.get(k):
            return a[k]
    return None


def _num(a, *keys, default=None):
    """The first of keys holding a number: the schema's name first, then the older probe name."""
    for k in keys:
        v = a.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
    return default


def plan_assertions(asserts):
    """Selectors to track, scopes to hash, and exact times to sample, from the spec's assertions."""
    track, scopes, extra = [], ["@root"], []

    def tr(s):
        if isinstance(s, str) and s not in track:
            track.append(s)

    for a in asserts:
        kind = a.get("kind")
        for key in ("selector", "element", "target", "a", "b", "tip", "labels", "anchors", "withinSelector"):
            if key == "labels" and kind == "labelTrailsTip" and not a.get(key):
                tr('[data-role="label"]')
            if key == "target" and not isinstance(a.get(key), str):
                continue
            tr(a.get(key))
        if kind in ("keepsMoving", "finalHoldBreathes"):
            sc = _sel(a, "withinSelector", "selector", "element") or "@root"
            if sc not in scopes:
                scopes.append(sc)
        for key in ("bySec", "by", "fromSec"):
            if isinstance(a.get(key), (int, float)):
                extra.append(float(a[key]))
        at = _num(a, "at", "t")
        if kind == "landsOnCue" and at is not None:
            tol = _num(a, "toleranceSec", "tolerance_s", default=0.1)
            extra += [at + d for d in (-2 * tol, -tol, -tol / 2, 0, tol / 2, tol)]
    return track, scopes, [t for t in extra if t >= 0]


def _series(samples, a, *keys):
    s = _sel(a, *keys)
    if not s:
        return None, None
    return s, [smp["track"].get(s) for smp in samples]


def _matches(series) -> int:
    """How many elements a tracked selector matched (the most in any sample)."""
    return max((len(x or []) for x in series), default=0)


def _who(sel, series, idx, n):
    """A selector's match for a flag: the selector alone when it matched one element, else selector[idx] and its name."""
    if n <= 1 or idx is None:
        return sel
    m = next((ms[idx] for ms in series if ms and len(ms) > idx), None)
    return f"{sel}[{idx}]" + (f" {name(m)}" if m else "")


def _first(series, times, W, H, idx=0):
    for k, ms in enumerate(series):
        if ms and len(ms) > idx and visible(ms[idx], W, H, APPEAR):
            return times[k]
    return None


def _settle(series, times, W, H, hold=0.5):
    """First time, once visible, after which the element's box stays within 1 px, its opacity within 0.02 and its text
    unchanged for `hold` seconds. Text counts as motion: a count-up whose box stops growing before its last digit
    lands is not settled yet (b05 practice brief, 2026-10-21: a decelerating count read as settled 0.2 s early)."""
    start = next((k for k, ms in enumerate(series) if ms and visible(ms[0], W, H, APPEAR)), None)
    if start is None:
        return None
    for k in range(start, len(series)):
        m0 = series[k][0] if series[k] else None
        if not m0:
            continue
        steady = True
        for j in range(k + 1, len(series)):
            if times[j] - times[k] > hold + 1e-6:
                break
            mj = series[j][0] if series[j] else None
            if not mj or abs(mj.get("op", 0) - m0.get("op", 0)) > 0.02 or max(abs(x - y) for x, y in zip(mj["b"], m0["b"])) > 1.0 \
                    or mj.get("text") != m0.get("text"):
                steady = False
                break
        if steady:
            return times[k]
    return None


def _at(times, t):
    return min(range(len(times)), key=lambda k: abs(times[k] - t))


def _role_or_sel(samples, a):
    """Per sample, the measured elements an assertion is about: by role (the schema's `roles` list, or one `role`), or
    by selector. A role list counts as missing only when none of its roles is on the page."""
    roles = a.get("roles") or ([a["role"]] if a.get("role") else None)
    if roles:
        want = set(roles)
        return ", ".join(roles), [[m for m in s["roles"] if m.get("role") in want] for s in samples]
    s, ser = _series(samples, a, "selector", "element")
    return s, ser


_PX = re.compile(r"(-?\d+(?:\.\d+)?)px")


def _glow(value: str) -> bool:
    """A shadow drawn all round the glyphs: no offset, some blur."""
    for part in re.split(r",(?![^(]*\))", value or ""):
        n = [float(x) for x in _PX.findall(part)]
        if len(n) >= 3 and abs(n[0]) <= 0.5 and abs(n[1]) <= 0.5 and n[2] > 0:
            return True
    return False


def halo_breaks(h: dict, forbid=HALO_FORBID, allow_dark: bool = False) -> bool:
    """Whether one halo probe.js measured (kind text-shadow | drop-shadow | text-stroke | svg-stroke, plus `light`)
    breaks a noHalo rule: a forbidden stroke; a light shadow when light-shadow (or, for a glow, glow) is forbidden; a
    dark shadow whenever shadows are forbidden, unless allowDarkShadow."""
    kind = h.get("kind")
    if kind in ("text-stroke", "svg-stroke"):
        return kind in forbid
    if h.get("light"):
        return "light-shadow" in forbid or ("glow" in forbid and _glow(h.get("value", "")))
    return ("light-shadow" in forbid or "glow" in forbid) and not allow_dark


def evaluate_assertion(a, samples, times, W, H, F, end=None):  # noqa: C901 (one branch per kind keeps the table readable)
    """`end`: the graphic's last second in composition time (handles.head + duration_s); the tail handle after it is
    material for the editor's dissolve, not part of the designed hold."""
    kind = a.get("kind", "?")
    sev = SEVERITY.get(str(a.get("severity", "block")), "block")
    check = f"assert-{kind}"
    last = len(samples) - 1
    tag = {"id": a["id"]} if a.get("id") else {}

    def fail(at, detail, severity=None):
        F.add(check, at, severity or sev, detail, **tag)

    def missing(sel, series):
        if series is None or all(not x for x in series):
            F.add("assert-selector-missing", 0, "block", f"{kind}: selector {sel!r} matches nothing", **tag)
            return True
        return False

    if kind in ("appearsBy", "landsOnCue"):
        s, ser = _series(samples, a, "selector", "element")
        if missing(s, ser):
            return
        t = _first(ser, times, W, H)
        if kind == "appearsBy":  # every match
            by = _num(a, "bySec", "by", default=0.0)
            n = _matches(ser)
            late = []
            for idx in range(n):
                ti = _first(ser, times, W, H, idx)
                if ti is None or ti > by + 1e-3:
                    late.append(f"{_who(s, ser, idx, n)} {'never becomes visible' if ti is None else f'first visible at {ti:.2f} s'}")
            if late:
                more = f" (and {len(late) - 3} more)" if len(late) > 3 else ""
                fail(by, f"{'; '.join(late[:3])}{more}, wanted by {by:g} s"
                         + (f" ({len(late)} of {n} matches)" if n > 1 else ""))
        else:  # the first match in document order (quote-first-word-on-cue: `.q span` is every word)
            at = _num(a, "at", "t")
            if at is None:
                fail(0, f"landsOnCue on {s} needs at (the cue time in seconds)", "review")
                return
            tol = _num(a, "toleranceSec", "tolerance_s", default=0.1)
            settle = a.get("event") == "settle"
            got = _settle(ser, times, W, H) if settle else t
            verb = "settles" if settle else "lands"
            if got is None or abs(got - at) > tol + 1e-3:
                fail(at, f"{s} {('never ' + verb.rstrip('s')) if got is None else f'{verb} at {got:.2f} s'}, "
                         f"cue at {at:g} s ± {tol:g}")
    elif kind == "before":
        sa, sera = _series(samples, a, "a")
        sb, serb = _series(samples, a, "b")
        if missing(sa, sera) or missing(sb, serb):
            return
        # every match of a before any match of b: a's last first-appearance against b's first one
        na, nb = _matches(sera), _matches(serb)
        ta_all = [_first(sera, times, W, H, i) for i in range(na)]
        tb_all = [(t, j) for j, t in enumerate(_first(serb, times, W, H, j) for j in range(nb)) if t is not None]
        tb, jb = min(tb_all) if tb_all else (None, None)
        never = [i for i, t in enumerate(ta_all) if t is None]
        b_at = f"{_who(sb, serb, jb, nb)} at {tb:.2f} s" if tb is not None else f"{sb} (never visible)"
        if never:
            fail(tb or 0, f"{_who(sa, sera, never[0], na)} never appears, so it is not before {b_at}")
        else:
            ta, ia = max((t, i) for i, t in enumerate(ta_all))
            if tb is not None and ta >= tb:
                fail(tb, f"{_who(sa, sera, ia, na)} first appears at {ta:.2f} s, not before {b_at}")
    elif kind == "staysInFrame":
        s, ser = _series(samples, a, "selector", "element")
        if missing(s, ser):
            return
        margin = _num(a, "marginPx")
        tol = 1.0 if margin is not None else _num(a, "tolerance_px", default=1.0)
        frame = [margin, margin, W - margin, H - margin] if margin is not None else [0, 0, W, H]
        where = f"within {margin:g} px of the edge" if margin is not None else "off the canvas"
        frame_s = "the safe frame" if margin is not None else "the canvas"

        def box(b):
            return ", ".join(f"{v:.0f}" for v in b)

        for idx in range(_matches(ser)):
            seen, shown, gone, at_last = False, [], False, None
            for k, ms in enumerate(ser):
                m = ms[idx] if ms and len(ms) > idx else None
                if not m or m.get("op", 0) < APPEAR:
                    continue
                b = text_box(m) if m.get("r") else m["b"]
                ok = inside(b, frame, tol)
                shown.append(k)
                if k == last:
                    at_last = (ok, b)
                if seen and not ok and not gone:
                    fail(times[k], f"{s}[{idx}] goes {where} at {times[k]:.2f} s: [{box(b)}]")
                    gone = True
                seen = seen or ok
            if gone:
                continue
            if not seen and len(shown) >= 2:
                m0 = ser[shown[0]][idx]
                fail(times[shown[0]], f"{s}[{idx}] {name(m0)} is visible in {len(shown)} samples "
                                      f"({times[shown[0]]:.2f}-{times[shown[-1]]:.2f} s) but never inside {frame_s}: "
                                      f"[{box(text_box(m0) if m0.get('r') else m0['b'])}]")
            elif at_last and not at_last[0]:
                fail(times[last], f"{s}[{idx}] {name(ser[last][idx])} is visible outside {frame_s} at the last "
                                  f"frame ({times[last]:.2f} s): [{box(at_last[1])}]")
    elif kind in ("keepsMoving", "finalHoldBreathes"):
        sc = _sel(a, "withinSelector", "selector", "element") or "@root"
        sig = [s["sig"].get(sc) for s in samples]
        if all(x is None for x in sig):
            F.add("assert-selector-missing", 0, "block", f"{kind}: scope {sc!r} matches nothing", **tag)
            return
        if kind == "keepsMoving":  # under every match of the scope
            mx = _num(a, "maxStaticSec", default=2.0)
            n = max((len((s.get("sigs") or {}).get(sc) or []) for s in samples), default=0)
            boxes = [smp["track"].get(sc) for smp in samples]   # withinSelector is tracked too: names its matches
            for idx in (range(n) if n > 1 else [None]):
                for t0, t1 in static_runs(samples, times, sc, idx):
                    if t1 - t0 > mx:
                        fail(t0, f"{_who(sc, boxes, idx, n)} holds still from {t0:.2f} s to {t1:.2f} s "
                                 f"({t1 - t0:.1f} s, max {mx:g} s)")
                        break
        else:
            if end is not None:  # the hold ends where the graphic does, before any tail handle
                last = max([k for k in range(len(samples)) if times[k] <= end + 1e-6] or [last])
            t_from = _num(a, "fromSec")
            if t_from is None:
                t_from = times[last] - _num(a, "last_s", default=1.0)
            ks = [k for k in range(last + 1) if times[k] >= t_from - 1e-6] or [last]
            span = times[last] - times[ks[0]]
            min_px, moved = _num(a, "minPx"), None
            if min_px is not None and sc != "@root":
                box = [smp["track"].get(sc) for smp in samples]
                b0, b1 = (box[ks[0]] or [None])[0], (box[last] or [None])[0]
                if b0 and b1:
                    moved = max(abs(x - y) for x, y in zip(b0["b"], b1["b"]))
            if moved is not None:
                if moved < min_px:
                    fail(times[ks[0]], f"{sc} moves {moved:.1f} px from {times[ks[0]]:.2f} s to the end (min {min_px:g}); "
                                       "the final hold should keep a slow drift")
                    return
            elif len({sig[k] for k in ks}) < 2:
                fail(times[ks[0]], f"{sc} is frozen for the last {span:.1f} s; the final hold should keep a slow drift")
                return
            mxp = _num(a, "maxPx", "max_move_px", default=40.0)
            over = sev if "maxPx" in a else "review"
            for m0 in samples[ks[0]]["roles"]:
                m1 = next((m for m in samples[last]["roles"] if m["i"] == m0["i"]), None)
                if visible(m0, W, H) and visible(m1, W, H):
                    d = math.dist(centre(text_box(m0)), centre(text_box(m1)))
                    if d > mxp:
                        fail(times[ks[0]], f"{name(m0)} moves {d:.0f} px during the final hold from {times[ks[0]]:.2f} s "
                                           f"(max {mxp:g}); a hold should barely move", over)
    elif kind == "reaches":
        s, ser = _series(samples, a, "selector", "element")
        if missing(s, ser):
            return
        by = _num(a, "bySec", "by", default=times[last])
        k = _at(times, by)
        tgt, value = a.get("target"), _num(a, "value")
        if tgt is None and value is not None:
            def shown(j):
                m = (ser[j] or [None])[0]
                return m.get("num") if m else None
            bad = next((j for j in range(k, len(samples)) if shown(j) is None or abs(shown(j) - value) > 1e-6), None)
            if bad is not None:
                fail(times[bad], f"{s} reads {shown(bad)} at {times[bad]:.2f} s; it should read {value:g} from {by:g} s on")
            return
        if not (isinstance(tgt, str) or (isinstance(tgt, list) and len(tgt) == 2)):
            fail(0, f"reaches on {s} needs a target (a selector or [x, y]) or a value", "review")
            return
        tser = None
        if isinstance(tgt, str):
            _, tser = _series(samples, a, "target")
            if missing(tgt, tser):
                return
        tol = _num(a, "tolerancePx", "tolerance_px", default=12.0)

        def dist(j):
            m = (ser[j] or [None])[0]
            if not m or (tser is not None and not tser[j]):
                return None
            goal = centre(tser[j][0]["b"]) if tser is not None else tuple(tgt)
            return math.dist(centre(m["b"]), goal)

        d = dist(k)
        if d is None or d > tol:
            later = next((times[j] for j in range(k, len(samples)) if (dist(j) or 1e9) <= tol), None)
            fail(by, f"at {by:g} s {s} is {d if d is None else round(d)} px from {tgt} (tolerance {tol:g})"
                     + (f"; it arrives at {later:.2f} s" if later else "; it never arrives"))
            return
        off = next((j for j in range(k, len(samples)) if (dist(j) if dist(j) is not None else 1e9) > tol), None)
        if off is not None:
            dd = dist(off)
            fail(times[off], f"{s} reaches {tgt} by {by:g} s but is {'gone' if dd is None else f'{dd:.0f} px off'} at "
                             f"{times[off]:.2f} s (tolerance {tol:g})")
    elif kind == "labelTrailsTip":
        st, tser = _series(samples, a, "tip")
        sl = a.get("labels") or '[data-role="label"]'
        lser = [smp["track"].get(sl) for smp in samples]
        if missing(st, tser) or missing(sl, lser):
            return
        sa = a.get("anchors")
        aser = [smp["track"].get(sa) for smp in samples] if sa else None
        if sa and missing(sa, aser):
            return
        radius = _num(a, "radius_px", default=80.0)
        min_lag, max_lag = _num(a, "minLagSec", default=0.0), _num(a, "maxLagSec", "max_lag_s", default=1.2)
        for idx in range(max(len(x or []) for x in lser)):
            t_show = _first(lser, times, W, H, idx)
            if t_show is None:
                continue
            t_reach = None
            for k in range(len(samples)):
                tip = (tser[k] or [None])[0]
                anc = (aser[k] if aser else lser[k]) or []
                if tip and len(anc) > idx and math.dist(centre(tip["b"]), centre(anc[idx]["b"])) <= radius:
                    t_reach = times[k]
                    break
            lab = name(next(ms[idx] for ms in lser if ms and len(ms) > idx))
            if t_reach is None:
                fail(t_show, f"{lab} is shown but the tip never comes within {radius:g} px of it")
            elif t_reach <= times[0] + 1e-6:
                continue  # the tip starts on this anchor
            elif t_show < t_reach + min_lag - 0.05:
                fail(t_show, f"{lab} appears at {t_show:.2f} s, {t_reach + min_lag - t_show:.2f} s before it should "
                             f"(the tip comes within {radius:g} px at {t_reach:.2f} s; min lag {min_lag:g} s)")
            elif t_show - t_reach > max_lag:
                fail(t_show, f"{lab} appears {t_show - t_reach:.2f} s after the tip passes (max {max_lag:g} s)")
    elif kind in ("noOvershoot", "monotonic"):
        s, ser = _series(samples, a, "selector", "element")
        if missing(s, ser):
            return
        pts = [(times[k], ms[0]) for k, ms in enumerate(ser) if ms and ms[0].get("op", 0) >= 0.01]
        nums = [(t, m["num"]) for t, m in pts if m.get("num") is not None]
        smax = _num(a, "scaleMax")
        if kind == "monotonic":
            if not nums:
                fail(0, f"{s} shows no number to check")
                return
            direction = a.get("direction", "up")
            if direction == "auto":
                step = next((v1 - v0 for (_, v0), (_, v1) in zip(nums, nums[1:]) if v1 != v0), 0)
                direction = "down" if step < 0 else "up"
            down = direction == "down"
            for (t0, v0), (t1, v1) in zip(nums, nums[1:]):
                if (v1 > v0) if down else (v1 < v0):
                    fail(t1, f"{s} goes {'up' if down else 'down'} from {v0:g} to {v1:g} at {t1:.2f} s")
                    break
        elif nums:
            goal = _num(a, "value", "target", default=nums[-1][1])
            tol = _num(a, "tolerance", default=0.0)
            rising = goal >= nums[0][1]
            worst = max(nums, key=lambda x: x[1]) if rising else min(nums, key=lambda x: x[1])
            if (worst[1] > goal + tol) if rising else (worst[1] < goal - tol):
                fail(worst[0], f"{s} reaches {worst[1]:g} at {worst[0]:.2f} s, past its final value {goal:g}")
            fin = next((m.get("fpx") for _, m in reversed(pts) if m.get("fpx")), None)
            if smax is not None and fin:
                t_big, big = max(((t, m.get("fpx", 0)) for t, m in pts), key=lambda x: x[1])
                if big > smax * fin + 0.5:
                    fail(t_big, f"{s} renders at {big:.0f} px at {t_big:.2f} s, over {smax:g} x its final {fin:.0f} px")
        elif len(pts) >= 2:
            (c0, c1) = centre(pts[0][1]["b"]), centre(pts[-1][1]["b"])
            ux, uy = c1[0] - c0[0], c1[1] - c0[1]
            n = math.hypot(ux, uy)
            w1 = pts[-1][1]["b"][2] - pts[-1][1]["b"][0]
            grow_max = smax if smax is not None else 1 + _num(a, "tolerance", default=0.03)
            for t, m in pts:
                c = centre(m["b"])
                past = ((c[0] - c1[0]) * ux + (c[1] - c1[1]) * uy) / n if n > 1 else 0
                grow = (m["b"][2] - m["b"][0]) / w1 if w1 > 0 else 1
                if past > _num(a, "tolerance_px", default=3.0) or grow > grow_max:
                    fail(t, f"{s} overshoots its landing at {t:.2f} s ({past:.0f} px past, {100 * (grow - 1):+.0f} % size); "
                            "use a sharp ease without back or elastic")
                    break
    elif kind in ("minTextPx", "maxTextPct", "noHalo"):
        need = {"minTextPx": "px", "maxTextPct": "pct"}.get(kind)
        if need and _num(a, need) is None:
            fail(0, f"{kind} needs {need} as a number", "review")
            return
        s, ser = _role_or_sel(samples, a)
        if (ser is None or all(not x for x in ser)) and not (a.get("selector") or a.get("element")):
            # a size or halo rule on roles is not an existence rule: a chapter card with no eyebrow has nothing to
            # measure (b12 practice brief, 2026-10-21); an explicit selector that matches nothing still blocks
            F.add(check, 0, "info", f"{kind}: no text with role {s} in this piece; nothing to measure", **tag)
            return
        if missing(s, ser):
            return
        px, pct = _num(a, "px"), _num(a, "pct")
        by_font = a.get("measure") == "font-size"
        forbid = tuple(a.get("forbid") or HALO_FORBID)
        allow_dark = bool(a.get("allowDarkShadow"))
        for k, ms in enumerate(ser):
            bad = None
            for m in ms or []:
                if not visible(m, W, H) or not m.get("text"):
                    continue
                if kind == "minTextPx" and m.get("fpx", 1e9) < px - 0.5:
                    bad = f"{name(m)} renders at {m['fpx']:.0f} px, under {px:g} px"
                elif kind == "maxTextPct":
                    v = 100 * (m.get("fpx", 0) if by_font else m.get("ink", 0)) / H
                    if v > pct:
                        bad = f"{name(m)} {'font size is' if by_font else 'glyphs are'} {v:.1f} % of frame height, over {pct:g} %"
                elif kind == "noHalo":
                    hit = next((h for h in m.get("halo") or [] if halo_breaks(h, forbid, allow_dark)), None)
                    if hit:
                        bad = f"{name(m)} has {hit['kind']} {hit['value']}"
                if bad:
                    break
            if bad:
                fail(times[k], bad)
                break
    else:
        F.add(check, 0, "review", f"assertion kind {kind!r} is not checked by probe.py v1; verify it by eye or add "
                                  "its predicate here", **tag)


# ---------------------------------------------------------------- entry points

def probe(project, spec=None, tokens=None, out=None, step: float = 0.2) -> dict:
    project = Path(project).resolve()
    spec_d, spec_path = load_spec(project, spec)
    tok, tok_path = load_tokens(tokens, spec_d)
    W, H = canvas_size(project / "index.html", spec_d)
    # a raw card can hold off entries and patches (no kind) that only mmg.py's merge understands: skip them here
    asserts = [a for a in spec_d.get("assertions") or [] if a.get("kind") and not a.get("off")]
    track, scopes, extra = plan_assertions(asserts)
    raw = measure(project, W, H, step, track, scopes, extra, seam=loop_cfg(spec_d), reading=True)
    samples = raw.get("samples") or []
    times = [s["t"] for s in samples]
    F = Flags()
    check_page(raw, F)
    reading = check_reading(raw.get("reading", []), F)
    # "not_checked": a canvas page that exposes no TEXTS(t) and has no DOM text. Its words were never timed, which is
    # not a pass; the status and an info flag say so without blocking the pages built before TEXTS existed.
    reading_source = raw.get("reading_source", "dom")
    if reading_source == "not_checked":
        F.add("text-reading-not-checked", 0, "info", "the canvas page lists no words (no window.TEXTS(t), no DOM text): "
                                                    "how long its printed words stay readable was not checked")
    hit_sound = check_hit_sound(project, raw, F)
    if samples:
        check_frame0(raw, samples, W, H, spec_d, F)
        check_determinism(raw, F)
        check_seam(raw, spec_d, F)
        check_text(samples, times, W, H, tok, spec_d, F)
        check_lines(samples, times, W, H, F)
        check_halo(samples, times, W, H, tok, F)
        check_static(samples, times, F)
        dur = spec_d.get("duration_s")
        end = (float(((spec_d.get("handles") or {}).get("head")) or 0) + float(dur)) if isinstance(dur, (int, float)) else None
        for a in asserts:
            evaluate_assertion(a, samples, times, W, H, F, end)
    order = {"block": 0, "review": 1, "info": 2}
    flags = sorted(F.items, key=lambda f: (order.get(f["severity"], 3), f["at"], f["check"]))
    report = {"schema": SCHEMA, "project": str(project), "spec": spec_path, "tokens": tok_path, "pack": tok.get("style"),
              "canvas": {"w": W, "h": H, "fps": raw.get("fps"), "duration_s": raw.get("duration")},
              "samples": len(samples), "step_s": step, "chrome": raw.get("chrome"), "reading": reading,
              "reading_check": {"status": "not_checked" if reading_source == "not_checked" else "checked",
                                "source": reading_source},
              "hit_sound": hit_sound,
              "determinism": {"ran": bool(raw.get("determinism")), "orders": sorted(raw.get("determinism") or {}),
                              "times": len(next(iter((raw.get("determinism") or {}).values()), {}))},
              "counts": {s: sum(f["severity"] == s for f in flags) for s in ("block", "review", "info")},
              "flags": flags}
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(report, indent=1))
    return report


def print_report(rep, out):
    for f in rep["flags"]:
        if f["severity"] != "info":
            print(f'{f["severity"].upper():6s} {f["check"]:22s} {f["at"]:6.2f}s  {f["detail"]}')
    c = rep["counts"]
    print(f'{"FAIL" if c["block"] else "PASS"}: {rep["samples"]} samples, {c["block"]} block, {c["review"]} review, '
          f'{c["info"]} info -> {out}')


# ---------------------------------------------------------------- self-test

def _fixture(d: Path, dirty: bool):
    """A tiny route-style piece. Clean: everything inside the rules, the drawn route beside its labels, and a label a
    clipping container hides over the odometer (measured as not on screen). Dirty: a label
    on a label, a title 9 % over the vlog limit, a white halo, an overshooting counter, a label ahead of the tip, a
    frozen tail, the route through a label and a label that never comes on screen."""
    sys.path.insert(0, str(PLUGIN))
    from tools.motion.runtime.project import make

    T = 5.0
    title_px = 144 if dirty else 72      # 144 px Newsreader "Trip Days" = 13.1 % glyph height, 9 % over 12 %
    halo = "text-shadow: 0 0 18px rgba(255,250,240,.9), 0 0 6px rgba(255,250,240,.9);" if dirty else ""
    css = f"""
#bg {{ position: absolute; inset: 0; background: #ECE5D8; transform-origin: 50% 50%; }}
#bg i {{ position: absolute; left: 0; right: 0; height: 2px; background: #CFC6B4; }}
#road {{ position: absolute; left: 300px; top: 559px; width: 1200px; height: 2px; background: #2B2620; }}
.pin {{ position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; border-radius: 50%; border: 3px solid #2B2620; }}
#tip {{ position: absolute; left: 289px; top: 549px; width: 22px; height: 22px; border-radius: 50%; background: #2B2620; }}
.lbl {{ position: absolute; white-space: nowrap; font: 500 44px/1 "Newsreader"; color: #2B2620; transform: translate(-50%, 0); }}
#l1 {{ opacity: 0; }}
#l0 {{ {halo} }}
#ttl {{ position: absolute; left: 120px; bottom: 150px; color: #2B2620; }}
#ttl .t {{ font: 450 {title_px}px/1.05 "Newsreader"; }}
#ttl .m {{ font: 500 28px/1 "Inter"; letter-spacing: .18em; text-transform: uppercase; margin-top: 18px; }}
#odo {{ position: absolute; right: 140px; top: 120px; text-align: right; color: #2B2620; }}
#odo .n {{ font: 600 64px/1 "Inter"; font-variant-numeric: tabular-nums; }}
#odo .u {{ font: 500 26px/1 "Inter"; letter-spacing: .18em; margin-top: 12px; }}
#cr {{ position: absolute; right: 120px; bottom: 70px; font: 400 20px/1 "Inter"; color: #5A5248; }}
"""
    lines = "".join(f'<i style="top:{y}px"></i>' for y in range(90, 1080, 180))
    extra = '<div class="lbl" id="l2" data-role="label" style="left:420px;top:612px">Palm Springs</div>' if dirty else ""
    if not dirty:  # a label wholly cut away by a clipping container, right over the odometer: no flag (it can't be seen)
        extra += ('<div id="clipbox" style="position:absolute;left:1500px;top:0;width:400px;height:60px;overflow:hidden">'
                  '<div class="lbl" id="lclip" data-role="label" style="left:200px;top:130px">Hidden Valley</div></div>')
    # a route drawn as an SVG path (text-over-line): beside the labels in both; dirty turns down through "Joshua Tree"
    # and holds a label left off the canvas the whole time (staysInFrame: visible but never inside)
    route = "M300 560 L1500 560" + (" L1500 720" if dirty else "")
    svg = (f'<svg id="rt" width="1920" height="1080" viewBox="0 0 1920 1080" style="position:absolute;left:0;top:0">'
           f'<path id="route" data-geometry="route" d="{route}" fill="none" stroke="#2B2620" stroke-width="3"/></svg>')
    if dirty:
        extra += '<div class="lbl" id="l3" data-role="label" style="left:2300px;top:300px">Offstage</div>'
        # seek-order dependent: a counter that adds one on every update (nondeterministic-seek)
        extra += '<div id="tick" style="position:absolute;left:24px;top:24px;font:500 18px/1 Inter;color:#2B2620"></div>'
    body = (f'<div id="bg">{lines}</div><div id="road"></div>{svg}'
            '<div class="pin" id="p0" style="left:300px;top:560px"></div><div class="pin" id="p1" style="left:1500px;top:560px"></div>'
            '<div id="tip"></div>'
            '<div class="lbl" id="l0" data-role="label" style="left:300px;top:600px">Santa Monica</div>'
            f'<div class="lbl" id="l1" data-role="label" style="left:1500px;top:600px">Joshua Tree</div>{extra}'
            f'<div id="ttl"><div class="t" data-role="title">{"Trip Days" if dirty else "The drive out"}</div>'
            '<div class="m" data-role="sub">Day one</div></div>'
            '<div id="odo"><div class="n" data-role="number">0</div><div class="u" data-role="sub">MILES</div></div>'
            '<div id="cr" data-role="credit">Route © OpenStreetMap contributors</div>')
    if dirty:
        script = """
const odo = document.querySelector("#odo .n"), C = { v: 0 };
tl.from("#ttl .t, #ttl .m", { opacity: 0, y: 10, duration: 0.3, ease: "power2.out" }, 0.1);
tl.to("#tip", { x: 1200, duration: 1.6, ease: "power2.inOut" }, 0.2);
tl.to(C, { v: 144, duration: 1.4, ease: "back.out(2.5)", onUpdate: () => { odo.textContent = Math.round(C.v); } }, 0.2);
tl.to("#l1", { opacity: 1, duration: 0.2 }, 0.4);
let ticks = 0;
tl.to({}, { duration: 2.0, onUpdate: () => { document.querySelector("#tick").textContent = ++ticks; } }, 0);  // ends early: the frozen tail stays frozen
"""
    else:
        script = """
const odo = document.querySelector("#odo .n"), C = { v: 0 };
tl.from("#ttl .t, #ttl .m", { opacity: 0, y: 10, duration: 0.4, ease: "power2.out" }, 0.1);
tl.to("#tip", { x: 1200, duration: 2.5, ease: "power2.inOut" }, 0.3);
tl.to(C, { v: 144, duration: 2.3, ease: "power2.out", onUpdate: () => { odo.textContent = Math.round(C.v); } }, 0.2);
tl.to("#l1", { opacity: 1, duration: 0.3, ease: "power2.out" }, 2.85);
tl.to("#bg", { scale: 1.015, duration: T - 2.8, ease: "none" }, 2.8);
"""
    make(d, body, script, T, css=css, fonts=("Inter", "Newsreader"))
    by = 2.0 if dirty else 2.9
    return {"id": d.name, "style": {"pack": "vlog-family-v1-16x9"}, "placement": {"kind": "full-frame"},
            "canvas": {"aspect": "16:9", "w": 1920, "h": 1080, "fps": 30}, "duration_s": T,
            # the motion-spec.v1 schema's field names, as mmg.py writes them; a few older probe names (by, element,
            # tolerance_px, role, last_s) stay in to keep their aliases tested
            "assertions": [
                {"kind": "appearsBy", "selector": "#ttl .t", "bySec": 0.6, "severity": "error"},
                {"kind": "staysInFrame", "selector": "[data-role]"},
                {"kind": "keepsMoving", "maxStaticSec": 2},
                {"kind": "reaches", "selector": "#tip", "target": "#p1", "bySec": by, "tolerancePx": 6},
                {"kind": "reaches", "element": "#tip", "target": "#p1", "by": by, "tolerance_px": 6},
                {"kind": "labelTrailsTip", "tip": "#tip", "labels": "#l0, #l1", "anchors": "#p0, #p1",
                 "minLagSec": 0, "maxLagSec": 1.2},
                {"kind": "noOvershoot", "selector": "#odo .n", "value": 144, "scaleMax": 1.05},
                {"kind": "monotonic", "selector": "#odo .n", "direction": "auto"},
                {"kind": "noOvershoot", "selector": "#tip"},
                {"kind": "finalHoldBreathes", "last_s": 1.0},
                {"kind": "minTextPx", "roles": ["label"], "px": 40},
                {"kind": "maxTextPct", "role": "title", "pct": 12},
                {"kind": "noHalo", "roles": ["label", "number"], "severity": "error"},
            ] + ([{"kind": "appearsBy", "selector": "#l1", "bySec": 0.1, "severity": "warn"},
                  # every match, not the first: #l0 is on at 0 s, #l1 only from 0.5 s; #tip moves, #cr never does
                  {"id": "appears-every", "kind": "appearsBy", "selector": "#l0, #l1", "bySec": 0.1, "severity": "warn"},
                  {"id": "before-every", "kind": "before", "a": "#l0, #l1", "b": "#ttl .m"},
                  {"id": "moving-every", "kind": "keepsMoving", "withinSelector": "#tip, #cr", "maxStaticSec": 4}]
                 if dirty else
                 [{"kind": "landsOnCue", "selector": "#l1", "at": 3.15, "toleranceSec": 0.1, "event": "settle"},
                  {"kind": "finalHoldBreathes", "withinSelector": "#bg", "fromSec": 3.0, "minPx": 0.5, "maxPx": 24},
                  {"kind": "appearsBy", "selector": "#l0, #ttl .t", "bySec": 0.6},
                  {"kind": "before", "a": "#l0, #ttl .t", "b": "#l1"},
                  {"kind": "keepsMoving", "withinSelector": "#tip, #bg", "maxStaticSec": 3}])}


def _stays_cases() -> list:
    """staysInFrame on measured boxes, no Chrome: (name, boxes and opacities per sample, marginPx, should fail)."""
    IN, OUT, EDGE = [100, 100, 300, 160], [2000, 100, 2200, 160], [20, 100, 220, 160]
    cases = [("inside throughout", [(IN, 1)] * 4, None, False),
             ("inside, then off the canvas", [(IN, 1), (IN, 1), (OUT, 1), (OUT, 1)], None, True),
             ("visible but never inside", [(OUT, 1)] * 4, None, True),
             ("shown only at the last frame, outside", [(OUT, 0), (OUT, 0), (OUT, 0), (OUT, 1)], None, True),
             ("one outside sample mid-way (a seam)", [(OUT, 0), (OUT, 1), (OUT, 0), (OUT, 0)], None, False),
             ("outside but never visible", [(OUT, 0)] * 4, None, False),
             ("inside the canvas but never inside the 54 px margin", [(EDGE, 1)] * 4, 54, True),
             ("off the canvas while faded out, then inside", [(OUT, 0), (OUT, 0.3), (IN, 1), (IN, 1)], None, False)]
    problems = []
    for label, seq, margin, should_fail in cases:
        a = {"kind": "staysInFrame", "selector": ".x", **({"marginPx": margin} if margin is not None else {})}
        samples = [{"track": {".x": [{"i": 0, "op": op, "b": b}]}, "roles": [], "sig": {}} for b, op in seq]
        F = Flags()
        evaluate_assertion(a, samples, [0.0, 0.2, 0.4, 0.6], 1920, 1080, F)
        got = [f for f in F.items if f["check"] == "assert-staysInFrame"]
        if bool(got) != should_fail:
            problems.append(f"staysInFrame {label}: should {'fail' if should_fail else 'pass'}, got "
                            f"{[f['detail'] for f in got] or 'no flag'}")
    return problems


def _loop_self_test() -> list:
    """Loop seam fixtures (2026-10-22): a sine drift whose period is the loop (clean), a 1.3 s period in a 4 s loop
    (loop-seam-jump), out with power2.out and back with power2.in (loop-seam-velocity)."""
    from tools.motion.runtime.project import make
    body = '<div id="dot" style="position:absolute;left:900px;top:500px;width:80px;height:80px;background:#222"></div>'
    cases = {
        "good": ('const P = { p: 0 }; tl.to(P, { p: 1, duration: T, ease: "none", onUpdate: () => '
                 '{ document.querySelector("#dot").style.transform = `translateX(${100 * Math.sin(2 * Math.PI * P.p)}px)`; } }, 0);'
                 ' tl.to("#dot", { opacity: 0.6, duration: 1, ease: "sine.inOut", yoyo: true, repeat: 3 }, 0);', set()),
        "jump": ('tl.to("#dot", { x: 120, duration: 1.3, ease: "sine.inOut", yoyo: true, repeat: 1 }, 0);'
                 ' tl.to("#dot", { x: 120, duration: 1.4, ease: "sine.inOut" }, 2.6);', {"loop-seam-jump"}),
        "velocity": ('tl.to("#dot", { x: 300, duration: 2, ease: "power2.out" }, 0);'
                     ' tl.to("#dot", { x: 0, duration: 2, ease: "power2.in" }, 2);', {"loop-seam-velocity"}),
    }
    problems = []
    with tempfile.TemporaryDirectory(prefix="motion-loop-") as td:
        for name, (script, want) in cases.items():
            d = Path(td) / name
            make(d, body, script, 4.0)
            spec = {"id": name, "duration_s": 4.0, "canvas": {"fps": 30}, "loop": {"length_s": 4.0, "kind": "ambient"},
                    "placement": {"kind": "full-frame"}}
            rep = probe(d, spec=spec, step=1.0)
            got = {f["check"] for f in rep["flags"] if f["check"].startswith("loop-") and f["severity"] == "block"}
            if got != want:
                problems.append(f"loop fixture {name}: expected {sorted(want) or 'no loop flags'}, got {sorted(got)} "
                                f"({[f['detail'] for f in rep['flags'] if f['check'].startswith('loop-')]})")
    return problems


def self_test() -> int:
    try:
        chromes()
        node_path()
    except ProbeError as e:  # no Chrome or puppeteer-core here (a cloud session): a skip, not a pass or a failure
        print(json.dumps({"skipped": True, "reason": f"probe self-test needs Chrome and puppeteer-core: {e}"}))
        return 0
    tokens = _styles_dir() / "vlog-family-v1-16x9" / "tokens.json"
    problems = []
    with tempfile.TemporaryDirectory(prefix="motion-probe-") as td:
        reps = {}
        for dirty in (False, True):
            d = Path(td) / ("dirty" if dirty else "clean")
            spec = _fixture(d, dirty)
            reps[dirty] = probe(d, spec=spec, tokens=tokens if tokens.exists() else None, out=d / "probe-flags.json")
        clean, dirty = reps[False], reps[True]
        loud = [f for f in clean["flags"] if f["severity"] != "info"]
        if loud:
            problems.append("clean fixture raised: " + "; ".join(f'{f["check"]} ({f["detail"]})' for f in loud))
        got = {(f["check"], f["severity"]) for f in dirty["flags"]}
        want = {("text-overlap", "block"), ("text-too-big", "block"), ("label-halo", "block"),
                ("assert-maxTextPct", "block"), ("assert-noHalo", "block"), ("assert-noOvershoot", "block"),
                ("assert-monotonic", "block"), ("assert-labelTrailsTip", "block"), ("assert-keepsMoving", "block"),
                ("assert-finalHoldBreathes", "block"), ("static-stretch", "review"),
                ("assert-appearsBy", "review"),   # a schema "warn" entry reports as review
                ("text-over-line", "block"), ("assert-staysInFrame", "block"), ("assert-before", "block"),
                ("nondeterministic-seek", "block")}
        for w in sorted(want - got):
            problems.append(f"dirty fixture missed {w[0]} ({w[1]})")
        never = {"frame0-empty", "safe-zone", "fonts-unloaded", "page-error", "asset-missing", "assert-reaches",
                 "assert-minTextPx", "assert-selector-missing", "text-too-small"}
        if ("assert-appearsBy", "block") in got:
            problems.append("dirty fixture: the title's appearsBy (it appears by 0.6 s) blocked")
        # every match of a many-element selector, not its first (mmg.py's L1 hands these to the probe)
        ids = {f.get("id"): f for f in dirty["flags"] if f.get("id")}
        for fid, sev, needle in (("appears-every", "review", "Joshua Tree"), ("before-every", "block", "Joshua Tree"),
                                 ("moving-every", "block", "#cr[1]")):
            f = ids.get(fid)
            if not f or f["severity"] != sev or needle not in f["detail"]:
                problems.append(f"dirty fixture: {fid} should be {sev} naming {needle!r}, got {f and f['detail']}")
        # text-over-line: the route turns down through "Joshua Tree" (#l1) and runs beside "Santa Monica" (#l0)
        tol = [f for f in dirty["flags"] if f["check"] == "text-over-line"]
        if any("l1" not in (f.get("elements") or []) for f in tol):
            problems.append("dirty fixture: text-over-line flagged a label the route only runs beside: "
                            + "; ".join(f["detail"] for f in tol))
        # staysInFrame: only the label left off the canvas the whole time ("Offstage", #l3)
        sif = [f for f in dirty["flags"] if f["check"] == "assert-staysInFrame"]
        if any("Offstage" not in f["detail"] or "never inside" not in f["detail"] for f in sif):
            problems.append("dirty fixture: staysInFrame flagged more than the off-canvas label: "
                            + "; ".join(f["detail"] for f in sif))
        problems += _stays_cases()
        # the halo rule on its own: strokes and light shadows break it; a dark shadow only without allowDarkShadow
        dark = {"kind": "text-shadow", "value": "rgba(0, 0, 0, 0.5) 0px 2px 6px", "light": False}
        light = {"kind": "text-shadow", "value": "rgba(255, 250, 240, 0.9) 0px 0px 18px", "light": True}
        stroke = {"kind": "text-stroke", "value": "2px rgb(255, 255, 255)", "light": True}
        for h, forbid, allow, want_break in ((dark, HALO_FORBID, True, False), (dark, HALO_FORBID, False, True),
                                             (light, HALO_FORBID, True, True), (stroke, ("svg-stroke",), False, False),
                                             (stroke, HALO_FORBID, True, True), (light, ("glow",), False, True)):
            if halo_breaks(h, forbid, allow) != want_break:
                problems.append(f"halo rule: {h['kind']} {h['value']} with forbid {forbid}, allowDarkShadow {allow} "
                                f"should {'break' if want_break else 'pass'}")
        for f in dirty["flags"]:
            if f["check"] in never and f["severity"] != "info":
                problems.append(f'dirty fixture raised unexpected {f["check"]}: {f["detail"]}')
        big = [f for f in dirty["flags"] if f["check"] == "text-too-big"]
        if big and not 12.5 <= big[0]["value"] <= 13.8:
            problems.append(f'title should measure about 13.1 % (9 % over 12 %), got {big[0]["value"]} %')
        halo = [f for f in dirty["flags"] if f["check"] == "label-halo"]
        if halo and "light halo" not in halo[0]["detail"]:
            problems.append(f'halo flag should name a light halo: {halo[0]["detail"]}')
        print(f'clean: {clean["counts"]}  dirty: {dirty["counts"]}  ({clean["samples"]} + {dirty["samples"]} samples, '
              f'{clean["chrome"]})')
        for f in dirty["flags"]:
            print(f'  dirty {f["severity"]:6s} {f["check"]:24s} {f["at"]:5.2f}s  {f["detail"][:110]}')
        no_fix = [f["check"] for f in clean["flags"] + dirty["flags"] if not f.get("fix")]
        if no_fix:
            problems.append(f"flags without a fix line: {sorted(set(no_fix))}")
    problems += _loop_self_test()
    if problems:
        print("SELF-TEST FAIL")
        for p in problems:
            print("  " + p)
        return 1
    print("SELF-TEST PASS")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?", type=Path, help="HyperFrames project folder (holds index.html)")
    ap.add_argument("--spec", type=Path, help="motion-spec.v1 JSON (default: spec.resolved.json or spec.json in the project, else ../spec.json)")
    ap.add_argument("--tokens", type=Path, help="style pack tokens.json (default: the spec's style.pack)")
    ap.add_argument("--out", type=Path, help="flags JSON (default: PROJECT/probe-flags.json)")
    ap.add_argument("--step", type=float, default=0.2, help="seconds between samples (default 0.2)")
    ap.add_argument("--self-test", action="store_true", help="build two fixtures and check the flags")
    a = ap.parse_args()
    if a.self_test:
        sys.exit(self_test())
    if not a.project:
        ap.error("PROJECT_DIR is required (or --self-test)")
    out = a.out or a.project / "probe-flags.json"
    try:
        rep = probe(a.project, spec=a.spec, tokens=a.tokens, out=out, step=a.step)
    except ProbeError as e:
        sys.exit(f"probe failed: {e}")
    print_report(rep, out)
    sys.exit(1 if rep["counts"]["block"] else 0)


if __name__ == "__main__":
    main()
