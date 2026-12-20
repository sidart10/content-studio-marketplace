#!/usr/bin/env python3
"""Shared colour maths for grading: transfer curves, the DaVinci Wide Gamut / Intermediate working space, stops,
luma, the vectorscope skin line and lows/mids/highs chroma centres.

    python3 tools/editing/shared/color_math.py --self-test

Everything here is pure numpy and runs without Resolve. The grade-video v2 tree (idt > bal > adj > look > tex > odt)
works in DaVinci Wide Gamut (DWG) primaries with DaVinci Intermediate (DI) encoding, so the measurement tools decode a
frame the way the idt does: display code values -> linear light -> DWG primaries.

Conventions
- "Display" values are gamma-encoded code values in 0..1 (what a PNG or a decoded video frame holds).
- "Linear" values are scene light with 0.18 as mid grey. Phone and Rec.709 footage is decoded with the BT.1886
  inverse (pure power 2.4, black at 0), the same "Rec.709 Gamma 2.4" the idt CST uses for phone copies.
- Stops are log2(linear / 0.18): mid grey is 0 stops, +1 stop is twice the light.
- Y'CbCr is computed from display (gamma-encoded) R'G'B' with the Rec.709 coefficients, like Resolve's scopes.
- Vectorscope angles are atan2(Cr, Cb) in degrees, measured counter-clockwise from the +Cb (blue) axis with +Cr (red)
  pointing up, in 0..360. On that scale the skin line (the old NTSC I axis, Resolve's skin tone indicator) sits at
  about 123 degrees, between red (about 103) and yellow (about 167). grade_check.py uses the same atan2(cr, cb).

DaVinci Intermediate constants are the published Blackmagic ones (DaVinci Wide Gamut Intermediate, 2020). Mid grey 0.18
linear encodes to 0.336 DI, and one stop is C = 0.0733 DI code values in the log part (0.071 right at mid grey, where
the small A term still counts).
Note on 0.435: that is Resolve's default contrast pivot for Rec.709 work, not an exact transform of 0.18. Through
BT.1886 (power 2.4) 0.18 linear displays at 0.489; through the BT.709 camera curve it is 0.409.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import math
import sys

if __name__ == "__main__":
    from tools.shared.paths import engine_root

    sys.path.insert(0, str(engine_root()))
    from tools.shared.venv import reexec_in_workspace_venv

    reexec_in_workspace_venv("numpy")

import numpy as np

MID_GREY = 0.18

# DaVinci Intermediate (Blackmagic, DaVinci Wide Gamut Intermediate whitepaper)
DI_A = 0.0075
DI_B = 7.0
DI_C = 0.07329248
DI_M = 10.44426855
DI_LIN_CUT = 0.00262409
DI_LOG_CUT = 0.02740668
DI_PER_STOP = DI_C  # DI code values per stop in the log region (the plan's "0.0733 per stop")

# Primaries (CIE xy) and white point
D65 = (0.3127, 0.3290)
REC709_PRIMARIES = ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060))
DWG_PRIMARIES = ((0.8000, 0.3130), (0.1682, 0.9877), (0.0790, -0.1155))

REC709_LUMA = (0.2126, 0.7152, 0.0722)
SKIN_LINE_DEG = 123.0
LOW_HIGH = (0.30, 0.70)  # Resolve's 4-up scopes Low Range / High Range, in display luma


# ---------- transfer curves ----------

def bt1886_decode(v, gamma: float = 2.4):
    """Display code value (Rec.709 Gamma 2.4) to linear light: v ** 2.4 with black at 0."""
    return np.power(np.clip(np.asarray(v, dtype=np.float64), 0.0, None), gamma)


def bt1886_encode(x, gamma: float = 2.4):
    """Linear light to Rec.709 Gamma 2.4 display code value (inverse of bt1886_decode)."""
    return np.power(np.clip(np.asarray(x, dtype=np.float64), 0.0, None), 1.0 / gamma)


def bt709_oetf(x):
    """BT.709 camera curve (scene linear to code value). Reference only; the tree decodes phones with BT.1886."""
    x = np.clip(np.asarray(x, dtype=np.float64), 0.0, None)
    return np.where(x < 0.018, 4.5 * x, 1.099 * np.power(x, 0.45) - 0.099)


def bt709_oetf_inverse(v):
    """Inverse of bt709_oetf."""
    v = np.clip(np.asarray(v, dtype=np.float64), 0.0, None)
    return np.where(v < 0.081, v / 4.5, np.power((v + 0.099) / 1.099, 1 / 0.45))


def srgb_decode(v):
    """sRGB code value to linear (IEC 61966-2-1 piecewise curve)."""
    v = np.clip(np.asarray(v, dtype=np.float64), 0.0, None)
    return np.where(v <= 0.04045, v / 12.92, np.power((v + 0.055) / 1.055, 2.4))


def srgb_encode(x):
    """Linear to sRGB code value."""
    x = np.clip(np.asarray(x, dtype=np.float64), 0.0, None)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def di_encode(x):
    """Linear (DWG) to DaVinci Intermediate code value. 0.18 -> 0.336."""
    x = np.asarray(x, dtype=np.float64)
    safe = np.maximum(x + DI_A, 1e-12)
    return np.where(x <= DI_LIN_CUT, x * DI_M, (np.log2(safe) + DI_B) * DI_C)


def di_decode(y):
    """DaVinci Intermediate code value to linear (DWG)."""
    y = np.asarray(y, dtype=np.float64)
    return np.where(y <= DI_LOG_CUT, y / DI_M, np.power(2.0, y / DI_C - DI_B) - DI_A)


DECODERS = {"rec709-g24": bt1886_decode, "srgb": srgb_decode, "bt709-oetf": bt709_oetf_inverse}
ENCODERS = {"rec709-g24": bt1886_encode, "srgb": srgb_encode, "bt709-oetf": bt709_oetf}


# ---------- stops ----------

def stops(lin, ref: float = MID_GREY):
    """Linear light to stops relative to `ref` (0.18 mid grey by default)."""
    return np.log2(np.maximum(np.asarray(lin, dtype=np.float64), 1e-9) / ref)


def from_stops(s, ref: float = MID_GREY):
    """Stops relative to `ref` back to linear light."""
    return ref * np.power(2.0, np.asarray(s, dtype=np.float64))


def di_offset_for_stops(s):
    """The DI Offset that moves exposure by `s` stops (valid in DI's log region): s * 0.0733."""
    return np.asarray(s, dtype=np.float64) * DI_PER_STOP


# ---------- primaries ----------

def rgb_to_xyz_matrix(primaries=REC709_PRIMARIES, white=D65) -> np.ndarray:
    """3x3 RGB -> XYZ matrix from CIE xy primaries and white point (white maps to Y = 1)."""
    def xyz(xy):
        x, y = xy
        return np.array([x / y, 1.0, (1 - x - y) / y])
    P = np.stack([xyz(p) for p in primaries], axis=1)
    S = np.linalg.solve(P, xyz(white))
    return P * S


REC709_TO_XYZ = rgb_to_xyz_matrix(REC709_PRIMARIES)
DWG_TO_XYZ = rgb_to_xyz_matrix(DWG_PRIMARIES)
REC709_TO_DWG = np.linalg.solve(DWG_TO_XYZ, REC709_TO_XYZ)
DWG_TO_REC709 = np.linalg.inv(REC709_TO_DWG)
DWG_LUMA = tuple(DWG_TO_XYZ[1])  # luminance weights of DWG linear RGB


def apply_matrix(rgb, M: np.ndarray):
    """Apply a 3x3 matrix to an (..., 3) array."""
    return np.asarray(rgb, dtype=np.float64) @ np.asarray(M).T


def display_to_dwg_linear(display_rgb, curve: str = "rec709-g24"):
    """Display code values (Rec.709 primaries) -> linear DWG, the bal node's space."""
    return apply_matrix(DECODERS[curve](display_rgb), REC709_TO_DWG)


def dwg_linear_to_display(lin_dwg, curve: str = "rec709-g24", clip: bool = True):
    """Linear DWG -> Rec.709 display code values (a plain odt with hard clip, no tone mapping)."""
    rec = apply_matrix(lin_dwg, DWG_TO_REC709)
    out = ENCODERS[curve](rec)
    return np.clip(out, 0.0, 1.0) if clip else out


def luminance(lin, weights=REC709_LUMA):
    """Linear luminance with the given RGB weights (Rec.709 by default; use DWG_LUMA for DWG linear)."""
    a = np.asarray(lin, dtype=np.float64)
    return a[..., 0] * weights[0] + a[..., 1] * weights[1] + a[..., 2] * weights[2]


# ---------- Y'CbCr, vectorscope ----------

def ycbcr709(display_rgb):
    """Display R'G'B' (0..1) -> (Y', Cb, Cr) with Rec.709 coefficients, Cb/Cr in -0.5..0.5."""
    a = np.asarray(display_rgb, dtype=np.float64)
    kr, kg, kb = REC709_LUMA
    y = kr * a[..., 0] + kg * a[..., 1] + kb * a[..., 2]
    cb = (a[..., 2] - y) / (2 * (1 - kb))
    cr = (a[..., 0] - y) / (2 * (1 - kr))
    return y, cb, cr


def luma709(display_rgb):
    """Rec.709 luma Y' of display R'G'B'."""
    return ycbcr709(display_rgb)[0]


def hue_deg(cb, cr):
    """Vectorscope angle atan2(Cr, Cb) in degrees, 0..360 (see module docstring for the convention)."""
    return np.mod(np.degrees(np.arctan2(cr, cb)), 360.0)


def skin_line_distance(cb, cr, line_deg: float = SKIN_LINE_DEG):
    """Signed angle from the skin line in degrees, -180..180. Positive = towards yellow (bigger angle),
    negative = towards red/magenta."""
    return (hue_deg(cb, cr) - line_deg + 180.0) % 360.0 - 180.0


def chroma_centres(display_rgb, bands=LOW_HIGH, min_pixels: int = 50) -> dict:
    """Mean (Cb, Cr) of the lows (Y' < 0.30), mids (0.30-0.70) and highs (> 0.70), in display luma.
    Each band reports n, cb, cr, chroma and hue (None when the band has too few pixels)."""
    y, cb, cr = ycbcr709(display_rgb)
    y, cb, cr = y.ravel(), cb.ravel(), cr.ravel()
    lo, hi = bands
    out = {}
    for name, m in (("lows", y < lo), ("mids", (y >= lo) & (y <= hi)), ("highs", y > hi)):
        n = int(m.sum())
        if n < min_pixels:
            out[name] = {"n": n, "cb": None, "cr": None, "chroma": None, "hue": None}
            continue
        mcb, mcr = float(cb[m].mean()), float(cr[m].mean())
        out[name] = {"n": n, "cb": round(mcb, 5), "cr": round(mcr, 5), "chroma": round(math.hypot(mcb, mcr), 5),
                     "hue": round(float(hue_deg(mcb, mcr)), 2)}
    return out


# ---------- CDL helpers ----------

def cdl_dict(slope=(1, 1, 1), offset=(0, 0, 0), power=(1, 1, 1), saturation: float = 1.0, label: str = "bal") -> dict:
    """A SetCDL payload for the node labelled `label`. The executor fills NodeIndex from GetNodeLabel, never assumes 1."""
    f = lambda v: " ".join(f"{float(x):.5f}" for x in v)  # noqa: E731
    return {"NodeLabel": label, "Slope": f(slope), "Offset": f(offset), "Power": f(power),
            "Saturation": f"{float(saturation):.5f}"}


# ---------- self-test ----------

def self_test() -> dict:
    """Check the maths against known values. Returns a dict of case -> ok; raises nothing."""
    res = {}

    def case(name, ok, detail=""):
        res[name] = {"ok": bool(ok), "detail": detail}

    v = float(di_encode(0.18))
    case("di-mid-grey-0.336", abs(v - 0.336) < 0.0006, f"{v:.5f}")
    case("di-roundtrip", np.allclose(di_decode(di_encode(np.array([0.0, 0.001, 0.00262409, 0.01, 0.18, 1, 10, 100]))),
                                     [0.0, 0.001, 0.00262409, 0.01, 0.18, 1, 10, 100], rtol=1e-9, atol=1e-9))
    case("di-continuous-at-cut", abs(float(DI_LIN_CUT * DI_M) - float((math.log2(DI_LIN_CUT + DI_A) + DI_B) * DI_C)) < 1e-6)
    step = float(di_encode(4.0) - di_encode(2.0))      # well above A, one stop is C
    near = float(di_encode(0.36) - di_encode(0.18))    # near mid grey the + A term makes it a little smaller
    case("di-one-stop-0.0733", abs(step - 0.0733) < 0.0005 and 0.069 < near < 0.0733, f"high {step:.5f}, at grey {near:.5f}")
    case("di-offset-per-stop", abs(float(di_offset_for_stops(1)) - 0.07329248) < 1e-9)
    case("bt1886-mid-grey", abs(float(bt1886_encode(0.18)) - 0.48944) < 1e-4, f"{float(bt1886_encode(0.18)):.5f}")
    case("bt1886-roundtrip", np.allclose(bt1886_decode(bt1886_encode([0, 0.01, 0.18, 1])), [0, 0.01, 0.18, 1]))
    case("bt709-oetf-mid-grey", abs(float(bt709_oetf(0.18)) - 0.40901) < 1e-4, f"{float(bt709_oetf(0.18)):.5f}")
    case("bt709-oetf-roundtrip", np.allclose(bt709_oetf_inverse(bt709_oetf([0, 0.005, 0.018, 0.18, 1])), [0, 0.005, 0.018, 0.18, 1]))
    case("srgb-mid-grey", abs(float(srgb_encode(0.18)) - 0.46135) < 1e-4, f"{float(srgb_encode(0.18)):.5f}")
    case("srgb-roundtrip", np.allclose(srgb_decode(srgb_encode([0, 0.002, 0.18, 1])), [0, 0.002, 0.18, 1]))
    case("stops", np.allclose(stops([0.18, 0.36, 0.09, 1.44]), [0, 1, -1, 3]) and np.isclose(float(from_stops(3)), 1.44))
    known_dwg = np.array([[0.70062239, 0.14877482, 0.10105872], [0.27411851, 0.87363190, -0.14775041],
                          [-0.09896291, -0.13789533, 1.32591599]])
    case("dwg-to-xyz-matrix", np.allclose(DWG_TO_XYZ, known_dwg, atol=2e-5), str(np.round(DWG_TO_XYZ, 5).tolist()))
    case("rec709-to-xyz-matrix", np.allclose(REC709_TO_XYZ[1], REC709_LUMA, atol=2e-4))
    case("white-stays-white-in-dwg", np.allclose(apply_matrix([1, 1, 1], REC709_TO_DWG), [1, 1, 1], atol=1e-9))
    disp = np.array([[0.2, 0.5, 0.8], [0.9, 0.4, 0.1]])
    case("display-dwg-roundtrip", np.allclose(dwg_linear_to_display(display_to_dwg_linear(disp)), disp, atol=1e-9))
    y, cb, cr = ycbcr709(np.array([[1.0, 0, 0], [1.0, 1.0, 0], [0.5, 0.5, 0.5]]))
    case("ycbcr-red-max-cr", np.isclose(cr[0], 0.5) and np.isclose(y[0], 0.2126))
    case("ycbcr-grey-zero-chroma", np.isclose(cb[2], 0) and np.isclose(cr[2], 0) and np.isclose(y[2], 0.5))
    hr, hy = float(hue_deg(cb[0], cr[0])), float(hue_deg(cb[1], cr[1]))
    case("skin-line-between-red-and-yellow", hr < SKIN_LINE_DEG < hy, f"red {hr:.1f} skin {SKIN_LINE_DEG} yellow {hy:.1f}")
    _, scb, scr = ycbcr709(np.array([0.62, 0.45, 0.36]))
    d = float(skin_line_distance(scb, scr))
    case("skin-patch-near-line", abs(d) < 12, f"{d:.1f} deg")
    case("skin-distance-sign", float(skin_line_distance(*ycbcr709(np.array([0.8, 0.5, 0.2]))[1:])) > 0
         and float(skin_line_distance(*ycbcr709(np.array([0.8, 0.4, 0.55]))[1:])) < 0)
    img = np.zeros((30, 30, 3))
    img[:10] = 0.1
    img[10:20] = [0.55, 0.5, 0.45]
    img[20:] = [0.85, 0.85, 0.95]
    cc = chroma_centres(img)
    case("chroma-centres", cc["lows"]["n"] == 300 and abs(cc["lows"]["chroma"]) < 1e-9 and cc["mids"]["cr"] > 0
         and cc["highs"]["cb"] > 0, json.dumps(cc))
    c = cdl_dict((1.1, 1.0, 0.9))
    case("cdl-dict", c["Slope"] == "1.10000 1.00000 0.90000" and c["NodeLabel"] == "bal" and c["Saturation"] == "1.00000")
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="check the maths against known values")
    a = ap.parse_args()
    if not a.self_test:
        ap.print_help()
        return 0
    res = self_test()
    ok = all(r["ok"] for r in res.values())
    print(json.dumps({"ok": ok, "cases": res}, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
