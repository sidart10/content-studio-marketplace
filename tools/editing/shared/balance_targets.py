"""Measure each clip in linear light and write the gain for the tree's `bal` node.

    balance_targets.py CLIP [CLIP ...] [--frames 5] [--complexion brown] [--key auto] [--keep-lean 0]
                       [--face-box x,y,w,h] [--no-faces] [--out balance.json]
    balance_targets.py --self-test

CLIP is a working copy (video) or a still (.png, .jpg, .tif, or .npy holding display RGB 0..1). For a video it samples
the middle frame and 4 more (10%, 30%, 70%, 90%), decodes each the way the idt does (Rec.709 Gamma 2.4 -> linear ->
DaVinci Wide Gamut), and measures:
- neutral anchors: the tightest cluster of low-chroma, unclipped pixels (whites weighted up, faces left out). Their cast
  gives the white balance, so whites and greys come out as three even dots on the parade;
- scene key: the median linear luminance in stops from 0.18. Exposure is set from the key (and capped so white anchors
  stay under about +2.4 stops); low-key scenes (night, warm practicals) keep their key instead of being lifted;
- face exposure in stops, from Apple Vision's face box via tools.shared.vision.detect_faces;
- sky in stops (top of frame, blue, bright), where the method puts it at about +3.

Output per clip: the gain (exposure x white balance) as a SetCDL dict for the node labelled `bal` (Slope r g b, Offset 0,
Power 1, Saturation 1; NodeIndex is filled in by the executor from GetNodeLabel), and a fallback DI offset per channel
(0.0733 per stop) for a DI-space node if the linear-node CDL test fails in Phase B.

Faces never move the gain. House rule: skin targets measure and warn, never push. A face outside its
complexion range only produces a review flag.

Limits (in linear light):
- exposure: applied automatically within +-1.5 stops; beyond that it is clamped to +-1.5 and flagged for review;
  moves under 0.15 stop are left at 0 (do not fiddle);
- white balance: full correction of the measured cast (no half strength), each channel within 0.6-1.6 of green
  (about +-0.7 stop); a larger cast is clamped and flagged. --keep-lean F keeps a fraction F of the cast for
  deliberate warm practicals or cool mornings; a warm cast in a low-key scene is flagged so a person can choose it;
- whites guard: the exposure is lowered so the white anchor stays at or under +2.4 stops.

Assumes an SDR Rec.709 working copy; an HLG or PQ copy is flagged and its numbers are not valid. No Resolve calls.
Frames go to a temporary folder that is deleted afterwards.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402
from tools.shared.vision import detect_faces  # noqa: E402

if __name__ == "__main__":
    reexec_in_workspace_venv("numpy")

import numpy as np  # noqa: E402

try:
    from tools.editing.shared import color_math as cm  # noqa: E402
except ImportError:
    cm = None


def _cm():
    if cm is None:
        raise RuntimeError("tools.editing.shared.color_math is required for color-math measurements")
    return cm


IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".npy"}
SAMPLE_AT = (0.5, 0.1, 0.3, 0.7, 0.9)  # middle frame first

# Face exposure in stops from 0.18 by complexion. Warnings only.
COMPLEXION_STOPS = {
    "dark": (-2.0, 0.0),
    "brown": (0.0, 1.0),     # Middle Eastern / South Asian
    "light": (1.0, 1.5),     # Caucasian
    "pale": (1.5, 2.5),
}
FACE_TOL = 0.25
SKY_TARGET = 3.0
KEY_TARGET = {"normal": -0.5, "low": -2.5, "high": 0.5}  # median linear luminance, stops from 0.18
EXPOSURE_AUTO = 1.5
EXPOSURE_DEAD = 0.15
WB_RANGE = (0.6, 1.6)
WHITE_MAX = 2.4
LIMITS = {"exposure_auto_stops": EXPOSURE_AUTO, "exposure_dead_zone_stops": EXPOSURE_DEAD, "wb_vs_green": WB_RANGE,
          "white_anchor_max_stops": WHITE_MAX, "white_balance_strength": "full (keep_lean keeps a fraction)",
          "replaces": "grade_looks.balance 0.5 strength, 0.93-1.07 wb clamp, 0.88-1.18 display exposure clamp, guide 1.10"}


# ---------- frames ----------

def probe(path: str) -> dict:
    """Colour tags of the first video stream (empty dict if ffprobe fails)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=color_space,color_transfer,color_primaries,color_range:format=duration", "-of", "json", path],
                       capture_output=True, text=True)
    try:
        d = json.loads(r.stdout)
    except json.JSONDecodeError:
        return {}
    s = (d.get("streams") or [{}])[0]
    s["duration"] = float((d.get("format") or {}).get("duration") or 0)
    return s


def read_image(path: str) -> np.ndarray:
    """A still as float display RGB 0..1 (8- or 16-bit PNG/TIFF, JPEG, or .npy)."""
    if path.endswith(".npy"):
        return np.clip(np.load(path).astype(np.float64)[..., :3], 0, 1)
    from PIL import Image
    im = Image.open(path)
    if im.mode in ("I;16", "I;16B", "I"):
        a = np.asarray(im).astype(np.float64) / 65535.0
        return np.repeat(a[..., None], 3, axis=2)
    a = np.asarray(im.convert("RGB")).astype(np.float64)
    return a / 255.0


def write_png(path: str, disp: np.ndarray) -> None:
    """Save display RGB 0..1 as an 8-bit PNG."""
    from PIL import Image
    Image.fromarray((np.clip(disp, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)


def load_frames(path: str, n: int, tmp: str, width: int = 960) -> tuple[list[dict], dict]:
    """Sample frames from a clip (or load a still). Returns ([{t, png, disp}], probe). PNGs live in `tmp`."""
    if Path(path).suffix.lower() in IMAGE_EXT:
        disp = read_image(path)
        png = path
        if path.endswith(".npy"):
            png = str(Path(tmp) / (Path(path).stem + ".png"))
            write_png(png, disp)
        return [{"t": None, "png": png, "disp": disp}], {}
    info = probe(path)
    D = info.get("duration") or 0
    matrix = "bt601" if info.get("color_space") in ("smpte170m", "bt470bg") else "bt709"
    rng = "full" if info.get("color_range") == "pc" else "tv"
    out = []
    for i, f in enumerate(SAMPLE_AT[:max(1, n)]):
        t = max(0.0, D * f) if D else 0.0
        png = str(Path(tmp) / f"{Path(path).stem}-{i:02d}.png")
        vf = f"scale={width}:-2:in_color_matrix={matrix}:in_range={rng}:out_range=full,format=rgb24"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf", vf, png],
                       check=True)
        out.append({"t": round(t, 2), "png": png, "disp": read_image(png)})
    return out, info


def detect_face(png: str):
    """Vision face box (x, y, w, h normalised, origin bottom-left) or None; 'unavailable' when Vision is absent."""
    result = detect_faces(Path(png), landmarks=False)
    if result.status != "ok":
        return "unavailable"
    if not result.items:
        return None
    fb = tuple(result.items[0]["vision_bbox"])
    return fb if fb[2] >= 0.06 else None


def face_patch_mask(shape, fb) -> np.ndarray:
    """Cheek and forehead band of a face box (middle 50% width, 30-60% height)."""
    H, W = shape[:2]
    x, y, w, h = fb
    m = np.zeros((H, W), bool)
    x0, x1 = int((x + 0.25 * w) * W), int((x + 0.75 * w) * W)
    y0, y1 = int((1 - y - 0.70 * h) * H), int((1 - y - 0.40 * h) * H)
    m[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = True
    return m


def face_region_mask(shape, fb, grow: float = 0.25) -> np.ndarray:
    """The whole face box grown by `grow`, to keep skin out of the neutral search."""
    H, W = shape[:2]
    x, y, w, h = fb
    m = np.zeros((H, W), bool)
    x0, x1 = int((x - grow * w) * W), int((x + (1 + grow) * w) * W)
    y0, y1 = int((1 - y - (1 + grow) * h) * H), int((1 - y + grow * h) * H)
    m[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = True
    return m


# ---------- measurement ----------

def find_anchors(lin: np.ndarray, disp: np.ndarray, exclude: np.ndarray | None = None) -> dict:
    """Neutral anchors in DWG linear: the densest cluster of low-chroma, unclipped pixels in log(r/g), log(b/g),
    weighted by brightness. Returns centre (u, v), pixel fraction, spread, and whites/greys centres."""
    cmod = _cm()
    flat = lin.reshape(-1, 3)
    valid = (disp.reshape(-1, 3).max(1) < 0.97) & (flat.min(1) > 0.004)
    if exclude is not None:
        valid &= ~exclude.ravel()
    p = np.maximum(flat[valid], 1e-6)
    if len(p) < 100:
        return {"found": False, "frac": 0.0}
    u, v = np.log(p[:, 0] / p[:, 1]), np.log(p[:, 2] / p[:, 1])
    lum = cmod.luminance(p, cmod.DWG_LUMA)
    c = (np.abs(u) < 0.5) & (np.abs(v) < 0.5)
    if c.sum() < 100:
        return {"found": False, "frac": 0.0}
    u, v, lum = u[c], v[c], lum[c]
    w = np.sqrt(np.maximum(lum, 1e-4))
    bins = np.linspace(-0.5, 0.5, 51)
    H2, _, _ = np.histogram2d(u, v, bins=[bins, bins], weights=w)
    k = np.ones((3, 3))
    Hs = sum(np.roll(np.roll(H2, i, 0), j, 1) * k[i + 1, j + 1] for i in (-1, 0, 1) for j in (-1, 0, 1))
    iu, iv = np.unravel_index(np.argmax(Hs), Hs.shape)
    cu, cv = (bins[iu] + bins[iu + 1]) / 2, (bins[iv] + bins[iv + 1]) / 2
    for _ in range(3):
        sel = np.hypot(u - cu, v - cv) < 0.05
        if sel.sum() < 50:
            break
        cu, cv = float(np.average(u[sel], weights=w[sel])), float(np.average(v[sel], weights=w[sel]))
    sel = np.hypot(u - cu, v - cv) < 0.05
    n = int(sel.sum())
    frac_all = n / max(1, flat.shape[0])
    out = {"found": n >= 200 and frac_all >= 0.005, "u": round(cu, 4), "v": round(cv, 4), "frac": round(frac_all, 4),
           "spread": round(float(np.hypot(u[sel] - cu, v[sel] - cv).std()) if n else 0.0, 4)}
    if n >= 200:
        L = lum[sel]
        hi = L >= np.quantile(L, 0.75)
        if hi.all() or not hi.any():
            hi = np.zeros(L.size, bool); hi[np.argsort(L)[-max(1, L.size // 4):]] = True
        out["whites"] = {"u": round(float(u[sel][hi].mean()), 4), "v": round(float(v[sel][hi].mean()), 4),
                         "stops": round(float(cmod.stops(np.median(L[hi]))), 3)}
        out["greys"] = {"u": round(float(u[sel][~hi].mean()), 4), "v": round(float(v[sel][~hi].mean()), 4),
                        "stops": round(float(cmod.stops(np.median(L[~hi]))), 3)}
    return out


def wb_gain_from_cast(u: float, v: float, keep_lean: float = 0.0) -> np.ndarray:
    """Per-channel DWG gain that neutralises a cast (u = log r/g, v = log b/g), luminance-normalised so white balance
    does not change exposure. keep_lean keeps that fraction of the cast."""
    cmod = _cm()
    g = np.exp(np.array([-u, 0.0, -v]) * (1.0 - keep_lean))
    return g / float(np.dot(cmod.DWG_LUMA, g))


def sky_mask(lin_rec709: np.ndarray, disp: np.ndarray) -> np.ndarray:
    """Sky candidates: top 40% of the frame, blue-leaning and bright (Rec.709 linear)."""
    cmod = _cm()
    H = lin_rec709.shape[0]
    r, g, b = lin_rec709[..., 0], lin_rec709[..., 1], lin_rec709[..., 2]
    m = (b > 1.08 * r) & (b >= 0.95 * g) & (cmod.luminance(lin_rec709) > 0.05)
    m[int(0.4 * H):] = False
    return m


def scene_key_class(disp: np.ndarray, lin_lum: np.ndarray) -> str:
    """auto key: 'low' when the frame is mostly dark but has bright practicals; 'high' when nearly all of it is bright."""
    y = _cm().luma709(disp)
    med, p99 = float(np.median(y)), float(np.quantile(lin_lum, 0.99))
    if med < 0.22 and p99 > 0.35:
        return "low"
    if med > 0.72:
        return "high"
    return "normal"


def measure_frame(disp: np.ndarray, face, key: str = "auto", keep_lean: float = 0.0, curve: str = "rec709-g24") -> dict:
    """One frame: anchors, white balance, scene key, exposure move, face and sky before the gain."""
    cmod = _cm()
    lin = cmod.display_to_dwg_linear(disp, curve)
    excl = face_region_mask(disp.shape, face) if isinstance(face, tuple) else None
    anc = find_anchors(lin, disp, excl)
    wb = wb_gain_from_cast(anc["u"], anc["v"], keep_lean) if anc["found"] else np.ones(3)
    lum = cmod.luminance(lin * wb, cmod.DWG_LUMA)
    kc = scene_key_class(disp, lum) if key == "auto" else key
    key_stops = float(cmod.stops(np.median(lum)))
    move = KEY_TARGET[kc] - key_stops
    guard = False
    if anc.get("whites") and move > 0 and anc["whites"]["stops"] + move > WHITE_MAX:
        move, guard = max(0.0, WHITE_MAX - anc["whites"]["stops"]), True
    rec = cmod.bt1886_decode(disp) if curve == "rec709-g24" else cmod.DECODERS[curve](disp)
    fr = {"anchors": anc, "wb": wb, "key_class": kc, "key_stops": round(key_stops, 3), "move_stops": move,
          "white_guard": guard, "clipped": round(float((disp.max(2) >= 0.99).mean()), 4)}
    if isinstance(face, tuple):
        pm = face_patch_mask(disp.shape, face)
        if pm.sum() >= 30:
            fr["face_lin"] = float(np.median(cmod.luminance(lin[pm], cmod.DWG_LUMA)))
            fr["face_rgb_lin"] = np.median(lin[pm], axis=0)
    sm = sky_mask(rec, disp)
    if sm.mean() >= 0.01:
        fr["sky_lin"] = float(np.median(cmod.luminance(lin[sm], cmod.DWG_LUMA)))
        fr["sky_clipped"] = round(float((disp[sm].max(1) >= 0.99).mean()), 3)
    return fr


def _flag(flags, check, severity, detail):
    flags.append({"check": check, "severity": severity, "detail": detail})


def measure_clip(path: str, frames: int = 5, complexion: str | None = "brown", key: str = "auto", keep_lean: float = 0.0,
                 face_box=None, use_faces: bool = True) -> dict:
    """Balance targets for one clip. See the module docstring."""
    cmod = _cm()
    flags: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp:
        fs, info = load_frames(path, frames, tmp)
        tr = info.get("color_transfer")
        if tr in ("arib-std-b67", "smpte2084"):
            _flag(flags, "hdr-source", "block", f"working copy transfer is {tr}; numbers assume SDR Rec.709 and are not valid")
        rows = []
        for f in fs:
            fb = face_box if face_box else (detect_face(f["png"]) if use_faces else None)
            if fb == "unavailable":
                if not any(x["check"] == "faces-unavailable" for x in flags):
                    _flag(flags, "faces-unavailable", "info", "Apple Vision not available; no face measurement")
                fb = None
            m = measure_frame(f["disp"], tuple(fb) if fb else None, key, keep_lean)
            m["t"] = f["t"]
            rows.append(m)
    with_anchor = [r for r in rows if r["anchors"]["found"]]
    if with_anchor:
        lg = np.median(np.log(np.stack([r["wb"] for r in with_anchor])), axis=0)
        wb = np.exp(lg)
        wb = wb / float(np.dot(cmod.DWG_LUMA, wb))
        spread = float(np.ptp(np.log(np.stack([r["wb"] for r in with_anchor])), axis=0).max()) if len(with_anchor) > 1 else 0.0
        if spread > 0.2:
            _flag(flags, "wb-varies", "review", f"white balance changes inside the shot (spread {spread:.2f} log); check the frames")
        mixed = [r for r in with_anchor if "whites" in r["anchors"] and math.hypot(
            r["anchors"]["whites"]["u"] - r["anchors"]["greys"]["u"], r["anchors"]["whites"]["v"] - r["anchors"]["greys"]["v"]) > 0.06]
        if mixed:
            _flag(flags, "mixed-light", "review", "whites and greys lean differently (two light sources); balance is a compromise")
    else:
        wb = np.ones(3)
        _flag(flags, "no-neutral-anchor", "review", "no neutral surface found; white balance left at 1 1 1, balance by eye")
    ratio = wb / wb[1]
    if (ratio < WB_RANGE[0]).any() or (ratio > WB_RANGE[1]).any():
        ratio = np.clip(ratio, *WB_RANGE)
        wb = ratio / float(np.dot(cmod.DWG_LUMA, ratio))
        _flag(flags, "wb-clamped", "review", f"cast larger than the {WB_RANGE} limit; clamped")
    move = float(np.median([r["move_stops"] for r in rows]))
    if abs(move) < EXPOSURE_DEAD:
        move = 0.0
    if abs(move) > EXPOSURE_AUTO:
        _flag(flags, "exposure-large", "review", f"needs {move:+.2f} stops; clamped to +-{EXPOSURE_AUTO}")
        move = math.copysign(EXPOSURE_AUTO, move)
    if any(r["white_guard"] for r in rows):
        _flag(flags, "white-guard", "info", f"exposure held so white anchors stay under +{WHITE_MAX} stops")
    kcs = sorted({r["key_class"] for r in rows})
    u_med = float(np.median([r["anchors"]["u"] for r in with_anchor])) if with_anchor else 0.0
    v_med = float(np.median([r["anchors"]["v"] for r in with_anchor])) if with_anchor else 0.0
    if "low" in kcs and u_med - v_med > 0.25 and keep_lean == 0:
        _flag(flags, "warm-practical", "review", "warm light in a low-key scene: full correction may kill the mood; "
              "consider --keep-lean 0.3")
    gain = float(2.0 ** move)
    slope = wb * gain
    out = {"clip": path, "schema": "grade-balance.v2", "curve": "rec709-g24", "working_space": "DWG linear",
           "key_class": kcs[0] if len(kcs) == 1 else kcs, "exposure_stops": round(move, 3),
           "wb_gain": [round(float(x), 4) for x in wb], "slope": [round(float(x), 4) for x in slope],
           "bal": cmod.cdl_dict(slope), "di_offset": {"per_stop": cmod.DI_PER_STOP, "label": "bal",
                                                      "offset": [round(float(cmod.di_offset_for_stops(math.log2(s))), 5) for s in slope]},
           "limits": LIMITS}
    faces = [r for r in rows if "face_lin" in r]
    if faces:
        before = float(np.median([cmod.stops(r["face_lin"]) for r in faces]))
        after = float(np.median([cmod.stops(float(np.dot(cmod.DWG_LUMA, r["face_rgb_lin"] * slope))) for r in faces]))
        rgb_after = np.median(np.stack([r["face_rgb_lin"] * slope for r in faces]), axis=0)
        _, cb, cr = cmod.ycbcr709(cmod.dwg_linear_to_display(rgb_after))
        line = float(cmod.skin_line_distance(cb, cr))
        face = {"frames": len(faces), "stops_before": round(before, 3), "stops_after": round(after, 3),
                "skin_line_deg": round(line, 1)}
        if complexion:
            lo, hi = COMPLEXION_STOPS[complexion]
            face |= {"complexion": complexion, "target_stops": [lo, hi]}
            if after < lo - FACE_TOL or after > hi + FACE_TOL:
                _flag(flags, "face-exposure", "review", f"face at {after:+.2f} stops after balance; {complexion} target "
                      f"{lo:+.1f}..{hi:+.1f}. Not pushed (measure and warn); fix the light ratio by hand if it matters")
        if abs(line) > 12:
            _flag(flags, "skin-off-line", "review", f"skin {line:+.0f} deg from the skin line after balance")
        out["face"] = face
    skies = [r for r in rows if "sky_lin" in r]
    if skies:
        sb = float(np.median([cmod.stops(r["sky_lin"]) for r in skies]))
        sa = sb + math.log2(gain)
        clip = float(np.median([r["sky_clipped"] for r in skies]))
        out["sky"] = {"frames": len(skies), "stops_before": round(sb, 3), "stops_after": round(sa, 3), "target_stops": SKY_TARGET,
                      "clipped": round(clip, 3)}
        if clip > 0.2:
            _flag(flags, "sky-clipped", "review", f"{clip:.0%} of the sky is clipped in the source")
        elif sa < SKY_TARGET - 1.5:
            _flag(flags, "sky-low", "info", f"sky at {sa:+.1f} stops (method: about +{SKY_TARGET:.0f})")
    out["frames"] = [{"t": r["t"], "key_class": r["key_class"], "key_stops": r["key_stops"],
                      "move_stops": round(r["move_stops"], 3), "anchors": r["anchors"], "clipped": r["clipped"]} for r in rows]
    out["flags"] = flags
    return out


# ---------- synthetic scenes (self-test and fixtures) ----------

FACE_BOX = (0.40, 0.30, 0.20, 0.35)  # Vision convention: x, y from bottom-left, w, h


def synthetic_scene(H: int = 270, W: int = 480, cast=(1.0, 1.0, 1.0), stops_err: float = 0.0, skin=(0.30, 0.19, 0.13),
                    sat: float = 1.0, key: str = "normal", seed: int = 0) -> np.ndarray:
    """A display-RGB test frame built in Rec.709 linear: sky, a neutral background at the normal key, a grey card,
    a white card, six colour patches, and a skin patch filling FACE_BOX. `cast` (Rec.709 linear gains) and
    `stops_err` are applied before encoding, like a camera that got white balance and exposure wrong."""
    cmod = _cm()
    rng = np.random.default_rng(seed)
    base = 0.18 * 2 ** KEY_TARGET["normal"] if key == "normal" else 0.18 * 2 ** -3.0
    lin = np.full((H, W, 3), base) * (1 + 0.04 * rng.standard_normal((H, W, 1)))
    lin[: H // 5] = np.array([0.30, 0.42, 0.62])                  # sky
    lin[int(0.70 * H):int(0.85 * H), int(0.05 * W):int(0.20 * W)] = 0.18     # grey card
    lin[int(0.70 * H):int(0.85 * H), int(0.22 * W):int(0.32 * W)] = 0.60     # white card
    cols = [(0.35, 0.06, 0.05), (0.06, 0.25, 0.06), (0.04, 0.06, 0.30), (0.40, 0.35, 0.04), (0.05, 0.28, 0.32), (0.30, 0.05, 0.28)]
    for i, c in enumerate(cols):
        c = np.array(c)
        y = float(cmod.luminance(c))
        c = y + sat * (c - y)
        x0 = int((0.66 + 0.055 * i) * W)
        lin[int(0.25 * H):int(0.55 * H), x0:x0 + int(0.05 * W)] = c
    if key == "low":
        lin[int(0.3 * H):int(0.4 * H), int(0.05 * W):int(0.12 * W)] = np.array([0.95, 0.70, 0.35])  # lamp
    x, y, w, h = FACE_BOX
    lin[int((1 - y - h) * H):int((1 - y) * H), int(x * W):int((x + w) * W)] = np.array(skin)
    lin = lin * np.array(cast) * 2.0 ** stops_err
    return np.clip(cmod.bt1886_encode(lin), 0, 1)


def apply_slope_display(disp: np.ndarray, slope, power=(1, 1, 1)) -> np.ndarray:
    """What the bal node does to a display frame: decode to DWG linear, CDL slope and power, back to display."""
    cmod = _cm()
    lin = cmod.display_to_dwg_linear(disp) * np.asarray(slope)
    lin = np.power(np.maximum(lin, 0), np.asarray(power))
    return cmod.dwg_linear_to_display(lin)


def patch_stats(disp: np.ndarray, box) -> dict:
    """Stops and cast (log r/g, log b/g in DWG linear) of a rectangle given as fractions (y0, y1, x0, x1)."""
    cmod = _cm()
    H, W = disp.shape[:2]
    y0, y1, x0, x1 = box
    p = cmod.display_to_dwg_linear(disp[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]).reshape(-1, 3).mean(0)
    return {"stops": float(cmod.stops(np.dot(cmod.DWG_LUMA, p))), "u": float(np.log(p[0] / p[1])), "v": float(np.log(p[2] / p[1]))}


GREY_BOX = (0.71, 0.84, 0.06, 0.19)


def recover_case(cast, err, tmp: str, name: str, complexion="brown", stops_tol=0.12, cast_tol=0.02, key="normal") -> dict:
    """Build a scene with a known cast and exposure error, save it as a PNG, run measure_clip and check that the
    proposed slope brings the grey card back to neutral at its true stops. Shared by --self-test and the fixtures."""
    truth = patch_stats(synthetic_scene(key=key), GREY_BOX)
    disp = synthetic_scene(cast=cast, stops_err=err, key=key)
    png = str(Path(tmp) / f"{name}.png")
    write_png(png, disp)
    r = measure_clip(png, complexion=complexion, face_box=FACE_BOX, use_faces=False)
    fixed = patch_stats(apply_slope_display(read_image(png), r["slope"]), GREY_BOX)
    ok = (abs(fixed["stops"] - truth["stops"]) < stops_tol and abs(fixed["u"]) < cast_tol and abs(fixed["v"]) < cast_tol)
    return {"ok": bool(ok), "result": r, "grey_after": {k: round(v, 4) for k, v in fixed.items()},
            "grey_truth_stops": round(truth["stops"], 4)}


def self_test() -> dict:
    """Synthetic frames with known casts and exposure errors; the gain must recover them."""
    res = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, cast, err in (("neutral", (1, 1, 1), 0.0), ("warm-under-1", (1.15, 1.0, 0.80), -1.0),
                                ("cool-over-half", (0.88, 1.0, 1.18), 0.5), ("green-tint", (0.95, 1.08, 0.95), 0.0)):
            c = recover_case(cast, err, tmp, name)
            res[name] = {"ok": c["ok"], "detail": f"grey after {c['grey_after']}, truth {c['grey_truth_stops']}, "
                                                  f"exposure {c['result']['exposure_stops']}"}
        n = recover_case((1, 1, 1), 0.0, tmp, "n2")["result"]
        res["neutral-no-move"] = {"ok": n["exposure_stops"] == 0.0 and np.allclose(n["slope"], 1, atol=0.01),
                                  "detail": str(n["slope"])}
        res["face-in-range-no-flag"] = {"ok": "face" in n and not any(f["check"] == "face-exposure" for f in n["flags"]),
                                        "detail": json.dumps(n.get("face"))}
        p = recover_case((1, 1, 1), 0.0, tmp, "pale", complexion="pale")
        res["face-warns-never-pushes"] = {"ok": any(f["check"] == "face-exposure" for f in p["result"]["flags"])
                                          and p["result"]["slope"] == n["slope"], "detail": str(p["result"]["flags"])}
        res["sky-measured"] = {"ok": "sky" in n and n["sky"]["stops_after"] > 1.0, "detail": json.dumps(n.get("sky"))}
        low = synthetic_scene(key="low")
        png = str(Path(tmp) / "low.png"); write_png(png, low)
        lr = measure_clip(png, face_box=FACE_BOX, use_faces=False)
        res["low-key-not-lifted"] = {"ok": lr["key_class"] == "low" and lr["exposure_stops"] < 0.6,
                                     "detail": f"{lr['key_class']} {lr['exposure_stops']}"}
        res["cdl-shape"] = {"ok": set(n["bal"]) == {"NodeLabel", "Slope", "Offset", "Power", "Saturation"}
                            and n["bal"]["Offset"] == "0.00000 0.00000 0.00000" and n["bal"]["Power"] == "1.00000 1.00000 1.00000"}
        w = recover_case((1.15, 1.0, 0.80), -1.0, tmp, "w2")["result"]
        res["di-offset-per-stop"] = {"ok": abs(w["di_offset"]["offset"][1] - math.log2(w["slope"][1]) * 0.07329248) < 1e-4}
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clips", nargs="*")
    ap.add_argument("--frames", type=int, default=5)
    ap.add_argument("--complexion", choices=sorted(COMPLEXION_STOPS) + ["none"], default="brown")
    ap.add_argument("--key", choices=["auto", *KEY_TARGET], default="auto")
    ap.add_argument("--keep-lean", type=float, default=0.0)
    ap.add_argument("--face-box", help="x,y,w,h normalised, origin bottom-left (Vision convention); overrides detection")
    ap.add_argument("--no-faces", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        res = self_test()
        ok = all(r["ok"] for r in res.values())
        print(json.dumps({"ok": ok, "cases": res}, indent=1))
        return 0 if ok else 1
    if not a.clips:
        ap.error("give at least one clip, or --self-test")
    fb = tuple(float(x) for x in a.face_box.split(",")) if a.face_box else None
    out = {"schema": "grade-balance.v2", "clips": [measure_clip(c, a.frames, None if a.complexion == "none" else a.complexion,
                                                                a.key, a.keep_lean, fb, not a.no_faces) for c in a.clips]}
    text = json.dumps(out, indent=1, default=float)
    if a.out:
        Path(a.out).write_text(text)
    print(text)
    return 1 if any(f["severity"] == "block" for c in out["clips"] for f in c["flags"]) else 0


if __name__ == "__main__":
    sys.exit(main())
