#!/usr/bin/env python3
"""Put Sid's real face back into a generated image, so the face is his photo, not the model's guess.

Why: a face-recognition score can't tell Sid's "yes" from his "close" (2026-10-13 calibration). His "close"
verdicts are about eyes, nose, beard and grooming, which those models ignore. So the face comes from the approved
photo the image was built on: lined up on Apple Vision landmarks (eyes, brows, nose, lips, face outline),
colour-matched to the scene, and blended with a feathered face mask. Sid confirmed the result looks like him
(2026-10-13, ledger dab28d994e334d2e).

It only works when the generated face has the same expression and head angle as the base photo. If the
landmarks don't line up within MAX_ALIGN_ERR of the face width, the image is rejected (never forced): regenerate
with the expression kept, or pick a base photo whose expression matches the design.

  face_restore.py GENERATED BASE [--out PATH] [--strength 0.75]   prints JSON: status, align_err, base_sim, out
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

try:
    from tools.presenter.likeness import face_id as F  # noqa: E402
except (ImportError, ModuleNotFoundError):
    F = None

MAX_ALIGN_ERR = 0.01     # mean landmark error as a share of face width; 0.005 looked seamless, 0.022 looked wrong
MIN_BASE_SIM = 0.95      # after restoring, the face must match the base photo this closely (restored faces scored 0.968-0.992)
ALIGN_KEYS = ("leftEye", "rightEye", "leftEyebrow", "rightEyebrow", "nose", "noseCrest", "outerLips", "faceContour")


def _full(path):
    """Full-resolution RGB image and its largest face (with landmark regions)."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    s = min(1.0, F.MAX_SIDE / max(im.size))
    small = im if s == 1 else im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    faces = F._vision_faces(small)
    if not faces:
        return im, None
    f = faces[0]
    regions = {k: (v / s if v is not None else None) for k, v in f["regions"].items()}
    return im, regions


def _points(regions):
    if any(regions.get(k) is None for k in ALIGN_KEYS):
        return None
    return np.vstack([regions[k] for k in ALIGN_KEYS])


def _mask(size, regions, face_w):
    """Face outline plus brows, extended up to the forehead, feathered."""
    cont = regions["faceContour"]
    brows = np.vstack([regions["leftEyebrow"], regions["rightEyebrow"]])
    top = brows[:, 1].min() - 0.12 * face_w
    poly = np.vstack([cont, [[brows[:, 0].max(), top], [brows[:, 0].min(), top]]])
    c = poly.mean(0)
    poly = poly[np.argsort(np.arctan2(poly[:, 1] - c[1], poly[:, 0] - c[0]))]
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon([tuple(p) for p in poly], fill=255)
    return m.filter(ImageFilter.GaussianBlur(float(max(2.0, face_w * 0.04))))


def restore(generated, base, out=None, strength=0.75):
    """Returns {"status": "restored"|"rejected", "reason", "align_err", "base_sim", "out"}."""
    res = {"generated": generated, "base": base, "align_err": None, "base_sim": None, "out": None}
    if F is None:
        return dict(res, status="rejected", reason="optional face_id module is not installed in this export")
    G, gr = _full(generated)
    B, br = _full(base)
    if gr is None or br is None:
        return dict(res, status="rejected", reason="no face with full landmarks in the " + ("generated image" if gr is None else "base photo"))
    gp, bp = _points(gr), _points(br)
    if gp is None or bp is None:
        return dict(res, status="rejected", reason="landmarks incomplete")
    M = F._similarity(gp, bp)                      # generated coords -> base coords (PIL samples the base this way)
    face_w = gp[:, 0].max() - gp[:, 0].min()
    err = float(np.linalg.norm(np.c_[gp, np.ones(len(gp))] @ M.T - bp, axis=1).mean() / face_w)
    res["align_err"] = round(err, 4)
    if err > MAX_ALIGN_ERR:
        return dict(res, status="rejected", reason=f"expression or head angle differs from the base photo "
                                                   f"(landmark error {err:.1%} of face width > {MAX_ALIGN_ERR:.0%})")
    warped = np.asarray(B.transform(G.size, Image.AFFINE, data=M.flatten().tolist(), resample=Image.BICUBIC), dtype=np.float64)
    m = np.asarray(_mask(G.size, gr, face_w), dtype=np.float64)[..., None] / 255
    g = np.asarray(G, dtype=np.float64)
    inner = m[..., 0] > 0.5
    gm, gs = g[inner].mean(0), g[inner].std(0)
    wm, ws = warped[inner].mean(0), warped[inner].std(0)
    matched = strength * ((warped - wm) / (ws + 1e-6) * gs + gm) + (1 - strength) * warped   # lean toward the scene's light
    final = np.clip(m * matched + (1 - m) * g, 0, 255).astype(np.uint8)
    out = out or os.path.splitext(generated)[0] + "-face.png"
    Image.fromarray(final).save(out)
    res["out"] = out
    s = F.score(out, base=base)
    res["base_sim"] = s["base"]
    if s["base"] is None or s["base"] < MIN_BASE_SIM:
        return dict(res, status="rejected", reason=f"restored face doesn't match the base closely enough ({s['base']} < {MIN_BASE_SIM})")
    return dict(res, status="restored", reason="")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("generated")
    ap.add_argument("base", help="the approved photo the image was built on (path or ledger key)")
    ap.add_argument("--out")
    ap.add_argument("--strength", type=float, default=0.75, help="how far to shift the face's colour toward the scene")
    a = ap.parse_args()
    base = F.resolve_item(a.base) if F is not None else os.path.abspath(os.path.expanduser(a.base))
    r = restore(a.generated, base, a.out, a.strength)
    print(json.dumps(r))
    sys.exit(0 if r["status"] == "restored" else 1)


if __name__ == "__main__":
    main()
