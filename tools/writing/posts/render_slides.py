#!/usr/bin/env python3
"""Render a carousel copy spec (slides.json) or a quote card (card.json) in a look from the style registry
(studio-plugin/references/post-styles/). The words come only from the spec; the look only from the style file, so a
new style is a new JSON file, never a code change. Rendering is local Chrome through social_kit.py: exact text, no cost.

  R=tools.writing.posts.render_slides
  python3 -m $R <slides.json|card.json> --out <dir> [--style sketchnote | --style-file <episode style.json>] [--pdf <name>]
  python3 -m $R --check-styles        # every registry file has its keys, fonts and object folders; one default
  python3 -m $R --self-test           # renders a fixture carousel and card when Chrome and ffmpeg are present

slides.json: {"cover": {"claim", "key"?, "kick"?, "prompt"?, "object"?}, "slides": [{"title", "key"?, "kick"?,
"lines": [<=3], "example"?, "object"?}], "close": {"line", "keyword"?, "where"?}, "alt": [one per image],
"style"?, "allow_dense"?}. card.json: {"text", "key"?, "attribution"?, "alt", "style"?, "photo"?: {"path" (relative to card.json), "source", "licence",
"credit"?}} (a real photo behind the line; render it with --style photo). "object" is
"<object_dirs name>/<file>" from the style. Writes <out>/png/slide-NN.png (or card-01.png), an optional PDF, a
contact sheet and render.json (style, files, sha256, any text that still overflowed after shrinking to 60%).
Exit 1 when text overflows: shorten the words rather than accept a cramped slide.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root

PLUGIN = plugin_root()
from tools.packaging.social.social_kit import Kit  # noqa: E402

STYLES = PLUGIN / "references/post-styles"
REQUIRED = ["name", "paper", "ink", "muted", "accent", "highlight", "blocked", "font_path", "uppercase", "byline", "sizes"]
SIZES = {"cover": 96, "title": 76, "line": 44, "example": 38, "close": 72, "card": 84}

LAYOUT = """
.body { position:absolute; left:84px; right:84px; top:150px; bottom:150px; display:flex; flex-direction:column; gap:34px; overflow:hidden; }
.cover .body, .close .body, .cardslide .body, .point .body { justify-content:center; top:120px; }
.cover-claim, .ptitle, .close-line, .card-text { line-height:1.12; }
.cover-prompt, .plines div, .close-where, .card-attr { color:var(--muted); line-height:1.28; }
.plines { display:flex; flex-direction:column; gap:22px; }
.example { border:3px solid var(--ink); padding:26px 30px; line-height:1.3; text-transform:none; white-space:pre-wrap; align-self:flex-start; max-width:100%; }
.keyword { border:4px solid var(--ink); padding:18px 28px; align-self:flex-start; }
.pobj { max-height:340px; max-width:520px; object-fit:contain; align-self:center; }
.pobj.blend { mix-blend-mode:multiply; }
"""

FIT_JS = """<script>
document.fonts.ready.then(function(){
  document.querySelectorAll('.body').forEach(function(b){
    var items = b.querySelectorAll('[data-px]'), s = 1;
    function apply(){ items.forEach(function(e){ e.style.fontSize = (e.dataset.px * s) + 'px'; }); }
    apply();
    while ((b.scrollHeight > b.clientHeight + 1 || b.scrollWidth > b.clientWidth + 1) && s > 0.6) { s -= 0.04; apply(); }
    b.dataset.scale = s.toFixed(2);
    if (b.scrollHeight > b.clientHeight + 1 || b.scrollWidth > b.clientWidth + 1) b.dataset.overflow = '1';
  });
  document.body.dataset.fitted = '1';
});
</script>"""


def load_style(name: str | None) -> Path:
    files = sorted(STYLES.glob("*.json"))
    if name:
        path = STYLES / f"{name}.json"
        if not path.is_file():
            sys.exit(f"no style {name!r} in {STYLES} (have: {', '.join(f.stem for f in files)})")
        return path
    defaults = [f for f in files if json.loads(f.read_text(encoding="utf-8")).get("default")]
    if len(defaults) != 1:
        sys.exit(f"the style registry needs exactly one default style, found {len(defaults)}")
    return defaults[0]


def check_styles() -> list[str]:
    problems, defaults = [], 0
    for f in sorted(STYLES.glob("*.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        defaults += bool(s.get("default"))
        problems += [f"{f.name}: missing {k}" for k in REQUIRED if k not in s]
        if s.get("name") and s["name"] != f.stem:
            problems.append(f"{f.name}: name {s['name']!r} differs from the file name")
        if "font_path" in s and not (f.parent / s["font_path"]).resolve().is_file():
            problems.append(f"{f.name}: font {s['font_path']} not found")
        for k, d in (s.get("object_dirs") or {}).items():
            if not (f.parent / d).resolve().is_dir():
                problems.append(f"{f.name}: object folder {k} ({d}) not found")
    if defaults != 1:
        problems.append(f"{defaults} default styles; exactly one file sets \"default\": true")
    return problems


def esc(text: str) -> str:
    return html.escape(text or "", quote=False).replace("\n", "<br>")


def marked(text: str, key: str | None) -> str:
    t = esc(text)
    if key and key.lower() in (text or "").lower():
        i = text.lower().index(key.lower())
        t = esc(text[:i]) + f'<span class="hl">{esc(text[i:i + len(key)])}</span>' + esc(text[i + len(key):])
    return t


class Renderer:
    def __init__(self, style_path: Path):
        self.style = json.loads(style_path.read_text(encoding="utf-8"))
        self.style.setdefault("name", style_path.stem)   # an episode's style.json (--style-file) has no registry keys
        if "byline" not in self.style:
            from tools.shared.workspace_layout import creator_profile

            profile = creator_profile()
            default = profile.get("byline_short") or str(profile.get("brand_name") or profile.get("name") or "").lower()
            self.style["byline"] = default
        root_vars = f":root{{--ink:{self.style['ink']};--muted:{self.style['muted']};}}"
        box = self.style.get("example_box") or {}
        box_css = f".example{{background:{box.get('fill', self.style['paper'])};transform:rotate({box.get('rotate', 0)}deg);}}"
        self.kit = Kit(style_path, extra_css=root_vars + LAYOUT + box_css + (self.style.get("css") or ""))
        self.kit.chrome_flags.append("--virtual-time-budget=4000")   # let the font load and the fit script run
        self.px = {**SIZES, **(self.style.get("sizes") or {})}
        self.byline = self.style.get("byline", "")

    def obj(self, ref: str | None) -> str:
        if not ref:
            return ""
        group, _, name = ref.partition("/")
        if group not in self.kit.objects:
            raise SystemExit(f"object {ref!r}: style {self.style['name']!r} has no object folder {group!r} "
                             f"(it has: {', '.join(self.kit.objects) or 'none'})")
        src = self.kit.o(group, name)
        blend = "" if group == "mochi" else " blend"
        return f'<img class="pobj{blend}" src="{src}">'

    def t(self, cls: str, size: str, inner: str) -> str:
        return f'<div class="{cls}" data-px="{self.px[size]}">{inner}</div>'

    def carousel(self, spec: dict) -> list[str]:
        cover, slides, close = spec.get("cover") or {}, spec.get("slides") or [], spec.get("close") or {}
        n = 1 + len(slides) + (1 if close else 0)
        out = [f'<div class="slide cover"><div class="kick">{esc(cover.get("kick", ""))}</div><div class="body">'
               + self.t("cover-claim", "cover", marked(cover.get("claim", ""), cover.get("key")))
               + (self.t("cover-prompt", "line", esc(cover["prompt"])) if cover.get("prompt") else "")
               + self.obj(cover.get("object")) + f'</div>{self.kit.foot(1, n, self.byline)}</div>']
        for i, s in enumerate(slides, 2):
            lines = "".join(f'<div data-px="{self.px["line"]}">{esc(x)}</div>' for x in s.get("lines") or [])
            out.append(f'<div class="slide point"><div class="kick">{esc(s.get("kick", ""))}</div><div class="body">'
                       + self.t("ptitle", "title", marked(s.get("title", ""), s.get("key")))
                       + (f'<div class="plines">{lines}</div>' if lines else "")
                       + (self.t("example", "example", esc(s["example"])) if s.get("example") else "")
                       + self.obj(s.get("object")) + f'</div>{self.kit.foot(i, n, self.byline)}</div>')
        if close:
            out.append(f'<div class="slide close"><div class="kick">{esc(close.get("kick", ""))}</div><div class="body">'
                       + self.t("close-line", "close", marked(close.get("line", ""), close.get("key")))
                       + (self.t("keyword", "title", f'comment {esc(close["keyword"])}') if close.get("keyword") else "")
                       + (self.t("close-where", "line", esc(close["where"])) if close.get("where") else "")
                       + f'</div>{self.kit.foot(n, n, self.byline)}</div>')
        return out

    def card(self, spec: dict) -> list[str]:
        photo = spec.get("_photo_uri")                   # a real photo behind the line (card.json "photo"; the look stays in the style)
        back = (f'<img class="cardphoto" src="{photo}"><div class="scrim"></div>' if photo else "")
        credit = (spec.get("photo") or {}).get("credit") if photo else None
        return [f'<div class="slide cardslide{" photo" if photo else ""}">{back}<div class="body">'
                + self.t("card-text", "card", marked(spec.get("text", ""), spec.get("key")))
                + (self.t("card-attr", "line", esc(spec["attribution"])) if spec.get("attribution") else "")
                + self.obj(spec.get("object")) + "</div>"
                + (f'<div class="photocredit">{esc(credit)}</div>' if credit else "") + f'{self.kit.foot(1, 1, self.byline)}</div>']

    def overflow(self, slides: list[str], work: Path) -> list[dict]:
        page = work / "fit-check.html"
        page.write_text(self.kit._head() + "".join(slides) + FIT_JS + "</body></html>", encoding="utf-8")
        dom = subprocess.run([self.kit.chrome, *self.kit.chrome_flags, "--headless=new", "--disable-gpu", "--allow-file-access-from-files",
                              "--dump-dom", page.as_uri()], capture_output=True, text=True).stdout
        bodies = re.findall(r'<div class="body"([^>]*)>', dom)
        out = []
        for i, attrs in enumerate(bodies, 1):
            scale = re.search(r'data-scale="([\d.]+)"', attrs)
            if 'data-overflow="1"' in attrs:
                out.append({"slide": i, "problem": "text overflows even at 60%"})
            elif scale and float(scale.group(1)) < 0.8:
                out.append({"slide": i, "problem": f"text shrunk to {float(scale.group(1)):.0%}; consider fewer words"})
        if "data-fitted" not in dom:
            out.append({"slide": 0, "problem": "fit check did not run (font or Chrome problem)"})
        return out

    def render(self, spec: dict, out: Path, pdf: str | None) -> dict:
        is_card = "text" in spec and "cover" not in spec
        slides = self.card(spec) if is_card else self.carousel(spec)
        out.mkdir(parents=True, exist_ok=True)
        (out / "source").mkdir(exist_ok=True)
        problems = self.overflow(slides, out / "source")
        pngs = self.kit.render_set([b + FIT_JS for b in slides], out, "card" if is_card else "slide", pdf_name=None if is_card else pdf)
        info = {"style": self.style["name"], "kind": "card" if is_card else "carousel",
                "files": [{"path": str(p.relative_to(out)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in pngs],
                "pdf": f"{pdf}.pdf" if pdf and not is_card and (out / f"{pdf}.pdf").is_file() else None,
                "alt": spec.get("alt") if not is_card else [spec.get("alt")], "fit_problems": problems}
        (out / "render.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
        return info


def self_test() -> int:
    problems = check_styles()
    if problems:
        print(json.dumps({"passed": False, "styles": problems}))
        return 1
    try:
        r = Renderer(load_style(None))
    except SystemExit as exc:
        print(json.dumps({"passed": True, "skipped": f"no renderer: {exc}"}))
        return 0
    obj_name = "sketch/magnifier.png"
    for group, folder in (r.kit.objects or {}).items():
        pngs = sorted(p for p in Path(folder).glob("*.png") if p.is_file())
        if pngs:
            obj_name = f"{group}/{pngs[0].name}"
            break
    spec = {"cover": {"claim": "Your agent saying done isn't proof", "key": "proof", "prompt": "swipe for the check"},
            "slides": [{"title": "Ask for the sources", "lines": ["Links, not a summary."], "example": "show me the 3 links", "object": obj_name}],
            "close": {"line": "Make it show its work.", "where": "full video on my channel"}, "alt": ["a", "b", "c"]}
    with tempfile.TemporaryDirectory() as tmp:
        info = r.render(spec, Path(tmp) / "c", "c")
        card = r.render({"text": "The model didn't change. The files did.", "key": "files", "alt": "card"}, Path(tmp) / "k", None)
        long_ = r.render({"text": "word " * 400, "alt": "x"}, Path(tmp) / "l", None)
        ok = (len(info["files"]) == 3 and info["pdf"] and not info["fit_problems"] and len(card["files"]) == 1
              and not card["fit_problems"] and any("overflow" in p["problem"] for p in long_["fit_problems"]))
        print(json.dumps({"passed": bool(ok), "carousel": info["fit_problems"], "card": card["fit_problems"], "overflow_caught": long_["fit_problems"]}))
    return 0 if ok else 1


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if "--check-styles" in sys.argv:
        problems = check_styles()
        print(json.dumps({"ok": not problems, "problems": problems, "styles": [f.stem for f in sorted(STYLES.glob('*.json'))]}))
        return 1 if problems else 0
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec"); ap.add_argument("--out", required=True); ap.add_argument("--style"); ap.add_argument("--pdf")
    ap.add_argument("--style-file", help="a social_kit style.json outside the registry, e.g. an episode's publish/social/build/style.json")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    if isinstance(spec.get("photo"), dict) and spec["photo"].get("path"):   # path relative to the spec; licence and source travel with it
        ph = (Path(a.spec).resolve().parent / spec["photo"]["path"]).resolve()
        if not ph.is_file():
            raise SystemExit(f"photo {ph} not found")
        spec["_photo_uri"] = ph.as_uri()
    style = Path(a.style_file).resolve() if a.style_file else load_style(a.style or spec.get("style"))
    info = Renderer(style).render(spec, Path(a.out), a.pdf)
    print(json.dumps({"ok": not any("overflow" in p["problem"] for p in info["fit_problems"]), **info}, ensure_ascii=False))
    return 1 if any("overflow" in p["problem"] for p in info["fit_problems"]) else 0


if __name__ == "__main__":
    sys.exit(main())
