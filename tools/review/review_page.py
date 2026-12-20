"""Build and check review pages against the one review page kit (references/review-pages/kit.css).

A page source puts `/* @kit */` as the first line of its <style>; `build` writes a copy with the kit inlined there
(artifacts cannot load local CSS). `check` fails a page whose own CSS brings its own colours, fonts or web fonts,
so every review page opens with the same clean layout.

    python3 -m tools.review.review_page build <page.html> --out <built.html>
    python3 -m tools.review.review_page check <page.html> [...]
    python3 -m tools.review.review_page --self-test
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path
from typing import List

from tools.shared.paths import engine_root


def _resolve_kit() -> Path:
    local = Path(__file__).with_name("resources") / "kit.css"
    try:
        candidate = engine_root() / "studio-plugin" / "references" / "review-pages" / "kit.css"
        if candidate.is_file():
            return candidate
    except FileNotFoundError:
        pass
    return local


KIT = _resolve_kit()
MARKER = "/* @kit */"
# Without it a phone lays the page out 980px wide and shrinks it, so the kit's phone layouts never switch on (Studio on
# the Claude iOS app, 2026-10-19). build adds it to any page that has none.
VIEWPORT = '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
FONT_DECL = re.compile(r"font(?:-family)?\s*:\s*([^;}]+)")


def _own_css(html: str) -> str:
    """The page's own CSS: every <style> block with the kit marker and any inlined kit removed."""
    kit = KIT.read_text(encoding="utf-8")
    blocks = re.findall(r"<style[^>]*>(.*?)</style>", html, flags=re.S | re.I)
    return "\n".join(block.replace(kit, "").replace(MARKER, "") for block in blocks)


def problems(html: str) -> List[str]:
    found = []
    if MARKER not in html and KIT.read_text(encoding="utf-8") not in html:
        found.append(f"no kit: put {MARKER} as the first line of the page's <style>")
    if re.search(r"fonts\.googleapis\.com|@font-face", html.replace(KIT.read_text(encoding="utf-8"), "")):
        found.append("brings its own web fonts; the kit uses --f-title, --f-body and --f-mono")
    css = _own_css(html)
    colours = sorted(set(HEX.findall(css)))
    if colours:
        found.append(f"own colours {', '.join(colours[:8])}; use the kit tokens (var(--accent), var(--quiet), ...)")
    for value in FONT_DECL.findall(css):
        if any(name in value for name in ('"', "serif", "sans-serif", "monospace")) and "var(--f-" not in value:
            found.append(f"own font stack '{value.strip()[:60]}'; use var(--f-title|body|mono)")
            break
    if re.search(r":root\s*\{[^}]*--(?:bg|ink|accent)\s*:", css):
        found.append("redefines kit tokens in :root; change kit.css instead, so every page changes together")
    return found


def build(source: Path, out: Path) -> Path:
    html = source.read_text(encoding="utf-8")
    if MARKER not in html:
        raise SystemExit(f"{source}: no {MARKER} marker in its <style>")
    out.parent.mkdir(parents=True, exist_ok=True)
    html = html.replace(MARKER, KIT.read_text(encoding="utf-8").strip(), 1)
    if not re.search(r'<meta[^>]+name=["\']viewport["\']', html, flags=re.I):
        html = VIEWPORT + "\n" + html
    out.write_text(html, encoding="utf-8")
    return out


def _self_test() -> int:
    good = f"<title>T</title><style>{MARKER}\n.x {{ color: var(--accent) }}</style><div class=page></div>"
    bad = "<title>T</title><link href='https://fonts.googleapis.com/css2?family=X'><style>:root{--bg:#fff} .x{color:#123456;font:14px \"Comic\", sans-serif}</style>"
    assert problems(good) == [], problems(good)
    issues = problems(bad)
    assert len(issues) == 5, issues
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / "p.html"
        src.write_text(good, encoding="utf-8")
        built = build(src, Path(folder) / "out.html").read_text(encoding="utf-8")
        assert MARKER not in built and "--accent:" in built and problems(built) == [], problems(built)
        assert built.count('name="viewport"') == 1, "build adds the phone viewport tag once"
    print(json.dumps({"ok": True, "self_test": "review_page"}))
    return 0


def main(argv: List[str]) -> int:
    if "--self-test" in argv:
        return _self_test()
    if argv[:1] == ["build"] and len(argv) == 4 and argv[2] == "--out":
        print(json.dumps({"ok": True, "built": str(build(Path(argv[1]), Path(argv[3])))}))
        return 0
    if argv[:1] == ["check"] and len(argv) > 1:
        report = {path: problems(Path(path).read_text(encoding="utf-8")) for path in argv[1:]}
        print(json.dumps({"ok": not any(report.values()), "pages": report}, indent=1))
        return 0 if not any(report.values()) else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
