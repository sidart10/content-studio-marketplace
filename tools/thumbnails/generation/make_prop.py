#!/usr/bin/env python3
"""Generate a thumbnail prop (no people, no text) and register it. One command.

Usage (from the workspace root):
  tools/workspace/with-secrets.sh .venv/bin/python <this> NAME --desc "what it is" --prompt "the scene" [--quality high] [--n 1] [--full-frame] [--yes]

--full-frame makes a faceless thumbnail plate (references/faceless-concepts.md): the hero object fills
the frame instead of leaving space for Sid.

Without --yes it only prints the cost estimate and the exact prompt (nothing is
billed). With --yes it:
  1. calls GPT Image 2 on fal at 1280x720 (multiples of 16, so no crop needed)
  2. saves props/NAME.png (n=1) or props/_candidates/NAME-1..n.png (n>1, pick one later
     and register it with `thumbnail_studio.py add-prop`)
  3. registers the prop in props/props.yaml with its prompt, model and cost
  4. logs the spend in history.jsonl
The prop rule is appended to every prompt: no people, no text, no logos (logos are
added later from the kit, text is typeset by the spec).
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
from tools.thumbnails.generation import fal_api  # noqa: E402
from tools.thumbnails import studio_lib as L  # noqa: E402

PERSON_SPACE = "16:9 composition with clear empty space for a person on one side."
FULL_FRAME = ("16:9 composition with the hero object large and filling the frame, composed as a finished thumbnail "
              "with no empty side.")
NO_PEOPLE = ("Absolutely no people, no faces, no hands. No text, letters, numbers, labels, logos or watermarks "
             "anywhere in the image.")
RULE = f"Photorealistic, cinematic studio lighting, high detail, {PERSON_SPACE} {NO_PEOPLE}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name", help="kebab-case prop name, e.g. robot-reads-note")
    ap.add_argument("--desc", required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--quality", choices=list(fal_api.PRICE), default="high")
    ap.add_argument("--n", type=int, default=1)
    ap.add_argument("--full-frame", action="store_true",
                    help="faceless thumbnail plate: the hero fills the frame, no space kept for Sid")
    ap.add_argument("--yes", action="store_true", help="actually generate and bill")
    a = ap.parse_args()
    if L.check_name(a.name, "concept"):
        raise SystemExit("prop names are lowercase-kebab (references/naming.md)")
    dst = os.path.join(L.STUDIO, "props", f"{a.name}.png")
    if os.path.exists(dst):
        raise SystemExit(f"{L.rel(dst)} already exists; pick another name (props are never overwritten)")
    rule = f"Photorealistic, cinematic studio lighting, high detail, {FULL_FRAME} {NO_PEOPLE}" if a.full_frame else RULE
    prompt = f"{a.prompt.strip().rstrip('.')}. {rule}"
    cost = fal_api.estimate("generate", a.quality, a.n)
    print(f"model {fal_api.GPT_IMAGE} | 1280x720 | quality {a.quality} | {a.n} image(s) | est. ${cost:.2f}")
    print(f"prompt: {prompt}")
    if not a.yes:
        print("dry run: nothing generated. Add --yes to generate and bill.")
        return 0
    res = fal_api.run(fal_api.GPT_IMAGE, {"prompt": prompt, "image_size": {"width": 1280, "height": 720},
                                          "quality": a.quality, "num_images": a.n, "output_format": "png"})
    imgs = res.get("images", [])
    if not imgs:
        raise SystemExit(f"no images returned: {res}")
    L.log_event("spend", usd=cost, what=f"prop {a.name}: {a.n}x GPT Image 2 {a.quality} (estimate)", model=fal_api.GPT_IMAGE)
    if a.n == 1:
        fal_api.download(imgs[0]["url"], dst)
        import subprocess
        subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), "thumbnail_studio.py"), "add-prop", dst, "--desc", a.desc,
                        "--prompt", prompt, "--model", f"{fal_api.GPT_IMAGE} {a.quality} 1280x720", "--cost", str(cost)], check=True)
        print(dst)
    else:
        for i, im in enumerate(imgs, 1):
            p = fal_api.download(im["url"], os.path.join(L.STUDIO, "props", "_candidates", f"{a.name}-{i}.png"))
            print(p)
        print("pick one, rename it to props/<name>.png and register it with thumbnail_studio.py add-prop (same prompt)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
