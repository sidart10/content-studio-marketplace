#!/usr/bin/env python3
"""Measured check of a graded render (grade-video v2, plan item A5). Scope-style numbers, no model looks at frames.

    check_grade.py GRADED UNGRADED PLAN OUT                       (the old call still works)
    check_grade.py --graded G.mp4 [--ungraded U.mp4] --plan plan.json --out out.json
                   [--after-texture T.mp4] [--complexion brown|dark|light|pale|none] [--no-faces]
                   [--look sid-x.cube[:di|:rec709] ...] [--false-colour-dir DIR] [--fail-on-block]
    check_grade.py --self-test

GRADED and UNGRADED are renders of the same cut (same plan, same timings). PLAN has "events" (start, seconds, kind,
source or text, section; optional id, group, hero, complexion, face_box) and optional "overlays" (track, start, seconds,
text), "fps" and "grade" (the A7 schema: grade.groups.NAME.members/hero and grade.nodes.EVENT_ID.bal.cdl.Slope).
UNGRADED is optional: without it the checks against the ungraded render are skipped and the absolute ones still run.

Three levels in the report: blocks (must fix), reviews (a person looks), warnings (measured, never pushed).

For every V1 event, at its middle frame:
- non-clip events (bursts, cards): must be unchanged against the ungraded render (mean difference under 2/255), block.
- false colour: the share of pixels in each stop band relative to 0.18 linear (display decoded with Rec.709 Gamma 2.4,
  as color_math does), a free stand-in for paid false colour charts. Reported per clip; --false-colour-dir writes a
  false colour PNG per clip.
- mid-grey drift at the Rec.709 output: pixels that were neutral and at the 0.435 pivot in the ungraded render, where
  they landed in the graded one. When the plan gives the clip's bal slope the expected exposure move is taken out and
  a leftover over 0.03 is a review (the look or adj moved mid grey); without a bal slope it is reported only, since
  balance moves mid grey on purpose.
- face exposure in stops by complexion (study 2.7: dark -2..0, brown 0..+1, light +1..+1.5, pale +1.5..+2.5, the same
  table as balance_targets.py): outside the range by more than 0.25 stop is a warning. Measure and warn, never push.
- skin distance from the vectorscope skin line (123 deg, color_math convention), with a lean by complexion (brown
  leans olive, pale and dark lean pink): outside the window is a review.
- skin against the ungraded shot (R:G +5%, hue +6 deg, saturation +15%) and face brightness beyond +-15%: review only
  ("skin must not change from ungraded" is retired as a block; balance is meant to move skin).
- clipping (share of pixels at or above 250/255, at or below 5/255) measured after texture: on --after-texture when
  given (grain and halation can push pixels over), else on GRADED. Growth over 2 points against ungraded is a review.
- red in the blurred side panels of phone clips (sources starting "Iphone/"): review above +5 points.
Across clips:
- lows / mids / highs chroma centres (Y' < 0.30, 0.30-0.70, > 0.70, Resolve's 4-up split) of every shot against its
  group's hero. Groups come from event "group", then grade.groups members, then the plan section. The hero is the
  event marked hero, else the shot closest to all the others. A distance over 0.02 (Cb/Cr units) is a review.
- jumps at cuts: within a section, the graded median-luma spread next to the ungraded one, and each cut between
  neighbouring clips where the graded jump is more than 0.5 stop bigger than the ungraded jump (review).
- every V2 transition's first and last frame against the frame next to it, graded step minus ungraded step per
  channel above 6/255: a colour pop, block.
Looks (--look): each .cube is fed the pivot grey (0.336 for a DI look, 0.435 for a Rec.709 look). Output away from
the pivot by more than 0.1 stop in DI (0.0073) or 0.02 in Rec.709, or a cast over 0.01 between channels, is a review.

No Resolve calls. Frames go through ffmpeg into memory (and temp files that are deleted); family footage stays local.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared import vision


import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(engine_root()))
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

if __name__ == "__main__":
    reexec_in_workspace_venv("numpy")

import numpy as np  # noqa: E402

from tools.editing.shared import color_math as cm  # noqa: E402
from tools.editing.shared.balance_targets import COMPLEXION_STOPS, FACE_TOL  # noqa: E402

PIVOT_709 = 0.435
PIVOT_DI = float(cm.di_encode(cm.MID_GREY))  # 0.336
# Skin line window in degrees by complexion (study 2.7 hue lean: pale and dark lean pink = negative, brown and
# Asian / Middle Eastern lean olive = positive). Starting values; tune on real faces.
SKIN_LINE_WINDOW = {"dark": (-14.0, 6.0), "brown": (-6.0, 12.0), "light": (-8.0, 8.0), "pale": (-14.0, 6.0)}
FALSE_COLOUR_BANDS = [  # (label, low stop, high stop, colour of the band in the false colour image)
    ("below -6", -99, -6, (40, 0, 60)), ("-6..-4", -6, -4, (0, 0, 160)), ("-4..-2", -4, -2, (0, 110, 230)),
    ("-2..-1", -2, -1, (0, 170, 170)), ("-1..0", -1, 0, (110, 110, 110)), ("0..+1", 0, 1, (60, 200, 60)),
    ("+1..+2", 1, 2, (240, 210, 0)), ("+2..+2.4", 2, 2.4, (255, 120, 0)), ("+2.4 and up", 2.4, 99, (255, 0, 0)),
]
T = {  # thresholds
    "unchanged_diff": 2.0, "clip_growth_pts": 2.0, "skin_rg": 0.05, "skin_hue": 6.0, "skin_sat": 0.15,
    "face_luma": 0.15, "side_red_pts": 5.0, "pop": 6.0, "pivot_drift": 0.03, "chroma_dist": 0.02,
    "cut_jump_stops": 0.5, "look_drift_di": 0.0073, "look_drift_709": 0.02, "look_cast": 0.01,
}
HI_CLIP, LO_CLIP = 250 / 255, 5 / 255
DEFAULT_FPS = 30000 / 1001


# ---------- frames ----------

class VideoFrames:
    """Frames of a render, decoded with the matrix and range from its tags, as display RGB 0..1."""

    def __init__(self, path: str):
        self.path = path
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=color_space,color_range", "-of", "json", path], capture_output=True, text=True)
        try:
            s = (json.loads(r.stdout).get("streams") or [{}])[0]
        except json.JSONDecodeError:
            s = {}
        self.matrix = "bt601" if s.get("color_space") in ("smpte170m", "bt470bg") else "bt709"
        self.range = "full" if s.get("color_range") == "pc" else "tv"
        self.cache: dict = {}

    def at(self, t: float) -> np.ndarray:
        key = round(t, 4)
        if key not in self.cache:
            vf = f"scale=in_color_matrix={self.matrix}:in_range={self.range}:out_range=full,format=rgb24"
            r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.4f}", "-i", self.path, "-frames:v", "1",
                                "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)
            w, h = self._size()
            self.cache[key] = np.frombuffer(r.stdout, np.uint8)[: w * h * 3].reshape(h, w, 3).astype(np.float64) / 255.0
        return self.cache[key]

    def _size(self):
        if not hasattr(self, "_wh"):
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                "-of", "csv=p=0", self.path], capture_output=True, text=True, check=True)
            # Resolve 21 mp4s carry a stream group, so ffprobe can print the size twice: take the first full line
            line = next(ln for ln in r.stdout.splitlines() if ln.strip().count(",") >= 1)
            self._wh = tuple(int(v) for v in line.strip().split(",")[:2])
        return self._wh


class ArrayFrames:
    """Frames from a function t -> display RGB 0..1 (the self-test and fixtures use this)."""

    def __init__(self, fn):
        self.fn = fn

    def at(self, t: float) -> np.ndarray:
        return self.fn(t)


def vision_face(disp: np.ndarray):
    """Largest Apple Vision face box (x, y, w, h normalised, origin bottom-left) or None. None too without Vision."""
    try:
        from PIL import Image
    except ImportError:
        return None
    if not vision.vision_available():
        return None
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        Image.fromarray((np.clip(disp, 0, 1) * 255 + 0.5).astype(np.uint8)).resize((960, 540)).save(f.name)
        res = vision.detect_faces(Path(f.name), landmarks=False)
    if res.status != "ok" or not res.items:
        return None
    fb = tuple(res.items[0]["vision_bbox"])
    return fb if fb[2] >= 0.04 else None


# ---------- measurements on one frame ----------

def skin_rgb(disp: np.ndarray, fb):
    """Median display RGB of the cheek and forehead band of a face box (middle 50% width, 30-60% height)."""
    H, W = disp.shape[:2]
    x, y, w, h = fb
    p = disp[max(0, int((1 - y - 0.70 * h) * H)):max(0, int((1 - y - 0.40 * h) * H)),
             max(0, int((x + 0.25 * w) * W)):max(0, int((x + 0.75 * w) * W))].reshape(-1, 3)
    return None if len(p) < 50 else np.median(p, 0)


def skin_stats(rgb) -> dict:
    """Skin numbers of a median display RGB: R:G, saturation (chroma / luma), hue, luma (0..255), stops, skin line."""
    y, cb, cr = cm.ycbcr709(rgb)
    y, cb, cr = float(y), float(cb), float(cr)
    return {"rg": float(rgb[0] / max(rgb[1], 1e-3)), "sat": math.hypot(cb, cr) / max(y, 1e-3),
            "hue": float(cm.hue_deg(cb, cr)), "luma": y * 255,
            "stops": float(cm.stops(max(float(cm.luminance(cm.bt1886_decode(rgb))), 1e-6))),
            "skin_line_deg": float(cm.skin_line_distance(cb, cr))}


def stop_map(disp: np.ndarray) -> np.ndarray:
    """Stops relative to 0.18 linear for every pixel (Rec.709 Gamma 2.4 decode, Rec.709 luminance)."""
    return np.asarray(cm.stops(np.maximum(cm.luminance(cm.bt1886_decode(disp)), 1e-6)))


def false_colour(disp: np.ndarray) -> dict:
    """Share of pixels (percent) in each false colour band."""
    s = stop_map(disp)
    return {lab: round(float(((s >= lo) & (s < hi)).mean() * 100), 2) for lab, lo, hi, _ in FALSE_COLOUR_BANDS}


def false_colour_image(disp: np.ndarray) -> np.ndarray:
    """An 8-bit false colour picture of the frame, one flat colour per stop band."""
    s = stop_map(disp)
    out = np.zeros(s.shape + (3,), np.uint8)
    for _, lo, hi, col in FALSE_COLOUR_BANDS:
        out[(s >= lo) & (s < hi)] = col
    return out


def clipping(disp: np.ndarray) -> tuple[float, float]:
    """Percent of pixels with luma at or above 250/255 and at or below 5/255."""
    y = cm.luma709(disp)
    return round(float((y >= HI_CLIP).mean() * 100), 2), round(float((y <= LO_CLIP).mean() * 100), 2)


def pivot_drift(u: np.ndarray, g: np.ndarray, slope=None, tol: float = 0.03, min_px: int = 200):
    """Where pixels that were neutral and at the 0.435 pivot in the ungraded frame landed in the graded frame.
    Returns {n, ungraded, graded, expected, drift} or None. `expected` is the ungraded level of those pixels, moved by
    the bal slope (DWG linear luminance gain) when the plan gives one."""
    yu, cbu, cru = cm.ycbcr709(u)
    m = (np.abs(yu - PIVOT_709) < tol) & (np.hypot(cbu, cru) < 0.03)
    if int(m.sum()) < min_px:
        return None
    graded = float(np.median(cm.luma709(g)[m]))
    expected = float(np.median(yu[m]))  # the ungraded level of the same pixels (close to the pivot)
    if slope is not None:
        gain = float(np.dot(cm.DWG_LUMA, np.asarray(slope, float)))
        expected = float(cm.bt1886_encode(min(1.0, float(cm.bt1886_decode(expected)) * gain)))
    return {"n": int(m.sum()), "ungraded": round(float(np.median(yu[m])), 4), "graded": round(graded, 4),
            "expected": round(expected, 4), "drift": round(graded - expected, 4), "bal_known": slope is not None}


def side_red(disp: np.ndarray) -> float:
    """Percent of red-dominant pixels in the outer side panels (left and right 400/1920 of the width)."""
    W = disp.shape[1]
    k = max(1, round(W * 400 / 1920))
    p = np.concatenate([disp[:, :k].reshape(-1, 3), disp[:, -k:].reshape(-1, 3)]) * 255
    return round(float(((p[:, 0] > p[:, 1] + 12) & (p[:, 0] > p[:, 2] + 12)).mean() * 100), 1)


# ---------- looks ----------

def read_cube(path: str) -> dict:
    """A .cube 3D LUT: {size, lut[b, g, r, 3], dmin, dmax} (red changes fastest in the file)."""
    size, dmin, dmax, rows = None, np.zeros(3), np.ones(3), []
    for line in Path(path).read_text().splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("TITLE"):
            continue
        k = s.split()
        if k[0] == "LUT_3D_SIZE":
            size = int(k[1])
        elif k[0] == "DOMAIN_MIN":
            dmin = np.array([float(v) for v in k[1:4]])
        elif k[0] == "DOMAIN_MAX":
            dmax = np.array([float(v) for v in k[1:4]])
        elif k[0][0].isdigit() or k[0][0] in "-.":
            rows.append([float(v) for v in k[:3]])
    if not size or len(rows) != size ** 3:
        raise ValueError(f"{path}: not a 3D cube (size {size}, {len(rows)} rows)")
    return {"size": size, "lut": np.array(rows).reshape(size, size, size, 3), "dmin": dmin, "dmax": dmax}


def apply_cube(cube: dict, rgb) -> np.ndarray:
    """Trilinear lookup of one RGB triple."""
    n = cube["size"]
    p = (np.asarray(rgb, float) - cube["dmin"]) / (cube["dmax"] - cube["dmin"]) * (n - 1)
    p = np.clip(p, 0, n - 1)
    i0 = np.minimum(np.floor(p).astype(int), n - 2)
    f = p - i0
    out = np.zeros(3)
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                w = (f[0] if dr else 1 - f[0]) * (f[1] if dg else 1 - f[1]) * (f[2] if db else 1 - f[2])
                out += w * cube["lut"][i0[2] + db, i0[1] + dg, i0[0] + dr]
    return out


def look_pivot(path: str, space: str) -> dict:
    """Feed the pivot grey through a look and report where it lands."""
    pivot = PIVOT_DI if space == "di" else PIVOT_709
    out = apply_cube(read_cube(path), [pivot] * 3)
    level = float(out.mean()) if space == "di" else float(cm.luma709(out))
    r = {"look": path, "space": space, "pivot": round(pivot, 4), "out": [round(float(v), 4) for v in out],
         "drift": round(level - pivot, 4), "cast": round(float(out.max() - out.min()), 4)}
    if space == "di":
        r["drift_stops"] = round(r["drift"] / cm.DI_PER_STOP, 3)
    return r


# ---------- plan helpers ----------

def event_id(e: dict, i: int) -> str:
    return str(e.get("id", i))


def bal_slope(plan: dict, eid: str):
    """The clip's bal slope from grade.nodes (A7 schema), or None."""
    n = (((plan.get("grade") or {}).get("nodes") or {}).get(eid) or {}).get("bal") or {}
    s = (n.get("cdl") or n).get("Slope") if isinstance(n, dict) else None
    if s is None:
        return None
    return [float(v) for v in (s.split() if isinstance(s, str) else s)]


def group_of(plan: dict, e: dict, i: int):
    if e.get("group"):
        return str(e["group"])
    for name, g in ((plan.get("grade") or {}).get("groups") or {}).items():
        mem = [str(m) for m in (g.get("members") or [])]
        if event_id(e, i) in mem or str(i) in mem:
            return name
    return e.get("section")


def group_hero(plan: dict, name, rows: list[dict]):
    g = ((plan.get("grade") or {}).get("groups") or {}).get(name) or {}
    for r in rows:
        if r.get("hero") or (g.get("hero") is not None and str(g["hero"]) == r["id"]):
            return r
    def dsum(r):
        return sum(centre_dist(r["chroma"], o["chroma"]) or 0 for o in rows if o is not r)
    return min(rows, key=dsum)


def centre_dist(a: dict, b: dict, band: str | None = None):
    """Distance between two chroma centre sets: one band, or the largest over the bands both have."""
    bands = [band] if band else ["lows", "mids", "highs"]
    d = [math.hypot(a[k]["cb"] - b[k]["cb"], a[k]["cr"] - b[k]["cr"]) for k in bands
         if a[k]["cb"] is not None and b[k]["cb"] is not None]
    return max(d) if d else None


# ---------- the check ----------

def run_check(plan: dict, G, U=None, Tx=None, complexion: str | None = "brown", face_fn=vision_face,
              looks: list[tuple[str, str]] = (), false_colour_dir: str | None = None) -> dict:
    """Run every check. G, U, Tx are frame sources with .at(t) (graded, ungraded, after texture). Returns the report."""
    blocks, reviews, warnings, rows = [], [], [], []
    for i, e in enumerate(plan["events"]):
        t = e["start"] + e["seconds"] / 2
        g = G.at(t)
        u = U.at(t) if U else None
        name = e.get("source") or e.get("text")
        r = {"event": i, "id": event_id(e, i), "t": round(t, 2), "kind": e["kind"], "source": name, "hero": bool(e.get("hero"))}
        where = f"{t:.1f}s {name}"
        if e["kind"] != "clip":
            if u is not None:
                r["diff"] = round(float(np.abs(g - u).mean() * 255), 2)
                if r["diff"] > T["unchanged_diff"]:
                    blocks.append(f"{where}: ungraded item changed (mean diff {r['diff']})")
            rows.append(r)
            continue
        r["group"] = group_of(plan, e, i)
        yg = cm.luma709(g)
        r["luma"] = [round(float(np.median(cm.luma709(u))) * 255, 1) if u is not None else None, round(float(np.median(yg)) * 255, 1)]
        r["key_stops"] = round(float(np.median(stop_map(g))), 2)
        r["false_colour"] = false_colour(g)
        r["chroma"] = cm.chroma_centres(g)
        if false_colour_dir:
            from PIL import Image
            Path(false_colour_dir).mkdir(parents=True, exist_ok=True)
            Image.fromarray(false_colour_image(g)).save(Path(false_colour_dir) / f"fc-{i:03d}-{t:07.2f}s.png")
        # clipping after texture
        c = Tx.at(t) if Tx else g
        hi, lo = clipping(c)
        r["clipping_on"] = "after-texture" if Tx else "graded"
        if u is not None:
            hu, lu = clipping(u)
            r["hi"], r["lo"] = [hu, hi], [lu, lo]
            if hi - hu > T["clip_growth_pts"] or lo - lu > T["clip_growth_pts"]:
                reviews.append(f"{where}: clipping {r['clipping_on']} highs {r['hi']} lows {r['lo']} (% of pixels, ungraded -> graded)")
        else:
            r["hi"], r["lo"] = [None, hi], [None, lo]
        # mid-grey drift
        if u is not None:
            slope = bal_slope(plan, r["id"])
            pd = pivot_drift(u, g, slope)
            if pd:
                r["pivot"] = pd
                if pd["bal_known"] and abs(pd["drift"]) > T["pivot_drift"]:
                    reviews.append(f"{where}: mid grey moved {pd['drift']:+.3f} beyond the bal exposure at the 0.435 pivot "
                                   "(the look or adj is shifting mid grey)")
        # faces
        fb = e.get("face_box")
        if fb is None and face_fn is not None:
            fb = face_fn(u if u is not None else g)
        cx = e.get("complexion", complexion)
        cx = None if cx in (None, "none") else cx
        if fb:
            sg_rgb = skin_rgb(g, fb)
            if sg_rgb is not None:
                sg = skin_stats(sg_rgb)
                r["face"] = {"stops": round(sg["stops"], 2), "skin_line_deg": round(sg["skin_line_deg"], 1), "complexion": cx}
                if cx:
                    lo_s, hi_s = COMPLEXION_STOPS[cx]
                    r["face"]["target_stops"] = [lo_s, hi_s]
                    if sg["stops"] < lo_s - FACE_TOL or sg["stops"] > hi_s + FACE_TOL:
                        warnings.append(f"{where}: face at {sg['stops']:+.2f} stops; {cx} target {lo_s:+.1f}..{hi_s:+.1f} "
                                        "(measure and warn, not pushed)")
                    wlo, whi = SKIN_LINE_WINDOW[cx]
                    if not wlo <= sg["skin_line_deg"] <= whi:
                        reviews.append(f"{where}: skin {sg['skin_line_deg']:+.0f} deg from the skin line ({cx} window "
                                       f"{wlo:+.0f}..{whi:+.0f})")
                su_rgb = skin_rgb(u, fb) if u is not None else None
                if su_rgb is not None:
                    su = skin_stats(su_rgb)
                    d = dict(rg=round(sg["rg"] / su["rg"] - 1, 3), sat=round(sg["sat"] / max(su["sat"], 1e-3) - 1, 3),
                             hue=round(sg["hue"] - su["hue"], 1), luma=round(sg["luma"] / max(su["luma"], 1) - 1, 3))
                    r["skin"] = d
                    if d["rg"] > T["skin_rg"] or d["hue"] > T["skin_hue"] or d["sat"] > T["skin_sat"]:
                        reviews.append(f"{where}: skin vs ungraded R:G {d['rg']:+.1%} hue {d['hue']:+.1f} sat {d['sat']:+.1%}")
                    if abs(d["luma"]) > T["face_luma"]:
                        reviews.append(f"{where}: face brightness {d['luma']:+.0%} vs ungraded")
        if str(e.get("source", "")).startswith("Iphone/") and u is not None:
            r["side_red"] = [side_red(u), side_red(g)]
            if r["side_red"][1] - r["side_red"][0] > T["side_red_pts"]:
                reviews.append(f"{where}: red in the side panels {r['side_red'][0]}% -> {r['side_red'][1]}%")
        rows.append(r)

    clips = [r for r in rows if r["kind"] == "clip"]
    # chroma centres against each group's hero
    matching = {}
    for name in dict.fromkeys(r["group"] for r in clips if r["group"] is not None):
        members = [r for r in clips if r["group"] == name]
        if len(members) < 2:
            continue
        hero = group_hero(plan, name, members)
        m = {"hero": hero["id"], "shots": {}}
        for r in members:
            if r is hero:
                continue
            per = {b: (None if (d := centre_dist(r["chroma"], hero["chroma"], b)) is None else round(d, 4))
                   for b in ("lows", "mids", "highs")}
            m["shots"][r["id"]] = per
            bad = [f"{b} {d:.3f}" for b, d in per.items() if d is not None and d > T["chroma_dist"]]
            if bad:
                reviews.append(f"{r['t']:.1f}s {r['source']}: chroma centres off the hero {hero['source']} ({', '.join(bad)})")
        matching[str(name)] = m
    # jumps at cuts
    secs = {}
    for r, e in zip(rows, plan["events"]):
        if r["kind"] == "clip":
            secs.setdefault(e.get("section"), []).append(r)
    spread, jumps = {}, []
    for s, L in secs.items():
        if len(L) < 2:
            continue
        gl = [r["luma"][1] for r in L]
        spread[str(s)] = {"graded": round(max(gl) - min(gl), 1)}
        if all(r["luma"][0] is not None for r in L):
            ul = [r["luma"][0] for r in L]
            spread[str(s)]["ungraded"] = round(max(ul) - min(ul), 1)
        for a, b in zip(L, L[1:]):
            jg = abs(b["key_stops"] - a["key_stops"])
            ju = None
            if U is not None:
                ju = abs(float(np.median(stop_map(U.at(b["t"])))) - float(np.median(stop_map(U.at(a["t"])))))
            jumps.append({"from": a["id"], "to": b["id"], "graded_stops": round(jg, 2), "ungraded_stops": None if ju is None else round(ju, 2)})
            if ju is not None and jg - ju > T["cut_jump_stops"]:
                reviews.append(f"{b['t']:.1f}s {b['source']}: jump at the cut {jg:.2f} stops (ungraded {ju:.2f})")
    # transition colour pops
    fps = float(plan.get("fps") or DEFAULT_FPS)
    if U is not None:
        for o in [o for o in plan.get("overlays", []) if o.get("track") == 2]:
            f0 = round(o["start"] * fps)
            f1 = round((o["start"] + o["seconds"]) * fps)
            for which, a_, b_ in (("start", f0 - 1, f0), ("end", f1 - 1, f1)):
                def mean_at(src, n):
                    return src.at((n + 0.5) / fps).reshape(-1, 3).mean(0) * 255
                dg = mean_at(G, b_) - mean_at(G, a_)
                du = mean_at(U, b_) - mean_at(U, a_)
                step = float(np.abs(dg - du).max())
                if step > T["pop"]:
                    blocks.append(f"{o['start']:.2f}s {o.get('text')}: colour pop at the transition {which} "
                                  f"({step:.0f}/255 beyond the ungraded cut)")
    # looks
    look_rows = []
    for path, space in looks:
        lr = look_pivot(path, space)
        look_rows.append(lr)
        lim = T["look_drift_di"] if space == "di" else T["look_drift_709"]
        if abs(lr["drift"]) > lim or lr["cast"] > T["look_cast"]:
            reviews.append(f"look {Path(path).name}: pivot {lr['pivot']} -> {lr['out']} (drift {lr['drift']:+.4f}, cast {lr['cast']:.4f})")
    return {"blocks": blocks, "reviews": reviews, "warnings": warnings, "scene_luma_spread": spread, "cut_jumps": jumps,
            "chroma_matching": matching, "looks": look_rows, "faces_measured": sum("face" in r for r in rows),
            "thresholds": T, "rows": rows}


# ---------- self-test ----------

def _scene(cast=(1, 1, 1), stops_err=0.0, skin=(0.30, 0.19, 0.13), H=120, W=200, seed=0):
    """Display test frame: neutral background, a grey card at the 0.435 pivot, a white card, a skin face box."""
    from tools.editing.shared.balance_targets import synthetic_scene
    d = synthetic_scene(H=H, W=W, cast=cast, stops_err=stops_err, skin=skin, seed=seed)
    d[int(0.05 * H):int(0.18 * H), int(0.55 * W):int(0.95 * W)] = PIVOT_709   # pivot patch
    return d


def _look_gamma(d, gamma=0.85):
    return np.clip(d, 0, 1) ** gamma


def _write_cube(path, n=9, fn=lambda rgb: rgb, domain="di"):
    lines = [f"LUT_3D_SIZE {n}"]
    for b in range(n):
        for g in range(n):
            for r in range(n):
                v = fn(np.array([r, g, b]) / (n - 1))
                lines.append(" ".join(f"{x:.6f}" for x in v))
    Path(path).write_text("\n".join(lines) + "\n")


def self_test() -> dict:
    """Synthetic renders for every check. No ffmpeg, no Vision (face boxes come from the plan)."""
    from tools.editing.shared.balance_targets import FACE_BOX
    res = {}

    def case(name, ok, detail=""):
        res[name] = {"ok": bool(ok), "detail": detail if isinstance(detail, str) else json.dumps(detail)[:400]}

    ev = lambda **k: {"start": 0.0, "seconds": 2.0, "kind": "clip", "source": "A.mov", "section": "s1",  # noqa: E731
                      "face_box": list(FACE_BOX), **k}
    base = _scene()
    same = ArrayFrames(lambda t: base)
    plan = {"events": [ev()]}
    r = run_check(plan, same, same, face_fn=None)
    case("identity-clean", not r["blocks"] and not r["reviews"] and not r["warnings"] and r["faces_measured"] == 1,
         {k: r[k] for k in ("blocks", "reviews", "warnings")})
    case("false-colour-bands", abs(sum(r["rows"][0]["false_colour"].values()) - 100) < 0.1
         and r["rows"][0]["false_colour"]["0..+1"] > 5, r["rows"][0]["false_colour"])
    flat = ArrayFrames(lambda t: np.full((40, 40, 3), float(cm.bt1886_encode(0.18 * 2 ** 0.5))))
    fc = run_check({"events": [ev(face_box=None)]}, flat, face_fn=None)["rows"][0]["false_colour"]
    case("false-colour-mid-grey-half-stop", fc["0..+1"] == 100.0, fc)
    # cards must be unchanged
    card = {"start": 0.0, "seconds": 2.0, "kind": "card", "text": "title"}
    r = run_check({"events": [card]}, ArrayFrames(lambda t: base * 0.9), same, face_fn=None)
    case("card-changed-blocks", len(r["blocks"]) == 1 and "ungraded item changed" in r["blocks"][0], r["blocks"])
    # skin warmer than ungraded: review, not block
    warm = ArrayFrames(lambda t: _scene(cast=(1.12, 1.0, 0.85)))
    r = run_check(plan, warm, same, face_fn=None)
    case("skin-vs-ungraded-review-only", not r["blocks"] and any("skin vs ungraded" in x for x in r["reviews"]), r["reviews"])
    # face exposure by complexion: warn only
    r = run_check({"events": [ev(complexion="pale")]}, same, same, face_fn=None)
    case("face-exposure-warns", not r["blocks"] and any("target" in w for w in r["warnings"]), r["warnings"])
    r = run_check(plan, same, same, complexion="brown", face_fn=None)
    case("face-exposure-brown-in-range", not r["warnings"], r["rows"][0]["face"])
    # skin off the skin line
    mag = ArrayFrames(lambda t: _scene(skin=(0.30, 0.15, 0.22)))
    r = run_check(plan, mag, None, face_fn=None)
    case("skin-line-review", any("skin line" in x for x in r["reviews"]), r["reviews"])
    # mid-grey drift
    gam = ArrayFrames(lambda t: _look_gamma(base))
    plan_bal = {"events": [ev(id="c1")], "grade": {"nodes": {"c1": {"bal": {"cdl": {"Slope": "1.0 1.0 1.0"}}}}}}
    r = run_check(plan_bal, gam, same, face_fn=None)
    case("pivot-drift-review", any("mid grey moved" in x for x in r["reviews"]), r["rows"][0].get("pivot"))
    up = ArrayFrames(lambda t: np.clip(cm.bt1886_encode(cm.bt1886_decode(base) * 2 ** 0.5), 0, 1))  # +0.5 stop gain
    plan_up = {"events": [ev(id="c1")], "grade": {"nodes": {"c1": {"bal": {"cdl": {"Slope": [2 ** 0.5] * 3}}}}}}
    r = run_check(plan_up, up, same, face_fn=None)
    case("pivot-bal-exposure-not-drift", not any("mid grey" in x for x in r["reviews"]) and abs(r["rows"][0]["pivot"]["drift"]) < 0.01,
         r["rows"][0].get("pivot"))
    r = run_check({"events": [ev()]}, up, same, face_fn=None)
    case("pivot-unknown-bal-reported-only", "pivot" in r["rows"][0] and not any("mid grey" in x for x in r["reviews"]),
         r["rows"][0].get("pivot"))
    # chroma centres in a group
    cool = _scene(cast=(0.85, 1.0, 1.2), seed=1)
    two = {"events": [ev(id="a", hero=True), ev(id="b", start=2.0)]}
    src = ArrayFrames(lambda t: base if t < 2 else cool)
    r = run_check(two, src, None, face_fn=None)
    case("chroma-matching-review", any("chroma centres off the hero" in x for x in r["reviews"])
         and r["chroma_matching"]["s1"]["hero"] == "a", r["chroma_matching"])
    src2 = ArrayFrames(lambda t: base if t < 2 else _scene(seed=1))
    r = run_check(two, src2, None, face_fn=None)
    case("chroma-matched-clean", not any("chroma" in x for x in r["reviews"]), r["chroma_matching"])
    grp = {"events": [ev(id="a", section="x"), ev(id="b", start=2.0, section="y")],
           "grade": {"groups": {"G": {"members": ["a", "b"], "hero": "b"}}}}
    r = run_check(grp, src, None, face_fn=None)
    case("groups-from-grade-schema", r["chroma_matching"].get("G", {}).get("hero") == "b", r["chroma_matching"])
    # clipping after texture
    hot = base.copy()
    hot[: hot.shape[0] // 3] = 1.0
    r = run_check(plan, same, same, Tx=ArrayFrames(lambda t: hot), face_fn=None)
    case("clipping-after-texture", any("clipping after-texture" in x for x in r["reviews"]), r["reviews"])
    # jumps at cuts
    r = run_check(two, ArrayFrames(lambda t: base if t < 2 else _scene(stops_err=-1.5, seed=1)), same, face_fn=None)
    case("jump-at-cut-review", any("jump at the cut" in x for x in r["reviews"]) and r["scene_luma_spread"]["s1"]["ungraded"] == 0,
         r["cut_jumps"])
    # transition colour pop (V2 overlay at 1.0 s; graded jumps colour on the first frame, ungraded does not)
    fps = 30.0
    f0 = round(1.0 * fps)
    popsrc = ArrayFrames(lambda t: base if int(t * fps) < f0 else np.clip(base * np.array([1.1, 1.0, 0.9]), 0, 1))
    r = run_check({"fps": fps, "events": [ev()], "overlays": [{"track": 2, "start": 1.0, "seconds": 0.5, "text": "wipe"}]},
                  popsrc, same, face_fn=None)
    case("transition-pop-blocks", any("colour pop" in x for x in r["blocks"]), r["blocks"])
    # looks: identity DI cube is clean, a lifted cube is a review
    with tempfile.TemporaryDirectory() as tmp:
        ident, lift = str(Path(tmp) / "ident.cube"), str(Path(tmp) / "lift.cube")
        _write_cube(ident)
        _write_cube(lift, fn=lambda v: np.clip(v + 0.02, 0, 1))
        r = run_check({"events": []}, same, looks=[(ident, "di"), (lift, "di")], face_fn=None)
        case("look-pivot-drift", abs(r["looks"][0]["drift"]) < 1e-6 and len(r["reviews"]) == 1 and "lift.cube" in r["reviews"][0]
             and abs(r["looks"][1]["drift_stops"] - 0.273) < 0.01, r["looks"])
        fcdir = str(Path(tmp) / "fc")
        run_check(plan, same, false_colour_dir=fcdir, face_fn=None)
        case("false-colour-png", len(list(Path(fcdir).glob("fc-*.png"))) == 1)
    # no ungraded render: absolute checks still run
    r = run_check(plan, same, None, face_fn=None)
    case("graded-only", "false_colour" in r["rows"][0] and r["rows"][0]["hi"][0] is None and r["faces_measured"] == 1)
    # argument parsing: the old positional call
    a = parse_args(["g.mp4", "u.mp4", "p.json", "o.json"])
    b = parse_args(["--graded", "g.mp4", "--plan", "p.json", "--out", "o.json", "--look", "x.cube:rec709", "--look", "y.cube"])
    case("cli-legacy-and-flags", (a.graded, a.ungraded, a.plan, a.out) == ("g.mp4", "u.mp4", "p.json", "o.json")
         and b.ungraded is None and b.looks == [("x.cube", "rec709"), ("y.cube", "di")])
    return res


# ---------- CLI ----------

def _look_arg(s: str) -> tuple[str, str]:
    path, _, space = s.rpartition(":") if s.endswith((":di", ":rec709")) else (s, "", "di")
    return path, space


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("legacy", nargs="*", help="old form: GRADED UNGRADED PLAN OUT")
    ap.add_argument("--graded")
    ap.add_argument("--ungraded")
    ap.add_argument("--plan")
    ap.add_argument("--out")
    ap.add_argument("--after-texture", help="render after the texture node (grain, halation); clipping is measured on it")
    ap.add_argument("--complexion", choices=sorted(COMPLEXION_STOPS) + ["none"], default="brown")
    ap.add_argument("--no-faces", action="store_true", help="skip Apple Vision (face_box in the plan still counts)")
    ap.add_argument("--look", action="append", default=[], help="a .cube to check at the pivot, PATH[:di|:rec709] (default di)")
    ap.add_argument("--false-colour-dir", help="write a false colour PNG per clip here (keep it local)")
    ap.add_argument("--fail-on-block", action="store_true", help="exit 1 when there is a block (the old call always exits 0)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.legacy:
        if len(a.legacy) != 4:
            ap.error("positional form is GRADED UNGRADED PLAN OUT")
        a.graded, a.ungraded, a.plan, a.out = a.legacy
    a.looks = [_look_arg(s) for s in a.look]
    if not a.self_test and not (a.graded and a.plan and a.out):
        ap.error("need --graded, --plan and --out (or the four positional arguments)")
    return a


def main() -> int:
    a = parse_args()
    if a.self_test:
        res = self_test()
        ok = all(r["ok"] for r in res.values())
        print(json.dumps({"ok": ok, "cases": res}, indent=1))
        return 0 if ok else 1
    plan = json.load(open(a.plan))
    res = run_check(plan, VideoFrames(a.graded), VideoFrames(a.ungraded) if a.ungraded else None,
                    VideoFrames(a.after_texture) if a.after_texture else None,
                    complexion=None if a.complexion == "none" else a.complexion,
                    face_fn=None if a.no_faces else vision_face, looks=a.looks, false_colour_dir=a.false_colour_dir)
    res = {"graded": a.graded, "ungraded": a.ungraded, "after_texture": a.after_texture, **res}
    json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("blocks", "reviews", "warnings", "scene_luma_spread", "faces_measured")}, indent=1))
    return 1 if (a.fail_on_block and res["blocks"]) else 0


if __name__ == "__main__":
    sys.exit(main())
