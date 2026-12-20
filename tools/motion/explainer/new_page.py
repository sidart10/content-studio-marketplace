#!/usr/bin/env python3
"""Create a new hand-drawn motion page from a sketchnote style template.

    new_page.py <template> <VID-project>/assets/motion/<page-id> [--style sketchnote-v0]
    new_page.py --list

Copies templates/<template>/index.html plus the style's kit (kit.css, kit.js, vendored GSAP and font) into the
new page folder's assets/kit/, writes hyperframes.json, package.json and meta.json, and records the kit version
and checksums in assets/kit/KIT.json. The page owns its copy of the kit, so changing the shared kit never alters
an approved page; re-run with --refresh-kit on a page only when Sid wants that page moved to the newer kit.
Objects (chip, bottle, jar, funnel) are copied on request with --objects chip,bottle-1200.
Refuses to overwrite an existing page. Refuses a rejected or archived style: each style's DESIGN.md frontmatter carries
`status: approved | trial | rejected`, and rejected styles live in styles/_archive/ (list: <brand>/rejected.md).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout


import argparse
import datetime
import json
import shutil
import sys
from pathlib import Path

_ROOT = engine_root()
sys.path.insert(0, str(_ROOT / "studio-plugin"))  # studio-plugin root, for lib/ when present
sys.path.insert(0, str(_ROOT))
from tools.shared.hashing import sha256_file as sha  # noqa: E402


def _styles_dir() -> Path:
    return resolve_layout().brand_dir / "styles"


def _rejected_path() -> Path:
    return resolve_layout().brand_dir / "rejected.md"


def style_status(style: Path) -> str:
    """The `status:` value in the style record's DESIGN.md frontmatter (approved, trial or rejected); "" if absent."""
    record = style / "DESIGN.md"
    lines = record.read_text().splitlines() if record.is_file() else []
    if not lines or lines[0].strip() != "---": return ""
    for line in lines[1:]:
        if line.strip() == "---": break
        if line.startswith("status:"): return (line.split(":", 1)[1].split() or [""])[0].lower()
    return ""


def resolve_style(name: str) -> Path:
    """The folder for --style NAME. Exits if the style is unknown, archived or marked rejected."""
    if not name or "/" in name or name.startswith((".", "_")): sys.exit(f"--style takes a style folder name, not {name!r}")
    styles_dir = _styles_dir()
    style, archived = styles_dir / name, styles_dir / "_archive" / name
    why = ""
    if style.is_dir() and style_status(style) == "rejected": why = f"status: rejected in {style / 'DESIGN.md'}"
    elif not style.is_dir() and archived.is_dir(): why = f"archived in {archived}" + (" (status: rejected)" if style_status(archived) == "rejected" else "")
    elif not style.is_dir(): sys.exit(f"no style {style}")
    if why:
        sys.exit(f"style {name} is not usable: {why}. See {_rejected_path()}. "
                 "Use sketchnote-v0 (the default) for 16:9 pages; Shorts use new_short_page.py or compose-editorial-short.")
    return style


def copy_kit(style: Path, dest: Path) -> None:
    kit = dest / "assets/kit"
    if kit.exists(): shutil.rmtree(kit)
    shutil.copytree(style / "kit", kit)
    files = sorted(p for p in kit.rglob("*") if p.is_file())
    (kit / "KIT.json").write_text(json.dumps(dict(style=style.name, copied=datetime.date.today().isoformat(),
        files={str(p.relative_to(kit)): sha(p) for p in files}), indent=1) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("template", nargs="?"); ap.add_argument("dest", nargs="?")
    ap.add_argument("--style", default="sketchnote-v0"); ap.add_argument("--objects", default="")
    ap.add_argument("--list", action="store_true"); ap.add_argument("--refresh-kit", action="store_true")
    a = ap.parse_args()
    style = resolve_style(a.style)
    names = sorted(p.name for p in (style / "templates").iterdir() if (p / "index.html").exists())   # pop-sticky has its own generator, make_pops.py
    if a.list or not a.template:
        for n in names:
            readme = style / "templates" / n / "README.md"
            print(f"{n:18s} {readme.read_text().splitlines()[0].lstrip('# ') if readme.exists() else ''}")
        return 0
    dest = Path(a.dest)
    if a.refresh_kit:
        if not (dest / "index.html").exists(): sys.exit(f"{dest} is not a page")
        copy_kit(style, dest); print(f"kit refreshed in {dest}"); return 0
    if a.template not in names: sys.exit(f"unknown template {a.template}; choose from {', '.join(names)}")
    if dest.exists(): sys.exit(f"{dest} exists; not overwriting")
    page_id = dest.name
    shutil.copytree(style / "templates" / a.template, dest, ignore=shutil.ignore_patterns("README.md"))   # index.html plus any template assets
    (dest / "renders").mkdir(exist_ok=True)
    copy_kit(style, dest)
    proj = style / "templates/_project"
    shutil.copy(proj / "hyperframes.json", dest / "hyperframes.json")
    (dest / "package.json").write_text((proj / "package.json").read_text().replace("__PAGE_ID__", page_id))
    (dest / "meta.json").write_text(json.dumps(dict(id=page_id, name=page_id, createdAt=datetime.datetime.now().isoformat(timespec="seconds"),
        style=a.style, template=a.template), indent=2) + "\n")
    for o in [x for x in a.objects.split(",") if x]:
        src = style / "objects" / (o if o.endswith(".png") else o + ".png")
        if not src.exists(): sys.exit(f"no object {src.name}; see {style / 'objects.json'}")
        shutil.copy(src, dest / "assets" / src.name)
    print(f"created {dest} from {a.style}/{a.template}. Next: set K (cue seconds from the page's anchor words), edit the labels, "
          f"run hidden_code_check.py and `npx --yes hyperframes@0.8.124 check`, then render.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
