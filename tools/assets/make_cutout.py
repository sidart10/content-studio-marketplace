#!/usr/bin/env python3
"""Cut the main subject out of a photo or generated image (free, local, Apple Vision via tools.shared.vision).

    make_cutout.py IN.png OUT.png [--stroke 10] [--shadow] [--fill-holes] [--largest] [--pad 40] [--max 1400]

On non-macOS hosts or when Apple Vision is unavailable, returns structured
{"status": "skipped_platform_unsupported", "reason": ...} without crashing.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import sys
import tempfile
from pathlib import Path

from tools.shared import vision


def cutout_file(
    src: str | Path,
    out: str | Path,
    *,
    stroke: int = 0,
    shadow: bool = False,
    fill_holes: bool = False,
    largest: bool = False,
    pad: int = 40,
    max_size: int = 1400,
) -> dict:
    """Cut the foreground subject out of ``src`` into ``out``; returns a structured status dict."""
    src_path = Path(src)
    out_path = Path(out)
    with tempfile.TemporaryDirectory(prefix="cutout-") as tmp:
        mask_path = Path(tmp) / "mask.png"
        res = vision.foreground_mask(src_path, mask_path, largest=largest)
        if res.status == "skipped_platform_unsupported":
            return {"status": res.status, "reason": res.reason, "output": None}
        if res.status != "ok":
            return {"status": "error", "reason": res.reason, "output": None}
        import numpy as np
        from PIL import Image, ImageFilter

        im = Image.open(src_path).convert("RGBA")
        alpha_raw = Image.open(mask_path).convert("L").resize(im.size)
        m = np.asarray(alpha_raw, dtype=np.float32) / 255.0
        if fill_holes:
            from scipy.ndimage import binary_fill_holes

            m = np.maximum(m, binary_fill_holes(m > 0.5).astype(np.float32))
        alpha = Image.fromarray((m * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(0.7))
        im.putalpha(alpha)
        bb = alpha.point(lambda v: 255 if v > 20 else 0).getbbox()
        if bb is None:
            return {"status": "error", "reason": f"empty foreground mask for {src_path}", "output": None}
        coverage = float((np.asarray(alpha) > 127).mean())
        im = im.crop(bb)
        im.thumbnail((max_size, max_size), Image.LANCZOS)

        p = pad + stroke + (40 if shadow else 0)
        canvas = Image.new("RGBA", (im.width + 2 * p, im.height + 2 * p), (0, 0, 0, 0))
        sub_a = Image.new("L", canvas.size, 0)
        sub_a.paste(im.getchannel("A"), (p, p))
        if shadow:
            sh = sub_a.filter(ImageFilter.GaussianBlur(18)).point(lambda v: int(v * 0.35))
            sh_img = Image.new("RGBA", canvas.size, (25, 23, 20, 0))
            sh_img.putalpha(sh)
            canvas.alpha_composite(sh_img, (0, 22))
        if stroke:
            ring = sub_a.filter(ImageFilter.MaxFilter(2 * (stroke // 2) + 1))
            for _ in range(max(0, stroke // 6)):
                ring = ring.filter(ImageFilter.MaxFilter(5))
            ring = ring.filter(ImageFilter.GaussianBlur(1)).point(lambda v: 255 if v > 60 else int(v * 4))
            white = Image.new("RGBA", canvas.size, (255, 255, 255, 0))
            white.putalpha(ring)
            canvas.alpha_composite(white)
        canvas.alpha_composite(im, (p, p))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out_path)
        return {
            "status": "ok",
            "output": str(out_path),
            "width": canvas.size[0],
            "height": canvas.size[1],
            "subject_coverage": round(coverage, 4),
        }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--stroke", type=int, default=0, help="white outline width in px (0 = none)")
    ap.add_argument("--shadow", action="store_true", help="add a soft contact shadow under the subject")
    ap.add_argument("--fill-holes", action="store_true", help="fill closed holes inside the subject's mask")
    ap.add_argument("--largest", action="store_true", help="keep only the largest subject (a person in a crowd)")
    ap.add_argument("--pad", type=int, default=40)
    ap.add_argument("--max", type=int, default=1400)
    a = ap.parse_args()
    result = cutout_file(
        a.src,
        a.out,
        stroke=a.stroke,
        shadow=a.shadow,
        fill_holes=a.fill_holes,
        largest=a.largest,
        pad=a.pad,
        max_size=a.max,
    )
    if result["status"] == "skipped_platform_unsupported":
        print(json.dumps(result))
        return 0
    if result["status"] != "ok":
        print(result.get("reason") or "cutout failed", file=sys.stderr)
        return 1
    print(f"{result['output']} {result['width']}x{result['height']} subject_coverage={result['subject_coverage']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
