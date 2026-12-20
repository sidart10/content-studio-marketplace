#!/usr/bin/env python3
"""Inspiration bank: conceptual photographs and photo edits from outside YouTube, kept as thumbnail and cover inspiration.

ant (@antxoch) built his 78x Harvard thumbnail from one Pinterest photo of eyes peeking through torn red paper, then
mocked up four versions with a Harvard paper. This bank is the shelf those photos live on, tagged by the visual
device each one shows (torn paper, peek, redaction, vitrine...), so a concept starts from a real, well-made image.

Images are third-party work: local study only, gitignored, never published, never fed to a model as a copy to
reproduce, never shown as usable. We recreate its look (angle, crop, background, light, palette, material) ourselves from a written read and swap the subject (faceless-concepts.md, step 3).

Commands (from the checkout root):
  add SRC --source-url URL [--credit NAME] --devices torn-paper,peek [--why TEXT] [--mood TEXT] [--video VID]
                     SRC is an image URL or a local file; saved as inspo/<first device>/<sha12>.<ext>
  find [WORDS...] [--device D]   keyword search over devices, why, mood, credit and source
  devices                        list devices with counts
  sheet [--device D] [--out JPG] contact sheet (default: inspo/_sheets/<device or all>.jpg)
  arena CHANNEL [--per N]        pull an Are.na channel's newest images into inspo/_pool/<channel>/ to curate

Every add is an `inspo` event in the studio's append-only history.jsonl; nothing else writes it.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import os
import re
import sys
import urllib.request

from tools.thumbnails import studio_lib as L

INSPO = os.path.join(L.STUDIO, "inspo")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
EXT = {b"\xff\xd8": ".jpg", b"\x89P": ".png", b"RI": ".webp", b"GI": ".gif"}


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _fetch(src):
    if os.path.exists(src):
        return open(src, "rb").read()
    req = urllib.request.Request(src, headers={"User-Agent": UA, "Referer": "https://www.pinterest.com/"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def records():
    out = {}
    for ev in L.events(kind="inspo"):
        out[ev["sha12"]] = ev  # a later add of the same image updates its tags
    return list(out.values())


def cmd_add(a):
    devices = [_slug(d) for d in a.devices.split(",") if d.strip()]
    if not devices:
        raise SystemExit("--devices: at least one visual device, e.g. torn-paper,peek")
    data = _fetch(a.src)
    ext = EXT.get(data[:2])
    if not ext or len(data) < 5000:
        raise SystemExit(f"not an image (or too small: {len(data)} bytes): {a.src}")
    sha12 = hashlib.sha256(data).hexdigest()[:12]
    dst = os.path.join(INSPO, devices[0], sha12 + ext)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst):
        open(dst, "wb").write(data)
    L.log_event("inspo", file=L.rel(dst), sha12=sha12, source_url=a.source_url, credit=a.credit or "",
                devices=devices, why=a.why or "", mood=a.mood or "", video=a.video)
    print(dst)


def _match(r, words, device):
    if device and _slug(device) not in r["devices"]:
        return False
    hay = " ".join([*r["devices"], r.get("why", ""), r.get("mood", ""), r.get("credit", ""), r.get("source_url", "")]).lower()
    return all(w.lower() in hay for w in words)


def cmd_find(a):
    hits = [r for r in records() if _match(r, a.words, a.device)]
    for r in hits:
        print(f"{r['sha12']}  {','.join(r['devices']):28}  {r.get('why','')[:70]}\n    {r['file']}  ({r['source_url']})")
    print(f"{len(hits)} of {len(records())}")


def cmd_devices(_):
    counts = {}
    for r in records():
        for d in r["devices"]:
            counts[d] = counts.get(d, 0) + 1
    for d, n in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"{n:4}  {d}")


def cmd_sheet(a):
    from PIL import Image, ImageDraw
    rs = [r for r in records() if _match(r, [], a.device)]
    if not rs:
        raise SystemExit("nothing to show")
    cols, w, h = 5, 300, 400
    rows = (len(rs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (w + 10) + 10, rows * (h + 34) + 10), (18, 18, 18))
    d = ImageDraw.Draw(sheet)
    for i, r in enumerate(rs):
        im = Image.open(os.path.join(L.STUDIO, r["file"])).convert("RGB")
        im.thumbnail((w, h))
        x, y = 10 + (i % cols) * (w + 10), 10 + (i // cols) * (h + 34)
        sheet.paste(im, (x + (w - im.width) // 2, y + (h - im.height) // 2))
        d.text((x, y + h + 6), f"{r['sha12']} {','.join(r['devices'])}"[:48], fill=(220, 220, 220))
    out = a.out or os.path.join(INSPO, "_sheets", f"{_slug(a.device) if a.device else 'all'}.jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sheet.save(out, quality=88)
    print(out)


def cmd_arena(a):
    """Pull the newest image blocks of one Are.na channel into inspo/_pool/<channel>/ with a numbered sheet to curate."""
    import json
    from PIL import Image, ImageDraw
    hdr = {"User-Agent": "content-studio-inspo/1.0"}  # Are.na's API refuses browser-like agents
    url = f"https://api.are.na/v2/channels/{a.channel}/contents?per={a.per}&direction=desc"
    blocks = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=60).read())["contents"]
    pool = os.path.join(INSPO, "_pool", a.channel)
    os.makedirs(pool, exist_ok=True)
    items = []
    for b in blocks:
        img = ((b.get("image") or {}).get("large") or {}).get("url")
        if b.get("class") != "Image" or not img:
            continue
        p = os.path.join(pool, f"{len(items):03d}.jpg")
        try:
            open(p, "wb").write(urllib.request.urlopen(urllib.request.Request(img, headers=hdr), timeout=60).read())
        except Exception as e:  # one dead image should not stop the pull
            print(f"skip {b['id']}: {e}", file=sys.stderr)
            continue
        items.append({"n": len(items), "file": p, "block": f"https://www.are.na/block/{b['id']}",
                      "original": (b.get("source") or {}).get("url") or "", "title": b.get("title") or ""})
    json.dump(items, open(os.path.join(pool, "items.json"), "w"), indent=1)
    cols, w = 10, 220
    sheet = Image.new("RGB", (cols * (w + 6) + 6, ((len(items) + cols - 1) // cols) * (w + 20) + 6), (15, 15, 15))
    d = ImageDraw.Draw(sheet)
    for it in items:
        im = Image.open(it["file"]).convert("RGB")
        im.thumbnail((w, w))
        x, y = 6 + (it["n"] % cols) * (w + 6), 6 + (it["n"] // cols) * (w + 20)
        sheet.paste(im, (x + (w - im.width) // 2, y + (w - im.height) // 2))
        d.text((x, y + w + 3), str(it["n"]), fill=(255, 230, 0))
    sheet.save(os.path.join(pool, "sheet.jpg"), quality=82)
    print(f"{len(items)} images in {pool}; look at sheet.jpg, then `add` the good ones with --source-url from items.json")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(required=True)
    x = sp.add_parser("add")
    x.add_argument("src")
    x.add_argument("--source-url", required=True, help="the page the image came from (pin, Behance project, article)")
    x.add_argument("--credit", help="photographer, artist or studio, when known")
    x.add_argument("--devices", required=True, help="comma list: torn-paper, peek, redaction, vitrine, still-life ...")
    x.add_argument("--why", help="what makes it work, in one line")
    x.add_argument("--mood")
    x.add_argument("--video", help="the video it was gathered for, if any")
    x.set_defaults(f=cmd_add)
    x = sp.add_parser("find")
    x.add_argument("words", nargs="*")
    x.add_argument("--device")
    x.set_defaults(f=cmd_find)
    sp.add_parser("devices").set_defaults(f=cmd_devices)
    x = sp.add_parser("sheet")
    x.add_argument("--device")
    x.add_argument("--out")
    x.set_defaults(f=cmd_sheet)
    x = sp.add_parser("arena", help="pull an Are.na channel into a curation pool")
    x.add_argument("channel", help="channel slug, e.g. still-life-objects-1517437779")
    x.add_argument("--per", type=int, default=60)
    x.set_defaults(f=cmd_arena)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    raise SystemExit(main())
