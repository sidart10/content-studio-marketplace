#!/usr/bin/env python3
"""Generate a varied batch of thumbnail drafts from one YAML file, then a numbered contact sheet.

For many concepts at once (Sid, 2026-11-22: "let's try generating some more variety... many at once"). Each draft
carries its own full prompt and look; there is no shared look string (faceless-concepts.md, step 3). Text, when a
draft has any, is part of the scene and listed under `text:` so the sheet and the claim check can see it.

Batch file (YAML):
  name: variety-2026-11-22             # folder under props/_candidates/
  size: [1536, 864]                    # default; a draft may set its own
  drafts:
    - id: A1-neon                      # file name
      video: VID-2026-09-ai-agent-evolution
      idea: one line
      text: ["always on"]              # words in the scene, exactly; [] for none
      proof: "script.md:202 ..."       # where the words or idea come from
      prompt: the full scene and look

Usage (from the checkout root, key-needing so through with-secrets.sh):
  python -m tools.thumbnails.generation.draft_batch BATCH.yaml            # dry run: count and cost
  tools/workspace/with-secrets.sh .venv/bin/python -m tools.thumbnails.generation.draft_batch BATCH.yaml --yes
  python -m tools.thumbnails.generation.draft_batch BATCH.yaml --sheet    # rebuild the sheet only

Drafts run one at a time (never in parallel); a file already on disk is skipped, so a stopped run resumes. Every call
goes through the spend gate in fal_api.run; the studio spend log gets one line per finished batch.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse
import json
import os

import yaml

from tools.thumbnails import studio_lib as L
from tools.thumbnails.generation import fal_api

USD = 0.211  # GPT Image 2, high quality, one image
GUARD = ("Real photograph, photorealistic, not illustration, not 3D render, not vector. No people, no faces, no hands "
         "unless the prompt names a mannequin or dummy. No logos or brand marks. Every word in the image spelled exactly "
         "as written in this prompt and nowhere else; no other readable text.")


def load(path):
    b = yaml.safe_load(open(path))
    out = os.path.join(L.STUDIO, "props", "_candidates", b["name"])
    ids = [d["id"] for d in b["drafts"]]
    if len(ids) != len(set(ids)):
        raise SystemExit("draft ids must be unique")
    return b, out


def generate(b, out):
    os.makedirs(out, exist_ok=True)
    logp = os.path.join(out, "batch.json")
    log = json.load(open(logp)) if os.path.exists(logp) else []
    made = 0
    for d in b["drafts"]:
        dst = os.path.join(out, f"{d['id']}.png")
        if os.path.exists(dst):
            continue
        w, h = d.get("size", b.get("size", [1536, 864]))
        prompt = f"{d['prompt'].strip()} {GUARD}"
        res = fal_api.run(fal_api.GPT_IMAGE, {"prompt": prompt, "image_size": {"width": w, "height": h},
                                             "quality": "high", "num_images": 1, "output_format": "png"},
                          cost_usd=USD, video=d.get("video"), caller="draft_batch")
        fal_api.download(res["images"][0]["url"], dst)
        log.append({"id": d["id"], "file": L.rel(dst), "video": d.get("video"), "idea": d.get("idea", ""),
                    "text": d.get("text", []), "proof": d.get("proof", ""), "prompt": prompt,
                    "model": fal_api.GPT_IMAGE, "usd_est": USD})
        json.dump(log, open(logp, "w"), indent=1)
        made += 1
        print(dst, flush=True)
    if made:
        L.log_event("spend", usd=round(made * USD, 2), what=f"draft_batch {b['name']}: {made} drafts", video=None)
    return made


def sheet(b, out):
    from PIL import Image, ImageDraw, ImageFont
    rows = [d for d in b["drafts"] if os.path.exists(os.path.join(out, f"{d['id']}.png"))]
    if not rows:
        raise SystemExit("no drafts on disk yet")
    try:
        f = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 26)
    except OSError:
        f = ImageFont.load_default()
    W, H, P = 800, 450, 180  # full tile, and a phone-size copy (180 px tall at 16:9 = 320 wide)
    cols = 2
    cw = W + int(P * 16 / 9) + 30
    sh = Image.new("RGB", (cols * cw + 10, ((len(rows) + cols - 1) // cols) * (H + 60) + 10), (16, 16, 16))
    d = ImageDraw.Draw(sh)
    for i, r in enumerate(rows):
        im = Image.open(os.path.join(out, f"{r['id']}.png")).convert("RGB")
        x, y = 10 + (i % cols) * cw, 10 + (i // cols) * (H + 60)
        sh.paste(im.resize((W, H)), (x, y))
        sh.paste(im.resize((int(P * 16 / 9), P)), (x + W + 10, y))
        words = f"  text: {' / '.join(r['text'])}" if r.get("text") else "  no text"
        d.text((x, y + H + 10), f"{r['id']}  {r.get('idea', '')[:40]}{words}"[:78], fill=(230, 230, 230), font=f)
    p = os.path.join(out, "sheet.jpg")
    sh.save(p, quality=86)
    print(p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("batch")
    ap.add_argument("--yes", action="store_true", help="generate (billed); without it, a dry run")
    ap.add_argument("--sheet", action="store_true", help="only rebuild the contact sheet")
    a = ap.parse_args()
    b, out = load(a.batch)
    todo = [d for d in b["drafts"] if not os.path.exists(os.path.join(out, f"{d['id']}.png"))]
    if a.sheet:
        return sheet(b, out)
    if not a.yes:
        print(f"{len(todo)} of {len(b['drafts'])} drafts to make, about ${len(todo) * USD:.2f}; add --yes to generate")
        return
    generate(b, out)
    sheet(b, out)


if __name__ == "__main__":
    raise SystemExit(main())
