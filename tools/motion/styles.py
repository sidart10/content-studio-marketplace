"""One registry of Sid's visual styles, read from the style packs themselves, so a new style is a new folder and no
script keeps its own list. Each pack's DESIGN.md frontmatter carries:

    style: documentary            the short word a script, plan or manifest uses (visual_style)
    name: Paper Atlas             what Sid calls it
    aliases: [johnny harris, jh]  other words that mean this style ("make it Johnny Harris style")
    status: trial                 approved | trial | rejected
    job: ...                      which videos it is for
    story_shape: network          mechanism | news | sequence | narrative | network | argument | footage
    inspired_by: [Johnny Harris]
    layers_done: [look, graphics] of LAYERS; a full style has all seven

Packs under _archive/ or marked rejected are never offered. How a creator becomes a style:
studio-plugin/references/style-lifecycle.md. Standard library only (the validators are stdlib-only).

    python3 lib/styles.py list             every live pack, its style word, aspect, status and missing layers
    python3 lib/styles.py resolve <words>  the style word for a name or alias
    python3 lib/styles.py check            registry problems (exit 1 when any)
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

from tools.shared.workspace_layout import resolve_layout


import json
import re
import sys
from pathlib import Path


def _styles_dir() -> Path:
    return resolve_layout().brand_dir / "styles"


def _rejected_path() -> Path:
    return resolve_layout().brand_dir / "rejected.md"

LAYERS = ["job", "look", "type", "graphics", "edit", "presenter", "sound"]
SHAPES = ["mechanism", "news", "sequence", "narrative", "network", "argument", "footage"]
STATUSES = ["approved", "trial", "rejected"]
# used only when the packs can't be read (the plugin without its workspace), so the validators keep working
FALLBACK = {"sketchnote", "editorial", "collage", "archive-story"}


def frontmatter(path: Path) -> dict:
    """The flat key: value frontmatter of a markdown file; [a, b] values become lists."""
    lines = path.read_text().splitlines() if path.is_file() else []
    out: dict = {}
    if not lines or lines[0].strip() != "---":
        return out
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not m:
            continue
        v = m.group(2).strip()
        if v.startswith("[") and v.endswith("]"):
            out[m.group(1)] = [x.strip().strip("\"'") for x in v[1:-1].split(",") if x.strip()]
        else:
            out[m.group(1)] = v.strip("\"'")
    return out


def _aspect(d: Path) -> str:
    try:
        c = json.loads((d / "tokens.json").read_text()).get("canvas") or {}
        c = c.get("full", c)
        w, h = int(c["width"]), int(c["height"])
        return "9:16" if h > w else "16:9" if w > h else "1:1"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "9:16" if "9x16" in d.name else "16:9" if "16x9" in d.name else ""


def _pack(d: Path) -> dict:
    fm = frontmatter(d / "DESIGN.md")
    status = (fm.get("status") or "").split(" ")[0].lower()
    return {"pack": d.name, "dir": d, "style": fm.get("style") or re.sub(r"-v\d+.*$", "", d.name),
            "name": fm.get("name") or "", "aliases": [a.lower() for a in fm.get("aliases") or []],
            "status": status, "aspect": _aspect(d), "job": fm.get("job") or "",
            "story_shape": fm.get("story_shape") or "", "inspired_by": fm.get("inspired_by") or [],
            "layers_done": [x for x in fm.get("layers_done") or [] if x in LAYERS]}


def packs(include_rejected: bool = False) -> list[dict]:
    """Every live pack (not _archive/, not hidden; rejected ones only on request), approved first."""
    styles_dir = _styles_dir()
    if not styles_dir.is_dir():
        return []
    out = [_pack(d) for d in sorted(styles_dir.iterdir()) if d.is_dir() and not d.name.startswith(("_", "."))]
    out = [p for p in out if include_rejected or p["status"] != "rejected"]
    return sorted(out, key=lambda p: (STATUSES.index(p["status"]) if p["status"] in STATUSES else 9, p["pack"]))


def allowed(aspect: str | None = None) -> set[str]:
    """The style words a script or plan may use; with an aspect, only styles that have a pack in that shape."""
    ps = packs()
    if not ps:
        return set(FALLBACK)
    return {p["style"] for p in ps if not aspect or p["aspect"] == aspect}


def resolve(words: str) -> str | None:
    """The style word for a style word, display name or alias ("Johnny Harris" -> documentary), or None."""
    w = " ".join(str(words or "").lower().replace("-", " ").replace("_", " ").split())
    for p in packs():
        names = {p["style"].replace("-", " "), p["name"].lower()} | {a.replace("-", " ") for a in p["aliases"]}
        if w in names - {""}:
            return p["style"]
    return None


def pack_for(style: str, aspect: str) -> str | None:
    """The pack folder for a style in a shape ("editorial", "9:16" -> editorial-v1-9x16), approved before trial."""
    for p in packs():
        if p["style"] == style and p["aspect"] == aspect:
            return p["pack"]
    return None


def missing_layers(pack: dict) -> list[str]:
    return [x for x in LAYERS if x not in pack["layers_done"]]


def check() -> list[str]:
    """Registry problems: clashing aliases, unknown shapes, and archive names that would ban a live style's word."""
    probs, seen = [], {}
    live = packs()
    for p in live:
        if p["status"] not in STATUSES:
            probs.append(f"{p['pack']}: DESIGN.md status {p['status']!r} is not one of {STATUSES}")
        if not p["aspect"]:
            probs.append(f"{p['pack']}: no aspect (tokens.json canvas missing and no 9x16/16x9 in the name)")
        if p["story_shape"] and p["story_shape"] not in SHAPES:
            probs.append(f"{p['pack']}: story_shape {p['story_shape']!r} is not one of {SHAPES}")
        for word in {p["style"], p["name"].lower(), *p["aliases"]} - {""}:
            other = seen.setdefault(word, p["style"])
            if other != p["style"]:
                probs.append(f"{p['pack']}: {word!r} already names style {other}")
    # mmg.py's rejected-look parser turns styles/_archive/<word>-vN/ into a banned word
    words = {w for p in live for w in (p["style"], *p["aliases"])}
    rejected_path = _rejected_path()
    text = rejected_path.read_text() if rejected_path.is_file() else ""
    for name in re.findall(r"styles/_archive/([a-z0-9-]+)/", text):
        bare = re.sub(r"-v\d+$", "", name)
        if bare in words:
            probs.append(f"rejected.md points at _archive/{name}/, which bans the word {bare!r} that a live style uses; "
                         "archive it under a name with its aspect (e.g. -16x9) instead")
    return probs


def _main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "list"
    if cmd == "list":
        for p in packs(include_rejected=True):
            miss = missing_layers(p)
            print(f"{p['pack']:24} {p['style']:12} {p['aspect']:5} {p['status']:9} {p['name'] or '-':14} "
                  f"{'full' if not miss else 'missing: ' + ', '.join(miss)}")
        return 0
    if cmd == "resolve":
        print(resolve(" ".join(argv[1:])) or "")
        return 0
    if cmd == "check":
        probs = check()
        print("\n".join(probs) or "ok")
        return 1 if probs else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
