"""Grade building blocks for stills boards, LUTs and per-shot balance.

All functions take and return float RGB in 0-1, Rec.709 display values (what the camera files hold). See
references/grading-guide.md for the method. Looks: look_A natural, look_B warm travel, look_C soft film, look_CB (Sid's pick
for the vlog: soft film + warm highlights). protect_skin(look, ref) keeps skin-hue pixels at the ungraded colour ratios.
balance(x) -> (balanced, {"wb": [r, g, b], "exposure": e}); the CDL slope for Resolve is wb * exposure.
write_cube(path, fn, title, space) bakes any of them into a 33-point .cube ("rec709" for these display looks, "di" for
grade-video's DaVinci Intermediate looks); read_cube/apply_cube read one back and apply it tetrahedrally; lift(gamma) is the shadow recovery used for
underexposed shots. skin(im8) measures a face the grade_check way (needs pyobjc Vision).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import os, sys, tempfile
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tools.editing.longform.grade_check import face_box

N = 33
luma = lambda x: 0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2]
def ycc(x):
    Y = luma(x); return Y, (x[..., 2] - Y) / 1.8556, (x[..., 0] - Y) / 1.5748
def rgb(Y, cb, cr):
    r = Y + 1.5748 * cr; b = Y + 1.8556 * cb; g = (Y - 0.2126 * r - 0.0722 * b) / 0.7152
    return np.stack([r, g, b], -1)
smooth = lambda e0, e1, x: np.clip((x - e0) / (e1 - e0), 0, 1) ** 2 * (3 - 2 * np.clip((x - e0) / (e1 - e0), 0, 1))
def scurve(x, k):   # contrast on brightness only (a per-channel curve also raises saturation: skin +18% on the boat close-up)
    Y = luma(x); return x + (k * (smooth(0, 1, Y) - Y))[..., None]
def sat(x, s):
    Y = luma(x)[..., None]; return Y + s * (x - Y)


# Exposure nudge limits for balance(), as display-value multipliers. The cap was 1.18 in code while
# references/grading-guide.md said 1.10; the guide wins (2026-10-20). Its lesson: exposure lifts clip bright windows
# before a look's highlight roll-off can save them, and 1.18 on display values is about +0.57 stop in linear light.
# Grades already built keep the CDL slopes recorded in their receipts; only new balance() calls change. The grade-video
# v2 tree does not use this function: grade-video/scripts/balance_targets.py balances in linear light with its own limits.
EXPOSURE_FLOOR, EXPOSURE_CAP = 0.88, 1.10


def balance(x):
    """White balance from near-neutral mid-tone pixels at half strength (keeps the mood of lamp light and sunsets),
    then a gentle exposure nudge toward a 0.45 median."""
    Y = luma(x); n = (np.abs(x[..., 0] - x[..., 1]) < 0.08) & (np.abs(x[..., 2] - x[..., 1]) < 0.08) & (Y > 0.2) & (Y < 0.85)
    if n.sum() > 2000:
        m = x[n].mean(0); gains = np.clip(1 + 0.5 * (m[1] / m - 1), 0.93, 1.07)
    else:
        gains = np.ones(3)
    x = x * gains
    e = np.clip((0.45 / max(np.median(luma(x)), 1e-3)) ** 0.5, EXPOSURE_FLOOR, EXPOSURE_CAP)
    return np.clip(x * e, 0, 1), dict(wb=[round(float(g), 3) for g in gains], exposure=round(float(e), 3))


def look_A(x):
    return np.clip(scurve(x, 0.15), 0, 1)
def look_B(x):   # golden-hour travel: softer contrast, warm highlights and mids, slightly richer colour
    y = scurve(x, 0.06); Y = luma(y); w = smooth(0.35, 1.0, Y)[..., None]; mid = (4 * Y * (1 - Y))[..., None]
    y = y + w * np.array([0.055, 0.018, -0.060]) + mid * np.array([0.020, 0.006, -0.025]) + ((1 - Y) ** 3)[..., None] * np.array([-0.006, 0.0, 0.012])
    return np.clip(sat(y, 1.10), 0, 1)
def look_C(x, seed=0):   # faded film: milky blacks, rolled highlights, muted colour, teal shadows / warm highlights, grain
    y = scurve(x, 0.05); y = 0.07 + 0.88 * y; y = np.where(y > 0.78, 0.78 + (y - 0.78) * 0.6, y)
    Y, cb, cr = ycc(y)
    calm = 1 - 0.35 * smooth(0.0, 0.04, -cr)   # greens and blues sit at negative cr
    y = rgb(Y, cb * 0.78 * calm, cr * 0.78 * calm)
    y = y + ((1 - Y) ** 2)[..., None] * np.array([-0.020, 0.008, 0.022]) + (Y ** 2)[..., None] * np.array([0.025, 0.008, -0.025])
    y = y + np.random.default_rng(seed).normal(0, 0.016, y.shape[:2])[..., None]
    return np.clip(y, 0, 1)
def look_CB(x, seed=0, grain=0.013):   # Sid 2026-10-13 "cb": C's soft film (lifted blacks, rolled highlights, grain) with B's warm highlights
    y = scurve(x, 0.05); y = 0.055 + 0.90 * y; y = np.where(y > 0.8, 0.8 + (y - 0.8) * 0.65, y)
    Y, cb, cr = ycc(y)
    calm = 1 - 0.22 * smooth(0.0, 0.04, -cr)
    y = rgb(Y, cb * 0.92 * calm, cr * 0.92 * calm)
    w = smooth(0.35, 1.0, Y)[..., None]; mid = (4 * Y * (1 - Y))[..., None]
    y = y + w * np.array([0.045, 0.015, -0.050]) + mid * np.array([0.015, 0.005, -0.020]) + ((1 - Y) ** 2)[..., None] * np.array([-0.010, 0.004, 0.012])
    if grain:
        y = y + np.random.default_rng(seed).normal(0, grain, y.shape[:2])[..., None]
    return np.clip(y, 0, 1)
def protect_skin(look, ref):
    """Pixels in the skin hue band keep the reference (look A) chroma; the look keeps its brightness."""
    Yr, cbr, crr = ycc(ref); h = np.degrees(np.arctan2(crr, cbr)); c = np.hypot(cbr, crr)
    sr = c / np.maximum(Yr, 0.04)   # saturation relative to brightness: skin in shadow has little chroma but the same ratio
    m = (smooth(75, 95, h) * (1 - smooth(175, 190, h)) * smooth(0.03, 0.07, sr) * (1 - smooth(0.2, 0.28, c)) * smooth(0.06, 0.12, Yr))[..., None] * 0.9   # near-black stays out: colour noise there is not skin (v17 review)   # wide: bluish light pulls skin hue down
    Yl = luma(look)   # skin = the ungraded pixel scaled to the look's brightness: R:G and hue exactly as the camera saw them
    return np.clip((1 - m) * look + m * ref * (Yl / np.maximum(Yr, 1e-3))[..., None], 0, 1)


def skin(im8):
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        Image.fromarray(im8).resize((960, int(960 * im8.shape[0] / im8.shape[1]))).save(f.name); fb = face_box(f.name)
    if not fb or fb[2] < 0.04:
        return None
    H, W, _ = im8.shape; x, y, w, h = fb
    p = im8[int((1 - y - 0.70 * h) * H):int((1 - y - 0.40 * h) * H), int((x + 0.25 * w) * W):int((x + 0.75 * w) * W)].reshape(-1, 3).astype(float)
    r, g, b = np.median(p, 0); Y = 0.299 * r + 0.587 * g + 0.114 * b; cb = -0.1687 * r - 0.3313 * g + 0.5 * b; cr = 0.5 * r - 0.4187 * g - 0.0813 * b
    return dict(rg=r / max(g, 1), chroma=float(np.hypot(cb, cr)), hue=float(np.degrees(np.arctan2(cr, cb))), luma=float(Y), box=fb)



CUBE_SPACES = {
    "rec709": "Rec.709 Gamma 2.4 display values in and out (ffmpeg lut3d, non-managed Rec.709 timelines)",
    "di": "DaVinci Wide Gamut / DaVinci Intermediate in and out (the look node inside the idt/odt sandwich)",
}


def write_cube(path, fn, title, space="rec709", size=N, domain=(0.0, 1.0)):
    """Bake fn into a size^3 .cube. `space` names what the code values mean on both sides ("rec709" or "di", see
    CUBE_SPACES) and is written into the file as a comment, so a Rec.709 LUT is not put on a DI node by mistake.
    fn gets an (n, 1, 3) array of input code values in `domain` and returns output code values; outputs are clipped
    to 0..1. The grid order is the .cube standard (red fastest)."""
    if space not in CUBE_SPACES:
        raise ValueError(f"unknown cube space {space!r}; use one of {sorted(CUBE_SPACES)}")
    lo, hi = domain
    g = np.linspace(lo, hi, size); b, gg, r = np.meshgrid(g, g, g, indexing="ij")   # .cube order: red fastest
    x = np.stack([r, gg, b], -1).reshape(-1, 1, 3)
    y = np.asarray(fn(x), dtype=np.float64).reshape(-1, 3)
    if not np.isfinite(y).all():
        raise ValueError(f"{title}: the look produced NaN or infinite values")
    y = np.clip(y, 0, 1)
    with open(path, "w") as f:
        f.write(f'# space: {space} ({CUBE_SPACES[space]})\n')
        f.write(f'TITLE "{title}"\nLUT_3D_SIZE {size}\nDOMAIN_MIN {lo:g} {lo:g} {lo:g}\nDOMAIN_MAX {hi:g} {hi:g} {hi:g}\n')
        f.writelines(f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n" for v in y)
    return path


def read_cube(path):
    """Read a 3D .cube into (lut[r, g, b, 3], domain_min, domain_max, space or None)."""
    size, lo, hi, space, rows = None, [0.0] * 3, [1.0] * 3, None, []
    for line in open(path):
        t = line.strip()
        if not t:
            continue
        if t.startswith("#"):
            if t.startswith("# space:"):
                space = t.split(":", 1)[1].split()[0]
            continue
        k = t.split()
        if k[0] == "LUT_3D_SIZE":
            size = int(k[1])
        elif k[0] == "DOMAIN_MIN":
            lo = [float(v) for v in k[1:4]]
        elif k[0] == "DOMAIN_MAX":
            hi = [float(v) for v in k[1:4]]
        elif k[0][0].isdigit() or k[0][0] in "-.":
            rows.append([float(v) for v in k[:3]])
    a = np.asarray(rows, dtype=np.float64)
    if size is None or a.shape != (size ** 3, 3):
        raise ValueError(f"{path}: expected LUT_3D_SIZE and size^3 rows, got {a.shape}")
    return a.reshape(size, size, size, 3).transpose(2, 1, 0, 3), np.array(lo), np.array(hi), space


def apply_cube(lut, x, lo=0.0, hi=1.0):
    """Tetrahedral interpolation (Resolve's 3D LUT setting) of lut[r, g, b, 3] at x (..., 3) code values."""
    n = lut.shape[0]
    x = np.asarray(x, dtype=np.float64)
    shp = x.shape
    p = np.clip((x.reshape(-1, 3) - lo) / (np.asarray(hi) - lo), 0, 1) * (n - 1)
    i0 = np.minimum(np.floor(p).astype(int), n - 2)
    f = p - i0
    order = np.argsort(-f, axis=1)
    fs = np.take_along_axis(f, order, 1)
    w = np.stack([1 - fs[:, 0], fs[:, 0] - fs[:, 1], fs[:, 1] - fs[:, 2], fs[:, 2]], 1)
    v = i0.copy(); out = w[:, :1] * lut[v[:, 0], v[:, 1], v[:, 2]]
    rows = np.arange(len(p))
    for k in range(3):
        v[rows, order[:, k]] += 1
        out = out + w[:, k + 1:k + 2] * lut[v[:, 0], v[:, 1], v[:, 2]]
    return out.reshape(shp)


def lift(g, knee=0.75, max_ratio=2.0):
    """Shadow recovery: brightness Y -> knee*(Y/knee)^g below the knee, sky untouched. Colour ratios are kept by scaling RGB,
    but only up to max_ratio; the rest of the lift is neutral, so near-black pixels (blurred phone side panels) don't get
    their colour noise multiplied into red contours (cut review v17)."""
    def f(x):
        Y = luma(x); Yn = np.where(Y < knee, knee * (np.maximum(Y, 0) / knee) ** g, Y)
        r = np.minimum(Yn / np.maximum(Y, 1e-4), max_ratio)
        return np.clip(x * r[..., None] + (Yn - Y * r)[..., None], 0, 1)
    return f


def grade_vf(slope=None, luts=()):
    """ffmpeg filter chain that reproduces a Resolve node-1 CDL slope (or LUTs) followed by LUTs, on Rec.709 video.
    Calibrated against a non-managed Rec.709 Resolve timeline (see references/grading-guide.md)."""
    f = ["scale=in_color_matrix=bt709:in_range=tv:out_range=pc", "format=gbrp"]
    if slope is not None:
        f.append("colorchannelmixer=rr={}:gg={}:bb={}".format(*slope))
    f += [f"lut3d=file='{p}'" for p in luts]
    f += ["scale=out_color_matrix=bt709:out_range=tv", "format=yuv420p"]
    return ",".join(f)
