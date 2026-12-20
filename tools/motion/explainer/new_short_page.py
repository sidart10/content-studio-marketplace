#!/usr/bin/env python3
"""Create a new sketchnote 9:16 page (kit sketchnote-9x16-v1) for a Short.

    new_short_page.py <VID-project>/assets/motion/<page-id> --kind full|top-panel [--objects cassette-cut,reel]
                      [--line "the beat's locked line"] [--duration 3.6]
    new_short_page.py <page-dir> --refresh-kit          # only when Sid wants that page moved to the newer kit
    new_short_page.py --list-objects

Copies the kit's page assets (sk.js, tape.js, vendored GSAP 3.14.2 and Architects Daughter), the chosen objects into
assets/obj/, every SFX file into assets/sfx/ (with CREDITS.md), the template for the kind (index.html, cues.json,
sfx.json) and hyperframes.json, then writes meta.json and assets/KIT.json (kit version and checksums). The page owns
its copy of everything, so changing the kit never alters an approved page. Refuses to overwrite an existing page.

kind full      = 1080x1920 page; art in y 220-1360, caption band y 1380-1580 kept empty.
kind top-panel = 1080x960 panel over the face twin; critical content in y 220-900, caption seam below.
kind wide      = 1920x1080 page for 16:9 explainers; safe box x 96-1824, y 54-1026 (grammar sketchnote-explainer-v1).

Next steps (printed on success): real cue times from whisper (assets/tools/cues_from_whisper.py), edit the page,
hidden_code_check.py, build_short_page.py (render + SFX mix), check_short_page.py (QA gate).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root, repo_root


import argparse
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

_GSAP_TAG_RE = re.compile(r'<script\s+src="(assets/(?:vendor/)?gsap[^"]*\.js)"\s*></script>')


def _rewrite_gsap_tag(index_path: Path, gsap_path: Path | None, gsap_source: str) -> None:
    if not index_path.is_file():
        return
    html = index_path.read_text(encoding="utf-8")
    target = "assets/gsap.min.js" if gsap_path is not None else gsap_source
    updated, count = _GSAP_TAG_RE.subn(f'<script src="{target}"></script>', html)
    if count and updated != html:
        index_path.write_text(updated, encoding="utf-8")

KIT = (Path(__file__).resolve().parent / "assets/sketchnote-9x16-kit")
KIT_VERSION = "sketchnote-9x16-v1"
KINDS = {"full": "templates/full", "top-panel": "templates/top-panel", "wide": "templates/wide"}


_ROOT = engine_root()
sys.path.insert(0, str(_ROOT / "studio-plugin"))  # studio-plugin root, for lib/ when present
sys.path.insert(0, str(_ROOT))
from tools.motion.runtime.gsap_resolver import resolve_gsap_script  # noqa: E402
from tools.shared.hashing import sha256_file as sha  # noqa: E402


def _kit_source_label() -> str:
    try:
        return str(KIT.relative_to(repo_root()))
    except (FileNotFoundError, ValueError):
        try:
            return str(KIT.relative_to(_ROOT))
        except ValueError:
            return KIT.name


def objects():
    return json.loads((KIT / "objects/objects.json").read_text())["objects"]


def copy_kit(
    dest: Path,
    objs: list[str],
    *,
    gsap_cdn: bool = False,
    gsap_search_roots: list[Path] | None = None,
) -> tuple[Path | None, str]:
    assets = dest / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    for item in (KIT / "page-assets").iterdir():
        t = assets / item.name
        if item.is_dir():
            if t.exists():
                shutil.rmtree(t)
            ignore = shutil.ignore_patterns("gsap-*.min.js", "gsap.min.js") if item.name == "vendor" else None
            shutil.copytree(item, t, ignore=ignore)
        else:
            shutil.copy2(item, t)
    roots = list(gsap_search_roots) if gsap_search_roots is not None else [dest, dest.parent, Path.cwd()]
    gsap_path, gsap_source = resolve_gsap_script(roots, allow_cdn=gsap_cdn)
    if gsap_path is not None:
        shutil.copy2(gsap_path, assets / "gsap.min.js")
    sfx = assets / "sfx"
    if sfx.exists():
        shutil.rmtree(sfx)
    shutil.copytree(KIT / "sfx", sfx, ignore=shutil.ignore_patterns("_retired"))
    (assets / "tools").mkdir(exist_ok=True)
    for tool in (KIT / "tools").glob("*.py"):
        shutil.copy2(tool, assets / "tools" / tool.name)
    (assets / "obj").mkdir(exist_ok=True)
    known = objects()
    for o in objs:
        o = o.removesuffix(".png")
        if o not in known:
            sys.exit(f"no object {o}; choose from {', '.join(sorted(known))}")
        shutil.copy2(KIT / "objects" / f"{o}.png", assets / "obj" / f"{o}.png")
    files = sorted(p for p in assets.rglob("*") if p.is_file() and p.name != "KIT.json")
    (assets / "KIT.json").write_text(json.dumps(dict(kit=KIT_VERSION, source=_kit_source_label(),
        copied=datetime.date.today().isoformat(), files={str(p.relative_to(assets)): sha(p) for p in files}), indent=1) + "\n")
    return gsap_path, gsap_source


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dest", nargs="?")
    ap.add_argument("--kind", choices=sorted(KINDS))
    ap.add_argument("--objects", default=None, help="comma list of kit objects (defaults to cassette-cut when present)")
    ap.add_argument("--gsap-cdn", action="store_true", help="opt in to loading GSAP from CDN when no local GSAP is installed")
    ap.add_argument("--line", default="", help="the beat's locked line, written into the page comment and cues.json")
    ap.add_argument("--duration", type=float, default=3.0, help="beat length in seconds (narration length)")
    ap.add_argument("--refresh-kit", action="store_true")
    ap.add_argument("--list-objects", action="store_true")
    a = ap.parse_args()
    if a.list_objects:
        for name, o in sorted(objects().items()):
            print(f"{name:14s} {o['use']}")
        return 0
    if not a.dest:
        ap.error("page folder required")
    dest = Path(a.dest)
    known_objs = objects()
    if a.objects is None:
        raw_objs = "cassette-cut" if "cassette-cut" in known_objs else next(iter(sorted(known_objs)), "")
    else:
        raw_objs = a.objects
    objs = [x for x in raw_objs.split(",") if x]
    if a.refresh_kit:
        if not (dest / "index.html").exists():
            sys.exit(f"{dest} is not a page")
        have = [p.stem for p in (dest / "assets/obj").glob("*.png")] if (dest / "assets/obj").exists() else objs
        gsap_path, gsap_source = copy_kit(dest, have, gsap_cdn=a.gsap_cdn)
        _rewrite_gsap_tag(dest / "index.html", gsap_path, gsap_source)
        print(f"kit refreshed in {dest}; re-render and re-run check_short_page.py")
        return 0
    if not a.kind:
        ap.error("--kind full|top-panel|wide is required")
    if dest.exists():
        sys.exit(f"{dest} exists; not overwriting")
    tpl = KIT / KINDS[a.kind]
    shutil.copytree(tpl, dest)
    for d in ("renders", "stills"):
        (dest / d).mkdir(exist_ok=True)
    gsap_path, gsap_source = copy_kit(dest, objs, gsap_cdn=a.gsap_cdn)
    shutil.copy2(KIT / "hyperframes.json", dest / "hyperframes.json")
    dur = f"{a.duration:.3f}"
    html = (dest / "index.html").read_text().replace("__DURATION__", dur).replace("__LINE__", a.line or "REPLACE with the locked line")
    (dest / "index.html").write_text(html)
    _rewrite_gsap_tag(dest / "index.html", gsap_path, gsap_source)
    for name in ("cues.json", "sfx.json"):
        doc = json.loads((dest / name).read_text())
        if name == "cues.json":
            doc["window"].update(duration_s=a.duration, line=a.line or "REPLACE", timeline=a.line or "REPLACE")
        else:
            doc["duration_s"] = a.duration
        (dest / name).write_text(json.dumps(doc, indent=1) + "\n")
    (dest / "meta.json").write_text(json.dumps(dict(id=dest.name, name=dest.name, kind=a.kind, kit=KIT_VERSION,
        createdAt=datetime.datetime.now().isoformat(timespec="seconds")), indent=2) + "\n")
    s = "tools/motion/explainer"
    print(f"created {dest} ({a.kind}, {KIT_VERSION}). Next:\n"
          f"  1. styleframes first: 2-3 stills, pick with a reason (Sid's pick when he is available)\n"
          f"  2. cues: python3 {dest}/assets/tools/cues_from_whisper.py <whisper.json> {dest}/cues.json --line ... --narration ... --duration {dur}\n"
          f"  3. edit index.html and sfx.json (hits only where something lands, none on strokes, level_db -9 to -14)\n"
          f"  4. python3 tools/editing/longform/hidden_code_check.py {dest}/index.html\n"
          f"  5. .venv/bin/python {s}/build_short_page.py {dest} --stills 0,1.5,3\n"
          f"  6. .venv/bin/python {s}/check_short_page.py {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
