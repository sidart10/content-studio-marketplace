"""Story collage (9:16): a whole vertical story video from one scenes spec, timed by the narration's words.

The look and the motion were learned from Hex Creatives (creator study 2026-10-hex-creatives): colourised-archival
plates and cut-outs on layers, a camera that moves on twos (12 pictures a second), caption bars that live in the scene
(drawn at the finished line's width, each word appearing when spoken), story events that happen on the word, and a
print finish (lifted blacks, halftone, grain, vignette). The pull-back reads the measured recipe
(motion/01-stepped-pullback-end/recipe.json) through lib/motion/recipe.py. First used on VID-2026-10-nvidia-origin-story.
Sid on rough v05 (2026-10-22): text he could not read on dark plates, and animation "a bit lazy... there are a lot of
moving pieces" in the original. So shots are layered (depth parallax), the camera travels, secondary motion runs all
the time (blink, dust, rays, steam, bob, sway, flicker, ken), shots join with moves (push, whip, zoom, flash), and
`--check` measures every line's contrast against what is actually behind it.

  python3 tools/motion/runtime/story_collage.py <scenes.json> <out-dir> [--render] [--stills 1.0,5.2] [--check]
  python3 tools/motion/runtime/story_collage.py <scenes.json> <out-dir> --lint   quality rules only (no build)
  python3 tools/motion/runtime/story_collage.py --self-test      offline check of the builder (no render)

The look (bar, count, ink, light, paper, grades, finish) is read from the style pack's tokens.json
(<brand>/styles/archive-story-v1-9x16/, or the spec's "style_pack" folder);
the spec's "look" overrides single values. The spec is validated before anything builds (validate()).

scenes.json (paths relative to the spec file; positions in 1080x1920 px of the scene plate):
  {"words": timeline-aligned.json (align_master.py), "recipe": recipe.json, "tail_s": 0.6, "fps": 24 | 30,
   "look": {"bar": "#2346B8", "count": "#5B8CFF", "ink": "#2a2420", "light": "#E6E2E6", "vignette": 0.42},
   "assets": {"name": "path", ...}, "plate_gain": {"asset": 1.25},
   "scenes": [{"id": "s01", "at": "w:0" | seconds, "grade": "warm" | "cool" | "none", "trans": {"kind": "push" |
        "whip" | "zoom" | "flash" | "rise", "dur": 0.25},
      "plate": "asset" | {"color": "#ECE7E2"}, "ghost": {"src": "asset", "opacity": 0.34}, "mirror": false,
      "camera": {"kind": "pullback" | "pullin", "ratio": 1.357, "origin": [x, y]} | {"kind": "push", "from": 1.0,
                "to": 1.06, "origin": [x, y]} | {"kind": "move", "from": [s, tx, ty], "to": [s, tx, ty], "ease":
                "circ.out" | "sine.inOut" | "linear"} | {"kind": "hold", "scale": 1.1, "origin": [x, y]},
      "items": [{"id": "rack", "src": "asset", "x": 235, "y": 470, "w": 500, "shadow": true, "hidden": false,
                 "depth": 1.0, "print": false, "screen": {"quad": [[x, y] x4 source px], "mode": "paint" | "code",
                 "src": "asset"}}],
      "lines": [{"w": [a, b], "x": 300, "y": 560, "size": 66, "face": "italic" | "roman", "style": "bar" | "ink" |
                 "light", "align": "left" | "center", "typed": false}],   word indices are [first, last)
      "events": [{"kind": ..., "at": "w:N" | seconds (default: the cut), ...}], "source": "Source: ..."}]}
Story events: pile {src, towers: [[x, y]], booms: [at], per, dy, w, fall, shake}, drop {item}, tip {item}, slide {item, dx, back}, enter {item, dx, dy, dur}, walk {item, dur, dx, dy, s},
  appear {item}, flash {}, dim {levels}, count {to, prefix, y, size, dur}, paint {item, dur}, code {item, cps},
  flow {x, y, until, n}, stack {src, n, every, x, y, dx, dy, w, cols, colw}, timeline {y, x0, x1, dur, pins: [...]}.
Secondary motion (runs from its cue to the end of the shot): bob {item, amp, period}, sway {item, deg, period},
  ken {item, dx, dy, ds, dur}, blink {x, y, w, h, n}, dust {n}, rays {x, deg, width, opacity}, steam {x, y},
  flicker {}.
Every time ("w:N" is word N's start) lands on the nearest earlier key, so all motion is on twos.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout


import argparse
import json
import sys
from pathlib import Path

LIB = engine_root() / "studio-plugin" / "lib"
if LIB.is_dir():
    sys.path.insert(0, str(LIB))
from tools.shared import venv  # noqa: E402
venv.reexec_in_analysis_venv("cv2")   # OpenCV lives in the analysis venv; plain python3 re-runs this there

try:
    import cv2  # noqa: E402
except ImportError:  # pragma: no cover - optional [media] extra
    cv2 = None
import numpy as np  # noqa: E402
from tools.motion.runtime import project, recipe as recipe_mod, render  # noqa: E402

W, H, FPS, KEYS_PER_S = 1080, 1920, 24, 12


def _pack_dir() -> Path:
    return resolve_layout().brand_dir / "styles/archive-story-v1-9x16"
DEFAULT_LOOK = {"bar": "#2346B8", "count": "#5B8CFF", "ink": "#2a2420", "light": "#E6E2E6", "paper": "#F2ECE0",
                "vignette": 0.42, "lift": "#2b241e", "halftone_opacity": 0.16, "grain_opacity": 0.22,
                "grades": {"warm": "sepia(.22) saturate(.78) contrast(.96)",
                           "cool": "sepia(.06) saturate(.5) contrast(.98) hue-rotate(-8deg) brightness(.98)",
                           "none": "none"}}
GRADES = {"warm": "sepia(.22) saturate(.78) contrast(.96)",
          "cool": "sepia(.06) saturate(.5) contrast(.98) hue-rotate(-8deg) brightness(.98)",
          "none": "none"}
LEAD = 0.06   # a cut lands just before its first word


def key(t: float) -> float:
    return float(np.floor(t * KEYS_PER_S + 1e-4) / KEYS_PER_S)


class Spec:
    def __init__(self, path: Path):
        self.path = path
        self.base = path.parent
        self.d = json.loads(path.read_text())
        self.words = json.loads(self.p(self.d["words"]).read_text())["words"]
        self.rec = recipe_mod.load(self.p(self.d["recipe"])) if self.d.get("recipe") else None
        # the look comes from the style pack's tokens.json (archive-story-v1-9x16 by default), then the spec's own
        # "look" overrides; the values below are only the fallback when the pack can't be read
        look = dict(DEFAULT_LOOK)
        pack = self.d.get("style_pack")
        tok = (self.p(pack) if pack else _pack_dir()) / "tokens.json"
        if tok.is_file():
            col = json.loads(tok.read_text()).get("color", {})
            look.update({k: v for k, v in col.items() if k in DEFAULT_LOOK})
        look.update(self.d.get("look", {}))
        self.look = look

    def p(self, rel) -> Path:
        q = Path(rel).expanduser()
        return q if q.is_absolute() else (self.base / q).resolve()

    def t(self, at) -> float:
        """'w:N' -> word N's start; a number -> seconds."""
        if isinstance(at, str) and at.startswith("w:"):
            return float(self.words[int(at[2:])]["start"])
        return float(at)

    def end(self) -> float:
        return float(self.words[-1]["end"]) + float(self.d.get("tail_s", 0.6))


def crop_border(img: np.ndarray) -> np.ndarray:
    """Drop a generated 'print' border: near-white or near-black rows/columns at the edges."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(float)
    def edge(v):
        n = 0
        while n < len(v) // 8 and (v[n] > 222 or v[n] < 18):
            n += 1
        return n
    rows, cols = g.mean(1), g.mean(0)
    t, b = edge(rows), edge(rows[::-1])
    l, r = edge(cols), edge(cols[::-1])
    m = 12 if (t or b or l or r) else 0   # rounded corners sit inside the border: take a little more
    return img[t + m: img.shape[0] - b - m, l + m: img.shape[1] - r - m]


def cover(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    s = max(W / w, H / h)
    img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    y0, x0 = (img.shape[0] - H) // 2, (img.shape[1] - W) // 2
    return img[y0:y0 + H, x0:x0 + W]


def prep_assets(spec: Spec, out: Path) -> dict:
    """Plates cropped and cover-fitted to 1080x1920 (jpg, optionally brightened), cut-outs, photos and logos as they
    are, grain frames."""
    out.mkdir(parents=True, exist_ok=True)
    used_plates = {s["plate"] for s in spec.d["scenes"] if isinstance(s.get("plate"), str)}
    used_plates |= {s["ghost"]["src"] for s in spec.d["scenes"] if s.get("ghost")}
    gain = spec.d.get("plate_gain", {})
    files, sizes = {}, {}
    for name, rel in spec.d["assets"].items():
        src = spec.p(rel)
        if name in used_plates:
            img = cover(crop_border(cv2.imread(str(src))))
            if name in gain:   # lift a dark plate so ink type reads on it (gamma, keeps the whites)
                img = np.clip(255 * (img / 255.0) ** (1 / gain[name]), 0, 255).astype(np.uint8)
            dst = out / f"{name}.jpg"
            cv2.imwrite(str(dst), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        else:
            dst = out / f"{name}{src.suffix.lower()}"
            dst.write_bytes(src.read_bytes())
            im = cv2.imread(str(src), cv2.IMREAD_UNCHANGED)
            sizes[name] = (im.shape[1], im.shape[0])
        files[name] = dst
    rng = np.random.default_rng(7)
    for k in range(6):
        g = rng.normal(128, 38, (H // 2, W // 2)).clip(0, 255).astype(np.uint8)
        cv2.imwrite(str(out / f"grain{k}.png"), cv2.GaussianBlur(g, (0, 0), 0.6))
        files[f"grain{k}"] = out / f"grain{k}.png"
    return {"files": files, "sizes": sizes}


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def line_html(spec: Spec, sid: str, n: int, ln: dict) -> str:
    a, b = ln["w"]
    face = "Instrument Serif" if ln.get("face") == "roman" else "Instrument Serif Italic"
    style = ln.get("style", "bar")
    size = ln.get("size", 64)
    if ln.get("align") == "center":
        pos = f"left:0; width:{W}px; text-align:center; top:{ln['y']}px;"
    else:
        pos = f"left:{ln['x']}px; top:{ln['y']}px;"
    parts = []
    for i in range(a, b):
        w = spec.words[i]
        txt, t0, t1 = w["w"], spec.t(f"w:{i}"), float(w["end"])
        if ln.get("typed"):   # characters type on across the word
            step = max(1 / KEYS_PER_S, (t1 - t0) / max(1, len(txt)))
            parts.append("".join(f'<span class="w" data-t="{t0 + k * step:.3f}">{esc(c)}</span>' for k, c in enumerate(txt)))
        else:
            parts.append(f'<span class="w" data-t="{t0:.3f}">{esc(txt)}</span>')
    first = spec.t(f"w:{a}")
    last_end = float(spec.words[b - 1]["end"])
    return (f'<div class="ln {style}" id="{sid}-ln{n}" data-t="{first:.3f}" data-done="{last_end:.3f}" '
            f'data-size="{size}" style="{pos} font-family:\'{face}\'; font-size:{size}px;">'
            f'<span>{" ".join(parts)}</span></div>')


def item_html(spec: Spec, sid: str, it: dict, sizes: dict, files: dict) -> str:
    iid = f"{sid}-{it['id']}"
    sw, sh = sizes[it["src"]]
    w = it["w"]
    h = w * sh / sw
    shadow = ""
    if it.get("shadow"):
        shadow = (f'<div class="shadow" style="left:{w * 0.08:.0f}px; top:{h - 26:.0f}px; width:{w * 0.84:.0f}px; '
                  f'height:{max(30, w * 0.1):.0f}px;"></div>')
    screen = ""
    if it.get("screen"):
        # the screen's content is a flat rectangle mapped onto the screen's four corners by a homography (CSS
        # matrix3d), so painted frames and typed code follow the glass in perspective (Sid, rough v06: "the
        # perception of the text that is coming on is not correct on the laptop screen")
        sc = it["screen"]
        k = w / sw
        q = np.float32([(x * k, y * k) for x, y in sc["quad"]])          # TL, TR, BR, BL in item px
        cw = float(max(np.linalg.norm(q[1] - q[0]), np.linalg.norm(q[2] - q[3])))
        ch = float(max(np.linalg.norm(q[3] - q[0]), np.linalg.norm(q[2] - q[1])))
        Hm = cv2.getPerspectiveTransform(np.float32([[0, 0], [cw, 0], [cw, ch], [0, ch]]), q)
        Hm = Hm / Hm[2, 2]
        m3d = [Hm[0, 0], Hm[1, 0], 0, Hm[2, 0], Hm[0, 1], Hm[1, 1], 0, Hm[2, 1], 0, 0, 1, 0, Hm[0, 2], Hm[1, 2], 0, Hm[2, 2]]
        mat = "matrix3d(" + ",".join(f"{v:.8f}" for v in m3d) + ")"
        inner = (f'<img src="assets/{files[sc["src"]].name}" style="position:absolute; left:0; top:0; width:{cw:.0f}px; '
                 f'height:{ch:.0f}px; object-fit:cover;" />' if sc.get("src") else "")
        if sc.get("mode", "paint") == "paint":
            inner += (f'<div class="unpainted" data-top="0" data-h="{ch:.1f}"></div><div class="beam"></div>')
        else:
            inner += f'<div class="code" style="left:0; top:0; width:{cw:.0f}px; height:{ch:.0f}px; box-sizing:border-box;"></div>'
        screen = (f'<div class="scr" id="{iid}-scr" style="width:{cw:.0f}px; height:{ch:.0f}px; overflow:hidden; '
                  f'transform-origin:0 0; transform:{mat};">{inner}</div>')
    vis = "hidden" if it.get("hidden") else "visible"
    cls = "it print" if it.get("print") else "it"
    rot = f" rotate:{it['rot']}deg;" if it.get("rot") else ""
    return (f'<div class="{cls}" id="{iid}" data-vis="{vis}" style="left:{it["x"]}px; top:{it["y"]}px; width:{w:.0f}px; '
            f'height:{h:.0f}px; z-index:{it.get("z", 1)};{rot}">{shadow}<img src="assets/{files[it["src"]].name}" '
            f'style="position:absolute; left:0; top:0; width:{w:.0f}px;" />{screen}</div>')


def event_data(spec: Spec, sid: str, ev: dict, sizes: dict, files: dict, t0: float, idx: int) -> tuple[dict, str]:
    """JS data for one event plus any HTML it needs."""
    e = {k: v for k, v in ev.items() if k not in ("at", "back", "until")}
    e["at"] = key(spec.t(ev["at"])) if "at" in ev else t0
    if "back" in ev:
        e["back"] = key(spec.t(ev["back"]))
    if "until" in ev:
        e["until"] = key(spec.t(ev["until"]))
    if "item" in ev:
        e["item"] = f"{sid}-{ev['item']}"
    html = ""
    k = ev["kind"]
    rng = np.random.default_rng(1000 + idx + 37 * len(sid))
    if k == "count":
        if ev.get("steps"):
            e["steps"] = [[key(spec.t(a)), v] for a, v in ev["steps"]]
        e["id"] = f"{sid}-count{idx}"
        html = (f'<div class="ln count" id="{e["id"]}" style="left:0; width:{W}px; text-align:center; top:{ev["y"]}px; '
                f'font-family:\'Instrument Serif\'; font-size:{ev.get("size", 120)}px;"><span>{esc(ev.get("prefix", ""))}0</span></div>')
    elif k == "stack":
        sw, sh = sizes[ev["src"]]
        w = ev["w"]
        e["ids"] = []
        for i in range(ev["n"]):
            cid = f"{sid}-stack{idx}-{i}"
            e["ids"].append(cid)
            cols = ev.get("cols", 1)   # a pile: fill a row of `cols` boxes, then the next row up
            c, r = i % cols, i // cols
            x = ev["x"] + ev.get("colw", w) * c + ev.get("dx", 0) * r + (ev.get("jitter", 0) * ((i * 37) % 7 - 3))
            y = ev["y"] + ev.get("dy", 0) * r
            html += (f'<img class="it" id="{cid}" src="assets/{files[ev["src"]].name}" style="left:{x:.0f}px; '
                     f'top:{y:.0f}px; width:{w}px; z-index:{ev.get("z", 2) + i}; visibility:hidden;" />')
    elif k == "pile":   # towers of the same object that grow by one layer per boom (Sid: "boom, boom, boom... stack them up")
        sw, sh = sizes[ev["src"]]
        w = ev["w"]
        h = w * sh / sw
        e["booms"] = [key(spec.t(b)) for b in ev["booms"]]
        e["ids"] = []
        per = ev.get("per", 1)
        towers = sorted(ev["towers"], key=lambda tw: tw[1])        # back (higher on screen) first
        for ti, (tx, ty) in enumerate(towers):
            for b in range(len(e["booms"])):
                for j in range(per):
                    layer = b * per + j
                    cid = f"{sid}-pile{idx}-{ti}-{layer}"
                    e["ids"].append([cid, b, j])
                    y = ty - layer * ev.get("dy", 22)
                    jit = ((layer * 37 + ti * 11) % 9 - 4) * ev.get("jitter", 1.5)
                    html += (f'<img class="it pilechip" id="{cid}" src="assets/{files[ev["src"]].name}" style="left:{tx + jit:.0f}px; '
                             f'top:{y:.0f}px; width:{w}px; z-index:{100 + int(ty) + layer}; visibility:hidden;" />')
    elif k == "calendar":   # a tear-off pad: one page per step, the old page tears away when the next one lands
        e["pages"] = []
        x, y, w = ev["x"], ev["y"], ev.get("w", 520)   # 420 was too narrow for a 4-digit year at 260 px (cold-author run 1)
        for i, pg in enumerate(ev["pages"]):
            pid = f"{sid}-cal{idx}-{i}"
            e["pages"].append({"id": pid, "at": key(spec.t(pg["at"]))})
            html += (f'<div class="calpage" id="{pid}" style="left:{x}px; top:{y}px; width:{w}px;">'
                     f'<div class="calhead">{esc(ev.get("head", ""))}</div><div class="calbig" style="font-size:{cal_fit(pg["big"], w)}px;">{esc(pg["big"])}</div>'
                     f'<div class="calsmall">{esc(pg.get("small", ""))}</div></div>')
    elif k == "flow":
        e["ids"] = [f"{sid}-g{idx}-{i}" for i in range(ev.get("n", 26))]
        glyphs = ev.get("glyphs", "0123456789+×=Σπ∫√%")
        for i, gid in enumerate(e["ids"]):
            html += (f'<div class="glyph" id="{gid}" style="font-size:{48 + (i * 13) % 40}px;">'
                     f'{glyphs[(i * 7) % len(glyphs)]}</div>')
    elif k == "timeline":
        e["line"] = f"{sid}-tl{idx}"
        col = f" background:{ev['color']};" if ev.get("color") else ""
        html = f'<div class="tl" id="{e["line"]}" style="left:{ev["x0"]}px; top:{ev["y"]}px; width:0;{col}"></div>'
        pins = []
        for i, pn in enumerate(ev["pins"]):
            pid = f"{sid}-pin{idx}-{i}"
            pins.append({"id": pid, "at": key(spec.t(pn["at"]))})
            img = (f'<img src="assets/{files[pn["src"]].name}" style="width:{pn.get("w", 200)}px; display:block;" />'
                   if pn.get("src") else "")
            label = f'<div class="pinlabel">{esc(pn.get("label", ""))}</div>' if pn.get("label") else ""
            html += (f'<div class="pin" id="{pid}" style="left:{pn["x"]}px; top:{pn["y"]}px; '
                     f'transform:rotate({pn.get("rot", 0)}deg);">{img}{label}</div>')
        e["pins"] = pins
    elif k == "blink":   # status lights on a machine: dots that switch on and off by key
        e["ids"] = []
        for i in range(ev.get("n", 18)):
            did = f"{sid}-led{idx}-{i}"
            e["ids"].append(did)
            x, y = ev["x"] + rng.uniform(0, ev["w"]), ev["y"] + rng.uniform(0, ev["h"])
            col = ["#7CFF7A", "#FFB547", "#7CFF7A", "#9BE7FF"][i % 4]
            html += (f'<div class="led" id="{did}" style="left:{x:.0f}px; top:{y:.0f}px; background:{col}; '
                     f'box-shadow:0 0 10px 3px {col}aa;"></div>')
    elif k == "dust":    # motes floating in the light
        e["ids"] = []
        e["p"] = []
        for i in range(ev.get("n", 40)):
            did = f"{sid}-dust{idx}-{i}"
            e["ids"].append(did)
            e["p"].append([round(rng.uniform(0, W)), round(rng.uniform(0, H)), round(rng.uniform(-14, 14), 1),
                           round(rng.uniform(-26, -6), 1), round(rng.uniform(2, 6), 1)])
            html += f'<div class="dust" id="{did}"></div>'
    elif k == "rays":    # a diagonal shaft of light that breathes
        e["id"] = f"{sid}-rays{idx}"
        html = (f'<div class="rays" id="{e["id"]}" style="left:{ev.get("x", 120)}px; width:{ev.get("width", 380)}px; '
                f'transform:rotate({ev.get("deg", 24)}deg); opacity:{ev.get("opacity", .22)};"></div>')
    elif k == "steam":   # soft wisps rising and fading
        e["ids"] = [f"{sid}-steam{idx}-{i}" for i in range(7)]
        for gid in e["ids"]:
            html += f'<div class="steam" id="{gid}" style="left:{ev["x"]}px; top:{ev["y"]}px;"></div>'
    return e, html


def build(spec: Spec, assets: dict) -> tuple[str, str, str, float, list]:
    files, sizes = assets["files"], assets["sizes"]
    T = spec.end()
    scenes = spec.d["scenes"]
    starts = [0.0] + [key(spec.t(s["at"]) - LEAD) for s in scenes[1:]]
    ends = starts[1:] + [T]
    rec = spec.rec
    keys_prog = rec["moves"][0]["keys_progress"] if rec else [0, 1]
    zr = rec["camera"]["zoom_out_ratio"] if rec else 1.36
    fx = rec["camera"]["fixed_point_frac"] if rec else [0.5, 0.0]
    html, meta = [], []
    for s, t0, t1 in zip(scenes, starts, ends):
        sid = s["id"]
        base, layers = [], {}
        if isinstance(s.get("plate"), str):
            mirror = ' style="transform:scaleX(-1);"' if s.get("mirror") else ""
            base.append(f'<img class="full" src="assets/{files[s["plate"]].name}"{mirror} />')
        elif isinstance(s.get("plate"), dict):
            base.append(f'<div class="full" style="background:{s["plate"]["color"]};"></div>')
        if s.get("ghost"):
            g = s["ghost"]
            base.append(f'<img class="full ghost" src="assets/{files[g["src"]].name}" style="opacity:{g.get("opacity", .3)};" />')
            base.append('<div class="full fog"></div>')
        for it in s.get("items", []):
            d = float(it.get("depth", 1.0))
            (base if d == 1.0 else layers.setdefault(d, [])).append(item_html(spec, sid, it, sizes, files))
        evs = []
        for i, ev in enumerate(s.get("events", [])):
            e, h = event_data(spec, sid, ev, sizes, files, t0, i)
            evs.append(e)
            base.append(h)
        text = [line_html(spec, sid, n, ln) for n, ln in enumerate(s.get("lines", []))]
        src = f'<div class="srcchip">{esc(s["source"])}</div>' if s.get("source") else ""
        cam = s.get("camera", {"kind": "hold", "scale": 1.0})
        origin = cam.get("origin") or ([fx[0] * W, fx[1] * H] if cam["kind"] in ("pullback", "pullin") else [W / 2, H / 2])
        meta.append({"id": sid, "t0": t0, "t1": t1, "cam": {**cam, "origin": origin, "ratio": cam.get("ratio", zr)},
                     "ev": evs, "items": [f"{sid}-{it['id']}" for it in s.get("items", [])],
                     "trans": s.get("trans")})
        back = sorted(d for d in layers if d < 1)
        front = sorted(d for d in layers if d > 1)
        lay = lambda d, parts: f'<div class="cam" data-depth="{d}">{"".join(parts)}</div>'
        # type rides the main plane's camera but sits above every layer, so nothing in front can cover a word
        # (Sid, rough v06: "held" was behind the engineer)
        stack = [lay(d, layers[d]) for d in back] + [lay(1.0, base)] + [lay(d, layers[d]) for d in front] + \
                [f'<div class="cam txt" data-depth="1.0">{"".join(text)}</div>']
        grade = spec.look["grades"][s.get("grade", "warm")]
        html.append(f'<div class="shot" id="{sid}"><div class="grade" style="filter:{grade};">'
                    f'{"".join(stack)}</div>{src}</div>')
    body = f'<div id="scenes">{"".join(html)}</div>' + """
<div id="flash"></div><div id="white"></div>
<div class="full fin" id="lift"></div>
<div class="full fin" id="halftone"></div>
<img class="full fin" id="grain" src="assets/grain0.png" />
<div class="full fin" id="vig"></div>"""
    L = spec.look
    css = f"""
.full {{ position:absolute; left:0; top:0; width:{W}px; height:{H}px; object-fit:cover; }}
.shot {{ position:absolute; inset:0; overflow:hidden; display:none; }}
.grade, .cam {{ position:absolute; left:0; top:0; width:{W}px; height:{H}px; }}
.it {{ position:absolute; transform-origin:50% 50%; filter:brightness(.93) saturate(.92); }}
.it.print {{ background:#F1ECE2; padding:16px 16px 16px; box-sizing:content-box; box-shadow:0 18px 40px rgba(0,0,0,.45); }}
.it.print > img {{ position:relative !important; display:block; }}
.shadow {{ position:absolute; border-radius:50%; background:rgba(20,14,10,.55); filter:blur(22px); }}
.ln {{ position:absolute; white-space:nowrap; line-height:1.0; z-index:20; }}
.ln.bar > span, .ln.count > span {{ background:{L['bar']}; color:{L['light']}; padding:.02em .22em .08em; letter-spacing:-.045em; display:inline-block; }}
.ln.count > span {{ background:{L['count']}; color:#0B0D12; letter-spacing:-.02em; }}
.ln.ink > span {{ color:{L['ink']}; letter-spacing:-.04em; background:{L['paper']}; padding:.04em .24em .1em;
                  display:inline-block; box-shadow:0 6px 18px rgba(0,0,0,.28); }}
.ln.light > span {{ color:{L['light']}; letter-spacing:-.04em; text-shadow:0 2px 18px rgba(0,0,0,.75), 0 0 4px rgba(0,0,0,.6); }}
.ghost {{ filter:grayscale(1) blur(1px) contrast(.8); }}
.fog {{ background:radial-gradient(ellipse at 50% 45%, rgba(240,236,232,.92) 0%, rgba(236,231,226,.55) 55%, rgba(236,231,226,.15) 100%); }}
.scr {{ position:absolute; left:0; top:0; }}
.unpainted {{ position:absolute; left:0; width:100%; height:100%; background:#24282a; box-shadow:inset 0 0 60px rgba(0,0,0,.6); }}
.beam {{ position:absolute; left:0; width:100%; height:5px; background:rgba(210,235,255,.85); filter:blur(1.5px); visibility:hidden; }}
.code {{ position:absolute; background:#101418; padding:22px 26px; font-family:'JetBrains Mono'; font-size:40px; line-height:1.45; color:#8fd18f; white-space:pre; overflow:hidden; }}
.glyph {{ position:absolute; font-family:'Instrument Serif'; color:{L['light']}; text-shadow:0 0 14px rgba(150,190,255,.6); visibility:hidden; z-index:15; }}
.tl {{ position:absolute; height:6px; background:{L['ink']}; border-radius:3px; z-index:5; }}
.pin {{ position:absolute; background:#F2EEE6; padding:10px 10px 8px; box-shadow:0 10px 26px rgba(0,0,0,.35); visibility:hidden; z-index:6; transform-origin:50% 50%; }}
.pinlabel {{ font-family:'Instrument Serif'; font-size:40px; color:{L['ink']}; text-align:center; margin-top:4px; }}
.calpage {{ position:absolute; background:#F4EFE5; box-shadow:0 14px 34px rgba(0,0,0,.4); visibility:hidden; transform-origin:50% 0; text-align:center; padding-bottom:22px; }}
.calhead {{ background:{L['bar']}; color:{L['light']}; font-family:'Inter'; font-weight:700; font-size:40px; letter-spacing:.14em; padding:16px 0; }}
.calbig {{ font-family:'Instrument Serif'; color:{L['ink']}; font-size:260px; line-height:1.0; margin-top:6px; }}
.calsmall {{ font-family:'Instrument Serif Italic'; color:{L['ink']}; font-size:52px; }}
.led {{ position:absolute; width:9px; height:9px; border-radius:50%; z-index:4; }}
.dust {{ position:absolute; border-radius:50%; background:rgba(255,246,226,.75); filter:blur(.6px); z-index:9; }}
.rays {{ position:absolute; top:-300px; height:2600px; transform-origin:50% 0; z-index:8; mix-blend-mode:screen;
        background:linear-gradient(90deg, transparent, rgba(255,236,200,.9) 45%, rgba(255,236,200,.9) 55%, transparent); filter:blur(18px); }}
.steam {{ position:absolute; width:120px; height:120px; border-radius:50%; background:radial-gradient(circle, rgba(255,255,255,.55), transparent 70%); z-index:9; visibility:hidden; }}
.srcchip {{ position:absolute; left:0; width:{W}px; text-align:center; top:1735px; font-family:'Inter'; font-size:26px; color:rgba(244,240,234,.92); letter-spacing:.01em; z-index:30; text-shadow:0 1px 8px rgba(0,0,0,.85), 0 0 3px rgba(0,0,0,.8); }}
#flash {{ position:absolute; inset:0; visibility:hidden; backdrop-filter:invert(1) hue-rotate(180deg) saturate(1.6); z-index:40; }}
#white {{ position:absolute; inset:0; visibility:hidden; background:#FFF8EC; z-index:39; }}
#lift {{ background:{L['lift']}; mix-blend-mode:lighten; z-index:41; }}
#halftone {{ background-image:radial-gradient(circle, rgba(0,0,0,.55) 1.1px, transparent 1.7px); background-size:5px 5px; mix-blend-mode:multiply; opacity:{L['halftone_opacity']}; z-index:42; }}
#grain {{ mix-blend-mode:overlay; opacity:{L['grain_opacity']}; z-index:43; }}
#vig {{ background:radial-gradient(ellipse at 50% 48%, transparent 58%, rgba(18,12,8,{L['vignette']}) 100%); z-index:44; }}
"""
    code_lines = json.dumps(spec.d.get("code_lines", [
        "for epoch in range(90):", "  for batch in images:", "    out = net.forward(batch)", "    loss = cross_entropy(out, y)",
        "    loss.backward()", "    sgd.step(lr=0.01)", "  print(epoch, top5_error)", "", "# conv1: 96 kernels 11x11"]))
    js = JS.replace("__SC__", json.dumps(meta)).replace("__KEYS__", json.dumps(keys_prog)).replace("__CODE__", code_lines)
    return body, js, css, T, meta


JS = r"""
const $ = id => document.getElementById(id);
const SC = __SC__, KEYS = __KEYS__, CODE = __CODE__;
const shots = SC.map(s => $(s.id)), words = [...document.querySelectorAll('.w')], lines = [...document.querySelectorAll('.ln:not(.count)')];
const grain = $('grain');
const key = t => Math.floor(t * 12 + 1e-4) / 12;
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const E = {'linear': p => p, 'circ.out': p => Math.sqrt(1 - (p - 1) ** 2), 'sine.inOut': p => -(Math.cos(Math.PI * p) - 1) / 2,
           'power2.out': p => 1 - (1 - p) ** 3, 'power2.in': p => p ** 3};
const circOut = E['circ.out'];
const nk = (tq, at) => Math.round((tq - at) * 12);          // keys since a cue
const H01 = n => { const x = Math.sin(n * 12.9898) * 43758.5453; return x - Math.floor(x); };   // stable hash
document.querySelectorAll('.code').forEach(c => c.textContent = '');
function camState(s, tq) {
  const c = s.cam; let sc = 1, tx = 0, ty = 0;
  const k = Math.min(KEYS.length - 1, Math.max(0, Math.floor((tq - s.t0) * 12)));
  const u = clamp((tq - s.t0) / Math.max(0.1, s.t1 - s.t0));
  if (c.kind === 'pullback') sc = c.ratio - (c.ratio - 1) * KEYS[k];
  else if (c.kind === 'pullin') sc = 1 + (c.ratio - 1) * KEYS[k];
  else if (c.kind === 'push') sc = c.from + (c.to - c.from) * (E[c.ease || 'linear'])(u);
  else if (c.kind === 'move') { const p = (E[c.ease || 'sine.inOut'])(clamp((tq - s.t0) / (c.dur || Math.max(0.1, s.t1 - s.t0))));
    sc = c.from[0] + (c.to[0] - c.from[0]) * p; tx = c.from[1] + (c.to[1] - c.from[1]) * p; ty = c.from[2] + (c.to[2] - c.from[2]) * p; }
  else sc = c.scale || 1;
  return {sc, tx, ty, o: c.origin};
}
function camera(s, tq) {
  const st = camState(s, tq);
  $(s.id).querySelectorAll('.cam').forEach(el => { const d = +el.dataset.depth;
    const sd = 1 + (st.sc - 1) * d;
    el.style.transformOrigin = `${st.o[0]}px ${st.o[1]}px`; el.style.transform = `translate(${st.tx * d}px, ${st.ty * d}px) scale(${sd})`; });
}
function events(s, tq) {
  const st = {}; s.items.forEach(id => st[id] = {dx: 0, dy: 0, r: 0, s: 1, v: $(id).dataset.vis !== 'hidden'});
  let dim = 1;
  for (const e of s.ev) {
    const on = tq >= e.at - 1e-6, k = nk(tq, e.at), u = tq - e.at;
    const it = e.item ? st[e.item] : null;
    switch (e.kind) {
      case 'drop': if (on) it.dy += (e.g || 20) * (k + 1) ** 2; break;
      case 'tip': if (on) { it.r += Math.min(e.deg || 26, 9 * (k + 1)); if (k >= 3) it.dy += 20 * (k - 2) ** 2; } break;
      case 'slide': { let p = on ? clamp(u / (e.dur || 0.33)) : 0; p = p * p;
        if (e.back !== undefined && tq >= e.back - 1e-6) p = 1 - circOut(clamp((tq - e.back) / (e.dur || 0.33)));
        it.dx += e.dx * p; it.r += (e.spin || 0) * p; break; }
      case 'enter': { if (!on) { it.v = false; break; } it.v = true; const p = circOut(clamp(u / (e.dur || 0.33)));
        it.dx += (e.dx || 0) * (1 - p); it.dy += (e.dy || 0) * (1 - p); it.r += (e.spin || 0) * (1 - p); break; }
      case 'appear': it.v = on; break;
      case 'walk': if (on) { const p = clamp(u / e.dur); it.dx += (e.dx || 0) * p; it.dy += (e.dy || 0) * p; it.s *= 1 + ((e.s || 1) - 1) * p; } break;
      case 'bob': if (on) { it.dy += (e.amp || 10) * Math.sin(2 * Math.PI * u / (e.period || 2.4)); } break;
      case 'sway': if (on) { it.r += (e.deg || 3) * Math.sin(2 * Math.PI * u / (e.period || 1.6)); } break;
      case 'ken': if (on) { const p = clamp(u / (e.dur || 4)); it.dx += (e.dx || 0) * p; it.dy += (e.dy || 0) * p; it.s *= 1 + (e.ds || 0) * p; } break;
      case 'flash': if (on && tq < e.at + 0.083) $('flash').dataset.on = '1'; break;
      case 'white': if (on && tq < e.at + 0.083) $('white').dataset.on = '1'; break;
      case 'dim': if (on) { const lv = e.levels || [1, .62, .45, .34]; dim = lv[Math.min(k + 1, lv.length - 1)]; } break;
      case 'flicker': if (on) { const h = H01(Math.floor(tq * 12) + 7); if (h > .86) dim = Math.min(dim, .8 + .1 * h); } break;
      case 'count': { const el = $(e.id); el.style.visibility = on ? 'visible' : 'hidden';
        let v;
        if (e.steps) { let last = null; for (const st of e.steps) if (tq >= st[0] - 1e-6) last = st; v = last ? last[1] : 0;
          const kk = last ? Math.round((tq - last[0]) * 12) : 9; el.style.scale = kk < 2 ? 1.12 - 0.06 * kk : 1; }
        else { const p = on ? clamp(u / (e.dur || 1.0)) : 0; v = Math.round(e.to * (1 - (1 - p) ** 3)); }
        el.firstChild.textContent = (e.prefix || '') + v.toLocaleString('en-US') + (e.suffix || ''); break; }
      case 'pile': { let last = -1; e.booms.forEach((b, i) => { if (tq >= b - 1e-6) last = i; });
        e.ids.forEach(([id, b, j]) => { const el = $(id), tb = e.booms[b] + j * 0.083, q = tq >= tb - 1e-6;
          el.style.visibility = q ? 'visible' : 'hidden'; const kk = Math.round((tq - tb) * 12);
          el.style.translate = q && kk < 2 ? `0 ${-(e.fall || 160) * (1 - kk / 2)}px` : '0 0'; });
        if (last >= 0) { const kk = Math.round((tq - e.booms[last]) * 12);           // the frame jolts on each boom
          if (kk < 2) { const a = (e.shake || 10) * (kk ? -0.5 : 1); $(s.id).style.translate = `${a}px ${a * 0.6}px`; } } break; }
      case 'calendar': e.pages.forEach((pg, i) => { const el = $(pg.id), next = e.pages[i + 1];
        const shown = tq >= pg.at - 1e-6; let tr = '', vis = shown;
        if (next && tq >= next.at - 1e-6) { const kk = Math.round((tq - next.at) * 12);   // the page tears off and falls
          if (kk >= 5) vis = false; else tr = `translate(${40 * kk}px, ${30 * kk * kk}px) rotate(${9 * kk}deg)`; }
        el.style.visibility = vis ? 'visible' : 'hidden'; el.style.transform = tr; el.style.zIndex = 50 - i; }); break;
      case 'paint': { const sc = $(e.item + '-scr'); if (!sc) break; const un = sc.querySelector('.unpainted'), b = sc.querySelector('.beam');
        const p = on ? clamp(u / (e.dur || 3.4)) : 0; const top = +un.dataset.top + p * +un.dataset.h;
        un.style.top = top + 'px'; b.style.top = (top - 3) + 'px'; b.style.visibility = on && p < 1 ? 'visible' : 'hidden'; break; }
      case 'code': { const sc = $(e.item + '-scr'); if (!sc) break; const c = sc.querySelector('.code');
        const chars = on ? Math.floor(u * (e.cps || 34)) : 0; c.textContent = CODE.join('\n').slice(0, chars) + (on && Math.floor(tq * 4) % 2 ? '▌' : ''); break; }
      case 'stack': e.ids.forEach((id, i) => { const el = $(id), ti = e.at + i * (e.every || 0.167); const q = on && tq >= ti - 1e-6;
        el.style.visibility = q ? 'visible' : 'hidden'; const kk = Math.round((tq - ti) * 12); el.style.translate = q && kk < 2 ? `0 ${-60 + 30 * kk}px` : '0 0'; }); break;
      case 'flow': e.ids.forEach((id, i) => { const g = $(id), t0 = e.at + (i % 13) * 0.083 + Math.floor(i / 13) * 0.5;
        const live = tq >= t0 && tq < (e.until || 1e9); g.style.visibility = live ? 'visible' : 'hidden'; if (!live) return;
        const uu = tq - t0, ang = -Math.PI / 2 + ((i * 53) % 100 - 50) / 100 * 1.6, sp = 260 + (i * 31) % 180;
        g.style.left = (e.x + Math.cos(ang) * sp * uu) + 'px'; g.style.top = (e.y + Math.sin(ang) * sp * uu) + 'px'; g.style.opacity = clamp(1.4 - uu * 0.5); }); break;
      case 'timeline': { const l = $(e.line), p = on ? clamp(u / (e.dur || 2.4)) : 0; l.style.width = ((e.x1 - e.x0) * p) + 'px';
        e.pins.forEach(pn => { const el = $(pn.id), q = tq >= pn.at - 1e-6; el.style.visibility = q ? 'visible' : 'hidden';
          const pp = q ? circOut(clamp((tq - pn.at) / 0.25)) : 0; el.style.scale = 0.6 + 0.4 * pp; }); break; }
      case 'blink': e.ids.forEach((id, i) => $(id).style.opacity = on && H01(i * 31 + Math.floor(tq * 12) * (i % 3 + 1)) > 0.35 ? 1 : 0.12); break;
      case 'dust': e.ids.forEach((id, i) => { const p = e.p[i], el = $(id); const tt = on ? u : 0;
        el.style.width = el.style.height = p[4] + 'px'; el.style.left = (p[0] + p[2] * tt) + 'px'; el.style.top = (((p[1] + p[3] * tt) % 1920) + 1920) % 1920 + 'px';
        el.style.opacity = on ? 0.35 + 0.5 * H01(i + Math.floor(tq * 12)) : 0; }); break;
      case 'rays': { const el = $(e.id); el.style.opacity = on ? (e.opacity || .22) * (0.75 + 0.25 * Math.sin(u * 1.7)) : 0; el.style.translate = `${on ? 14 * Math.sin(u * 0.6) : 0}px 0`; break; }
      case 'steam': e.ids.forEach((id, i) => { const el = $(id), ph = ((u + i * 0.42) % 2.9) / 2.9; const live = on;
        el.style.visibility = live ? 'visible' : 'hidden'; el.style.translate = `${Math.sin(ph * 6 + i) * 22}px ${-ph * 260}px`; el.style.opacity = live ? (1 - ph) * 0.8 : 0; el.style.scale = 0.6 + ph * 1.2; }); break;
    }
  }
  for (const id of s.items) { const o = st[id], el = $(id);
    el.style.visibility = o.v ? 'visible' : 'hidden'; el.style.transform = `translate(${o.dx}px, ${o.dy}px) rotate(${o.r}deg) scale(${o.s})`; }
  // lights out dims the picture, never the words
  $(s.id).querySelectorAll('.cam > .full, .cam > .it').forEach(el => el.style.filter = dim < 1 ? `brightness(${0.93 * dim}) saturate(.92)` : '');
}
function transition(s, prev, tq) {
  // shots join with a move: the outgoing shot leaves while the incoming one arrives, over a few keys
  const a = $(s.id), b = prev ? $(prev.id) : null;
  a.style.transform = ''; a.style.filter = ''; a.style.opacity = '';
  if (!s.trans || !b) return false;
  const dur = s.trans.dur || 0.25, p = clamp((tq - s.t0) / dur);
  if (p >= 1) return false;
  const q = circOut(p), kind = s.trans.kind;
  b.style.display = 'block'; b.style.zIndex = 1; a.style.zIndex = 2;
  if (kind === 'push') { b.style.transform = `translateY(${-1920 * q}px)`; a.style.transform = `translateY(${1920 * (1 - q)}px)`; }
  else if (kind === 'rise') { b.style.transform = `translateY(${1920 * q}px)`; a.style.transform = `translateY(${-1920 * (1 - q)}px)`; }
  else if (kind === 'whip') { b.style.transform = `translateX(${-1080 * q}px)`; a.style.transform = `translateX(${1080 * (1 - q)}px)`;
    b.style.filter = a.style.filter = `blur(${18 * Math.sin(Math.PI * p)}px)`; }
  else if (kind === 'zoom') { // zoom through: the old shot rushes past the lens while the new one settles from closer in
    b.style.transform = `scale(${1 + 1.6 * q})`; b.style.opacity = 1 - q; b.style.filter = `blur(${10 * q}px)`;
    a.style.transform = `scale(${1.3 - 0.3 * q})`; a.style.filter = `blur(${8 * (1 - q)}px)`; }
  else if (kind === 'flash') { if (p < 0.5) $('white').dataset.on = '1'; }
  return true;
}
function renderAt(t) {
  const tq = key(t);
  $('flash').dataset.on = ''; $('white').dataset.on = '';
  shots.forEach(el => { el.style.display = 'none'; el.style.transform = ''; el.style.filter = ''; el.style.opacity = ''; el.style.zIndex = ''; el.style.translate = ''; });
  SC.forEach((s, i) => { const on = tq >= s.t0 - 1e-6 && tq < s.t1 - 1e-6; if (!on) return;
    shots[i].style.display = 'block'; camera(s, tq); events(s, tq);
    if (transition(s, SC[i - 1], tq)) { camera(SC[i - 1], tq); events(SC[i - 1], tq); } });
  $('flash').style.visibility = $('flash').dataset.on === '1' ? 'visible' : 'hidden';
  $('white').style.visibility = $('white').dataset.on === '1' ? 'visible' : 'hidden';
  words.forEach(w => w.style.visibility = tq >= key(+w.dataset.t) - 1e-6 ? 'visible' : 'hidden');
  lines.forEach(l => l.style.visibility = tq >= key(+l.dataset.t) - 1e-6 ? 'visible' : 'hidden');
  grain.src = `assets/grain${Math.floor(tq * 12) % 6}.png`;
}
const clk = { t: 0 };
tl.to(clk, { t: T, duration: T, ease: "none", onUpdate: () => renderAt(clk.t) }, 0);
window.addEventListener("hf-seek", e => renderAt(e.detail.time)); renderAt(0);
"""

MASK_CSS = """
.ln.ink > span, .ln.light > span, .ln.ink .w, .ln.light .w { color:#FF00FF !important; text-shadow:none !important; }
.ln.bar > span, .ln.bar .w { background:transparent !important; color:#FF00FF !important; }
.ln.count, .srcchip { display:none !important; }
#lift, #halftone, #grain, #vig, #flash, #white { display:none !important; }
.grade { filter:none !important; }
"""


def lum(rgb: np.ndarray) -> np.ndarray:
    c = rgb.astype(float) / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def check(spec: Spec, out: Path, body: str, js: str, css: str, T: float, fps: int, assets: dict, meta: list) -> dict:
    """Readability: for every ink or light line, at the moment it is fully on screen, find its glyphs (a render with
    that type in pure magenta and the finish off) and measure the WCAG contrast between the glyphs and a ring of
    background around them in the real render. Bars carry their own background and pass by design. Small type needs
    4.5:1, type 96 px and up 3:1 (Sid, 2026-10-22: "because the background is black, I can't read the text properly")."""
    import re
    lines = []
    for m in re.finditer(r'class="ln (ink|light|bar)" id="([^"]+)" data-t="[^"]+" data-done="([^"]+)" data-size="([^"]+)"', body):
        sid = m.group(2).split("-ln")[0]
        t1 = next(x["t1"] for x in meta if x["id"] == sid)   # a line whose last word ends at the cut: measure before it
        lines.append({"style": m.group(1), "id": m.group(2), "t": round(min(float(m.group(3)) + 0.12, t1 - 0.09), 3),
                      "size": int(m.group(4))})
        sh = next(x for x in meta if x["id"] == sid)
        if sh["cam"].get("kind") in ("pullback", "pullin"):   # zoomed 1.47x at one end: measure there too (run 2)
            first = float(re.search(r'data-t="([^"]+)"', m.group(0)).group(1))
            t_zoom = key(max(first, sh["t0"]) + 0.05) if sh["cam"]["kind"] == "pullback" else t1 - 0.09
            lines.append({"style": m.group(1), "id": m.group(2) + "@zoom", "t": round(t_zoom, 3), "size": int(m.group(4))})
    if not lines:
        return {"lines": [], "failures": []}
    times = sorted({ln["t"] for ln in lines if ln["t"] < T})
    fonts = ("Instrument Serif", "Instrument Serif Italic", "Inter", "JetBrains Mono")
    files = {p.name: p for p in assets["files"].values()}
    project.make(out / "check-mask", body, js, round(T, 3), css=css + MASK_CSS, fonts=fonts, assets=files, width=W, height=H, fps=fps)
    real = render.stills(out / "build", out / "check" / "real", times)
    mask = render.stills(out / "check-mask", out / "check" / "mask", times)
    by_t = {round(t, 3): (r, m) for t, r, m in zip(times, real, mask)}
    report = []
    for ln in lines:
        if ln["t"] >= T:
            continue
        r, m = by_t[ln["t"]]
        a, b = cv2.imread(str(r)), cv2.imread(str(m))
        bb, gg, rr = [b[..., i].astype(int) for i in range(3)]
        glyph = ((rr > 200) & (bb > 200) & (gg < 90)).astype(np.uint8)
        # only this line's glyphs: other lines of the same shot are on screen too; keep the band at its y
        ys = np.where(glyph.any(1))[0]
        if len(ys) == 0:
            report.append({**ln, "contrast": None, "note": "no glyphs found", "need": None, "ok": False}); continue
        n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(glyph, np.ones((9, 25), np.uint8)))
        # the band whose rows match the line's own size best: nearest to the line by y from the HTML is unknown after
        # the camera moves, so measure every text band and keep the worst: a shot is only as readable as its worst line
        worst = None
        for c in range(1, n):
            x, y, w, h, area = st[c]
            if area < 400:
                continue
            g = (lab[y:y + h, x:x + w] == c) & (glyph[y:y + h, x:x + w] > 0)
            ring = cv2.dilate(g.astype(np.uint8), np.ones((15, 15), np.uint8)) - cv2.dilate(g.astype(np.uint8), np.ones((5, 5), np.uint8))
            patch = cv2.cvtColor(a[y:y + h, x:x + w], cv2.COLOR_BGR2RGB)
            if g.sum() < 30 or ring.sum() < 30:
                continue
            lt, lb = np.median(lum(patch[g])), np.median(lum(patch[ring > 0]))
            cr = (max(lt, lb) + 0.05) / (min(lt, lb) + 0.05)
            if ln["style"] == "bar":   # a bar carries its own background: only its place on the frame is checked
                cr = 21.0
            if worst is None or cr < worst[0]:
                worst = (round(float(cr), 2), int(y), int(h))
        need = 3.0 if ln["size"] >= 96 else 4.5
        gx = np.where(glyph.any(0))[0]
        if len(gx) and (gx.min() < 24 or gx.max() > W - 24 or ys.min() < 40 or ys.max() > 1700):   # type off the frame or into the source chip
            report.append({**ln, "contrast": worst and worst[0], "need": need, "ok": False, "note": "type cut off at the frame edge"})
            continue
        report.append({**ln, "contrast": worst and worst[0], "band_y": worst and worst[1], "need": need,
                       "ok": bool(worst and worst[0] >= need)})   # unmeasured is a failure, never a pass
    fails = [r for r in report if r.get("ok") is False]
    res = {"lines": report, "failures": fails}
    (out / "check" / "contrast.json").write_text(json.dumps(res, indent=1))
    return res


EVENT_KINDS = {"drop", "tip", "slide", "enter", "appear", "walk", "bob", "sway", "ken", "flash", "white", "dim", "flicker",
               "count", "paint", "code", "stack", "flow", "timeline", "blink", "dust", "rays", "steam", "pile", "calendar"}
CAMERA_KINDS = {"pullback", "pullin", "push", "move", "hold"}
TRANS_KINDS = {"push", "whip", "zoom", "flash", "rise"}
LINE_STYLES = {"bar", "ink", "light"}


def validate(spec: Spec) -> list[str]:
    """Problems that would build a broken video: unknown kinds, missing assets, words out of range, events pointing at
    items the shot doesn't have. The build refuses to start while any are found."""
    probs, n = [], len(spec.words)
    names = set(spec.d.get("assets", {}))
    for name, rel in spec.d.get("assets", {}).items():
        if not spec.p(rel).is_file():
            probs.append(f"asset {name}: file not found ({rel})")

    def at_ok(where, at):
        if isinstance(at, str):
            if not at.startswith("w:") or not at[2:].isdigit():
                probs.append(f"{where}: cue {at!r} is not 'w:N' or seconds")
            elif not 0 <= int(at[2:]) < n:
                probs.append(f"{where}: word {at} out of range (0..{n - 1})")
    grades = spec.look.get("grades", {})
    prev = -1.0
    for s in spec.d.get("scenes", []):
        sid = s.get("id", "?")
        at_ok(f"{sid}.at", s.get("at", 0))
        try:
            t = spec.t(s.get("at", 0))
            if t < prev:
                probs.append(f"{sid}: starts before the shot ahead of it")
            prev = t
        except (IndexError, ValueError):
            pass
        pl = s.get("plate")
        if isinstance(pl, str) and pl not in names:
            probs.append(f"{sid}.plate: unknown asset {pl!r}")
        if s.get("ghost") and s["ghost"].get("src") not in names:
            probs.append(f"{sid}.ghost: unknown asset")
        if s.get("grade", "warm") not in grades:
            probs.append(f"{sid}.grade: {s.get('grade')!r} not in {sorted(grades)}")
        cam = s.get("camera", {"kind": "hold"})
        if cam.get("kind") not in CAMERA_KINDS:
            probs.append(f"{sid}.camera: unknown kind {cam.get('kind')!r}")
        if s.get("trans") and s["trans"].get("kind") not in TRANS_KINDS:
            probs.append(f"{sid}.trans: unknown kind {s['trans'].get('kind')!r}")
        items = {it.get("id") for it in s.get("items", [])}
        for it in s.get("items", []):
            if it.get("src") not in names:
                probs.append(f"{sid}.{it.get('id')}: unknown asset {it.get('src')!r}")
            if it.get("screen") and len(it["screen"].get("quad", [])) != 4:
                probs.append(f"{sid}.{it.get('id')}.screen: quad needs 4 corners")
        for e in s.get("events", []):
            k = e.get("kind")
            if k not in EVENT_KINDS:
                probs.append(f"{sid}: unknown event kind {k!r}")
            if "item" in e and e["item"] not in items:
                probs.append(f"{sid}.{k}: item {e['item']!r} is not in this shot")
            if "src" in e and e["src"] not in names:
                probs.append(f"{sid}.{k}: unknown asset {e['src']!r}")
            for key_ in ("at", "back", "until"):
                if key_ in e:
                    at_ok(f"{sid}.{k}.{key_}", e[key_])
            for b in e.get("booms", []):
                at_ok(f"{sid}.pile.booms", b)
            for st in e.get("steps", []):
                at_ok(f"{sid}.count.steps", st[0])
            for pg in e.get("pages", []) + e.get("pins", []):
                at_ok(f"{sid}.{k}.page", pg.get("at", 0))
                if pg.get("src") and pg["src"] not in names:
                    probs.append(f"{sid}.{k}: unknown asset {pg['src']!r}")
        for ln in s.get("lines", []):
            a, b = ln.get("w", [0, 0])
            if not (0 <= a < b <= n):
                probs.append(f"{sid}: line words {a}..{b} out of range or empty (0..{n})")
            if "x" not in ln and ln.get("align") != "center":
                probs.append(f"{sid}: a line needs x or align: center ({ln.get('w')})")
            if ln.get("style", "bar") not in LINE_STYLES:
                probs.append(f"{sid}: line style {ln.get('style')!r} not in {sorted(LINE_STYLES)}")
    return probs


_FONT_CACHE: dict = {}
_SIZE_CACHE: dict = {}


def spec_size(spec: Spec, name: str):
    """(width, height) of an asset's image, for checks that need item geometry."""
    rel = spec.d.get("assets", {}).get(name)
    if not rel:
        return None
    path = str(spec.p(rel))   # keyed by file, not by asset name: two specs can use one name for different pictures
    if path not in _SIZE_CACHE:
        im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        _SIZE_CACHE[path] = (im.shape[1], im.shape[0]) if im is not None else None
    return _SIZE_CACHE[path]


def text_width(text: str, size: int, roman: bool) -> float:
    """Rendered width of a caption bar in px: the font itself (Instrument Serif), the CSS letter-spacing (-0.045em)
    and the bar padding (0.22em each side). Falls back to an average-width estimate without PIL."""
    try:
        from PIL import ImageFont
        face = "InstrumentSerif-Regular.ttf" if roman else "InstrumentSerif-Italic.ttf"
        k = (face, size)
        if k not in _FONT_CACHE:
            _FONT_CACHE[k] = ImageFont.truetype(str(Path(project.__file__).parent / "fonts" / face), size)
        w = _FONT_CACHE[k].getlength(text)
    except Exception:
        w = len(text) * size * 0.40
    return w - 0.045 * size * max(0, len(text) - 1) + 0.44 * size


AMBIENT = {"blink", "dust", "rays", "steam", "bob", "sway", "ken", "flicker"}
STORY = EVENT_KINDS - AMBIENT - {"flash", "white"}


def shot_times(spec: Spec) -> list[tuple[float, float]]:
    scenes = spec.d.get("scenes", [])
    starts = [0.0] + [key(spec.t(s["at"]) - LEAD) for s in scenes[1:]]
    return list(zip(starts, starts[1:] + [spec.end()]))


def cal_fit(text: str, w: float, size: int = 260) -> int:
    """Font size for a calendar page's big text so it stays inside the page: a 4-digit year at 260 px overflowed a
    420 px page (Elon Part 2 v06, "2008" spilling off the card, Sid 2026-10-23). Instrument Serif digits are about
    0.43 em wide; 0.47 em plus 30 px each side keeps a margin."""
    n = max(1, len(str(text)))
    return int(min(size, (w - 60) / (0.47 * n)))


def lint(spec: Spec) -> dict:
    """Quality rules from Sid's notes on the first Archive Story video (NVIDIA v05-v08), on the spec alone (no render):
    every shot moves (a travelling camera, two or more moving pieces, a join), nothing holds long without a change,
    every spoken word is on screen, real photos are credited, a number shows the thing piling up, the video loops.
    Returns {"fail": [...], "warn": [...]} with one code per problem (compose-archive-story references/lessons.md)."""
    fail, warn = [], []
    scenes = spec.d.get("scenes", [])
    times = shot_times(spec)
    photos = {it.get("src") for s in scenes for it in s.get("items", []) if it.get("print") and not it.get("logo")}   # real photos
    for n, (s, (t0, t1)) in enumerate(zip(scenes, times)):
        sid, evs, items = s.get("id", "?"), s.get("events", []), s.get("items", [])
        cam = s.get("camera", {"kind": "hold"})
        moving_cam = cam.get("kind") in ("pullback", "pullin") or (
            cam.get("kind") == "move" and cam.get("from") != cam.get("to")) or (
            cam.get("kind") == "push" and cam.get("from") != cam.get("to"))
        if not moving_cam:
            fail.append({"code": "static_camera", "shot": sid})
        movers = len({(e["kind"], e.get("item")) for e in evs if e.get("kind") not in ("flash", "white")})
        movers += sum(1 for it in items if float(it.get("depth", 1.0)) != 1.0)
        movers += sum(1 for ln in s.get("lines", []) if ln.get("typed"))   # letters typing on are motion too
        if movers < 2:
            fail.append({"code": "few_moving_pieces", "shot": sid, "movers": movers,
                         "sid_said": "There are a lot of moving pieces (v05)"})
        if n and not s.get("trans"):
            warn.append({"code": "plain_cut", "shot": sid})
        dur = t1 - t0
        cues = {round(key(spec.t(e["at"])), 3) for e in evs if "at" in e and e.get("kind") in STORY}
        cues |= {round(key(spec.t(f"w:{ln['w'][0]}")), 3) for ln in s.get("lines", []) if ln.get("w")}
        for e in evs:   # each pin, boom, counter step and calendar page lands as its own change
            subs = [p.get("at") for p in e.get("pins", [])] + list(e.get("booms", [])) \
                + [st[0] for st in e.get("steps", [])] + [p.get("at") for p in e.get("pages", [])]
            cues |= {round(key(spec.t(a)), 3) for a in subs if a is not None}
        if dur > 4.6 and len(cues) < 3:
            fail.append({"code": "long_static_hold", "shot": sid, "seconds": round(dur, 2), "changes": len(cues)})
        kinds = {e.get("kind") for e in evs}
        if "count" in kinds and not kinds & {"pile", "stack", "enter", "slide", "drop", "calendar"}:
            warn.append({"code": "bare_counter", "shot": sid,
                         "sid_said": "I cannot parse 1 million sold here through this image (v06)"})

        for ln in s.get("lines", []):
            if int(ln.get("size", 64)) < 48:
                fail.append({"code": "type_too_small", "shot": sid, "size": ln.get("size")})
            a_, b_ = ln.get("w", [0, 0])
            text = " ".join(w["w"] for w in spec.words[a_:b_]) if 0 <= a_ < b_ <= len(spec.words) else ""
            width = text_width(text, int(ln.get("size", 64)), ln.get("face") == "roman")
            room = W - 2 * 24 - (int(ln["x"]) - 24 if "x" in ln and ln.get("align") != "center" else 0)
            if width > room:   # lines never wrap; measured with the font itself, --check confirms on pixels
                fail.append({"code": "line_too_wide", "shot": sid, "text": text[:40], "px": int(width), "room": int(room)})
            if int(ln.get("y", 0)) < 160 or int(ln.get("y", 0)) + 1.15 * int(ln.get("size", 64)) > 1700:
                fail.append({"code": "line_out_of_band", "shot": sid, "y": ln.get("y"),
                             "note": "type sits between y 160 and 1700 (the source chip is at 1735)"})
        for e in evs:
            if e.get("kind") == "count" and (int(e.get("y", 0)) < 160 or int(e.get("y", 0)) + 1.2 * int(e.get("size", 120)) > 1700):
                fail.append({"code": "count_out_of_band", "shot": sid, "y": e.get("y")})
            if e.get("kind") == "paint" and e.get("at") is not None:
                left = t1 - key(spec.t(e["at"]))
                if float(e.get("dur", 3.4)) > left + 0.05:
                    warn.append({"code": "paint_unfinished", "shot": sid, "dur": e.get("dur", 3.4), "shot_left": round(left, 2)})
        for it in items:
            sc = it.get("screen")
            if sc and sc.get("mode") == "code" and spec.d.get("code_lines"):
                q = sc["quad"]
                sw_ = (it["w"] / max(1, (spec_size(spec, it["src"]) or (it["w"], 0))[0])) * ((q[1][0] - q[0][0] + q[2][0] - q[3][0]) / 2)
                fits = int((sw_ - 52) / 24)
                longest = max(len(x) for x in spec.d["code_lines"])
                if longest > fits:
                    fail.append({"code": "code_line_too_long", "shot": sid, "longest": longest, "fits": fits})
        src = s.get("source") or ""
        if len(src) * 26 * 0.52 > W - 60:
            fail.append({"code": "source_too_long", "shot": sid, "chars": len(src)})
        if "code" in kinds and not spec.d.get("code_lines"):
            fail.append({"code": "code_default_lines", "shot": sid,
                         "note": "set the spec's code_lines; the default is AlexNet training code"})
        story = [e for e in evs if e.get("kind") in STORY] + [it for it in items if float(it.get("depth", 1.0)) != 1.0]
        if not story and cam.get("kind") not in ("pullback", "pullin") and not any(ln.get("typed") for ln in s.get("lines", [])):
            warn.append({"code": "only_ambient", "shot": sid, "note": "nothing acts out the line; only background motion"})

    for ph in sorted(photos):
        showing = [s for s in scenes if any(it.get("src") == ph for it in s.get("items", []))
                   or any(pn.get("src") == ph for e in s.get("events", []) for pn in e.get("pins", []))]
        if showing and not any(s.get("source") for s in showing):
            fail.append({"code": "uncredited_photo", "item": ph, "shots": [s.get("id") for s in showing]})
    shown = set()
    for s in scenes:
        for ln in s.get("lines", []):
            shown |= set(range(*ln["w"]))
        for e in s.get("events", []):
            if e.get("kind") == "count" and e.get("words"):   # a counter that shows the spoken number ("$5,000,000")
                shown |= set(range(*e["words"]))
    missing = [i for i in range(len(spec.words)) if i not in shown]
    if missing:   # every spoken word on screen (cold-author run 2 dropped "AlexNet," under the old 5% tolerance)
        fail.append({"code": "words_not_on_screen", "missing": len(missing), "of": len(spec.words),
                     "first": [spec.words[i]["w"] for i in missing[:8]]})
    if scenes and scenes[-1].get("camera", {}).get("kind") not in ("pullback", "pullin"):
        warn.append({"code": "no_loop", "note": "the last shot should replay the opening move so the video loops"})
    plain = sum(1 for w in warn if w["code"] == "plain_cut")
    if len(scenes) > 3 and plain > 0.25 * (len(scenes) - 1):
        fail.append({"code": "too_many_plain_cuts", "plain": plain, "of": len(scenes) - 1})
    # Each video is its own world (Sid on the Elon 2008 roughs, 2026-10-22: "they look exactly like our first video: the
    # computer logo, the door logo, the door that is there, the Tesla logo. This is so cheaply made"): no image from another
    # video's project or the shared style sample, no plate behind more than about 1 in 8 shots, no logos stuck on as paper.
    project = next((q for q in [spec.base, *spec.base.parents] if q.parent.name == "1-Projects"), None)
    assets = spec.d.get("assets", {})
    used = set()
    for s in scenes:
        pl = s.get("plate")
        if isinstance(pl, str):
            used.add(pl)
        if (s.get("ghost") or {}).get("src"):
            used.add(s["ghost"]["src"])
        used |= {it.get("src") for it in s.get("items", [])}
        used |= {pn.get("src") for e in s.get("events", []) for pn in e.get("pins", [])} | {e.get("src") for e in s.get("events", []) if e.get("src")}
    for name in sorted(n for n in used if n in assets):
        path = spec.p(assets[name])
        foreign = ("creator-studies" in path.parts) or (project is not None and "1-Projects" in path.parts and project not in path.parents)
        if foreign:
            fail.append({"code": "foreign_asset", "asset": name, "path": str(path),
                         "note": "made for another video or the style sample; every video gets its own images"})
    counts = {}
    for s in scenes:
        if isinstance(s.get("plate"), str):
            counts[s["plate"]] = counts.get(s["plate"], 0) + 1
    cap = max(3, -(-len(scenes) // 8))
    for name, k in sorted(counts.items()):
        if k > cap:
            fail.append({"code": "plate_overuse", "plate": name, "shots": k, "cap": cap,
                         "note": "one backdrop behind too many shots reads as a template; make another scene or angle"})
    for s in scenes:
        for it in s.get("items", []):
            if it.get("logo"):
                fail.append({"code": "logo_sticker", "shot": s.get("id"), "item": it.get("id"),
                             "note": "logos only where they physically exist (a sign, a real photo, a screen), never as a paper label"})
    return {"fail": fail, "warn": warn, "shots": len(scenes),
            "median_shot_s": round(sorted(t1 - t0 for t0, t1 in times)[len(times) // 2], 2) if times else None}


def self_test() -> int:
    """Offline, in a temp folder: a tiny two-shot spec with a screen, a pile, a calendar and a stepped counter. Checks
    the spec loads and validates, cues land on keys, type sits above every depth layer, the screen's homography lands
    on its corners, the page builds, and a broken spec is refused. No render (HyperFrames is not needed)."""
    import re
    import tempfile
    res: dict = {}
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        words = [{"w": w, "start": round(0.4 * i, 3), "end": round(0.4 * i + 0.35, 3)}
                 for i, w in enumerate("In 1997 they bet everything on one chip and it sold a million".split())]
        (d / "words.json").write_text(json.dumps({"words": words}))
        cv2.imwrite(str(d / "plate.png"), np.full((1920, 1080, 3), 150, np.uint8))
        obj = np.zeros((400, 600, 4), np.uint8)
        obj[..., :3] = 60
        obj[40:360, 40:560, 3] = 255
        cv2.imwrite(str(d / "obj.png"), obj)
        quad = [[100, 80], [520, 100], [510, 330], [110, 340]]
        spec = {"words": "words.json", "tail_s": 0.4, "fps": 30,
                "assets": {"plate": "plate.png", "obj": "obj.png"},
                "scenes": [
                    {"id": "s1", "at": "w:0", "plate": "plate", "camera": {"kind": "push", "from": 1.0, "to": 1.06},
                     "items": [{"id": "tv", "src": "obj", "x": 240, "y": 900, "w": 600, "depth": 1.2,
                                "screen": {"quad": quad, "mode": "paint", "src": "obj"}}],
                     "events": [{"kind": "paint", "item": "tv", "at": "w:2"}, {"kind": "dust", "n": 10}],
                     "lines": [{"w": [0, 2], "y": 400, "size": 64, "align": "center"},
                               {"w": [2, 5], "y": 500, "size": 64, "style": "ink", "align": "center"}]},
                    {"id": "s2", "at": "w:7", "plate": "plate", "trans": {"kind": "whip"},
                     "camera": {"kind": "move", "from": [1.0, 0, 0], "to": [1.1, -20, -20]},
                     "events": [{"kind": "pile", "src": "obj", "w": 200, "towers": [[100, 1500], [600, 1500]],
                                 "booms": ["w:9", "w:10", "w:11"], "per": 2},
                                {"kind": "calendar", "x": 300, "y": 700, "pages": [{"at": "w:9", "big": "1"},
                                                                                   {"at": "w:11", "big": "2"}]},
                                {"kind": "count", "at": "w:9", "y": 250,
                                 "steps": [["w:9", 1], ["w:10", 2], ["w:11", 3]]}],
                     "lines": [{"w": [7, 12], "y": 420, "size": 60, "align": "center"}]}]}
        sp = d / "scenes.json"
        sp.write_text(json.dumps(spec))
        s = Spec(sp)
        res["validates"] = validate(s) == []
        res["cue_on_key"] = bool(abs(key(s.t("w:3")) * KEYS_PER_S - round(key(s.t("w:3")) * KEYS_PER_S)) < 1e-6)
        res["look_from_pack"] = s.look["bar"].lower() == "#2346b8"
        assets = prep_assets(s, d / "out" / "prep")
        body, js, css, T, meta = build(s, assets)
        shots = re.findall(r'<div class="shot" id="(s\d)">(.*?)</div><div class="(?:srcchip)|<div class="shot"', body)
        # type above every layer: in each shot, the text layer comes after the last depth layer
        ok_order = True
        for sid in ("s1", "s2"):
            seg = body[body.index(f'id="{sid}"'):]
            seg = seg[: seg.index('<div class="shot"', 10)] if '<div class="shot"' in seg[10:] else seg
            depths = [m.start() for m in re.finditer(r'class="cam" data-depth', seg)]
            txt = seg.find('class="cam txt"')
            ok_order &= txt > 0 and all(txt > x for x in depths)
        res["type_above_layers"] = ok_order
        m = re.search(r'id="s1-tv-scr" style="width:([\d.]+)px; height:([\d.]+)px;[^"]*transform:matrix3d\(([^)]*)\)', body)
        if m:
            cw, ch = float(m.group(1)), float(m.group(2))
            v = [float(x) for x in m.group(3).split(",")]
            Hm = np.array([[v[0], v[4], v[12]], [v[1], v[5], v[13]], [v[3], v[7], v[15]]])
            k = 600 / 600
            err = 0.0
            for (cx, cy), (qx, qy) in zip([(0, 0), (cw, 0), (cw, ch), (0, ch)], quad):
                p_ = Hm @ np.array([cx, cy, 1.0])
                err = max(err, abs(p_[0] / p_[2] - qx * k), abs(p_[1] / p_[2] - qy * k))
            res["homography_px_err"] = round(float(err), 3)
            res["homography_ok"] = err < 1.5
        else:
            res["homography_ok"] = False
        res["pile_chips"] = body.count("pilechip") == 2 * 3 * 2
        project.make(d / "out" / "build", body, js, round(T, 3), css=css,
                     fonts=("Instrument Serif", "Instrument Serif Italic", "Inter", "JetBrains Mono"),
                     assets={p_.name: p_ for p_ in assets["files"].values()}, width=W, height=H, fps=30)
        res["page_built"] = (d / "out" / "build" / "index.html").is_file()
        bad = json.loads(sp.read_text())
        bad["scenes"][0]["events"].append({"kind": "explode", "item": "nope"})
        bad["scenes"][1]["lines"].append({"w": [10, 99], "y": 1})
        sp.write_text(json.dumps(bad))
        res["refuses_bad_spec"] = len(validate(Spec(sp))) >= 3
    res["passed"] = all(v for k_, v in res.items() if k_.endswith(("validates", "key", "pack", "layers", "ok", "chips",
                                                                   "built", "spec")))
    res = {k_: (bool(v) if isinstance(v, (bool, np.bool_)) else v) for k_, v in res.items()}
    print(json.dumps(res))
    return 0 if res["passed"] else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    ap.add_argument("scenes", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--stills", help="comma-separated times for PNG stills")
    ap.add_argument("--check", action="store_true", help="measure every ink/light line's contrast (writes check/contrast.json)")
    ap.add_argument("--lint", action="store_true", help="quality rules from Sid's notes on the spec alone; exit 3 on any fail")
    ap.add_argument("--name", default="story", help="render file stem")
    a = ap.parse_args()
    spec = Spec(a.scenes.resolve())
    probs = validate(spec)
    if probs:
        print("scenes spec problems:\n  " + "\n  ".join(probs))
        sys.exit(2)
    check_failed = False
    lr = lint(spec)
    for f in lr["fail"]:
        print("  LINT FAIL", json.dumps(f))
    for w in lr["warn"]:
        print("  lint warn", json.dumps(w))
    if a.lint:
        print(json.dumps({"lint_fail": len(lr["fail"]), "lint_warn": len(lr["warn"]), "shots": lr["shots"]}))
        sys.exit(3 if lr["fail"] else 0)
    assets = prep_assets(spec, a.out / "prep")
    body, js, css, T, meta = build(spec, assets)
    fps = int(spec.d.get("fps", FPS))   # 24 is the look's own rate; Short delivery wants 30. Motion is keyed at 12/s
    fonts = ("Instrument Serif", "Instrument Serif Italic", "Inter", "JetBrains Mono")
    project.make(a.out / "build", body, js, round(T, 3), css=css, fonts=fonts,
                 assets={p.name: p for p in assets["files"].values()}, width=W, height=H, fps=fps)
    print(a.out / "build", f"{T:.2f} s, {len(meta)} shots")
    if a.check:
        res = check(spec, a.out, body, js, css, T, fps, assets, meta)
        for f in res["failures"]:
            print(f"  FAIL {f['id']} {f['contrast']}:1 (needs {f['need']}) at {f['t']} s, {f['style']} {f['size']} px {f.get('note', '')}")
        print(f"contrast: {len(res['lines'])} lines, {len(res['failures'])} failing")
        check_failed = bool(res["failures"])   # exits 4 after any stills (cold-author runs 1-2: --check used to exit 0)
    if a.stills:
        print(render.stills(a.out / "build", a.out / "stills", [float(x) for x in a.stills.split(",")]))
    if a.check and check_failed:
        sys.exit(4)
    if a.render:
        print(render.render(a.out / "build", a.out / f"{a.name}-silent.mp4", fmt="mp4", quality="looks", fps=fps))


if __name__ == "__main__":
    main()
