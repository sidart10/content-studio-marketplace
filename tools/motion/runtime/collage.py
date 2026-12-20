"""Collage v0 (9:16) Short builder: one HyperFrames composition from a scenes spec, timed by the narration's words.

The grammar and every move come from the Rituraj Das clock-beat recipe (styles/collage-v0-9x16/DESIGN.md), read through
lib/motion/recipe.py: cut-outs enter already moving with a blur, small words type on and slide toward their keyword,
big words type on and rise, reflow and pull-back ease the objects, the binary glint scans a cut-out, the dashed ring
draws on like a comet, and every beat ends with a dip and a rise into the hard cut. Type is the voice-over: each word
appears when it is spoken (align_master.py word times), so the composition needs no captions.

  python3 tools/motion/runtime/collage.py <scenes.json> <out-dir> [--render] [--stills 1.0,5.2] [--audio <wav>]

scenes.json:
  {"recipe": path, "words": master-words.json, "look": "A", "tail_s": 0.6,
   "beats": [{"id": "B1", "items": [...]} or {"id": "B2", "parts": [{"items": [...]}, {"at": "plan", "items": [...]}]}]}
  paths relative to the scenes file; a part after the first starts with a hard cut just before its `at` word
Beat times come from the words file's lines (B1 starts at 0, each beat ends where the next starts).
A cue ("at") is seconds after the beat's cut (a number) or a spoken word in the beat: "summer", "summer#2" (second
time it is said), "summer+0.2" (offset in seconds).
Items (positions in 1080x1920 px; x defaults to the centre):
  cutout  src, id, x, y (centre), w, at, enter ("left"|"right"|"none"), z, glint (cue), ring ({at, rx, ry, dy}),
          moves [{at, dx, dy, s, r, o, grey, dur, ease}]  (cumulative; s multiplies, r in degrees, o and grey set),
          bob {amp, period, phase, rot, flicker} (a satellite that floats; flicker for fire), flip (mirror),
          o0 (starting opacity: 0 and a move to o 1 fades it in)
  swarm   src, srcs [several] or texts [words], n, from [x,y] or froms [[x,y]...], targets [[x,y]...] (assemble a shape),, to [x,y], spread [dx,dy], at, until, size [min,max], dur, spin, arc, ease, z
  shock   x, y, at, r0, r1, dur, width, count, gap      (white shockwave rings)
  shake   at, amp, dur                                   (the beat's objects jolt on an impact)
  count   to, from, at, until, top, cell, x              (a pixel-block counter)
  jar     x, y (base), w, h, at, drop, z                 (a glass bell jar drops over an object)
  field   x, y, w, h, pitch, at, fade                    (a disc of tiny Go stones that greys out at `fade`)
  balance x, y (pivot), w, post, at, tip, left/right [{src, w, dx, dy, r}]  (a scale that tips)
  track   x0, y0, x1, y1, at, dur, gauge                 (a railway track that draws itself)
  tag     text, x, y, at, size                           (a small name tag: who is in the picture)
  small   text, top, from ("left"|"right"), x, size     (each word types on when spoken)
  big     text, top, x, size, at, say                   (types on at `at`, else when `say` or its first word is spoken)
  blocks  text (digits and % ? , . - /), top, cell, at
  bars    values, labels, base, cell, per, at [cue per bar]
  sentence words, top, at (first word lights), step, all (cue: every word lights)
  snow    at, count
  arrow   x0, y0, x1, y1, at, dur
  bubble  x, y, w, at, lines
  source  srcs [paths], label, at                        (credit chip, top centre)
  pullback at, s                                         (the beat's objects shrink together; type stays)
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

LIB = (plugin_root() / "lib")
sys.path.insert(0, str(LIB))
from tools.motion.runtime import project, recipe, render  # noqa: E402

W, H = 1080, 1920
LOOKS = {"A": {"plate": ("#A9C0FF", "#5B8CFF", "#2346B8"), "vignette": "rgba(10,20,70,.55)", "grain": 0.16,
               "ink": "#0B0D12", "block": ("#0B0D12", "#1D2A66", "#F4F7FF"), "ring": "#FFFFFF", "glint": "#FFFFFF",
               "chip": "rgba(11,13,18,.78)", "dim": "#1D2A66"}}
CUT = 0.10          # his clock lands 0.10 s into the recipe's window
SCREEN = H / 1936   # his frame was 1936 tall

GLYPHS = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "%": ["11000", "11001", "00010", "00100", "01000", "10011", "00011"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
    ",": ["00000", "00000", "00000", "00000", "00110", "00100", "01000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10011", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "@": ["01110", "01110", "00100", "11111", "00100", "01010", "10001"],   # a tiny person
    " ": ["000"] * 7,
}


def _rnd(uid, j, q) -> float:
    """Repeatable pseudo-random number in [0, 1) for particle j of item uid."""
    import hashlib
    return int(hashlib.md5(f"{uid}:{j}:{q}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


class Timing:
    """Beat windows and spoken-word times from align_master.py output."""

    def __init__(self, words_path: Path, ids, tail: float):
        d = json.loads(Path(words_path).read_text())
        lines = {l["n"]: l for l in d["lines"]}
        self.words = {i: [w for w in d["words"] if w["line"] == i] for i in ids}
        starts = [0.0] + [lines[i]["start"] for i in ids[1:]]
        end = max(d["duration_s"], lines[ids[-1]]["end"]) + tail
        self.beats = {i: (round(s, 3), round(e, 3)) for i, s, e in zip(ids, starts, starts[1:] + [end])}
        self.duration = round(end, 3)

    def cue(self, bid, at, default=None, t0=None):
        """Numbers count from t0 (the scene's cut; the beat's by default); words are looked up in the whole beat."""
        t0 = self.beats[bid][0] if t0 is None else t0
        if at is None:
            at = default if default is not None else 0.0
        if isinstance(at, (int, float)):
            return round(t0 + at, 3)
        m = re.fullmatch(r"(.+?)(?:#(\d+))?([+-][\d.]+)?", str(at).strip())
        word, nth, off = norm(m.group(1)), int(m.group(2) or 1), float(m.group(3) or 0)
        hits = [w for w in self.words[bid] if norm(w["w"]) == word]
        if len(hits) < nth:
            raise SystemExit(f"{bid}: cue {at!r} not spoken in this beat ({[w['w'] for w in self.words[bid]]})")
        return round(hits[nth - 1]["start"] + off, 3)

    def word_times(self, bid, text, start=None):
        """Spoken start of each word of `text`, matched in order inside the beat (after `start` when given)."""
        ws, out, k = self.words[bid], [], 0
        if start is not None:
            while k < len(ws) and ws[k]["start"] < start - 0.05:
                k += 1
        for tok in text.split():
            j = next((j for j in range(k, len(ws)) if norm(ws[j]["w"]) == norm(tok)), None)
            if j is None:
                out.append(None)
                continue
            out.append(ws[j]["start"])
            k = j + 1
        # words not spoken (or typed differently) take the previous word's time plus a beat
        for i, t in enumerate(out):
            if t is None:
                out[i] = (out[i - 1] + 0.12) if i else self.beats[bid][0] + 0.05
        return out


def mv(rec, q, scale=1.0):
    m = recipe.move(rec, q)
    return {"ease": recipe.ease(m), "dur": round(m["settle_s"] - m["start_s"], 3), "d": (m["to"] - m["from"]) * scale}


def letters(text, t0, step, cls):
    out, t = [], t0
    for ch in text:
        if ch == " ":
            out.append('<span class="sp"> </span>')
            continue
        out.append(f'<span class="L" data-t="{t:.3f}">{ch}</span>')
        t += step
    return f'<span class="{cls}">{"".join(out)}</span>'


def blocks_html(text, cell, x0, y0, t0):
    out, x, col = [], x0, 0
    for ch in text:
        g = GLYPHS[ch]
        for c in range(len(g[0])):
            for r, row in enumerate(g):
                if row[c] == "1":
                    out.append(f'<div class="blk" data-t="{t0 + (col + c) * 0.04 + r * 0.008:.3f}" style="left:{x + c * cell}px;'
                               f'top:{y0 + r * cell}px;width:{cell - 4}px;height:{cell - 4}px"></div>')
        x += (len(g[0]) + 1) * cell
        col += len(g[0]) + 1
    return "".join(out)


def blocks_width(text, cell):
    return sum((len(GLYPHS[c][0]) + 1) * cell for c in text) - cell


def build(spec_path: Path, out: Path):
    spec_path = Path(spec_path)
    base = spec_path.parent
    spec = json.loads(spec_path.read_text())
    look = LOOKS[spec.get("look", "A")]
    rec = recipe.load(base / spec["recipe"])
    ids = [b["id"] for b in spec["beats"]]
    tm = Timing(base / spec["words"], ids, spec.get("tail_s", 0.6))
    M = {"left": mv(rec, "type.he_put.x0", SCREEN), "right": mv(rec, "type.picked.x1", SCREEN),
         "rise": mv(rec, "rise.2am.y0", SCREEN), "enter": mv(rec, "enter.clock.x", SCREEN),
         "reflow": mv(rec, "reflow.clock.x"), "zoom": mv(rec, "zoom.clock.s"), "ring": mv(rec, "ring.draw"),
         "sweep": mv(rec, "glint.sweep"), "dip": mv(rec, "dip.clock.y", SCREEN), "exit": mv(rec, "exit.clock.y", SCREEN)}
    exit_lead = {"dip": round(3.20 - recipe.move(rec, "dip.clock.y")["start_s"], 3),
                 "exit": round(3.20 - recipe.move(rec, "exit.clock.y")["start_s"], 3)}
    glint = recipe.pulse(rec, "glint.count")["keys"]
    sweep0 = recipe.move(rec, "glint.sweep")

    assets, sections, cues, B = {}, [], {}, []
    # a beat may be cut into parts, each its own scene with a hard cut just before the word it starts on
    secs = []
    for b in spec["beats"]:
        bid = b["id"]
        parts = b.get("parts") or [{"items": b["items"]}]
        b0, b1 = tm.beats[bid]
        starts = [b0] + [tm.cue(bid, pt["at"]) - 0.08 for pt in parts[1:]]
        for j, (pt, s0, s1) in enumerate(zip(parts, starts, starts[1:] + [b1])):
            secs.append((bid, f"{bid}.{j + 1}" if len(parts) > 1 else bid, round(s0, 3), round(s1, 3), pt["items"]))
    for bid, sid, t0, t1, items in secs:
        B.append({"id": sid, "t0": t0, "t1": t1, "pull": None})

        def cue(at, default=None, _b=bid, _t=t0):
            return tm.cue(_b, at, default, _t)
        stage, top, cl = [], [], []
        for n, it in enumerate(items):
            k = it["type"]
            uid = f"{sid.replace('.', '_')}-{n}"
            if k == "cutout":
                src = base / it["src"]
                name = f"{it.get('id', uid)}{src.suffix}"
                assets[name] = src
                from PIL import Image
                iw, ih = Image.open(src).size
                w = it.get("w", 600)
                h = round(w * ih / iw)
                at = cue(it.get("at"), 0.0)
                moves = []
                x, y, s = it.get("x", W / 2), it["y"], 1.0
                for m in it.get("moves", []):
                    mt = cue(m["at"])
                    moves.append({"t": mt, "dur": m.get("dur", M["reflow"]["dur"]), "ease": m.get("ease", M["reflow"]["ease"]),
                                  "dx": m.get("dx", 0), "dy": m.get("dy", 0), "s": m.get("s", 1), "r": m.get("r", 0), "o": m.get("o"),
                                  "grey": m.get("grey")})
                    cl.append(mt)
                cfg = {"x": x, "y": y, "w": w, "h": h, "at": at, "enter": it.get("enter", "left"), "moves": moves,
                       "glint": cue(it["glint"]) if it.get("glint") is not None else None,
                       "bob": it.get("bob"), "flip": bool(it.get("flip")), "o0": it.get("o0", 1)}
                cl.append(at)
                z = it.get("z", 2)
                glint_html = ""
                if cfg["glint"] is not None:
                    rows = []
                    for r in range(int(h / 22) + 1):
                        cells = "".join(f'<i data-k="{c}" style="left:{c * 18}px;opacity:{1 if (r * 7 + c * 5) % 4 else 0.35}">'
                                        f'{"01"[(r * 7 + c * 13 + (r * c) % 3) % 2]}</i>' for c in range(int(w / 18) + 1))
                        rows.append(f'<div class="grow" data-y="{r * 22 + 11}" style="top:{r * 22}px">{cells}</div>')
                    glint_html = (f'<div class="glint" style="width:{w}px;height:{h}px;-webkit-mask-image:url(assets/{name})">'
                                  f'{"".join(rows)}</div>')
                    cl.append(cfg["glint"])
                stage.append(f'<div class="cut" id="{uid}" data-cfg=\'{json.dumps(cfg)}\' style="width:{w}px;height:{h}px;'
                             f'z-index:{z}"><img src="assets/{name}" style="width:100%;height:100%">{glint_html}</div>')
                if it.get("ring"):
                    rg = it["ring"]
                    rt = cue(rg["at"])
                    # the ring sits where the cut-out has settled by its cue (moves done by then)
                    fx, fy = x, y
                    for m in moves:
                        if m["t"] + m["dur"] <= rt + 1e-3:
                            fx, fy = fx + m["dx"], fy + m["dy"]
                    rx, ry = rg.get("rx", w * 0.62), rg.get("ry", w * 0.11)
                    cy = fy + rg.get("dy", h * 0.28)
                    th0 = math.radians(150)
                    p0 = (rx * math.cos(th0), ry * math.sin(th0))
                    arc = (f"M {p0[0]:.2f} {p0[1]:.2f} A {rx} {ry} 0 1 1 {-p0[0]:.2f} {-p0[1]:.2f} "
                           f"A {rx} {ry} 0 1 1 {p0[0]:.2f} {p0[1]:.2f}")
                    for half, zz in (("back", z - 1), ("front", z + 1)):
                        yy = -ry - 40 if half == "back" else 0
                        stage.append(
                            f'<svg class="ring" data-t="{rt}" width="{W}" height="{H}" style="z-index:{zz}"><defs>'
                            f'<clipPath id="c-{uid}-{half}"><rect x="{-rx - 60}" y="{yy}" width="{2 * rx + 120}" height="{ry + 40}"/>'
                            f'</clipPath><mask id="m-{uid}-{half}" maskUnits="userSpaceOnUse" x="{-rx - 60}" y="{-ry - 60}" '
                            f'width="{2 * rx + 120}" height="{2 * ry + 120}"><path class="drawn" d="{arc}" pathLength="1000" '
                            f'fill="none" stroke="#fff" stroke-width="22"/></mask></defs><g transform="translate({fx} {cy}) rotate(-6)">'
                            f'<g clip-path="url(#c-{uid}-{half})"><ellipse class="rl" rx="{rx}" ry="{ry}" fill="none" '
                            f'stroke="{look["ring"]}" stroke-width="3.4" stroke-dasharray="40 9" mask="url(#m-{uid}-{half})"/>'
                            f'</g></g></svg>')
                    cl.append(rt)
            elif k == "swarm":
                # copies of one image launched one after another between `at` and `until`, each flying from `from`
                # to `to` plus a spread, turning as it goes (pages blowing off, boards pouring out, bills flying away)
                texts = it.get("texts")
                imgs = []   # (asset name, w/h ratio) per image, cycled over the pieces
                if not texts:
                    from PIL import Image
                    for q, sp in enumerate(it.get("srcs") or [it["src"]]):
                        src = base / sp
                        name = f"sw-{uid}-{q}{src.suffix}"
                        assets[name] = src
                        iw, ih = Image.open(src).size
                        imgs.append((name, ih / iw))
                t_a, t_b = cue(it["at"]), cue(it["until"]) if it.get("until") is not None else cue(it["at"]) + 1.0
                n_p = it.get("n", 16)
                lo, hi = it.get("size", [80, 160])
                parts_html = []
                for j in range(n_p):
                    r1, r2, r3, r4 = (_rnd(uid, j, q) for q in range(4))
                    w_j = lo + (hi - lo) * r1
                    fx, fy = (it["froms"][j % len(it["froms"])] if it.get("froms") else it["from"])
                    if it.get("targets"):   # assemble: each piece lands on its own point (a shape)
                        tx, ty = it["targets"][j % len(it["targets"])]
                    else:
                        tx = it["to"][0] + (r2 - .5) * it.get("spread", [300, 200])[0]
                        ty = it["to"][1] + (r3 - .5) * it.get("spread", [300, 200])[1]
                    cfg = {"t": round(t_a + (t_b - t_a) * j / max(n_p - 1, 1), 3), "dur": it.get("dur", 1.2),
                           "x0": fx + (0 if it.get("froms") else (r2 - .5) * it.get("jitter", 40)), "y0": fy,
                           "x1": tx, "y1": ty,
                           "r0": (r4 - .5) * 40, "r1": (r4 - .5) * 2 * it.get("spin", 220), "arc": it.get("arc", -160) * (0.6 + r1),
                           "s0": it.get("s0", 0.6), "ease": it.get("ease", "power2.out"), "fade": it.get("fade", True)}
                    if texts:   # word tiles instead of an image
                        parts_html.append(f'<div class="sw-p sw-t" data-cfg=\'{json.dumps(cfg)}\' style="font-size:{w_j / 3:.0f}px">'
                                          f'{texts[j % len(texts)]}</div>')
                    else:
                        name, ratio = imgs[j % len(imgs)]
                        parts_html.append(f'<div class="sw-p" data-cfg=\'{json.dumps(cfg)}\' style="width:{w_j:.0f}px;'
                                          f'height:{w_j * ratio:.0f}px"><img src="assets/{name}" style="width:100%;height:100%"></div>')
                stage.append(f'<div class="swarm" style="z-index:{it.get("z", 3)}">{"".join(parts_html)}</div>')
                cl += [t_a, t_b]
            elif k == "shock":
                # white shockwave rings from a point on the impact word (his POUNDED rings)
                t = cue(it["at"])
                for j in range(it.get("count", 2)):
                    stage.append(f'<div class="shock" data-t="{t + j * it.get("gap", 0.16):.3f}" data-r0="{it.get("r0", 60)}" '
                                 f'data-r1="{it.get("r1", 520)}" data-dur="{it.get("dur", 0.7)}" data-w="{it.get("width", 46)}" '
                                 f'style="left:{it.get("x", W / 2)}px;top:{it["y"]}px;z-index:{it.get("z", 1)}"></div>')
                cl.append(t)
            elif k == "shake":
                t = cue(it["at"])
                B[-1].setdefault("shake", []).append({"t": t, "amp": it.get("amp", 16), "dur": it.get("dur", 0.45)})
                cl.append(t)
            elif k == "count":
                # a pixel-block counter that ticks from `from` to `to` between `at` and `until`
                t_a, t_b = cue(it["at"]), cue(it["until"])
                cell, nd = it.get("cell", 36), len(str(it["to"]))
                x0 = it.get("x", (W - blocks_width("0" * nd, cell)) / 2)
                slots = []
                for d in range(nd):
                    variants = "".join(f'<div class="cv" data-v="{v}">{blocks_html(str(v), cell, 0, 0, -99)}</div>' for v in range(10))
                    slots.append(f'<div class="cslot" style="left:{x0 + d * 6 * cell}px;top:{it["top"]}px">{variants}</div>')
                stage.append(f'<div class="count" data-a="{t_a}" data-b="{t_b}" data-from="{it.get("from", 0)}" data-to="{it["to"]}" '
                             f'data-nd="{nd}" style="z-index:{it.get("z", 5)}">{"".join(slots)}</div>')
                cl += [t_a, t_b]
            elif k == "jar":
                # a glass bell jar drawn in SVG that drops over whatever sits at (x, y): the object is shut in
                t = cue(it["at"])
                jw, jh = it.get("w", 520), it.get("h", 720)
                stage.append(
                    f'<svg class="jar" data-t="{t}" data-drop="{it.get("drop", 900)}" width="{jw + 40}" height="{jh + 80}" '
                    f'style="left:{it.get("x", W / 2) - jw / 2 - 20}px;top:{it["y"] - jh + 40}px;z-index:{it.get("z", 6)}">'
                    f'<defs><linearGradient id="g-{uid}" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity=".34"/>'
                    f'<stop offset=".22" stop-color="#fff" stop-opacity=".06"/><stop offset=".78" stop-color="#fff" stop-opacity=".04"/>'
                    f'<stop offset="1" stop-color="#fff" stop-opacity=".26"/></linearGradient></defs>'
                    f'<path d="M 20 {jh} L 20 {jh * 0.32} Q 20 30 {jw / 2 + 20} 30 Q {jw + 20} 30 {jw + 20} {jh * 0.32} L {jw + 20} {jh} Z" '
                    f'fill="url(#g-{uid})" stroke="#F4F7FF" stroke-opacity=".85" stroke-width="5"/>'
                    f'<path d="M 58 {jh * 0.9} L 58 {jh * 0.34} Q 60 90 {jw * 0.3} 70" fill="none" stroke="#fff" stroke-opacity=".7" '
                    f'stroke-width="9" stroke-linecap="round"/>'
                    f'<circle cx="{jw / 2 + 20}" cy="18" r="16" fill="#F4F7FF" stroke="#0B0D12" stroke-opacity=".5" stroke-width="3"/>'
                    f'<rect x="0" y="{jh - 6}" width="{jw + 40}" height="22" rx="8" fill="#1D2A66"/></svg>')
                cl.append(t)
            elif k == "field":
                # a field of tiny Go stones (white and black dots) that greys out at `fade`
                t = cue(it.get("at"), 0.0)
                stage.append(f'<div class="field" data-t="{t}" data-fade="{cue(it["fade"]) if it.get("fade") else 1e9}" '
                             f'style="left:{it["x"] - it["w"] / 2}px;top:{it["y"] - it["h"] / 2}px;width:{it["w"]}px;height:{it["h"]}px;'
                             f'--p:{it.get("pitch", 12)}px;z-index:{it.get("z", 1)}"></div>')
                cl.append(t)
            elif k == "balance":
                # a balance scale drawn in SVG: two pans with their loads; the beam tips to `tip` degrees at `at`
                t = cue(it["at"])
                x, y, bw = it.get("x", W / 2), it["y"], it.get("w", 760)
                pans = []
                for side, load in (("l", it.get("left", [])), ("r", it.get("right", []))):
                    imgs = []
                    for j, ld in enumerate(load):
                        src = base / ld["src"]
                        name = f"bal-{uid}-{side}{j}{src.suffix}"
                        assets[name] = src
                        imgs.append(f'<img src="assets/{name}" style="position:absolute;width:{ld.get("w", 140)}px;'
                                    f'left:{ld.get("dx", 0)}px;bottom:{ld.get("dy", 0)}px;transform:translateX(-50%) rotate({ld.get("r", 0)}deg)">')
                    pans.append(f'<div class="pan" data-side="{side}"><div class="load">{"".join(imgs)}</div>'
                                f'<svg width="260" height="190" style="position:absolute;left:-130px;top:0;overflow:visible">'
                                f'<path d="M 130 0 L 20 150 M 130 0 L 240 150" stroke="#0B0D12" stroke-width="4" fill="none"/>'
                                f'<path d="M 0 150 Q 130 200 260 150 Z" fill="#1D2A66" stroke="#0B0D12" stroke-width="4"/></svg></div>')
                stage.append(f'<div class="balance" data-t="{t}" data-tip="{it.get("tip", 14)}" data-x="{x}" data-y="{y}" data-w="{bw}" '
                             f'style="z-index:{it.get("z", 2)}"><svg class="bstand" width="{W}" height="{H}">'
                             f'<rect x="{x - 9}" y="{y}" width="18" height="{it.get("post", 520)}" fill="#0B0D12"/>'
                             f'<rect x="{x - 120}" y="{y + it.get("post", 520)}" width="240" height="26" rx="8" fill="#0B0D12"/>'
                             f'<circle cx="{x}" cy="{y}" r="18" fill="#0B0D12"/></svg>'
                             f'<svg class="bbeam" width="{W}" height="{H}"><rect x="{x - bw / 2}" y="{y - 8}" width="{bw}" height="16" '
                             f'rx="8" fill="#0B0D12"/></svg>{"".join(pans)}</div>')
                cl.append(t)
            elif k == "track":
                # a railway track that draws itself from (x0, y0) to (x1, y1): two rails and sleepers
                t = cue(it["at"])
                x0, y0, x1, y1 = it["x0"], it["y0"], it["x1"], it["y1"]
                ln = math.hypot(x1 - x0, y1 - y0)
                ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
                gap = it.get("gauge", 34)
                sleepers = "".join(f'<rect class="slp" data-f="{i / max(int(ln / 30), 1):.3f}" x="{i * 30}" y="{-gap / 2 - 12}" width="12" '
                                   f'height="{gap + 24}" rx="3" fill="#1D2A66"/>' for i in range(int(ln / 30) + 1))
                stage.append(f'<svg class="track" data-t="{t}" data-dur="{it.get("dur", 1.2)}" width="{W}" height="{H}" '
                             f'style="z-index:{it.get("z", 1)}"><g transform="translate({x0} {y0}) rotate({ang})">{sleepers}'
                             f'<path class="rail" d="M 0 {-gap / 2} L {ln} {-gap / 2}" pathLength="1000" stroke="#0B0D12" stroke-width="7" '
                             f'stroke-dasharray="1000 1000" fill="none"/><path class="rail" d="M 0 {gap / 2} L {ln} {gap / 2}" pathLength="1000" '
                             f'stroke="#0B0D12" stroke-width="7" stroke-dasharray="1000 1000" fill="none"/></g></svg>')
                cl.append(t)
            elif k == "tag":
                # a small name tag centred on (x, y): who is in the picture
                t = cue(it.get("at"), 0.0)
                stage.append(f'<div class="tag" data-t="{t}" style="left:{it["x"]}px;top:{it["y"]}px;font-size:{it.get("size", 30)}px;'
                             f'z-index:{it.get("z", 8)}">{it["text"]}</div>')
                cl.append(t)
            elif k == "small":
                ts = tm.word_times(bid, it["text"], cue(it["after"]) if it.get("after") else t0)
                words = it["text"].split()
                parts = []
                for j, (wd, t) in enumerate(zip(words, ts)):
                    inner = letters(wd, t, 1 / 30, "wi")
                    parts.append(f'<span class="W" data-t="{t:.3f}" data-tuck="{0 if j == 0 else -27}">{inner}</span>')
                side = it.get("from", "left")
                dx = it.get("x", 0)
                size = it.get("size", 58)
                top.append(f'<div class="line" data-move="{side}" data-t="{ts[0]:.3f}" style="top:{it["top"]}px;'
                           f'left:{dx}px;font-size:{size}px">{"<span class=sp> </span>".join(parts)}</div>')
                cl.append(ts[0])
            elif k == "big":
                if it.get("at") is not None:
                    t = cue(it["at"])
                else:
                    t = tm.word_times(bid, it.get("say", it["text"].split()[0]), t0)[0]
                n_l = len(it["text"].replace(" ", ""))
                step = min(0.05, 0.35 / max(n_l, 1))
                size = it.get("size", 124)
                top.append(f'<div class="word" data-t="{t:.3f}" style="top:{it["top"]}px;left:{it.get("x", 0)}px">'
                           f'{letters(it["text"], t, step, "big")}</div>')
                top[-1] = top[-1].replace('class="big"', f'class="big" style="font-size:{size}px"')
                cl.append(t)
            elif k == "blocks":
                t = cue(it.get("at"), 0.0)
                cell = it.get("cell", 40)
                x0 = it.get("x", (W - blocks_width(it["text"], cell)) / 2)
                stage.append(f'<div class="blocks" style="z-index:{it.get("z", 2)}">{blocks_html(it["text"], cell, x0, it["top"], t)}</div>')
                cl.append(t)
            elif k == "bars":
                cell, per = it.get("cell", 34), it.get("per", 2)
                n_b = len(it["values"])
                gap = it.get("gap", 220)
                xs = [it.get("x", W / 2) + (i - (n_b - 1) / 2) * gap for i in range(n_b)]
                html = []
                for i, (v, x) in enumerate(zip(it["values"], xs)):
                    t = cue(it["at"][i])
                    cl.append(t)
                    rows = math.ceil(v / per)
                    for r in range(rows):
                        for c in range(3):
                            html.append(f'<div class="blk" data-t="{t + r * 0.03:.3f}" style="left:{x - 1.5 * cell + c * cell}px;'
                                        f'top:{it["base"] - (r + 1) * cell}px;width:{cell - 4}px;height:{cell - 4}px"></div>')
                    html.append(f'<div class="barlab" data-t="{t:.3f}" style="left:{x - 160}px;top:{it["base"] + 16}px">'
                                f'{it["labels"][i]}</div>')
                stage.append(f'<div class="blocks" style="z-index:2">{"".join(html)}</div>')
            elif k == "sentence":
                t = cue(it["at"])
                t_all = cue(it["all"])
                step = it.get("step", 0.32)
                spans = "".join(f'<span class="sw" data-t="{t + j * step:.3f}" data-all="{t_all}">{w}</span>'
                                for j, w in enumerate(it["words"]))
                stage.append(f'<div class="sentence" data-t="{t:.3f}" style="top:{it["top"]}px;z-index:3">{spans}</div>')
                cl += [t, t_all]
            elif k == "snow":
                t = cue(it["at"])
                flakes = "".join(f'<div class="flake" data-t="{t + (j * 0.137) % 1.2:.3f}" data-x="{(j * 271) % W}" '
                                 f'data-v="{160 + (j * 53) % 140}" style="width:{10 + (j * 7) % 14}px;height:{10 + (j * 7) % 14}px"></div>'
                                 for j in range(it.get("count", 40)))
                stage.append(f'<div class="snow" style="z-index:4">{flakes}</div>')
                cl.append(t)
            elif k == "arrow":
                t = cue(it["at"])
                x0, y0, x1, y1 = it["x0"], it["y0"], it["x1"], it["y1"]
                ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
                stage.append(f'<svg class="arrow" data-t="{t}" data-dur="{it.get("dur", 0.8)}" width="{W}" height="{H}" style="z-index:1">'
                             f'<path class="adraw" d="M {x0} {y0} L {x1} {y1}" pathLength="1000" fill="none" stroke="{look["ink"]}" '
                             f'stroke-width="10" stroke-dasharray="1000 1000" stroke-linecap="round"/>'
                             f'<g class="ahead" transform="translate({x1} {y1}) rotate({ang})"><path d="M -34 -22 L 4 0 L -34 22" '
                             f'fill="none" stroke="{look["ink"]}" stroke-width="10" stroke-linejoin="round" stroke-linecap="round"/></g></svg>')
                cl.append(t)
            elif k == "bubble":
                t = cue(it["at"])
                bars = "".join(f'<i style="width:{v}%"></i>' for v in it.get("lines", [86, 64, 78]))
                stage.append(f'<div class="bubble" data-t="{t}" style="left:{it["x"] - it.get("w", 300) / 2}px;top:{it["y"]}px;'
                             f'width:{it.get("w", 300)}px;z-index:{it.get("z", 4)}">{bars}</div>')
                cl.append(t)
            elif k == "source":
                t = cue(it.get("at"), 0.15)
                thumbs = []
                for j, s in enumerate(it["srcs"]):
                    sp = base / s
                    name = f"src-{bid}-{j}{sp.suffix}"
                    assets[name] = sp
                    thumbs.append(f'<img src="assets/{name}">')
                top.append(f'<div class="chip" data-t="{t}"><span class="thumbs">{"".join(thumbs)}</span>'
                           f'<span class="clab">{it["label"].replace(chr(10), "<br>")}</span></div>')
            elif k == "pullback":
                t = cue(it["at"])
                B[-1]["pull"] = {"t": t, "s": it.get("s", 0.862)}
                cl.append(t)
            else:
                raise SystemExit(f"{bid}: unknown item type {k!r}")
        cues[sid] = sorted(set(round(c, 2) for c in cl if t0 - 0.3 <= c < t1))
        sections.append(f'<section class="beat" id="{sid.replace('.', '_')}"><div class="stage">{"".join(stage)}</div>{"".join(top)}</section>')

    p0, p1, p2 = look["plate"]
    btop, bside, bhi = look["block"]
    css = f"""
#plate {{ position:absolute; inset:0; background: radial-gradient(ellipse 70% 55% at 50% 48%, {p0} 0%, {p1} 55%, {p2} 100%); }}
#plate::after {{ content:""; position:absolute; inset:0;
  background: radial-gradient(ellipse 85% 70% at 50% 50%, transparent 55%, {look['vignette']} 100%); }}
#grain {{ position:absolute; inset:0; opacity:{look['grain']}; mix-blend-mode:overlay; z-index:50; pointer-events:none;
  background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='1.1' numOctaves='2' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 .5  0 0 0 0 .5  0 0 0 0 .5  0 0 0 1.4 -.2'/></filter><rect width='300' height='300' filter='url(%23n)'/></svg>"); }}
.beat {{ position:absolute; inset:0; display:none; }}
.stage {{ position:absolute; inset:0; transform-origin:540px 960px; }}
.cut {{ position:absolute; left:0; top:0; transform-origin:50% 50%; }}
.line, .word {{ position:absolute; width:{W}px; text-align:center; white-space:nowrap; line-height:1; z-index:10; }}
.W {{ display:inline-block; }}
.L {{ visibility:hidden; display:inline-block; }}
.wi, .sp {{ font-family:"Barlow Condensed Light Italic"; font-style:italic; color:{look['ink']}; }}
.line .sp {{ font-size:inherit; }}
.big {{ font-family:"Anton"; line-height:1; color:{look['ink']}; letter-spacing:0.5px; }}
.big .sp {{ font-family:"Anton"; font-style:normal; font-size:inherit; }}
.blocks {{ position:absolute; inset:0; }}
.blk {{ position:absolute; background:{btop}; box-shadow: 6px 6px 0 {bside}, 3px 3px 0 {bside}, inset 2px 2px 0 {bhi}33;
  border-radius:2px; opacity:0; }}
.barlab {{ position:absolute; width:320px; text-align:center; font:italic 300 44px/1 "Barlow Condensed Light Italic";
  color:{look['ink']}; opacity:0; }}
.glint {{ position:absolute; left:0; top:0; -webkit-mask-size:100% 100%; }}
.grow {{ position:absolute; left:0; height:22px; width:100%; visibility:hidden; }}
.grow i {{ position:absolute; top:0; width:18px; text-align:center; font:800 18px/22px "JetBrains Mono"; font-style:normal;
  color:{look['glint']}; text-shadow:0 0 3px #fff, 0 0 6px #fff, 0 0 12px #ffffffcc; }}
.ring, .arrow {{ position:absolute; left:0; top:0; overflow:visible; }}
.sentence {{ position:absolute; left:0; width:{W}px; text-align:center; }}
.sw {{ display:inline-block; margin:0 8px; padding:10px 14px 6px; font:400 50px/1 "Anton"; color:{look['dim']};
  background:rgba(255,255,255,.18); border-radius:6px; }}
.sw.on {{ color:{look['ink']}; background:#F4F7FF; box-shadow:0 0 18px #ffffffaa; }}
.flake {{ position:absolute; top:0; left:0; background:#F4F7FF; box-shadow:2px 2px 0 {bside}; opacity:0; }}
.bubble {{ position:absolute; background:#F4F7FF; border-radius:28px 28px 28px 6px; padding:26px 26px 16px;
  box-shadow:6px 6px 0 {bside}; opacity:0; }}
.bubble i {{ display:block; height:16px; border-radius:8px; background:{look['dim']}; margin-bottom:12px; opacity:.55; }}
.swarm, .count {{ position:absolute; inset:0; }}
.sw-p {{ position:absolute; left:0; top:0; opacity:0; }}
.sw-t {{ font-family:"Anton"; color:{look['ink']}; background:#F4F7FF; padding:.12em .3em .02em; border-radius:6px;
  box-shadow:4px 4px 0 {look['dim']}; white-space:nowrap; }}
.balance, .bstand, .bbeam, .track {{ position:absolute; left:0; top:0; overflow:visible; }}
.balance {{ inset:0; }}
.pan {{ position:absolute; left:0; top:0; width:0; height:0; }}
.load {{ position:absolute; left:0; top:150px; width:0; height:0; }}
.shock {{ position:absolute; border-radius:50%; border:solid #fff; opacity:0; transform:translate(-50%,-50%);
  box-shadow:0 0 30px #ffffff88, inset 0 0 30px #ffffff66; }}
.cslot {{ position:absolute; }} .cv {{ position:absolute; left:0; top:0; display:none; }} .cv .blk {{ opacity:1; }}
.jar {{ position:absolute; overflow:visible; opacity:0; }}
.field {{ position:absolute; border-radius:50%; opacity:0; background-color:#C3D2FF;
  background-image: radial-gradient(circle at 38% 36%, #FFFFFF 0 10%, #E4EBFF 18%, #9FB2E8 34%, transparent 37%),
    radial-gradient(circle at 38% 36%, #4A5A99 0 8%, #0B0D12 22%, #0B0D12 33%, transparent 36%),
    linear-gradient(#1D2A6655 1px, transparent 1px), linear-gradient(90deg, #1D2A6655 1px, transparent 1px);
  background-size: calc(var(--p) * 2) calc(var(--p) * 3), calc(var(--p) * 3) calc(var(--p) * 2), var(--p) var(--p), var(--p) var(--p);
  background-position: calc(var(--p) * -.5) calc(var(--p) * -.5), calc(var(--p) * .5) calc(var(--p) * .5), 0 0, 0 0;
  -webkit-mask-image: radial-gradient(closest-side, #000 70%, transparent 100%); }}
.tag {{ position:absolute; transform:translateX(-50%); padding:.18em .5em .12em; border-radius:8px; white-space:nowrap;
  background:{look['chip']}; color:#F4F7FF; font:italic 300 1em/1 "Barlow Condensed Light Italic"; opacity:0; }}
.chip {{ position:absolute; top:236px; left:50%; transform:translateX(-50%); display:flex; align-items:center; gap:16px;
  padding:10px 22px 10px 10px; background:{look['chip']}; border-radius:14px; z-index:20; white-space:nowrap; opacity:0; }}
.chip img {{ width:66px; height:82px; object-fit:cover; object-position:top; border-radius:6px; margin-right:6px; }}
.clab {{ font:italic 300 32px/1.12 "Barlow Condensed Light Italic"; color:#F4F7FF; }}
"""
    js = f"""
const PI = Math.PI;
const E = {{ none: u => u, 'power1.out': u => 1-(1-u)**2, 'power2.out': u => 1-(1-u)**3, 'power3.out': u => 1-(1-u)**4,
  'power1.in': u => u**2, 'power2.in': u => u**3, 'power3.in': u => u**4,
  'power2.inOut': u => u<.5 ? 4*u**3 : 1-(-2*u+2)**3/2, 'power3.inOut': u => u<.5 ? 8*u**4 : 1-(-2*u+2)**4/2,
  'sine.inOut': u => -(Math.cos(PI*u)-1)/2, 'expo.out': u => u===1 ? 1 : 1-2**(-10*u),
  'circ.in': u => 1-Math.sqrt(1-u*u), 'circ.out': u => Math.sqrt(1-(u-1)**2) }};
const clamp = (x, a=0, b=1) => Math.min(b, Math.max(a, x));
const keys = (t, k) => {{ if (t <= k[0][0]) return k[0][1]; for (let i = 1; i < k.length; i++) if (t <= k[i][0]) {{
  const [t0, v0] = k[i-1], [t1, v1] = k[i]; return v0 + (v1-v0) * (t-t0)/(t1-t0); }} return k[k.length-1][1]; }};
const M = {json.dumps(M)}, B = {json.dumps(B)}, XL = {json.dumps(exit_lead)};
const GLINT = {json.dumps(glint)}, SW0 = {sweep0['start_s']}, SWF = {sweep0['from']}, SWT = {sweep0['to']};
const p = (t, t0, m) => E[m.ease](clamp((t - t0) / m.dur));
const BLUR = [[0.0, 1.6], [0.033, 1.7], [0.067, 1.0], [0.1, 0.6], [0.133, 0.25], [0.167, 0]];
const secs = [...document.querySelectorAll('.beat')];
const cuts = [...document.querySelectorAll('.cut')].map(el => ({{ el, c: JSON.parse(el.dataset.cfg),
  rows: [...el.querySelectorAll('.grow')] }}));
const Ls = [...document.querySelectorAll('.L')], Ws = [...document.querySelectorAll('.W')];
const lines = [...document.querySelectorAll('.line')], words = [...document.querySelectorAll('.word')];
const blks = [...document.querySelectorAll('.blk')], labs = [...document.querySelectorAll('.barlab')];
const rings = [...document.querySelectorAll('.ring')], sws = [...document.querySelectorAll('.sw')];
const flakes = [...document.querySelectorAll('.flake')], arrows = [...document.querySelectorAll('.arrow')];
const bubbles = [...document.querySelectorAll('.bubble')], chips = [...document.querySelectorAll('.chip')];
const swps = [...document.querySelectorAll('.sw-p')].map(el => ({{ el, c: JSON.parse(el.dataset.cfg) }}));
const shocks = [...document.querySelectorAll('.shock')], jars = [...document.querySelectorAll('.jar')];
const counts = [...document.querySelectorAll('.count')], fields = [...document.querySelectorAll('.field')];
const bals = [...document.querySelectorAll('.balance')], tracks = [...document.querySelectorAll('.track')];
rings.forEach(r => r.querySelector('.drawn').setAttribute('stroke-dasharray', '1000 1000'));
function beatOf(t) {{ for (let i = 0; i < B.length; i++) if (t < B[i].t1) return i; return B.length - 1; }}
function renderAt(t) {{
  const bi = beatOf(t), b = B[bi];
  secs.forEach((s, i) => s.style.display = i === bi ? 'block' : 'none');
  // the stage: a slow push, the pull-back, then the dip and the rise into the next cut (not on the last beat)
  const st = secs[bi].querySelector('.stage');
  let sc = 1 + 0.02 * clamp((t - b.t0) / Math.max(b.t1 - b.t0, 0.1));
  if (b.pull) sc *= 1 + (b.pull.s - 1) * p(t, b.pull.t, M.zoom);
  let ey = 0;
  if (bi < B.length - 1) ey = M.dip.d * p(t, b.t1 - XL.dip, M.dip) + M.exit.d * p(t, b.t1 - XL.exit, M.exit);
  let sx = 0, sy = 0;
  for (const k of (b.shake || [])) {{ const u = (t - k.t) / k.dur; if (u < 0 || u > 1) continue;
    const a = k.amp * (1 - u) ** 2; sx += a * Math.sin(u * 61); sy += a * Math.cos(u * 47); }}
  st.style.transform = `translate(${{sx}}px, ${{ey + sy}}px) scale(${{sc}})`;
  Ls.forEach(el => el.style.visibility = t >= +el.dataset.t - 1e-6 ? 'visible' : 'hidden');
  Ws.forEach(w => {{ const tk = +w.dataset.tuck; const u = clamp((t - +w.dataset.t) / 0.1);
    w.style.transform = `translateX(${{tk * (1 - E['circ.out'](u))}}px)`; }});
  lines.forEach(l => {{ const m = M[l.dataset.move]; const sign = l.dataset.move === 'left' ? -1 : 1;
    l.style.transform = `translateX(${{sign * Math.abs(m.d) * (1 - p(t, +l.dataset.t, m))}}px)`; }});
  words.forEach(w => w.style.transform = `translateY(${{-M.rise.d * (1 - p(t, +w.dataset.t, M.rise))}}px)`);
  blks.forEach(k => {{ const u = clamp((t - +k.dataset.t) / 0.16);
    k.style.opacity = t >= +k.dataset.t - 1e-6 ? 1 : 0; k.style.transform = `translateY(${{-22 * (1 - E['power3.out'](u))}}px)`; }});
  labs.forEach(k => k.style.opacity = clamp((t - +k.dataset.t) / 0.2));
  cuts.forEach(({{ el, c, rows }}) => {{
    let x = c.x, y = c.y, s = 1, o = c.o0, g = 0, rot = 0;
    const u = t - c.at;
    if (c.enter !== 'none') x += (c.enter === 'left' ? 1 : -1) * M.enter.d * (p(t, c.at, M.enter) - 1);
    for (const m of c.moves) {{ const q = E[m.ease](clamp((t - m.t) / m.dur));
      x += m.dx * q; y += m.dy * q; s *= 1 + (m.s - 1) * q; rot += m.r * q;
      if (m.o !== null && m.o !== undefined) o += (m.o - o) * q;
      if (m.grey !== null && m.grey !== undefined) g += (m.grey - g) * q; }}
    if (c.bob) {{ const ph = 2 * PI * (t / (c.bob.period || 2.4) + (c.bob.phase || 0));
      y += (c.bob.amp || 12) * Math.sin(ph); rot += (c.bob.rot || 0) * Math.sin(ph * 0.7);
      if (c.bob.flicker) {{ const n = Math.sin(t * 23.1 + c.x) * 0.5 + Math.sin(t * 37.7 + c.y) * 0.5;
        s *= 1 + c.bob.flicker * n; o *= 0.85 + 0.15 * n; }} }}
    el.style.visibility = t >= c.at - 1e-6 ? 'visible' : 'hidden';
    el.style.transform = `translate(${{x - c.w / 2}}px, ${{y - c.h / 2}}px) scale(${{c.flip ? -s : s}}, ${{s}}) rotate(${{rot}}deg)`;
    el.style.opacity = o;
    const bl = c.enter !== 'none' ? keys(u, BLUR) : 0;
    el.style.filter = `blur(${{bl}}px) brightness(${{1 + 0.35 * g}}) contrast(${{1 - 0.45 * g}})`;
    if (c.glint !== null && rows.length) {{
      // window time: the cue sits where his sweep starts; the band climbs from the lower part to the top
      const wt = t - c.glint + SW0;
      const gc = clamp(keys(wt, GLINT));
      const sw = SWF + (SWT - SWF) * E[M.sweep.ease](clamp((wt - SW0) / M.sweep.dur));
      const by = c.h * (0.5 + sw * 0.5);
      const half = 72 * (c.h / 575) * gc ** 0.75;
      rows.forEach(r => {{ const d = Math.abs(+r.dataset.y - by); const on = d < half && wt > SW0 - 0.2;
        r.style.visibility = on ? 'visible' : 'hidden'; if (!on) return;
        const ri = Math.round(+r.dataset.y / 22);   // stair-stepped runs about seven digits long
        for (const ch of r.children) ch.style.visibility = ((+ch.dataset.k + ri * 3) % 12) < 7 ? 'visible' : 'hidden'; }});
    }}
  }});
  rings.forEach(r => {{ const rt = +r.dataset.t; const f = E['circ.out'](clamp((t - rt) / 0.25));
    r.querySelector('.drawn').setAttribute('stroke-dashoffset', 1000 * (1 - f));
    r.querySelector('.rl').setAttribute('opacity', t < rt ? 0 : 0.75 + 0.25 * p(t, rt, M.ring)); }});
  // one word at a time (each lit for 0.3 s), then every word at once
  sws.forEach(w => w.classList.toggle('on', t >= +w.dataset.all || (t >= +w.dataset.t - 1e-6 && t < +w.dataset.t + 0.3)));
  flakes.forEach(f => {{ const u = t - +f.dataset.t; f.style.opacity = u > 0 ? 1 : 0;
    f.style.transform = `translate(${{+f.dataset.x + 18 * Math.sin(u * 2 + +f.dataset.x)}}px, ${{-40 + u * +f.dataset.v * 2.2}}px)`; }});
  arrows.forEach(a => {{ const f = E['power3.inOut'](clamp((t - +a.dataset.t) / +a.dataset.dur));
    a.querySelector('.adraw').setAttribute('stroke-dashoffset', 1000 * (1 - f));
    a.querySelector('.ahead').setAttribute('opacity', f > 0.97 ? 1 : 0); }});
  bubbles.forEach(e => {{ const u = clamp((t - +e.dataset.t) / M.rise.dur);
    e.style.opacity = u > 0 ? 1 : 0; e.style.transform = `translateY(${{-M.rise.d * (1 - E[M.rise.ease](u))}}px)`; }});
  swps.forEach(({{ el, c }}) => {{ const u = clamp((t - c.t) / c.dur); const q = E[c.ease](u);
    const on = t >= c.t - 1e-6 && (u < 1 || !c.fade);   // pieces that do not fade stay where they land (a pile)
    el.style.opacity = on ? (c.fade ? 1 - clamp((u - 0.7) / 0.3) : 1) : 0;
    const x = c.x0 + (c.x1 - c.x0) * q, y = c.y0 + (c.y1 - c.y0) * q + c.arc * Math.sin(PI * q);
    el.style.transform = `translate(${{x - el.offsetWidth / 2}}px, ${{y - el.offsetHeight / 2}}px) rotate(${{c.r0 + c.r1 * q}}deg) scale(${{c.s0 + (1 - c.s0) * Math.min(1, q * 3)}})`; }});
  shocks.forEach(e => {{ const u = clamp((t - +e.dataset.t) / +e.dataset.dur); const q = E['expo.out'](u);
    const r = +e.dataset.r0 + (+e.dataset.r1 - +e.dataset.r0) * q;
    e.style.width = e.style.height = `${{2 * r}}px`; e.style.borderWidth = `${{+e.dataset.w * (1 - u) + 2}}px`;
    e.style.opacity = t >= +e.dataset.t && u < 1 ? (1 - u) ** 1.5 : 0; }});
  jars.forEach(e => {{ const u = clamp((t - +e.dataset.t) / 0.45);
    e.style.opacity = t >= +e.dataset.t ? 1 : 0;
    e.style.transform = `translateY(${{-(+e.dataset.drop) * (1 - E['circ.in'](u))}}px)`; }});   // falls, speeding up, and lands
  counts.forEach(e => {{ const a = +e.dataset.a, bb = +e.dataset.b, nd = +e.dataset.nd;
    const v = Math.round(+e.dataset.from + (+e.dataset.to - +e.dataset.from) * E['power2.out'](clamp((t - a) / (bb - a))));
    const str = String(v).padStart(nd, '0'); const lead = String(v).length;
    [...e.querySelectorAll('.cslot')].forEach((sl, i) => sl.querySelectorAll('.cv').forEach(cv =>
      cv.style.display = (t >= a && i >= nd - lead && cv.dataset.v === str[i]) ? 'block' : 'none')); }});
  fields.forEach(e => {{ const u = clamp((t - +e.dataset.t) / 0.4); e.style.opacity = u;
    const g = clamp((t - +e.dataset.fade) / 0.6); e.style.filter = `grayscale(${{g}}) brightness(${{1 - 0.45 * g}})`; }});
  bals.forEach(e => {{ const x = +e.dataset.x, y = +e.dataset.y, hw = +e.dataset.w / 2;
    // the beam tips hard on the cue with a small overshoot and settle
    const u = clamp((t - +e.dataset.t) / 0.9); const a = +e.dataset.tip * (u <= 0 ? 0 : 1 - Math.cos(u * PI * 2.2) * (1 - u) ** 2 * 0.6 - (1 - u) ** 3 * 0.4);
    e.querySelector('.bbeam').style.transform = `rotate(${{a}}deg)`; e.querySelector('.bbeam').style.transformOrigin = `${{x}}px ${{y}}px`;
    const r = a * PI / 180;
    e.querySelectorAll('.pan').forEach(pn => {{ const sg = pn.dataset.side === 'l' ? -1 : 1;
      pn.style.transform = `translate(${{x + sg * hw * Math.cos(r)}}px, ${{y + sg * hw * Math.sin(r)}}px)`; }}); }});
  tracks.forEach(e => {{ const f = E['power2.inOut'](clamp((t - +e.dataset.t) / +e.dataset.dur));
    e.querySelectorAll('.rail').forEach(rl => rl.setAttribute('stroke-dashoffset', 1000 * (1 - f)));
    e.querySelectorAll('.slp').forEach(sl => sl.setAttribute('opacity', +sl.dataset.f <= f ? 1 : 0)); }});
  document.querySelectorAll('.tag').forEach(e => {{ const u = clamp((t - +e.dataset.t) / 0.25);
    e.style.opacity = u; e.style.transform = `translate(-50%, ${{10 * (1 - E['circ.out'](u))}}px)`; }});
  chips.forEach(e => {{ const u = clamp((t - +e.dataset.t) / 0.3);
    e.style.opacity = u; e.style.transform = `translate(-50%, ${{14 * (1 - E['circ.out'](u))}}px)`; }});
}}
const clk = {{ t: 0 }};
tl.to(clk, {{ t: T, duration: T, ease: "none", onUpdate: () => renderAt(clk.t) }}, 0);
window.addEventListener("hf-seek", e => renderAt(e.detail.time)); renderAt(0);
"""
    known = set(re.findall(r"'([A-Za-z0-9.]+)': u =>", js)) | {"none"}
    used = set(re.findall(r'"ease": "([^"]+)"', json.dumps(spec))) | {m["ease"] for m in M.values()}
    if used - known:
        raise SystemExit(f"unknown ease(s) {sorted(used - known)}; the page knows {sorted(known)}")
    body = '<div id="plate"></div><div id="grain"></div>' + "".join(sections)
    d = project.make(Path(out) / "build", body, js, tm.duration, css=css,
                     fonts=("Anton", "Barlow Condensed Light Italic", "JetBrains Mono"), assets=assets, width=W, height=H, fps=30)
    info = {"duration_s": tm.duration, "beats": tm.beats, "cues": cues,
            "inputs": {"motion recipe": {"path": rec["_path"], "sha256": rec["_sha256"]},
                       "words": str(base / spec["words"]), "spec": str(spec_path)}}
    (Path(out) / "timing.json").write_text(json.dumps(info, indent=1))
    return Path(out) / "build", info


def check_js(build: Path, duration: float, step: float = 0.5):
    """Run the built page headless and call renderAt every `step` s; any script error fails the build. A missing ease
    once froze every cut-out after the first move that used it (2026-10-22), which stills alone did not catch."""
    import os
    from tools.motion.runtime import probe
    c = probe.chromes()[0]
    exe = c["path"] if isinstance(c, dict) else c
    ts = [f"{i * step:.2f}" for i in range(int(duration / step) + 1)]
    r = subprocess.run(["node", str(Path(__file__).with_name("jscheck.js")), exe, str(Path(build).resolve() / "index.html"), *ts],
                       capture_output=True, text=True, env={**os.environ, "NODE_PATH": probe.node_path()})
    bad = [l for l in r.stdout.splitlines() if not l.endswith(" ok")]
    if r.returncode or bad:
        raise SystemExit(f"page script errors: {bad[:4] or r.stderr[-400:]}")
    return len(ts)


def mux(video: Path, audio: Path, out: Path, lufs=-14):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k",
                    "-ar", "48000", "-shortest", str(out)], check=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--stills", default="")
    ap.add_argument("--audio", type=Path)
    ap.add_argument("--name", default="collage")
    a = ap.parse_args()
    b, info = build(a.spec, a.out)
    n_checked = check_js(b, info["duration_s"])
    print(json.dumps({"build": str(b), "duration_s": info["duration_s"], "script_checked_at": n_checked}))
    if a.stills:
        print(render.stills(b, a.out / "stills", [float(x) for x in a.stills.split(",")]))
    if a.render:
        v = render.render(b, a.out / f"{a.name}-silent.mp4", fmt="mp4", quality="looks", fps=30)
        print(v)
        if a.audio:
            print(mux(v, a.audio, a.out / f"{a.name}.mp4"))
