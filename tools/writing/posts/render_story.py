#!/usr/bin/env python3
"""Render a story carousel (story.json): the magazine / archive photo story, the strongest carousel format in the
2026-11 research (media brands 6-116x, Atlas Obscura 26.9x, NYT 19.1x). Real photos in black and white, a real
document or email where the story turns, big quotes on black, in Sid's serious post look (gold = B, mono = A).
Shares the palette, Chrome rendering and fit check with render_explainer.py. Local, exact text, no cost.

  python3 -m tools.writing.posts.render_story <story.json> --out <dir> [--palette gold|mono] [--pdf <name>]

story.json: {"kick": "How OpenAI started", "byline"?: "Creator Name", "slides": [<slide>, ...], "credits": ["..."]}
  Paths are relative to story.json. Every photo carries its credit (shown on the slide). Text marks: wrap the key
  phrase in [[double brackets]] to set it in gold.
    cover  {"photo": {"path", "credit", "focus"?: "30% 40%" | "auto", "zoom"?: 1.8}, "title", "dek"?}   zoom crops in on the focus point;  ("layout": "top" puts the photo above the title)
           focus "auto" (the default when focus is left out) finds the largest face with Apple Vision and places it
    photo  {"photo": {...}, "title", "text"?, "source"?, "big"?: true}   photo on top, <=35 words under it; big = an 80px title
    headline {"photo": {...}, "title", "text"?, "source"?}   full-bleed photo, one bold sentence (headline chain)
    chart  {"title", "chart": <render_explainer module: bars|line|pairs|stat>, "text"?, "source"?}   one real chart
    photo "highlight": [x, y, w, h] (fractions of the image) boxes the part to read in gold and dims the rest (document crops)
    email  {"title"?, "messages": [{"from", "to"?, "when"?, "lines": [...]}], "source"?}   a real email, [[key line]] underlined
    command {"title"?, "messages": [{"label", "lines": [...]}], "source"?}   setup commands / file names, one mono card per step
    quote  {"quote", "who", "where"?}                                    big quote on black
    text   {"title", "text"?}                                            one sentence, no picture
    stat   {"number", "label", "text"?, "source"?, "photo"?}             one big number in gold (over a dimmed photo if given)
    close  {"line", "accent"?, "where"?}                                 the payoff; credits listed under it
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.writing.posts.render_explainer import Render, W, H, default_byline  # noqa: E402

FONTS = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&display=swap">')

CSS = """
.story{position:relative;padding:0}
.story .ph{position:absolute;left:0;top:0;width:1080px;height:820px;overflow:hidden}
.story .ph img{width:100%;height:100%;object-fit:cover;filter:grayscale(1) contrast(1.08) brightness(.82)}
.story .ph:after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,0) 55%,var(--bg) 100%)}
.story.cover .ph{height:1350px}
.story.cover .ph:after{background:linear-gradient(180deg,rgba(0,0,0,.15) 0%,rgba(0,0,0,0) 30%,var(--bg) 82%)}
.story .cred{position:absolute;right:84px;top:784px;font-size:14px;color:var(--faint);max-width:600px;text-align:right;z-index:2}
.story.cover .cred{top:auto;bottom:118px}
.story .ph.doc img{filter:grayscale(1) contrast(1.05) brightness(.95)}
.story .ph.doc:after{background:linear-gradient(180deg,rgba(0,0,0,0) 72%,var(--bg) 100%)}
.story .hlbox{position:absolute;border:4px solid var(--accent);border-radius:6px;box-shadow:0 0 0 3000px rgba(0,0,0,.55);z-index:1}
.story.chart .tx{top:96px}
.story.chart .mod{margin-top:36px}
.story.chart .tx{justify-content:center}
.story.chart .mod svg{overflow:visible}
.story.chart .srcl{margin-top:40px}
.story.chart .mod+p{margin-top:44px}
.story.chart .pairs{grid-template-columns:1fr!important;gap:48px}
.story.chart .pair .who{font-size:26px}
.story.chart .pair .nums{font-size:96px;gap:22px}
.story.chart .pair .arr{font-size:52px}
.story.chart .pair .what{font-size:24px}
.story.hl h1{font-size:76px;line-height:1.02}
.story.hl .dek{font-size:34px;color:var(--sub)}
.story.hl .srcl{margin-top:22px;padding-top:0}
.story.cover.top .ph{height:820px}
.story.cover.top .ph:after{background:linear-gradient(180deg,rgba(0,0,0,0) 55%,var(--bg) 100%)}
.story.cover.top .cred{top:784px;bottom:auto}
.story .tx{position:absolute;left:84px;right:84px;top:800px;bottom:120px;display:flex;flex-direction:column;z-index:2}
.story .tx .kick{margin-bottom:18px}
.story h2{font-family:"Inter Tight",sans-serif;font-weight:600;font-size:58px;line-height:1.06;letter-spacing:-.025em;margin:0 0 22px}
.story p{font-size:33px;line-height:1.42;color:var(--sub);margin:0}
.story p b{color:var(--ink);font-weight:600}
.story .k{color:var(--accent)}
.story .srcl{font-size:17px;color:var(--faint);margin-top:auto;padding-top:20px}
.story.cover .tx{top:auto;bottom:170px}
.story.cover h1{font-size:92px;margin:0 0 26px;line-height:1.0}
.story.cover .dek{font-size:38px;color:var(--ink);line-height:1.3}
.story .ft{position:absolute;left:84px;right:84px;bottom:56px;z-index:2}
.story .ft .foot{margin-top:0}
.story.plain .tx,.story.mail .tx,.story.q .tx{top:96px}
.mail .card{border:1px solid var(--rule);background:rgba(255,255,255,.025);padding:40px 44px;display:flex;flex-direction:column;gap:34px}
.mail .meta{font-size:17px;letter-spacing:.12em;text-transform:uppercase;color:var(--faint);margin-bottom:12px}
.mail .body{font-family:"JetBrains Mono",monospace;font-size:34px;line-height:1.5;color:var(--ink)}
.mail .body .k{color:var(--ink);text-decoration:underline;text-decoration-color:var(--accent);text-decoration-thickness:4px;text-underline-offset:9px;text-decoration-skip-ink:none}
.story.mail .tx{justify-content:center}
.story.mail .tx .srcl{margin-top:28px}
.mail .msg+.msg{border-top:1px solid var(--rule);padding-top:30px}
.mail h2{margin-bottom:40px}
.q .mk{font-family:"Inter Tight",sans-serif;font-weight:700;font-size:200px;line-height:.8;color:var(--accent);height:120px}
.q .qt{font-family:"Inter Tight",sans-serif;font-weight:600;font-size:60px;line-height:1.14;letter-spacing:-.02em;margin-top:20px}
.q .who{margin-top:48px;font-size:19px;letter-spacing:.14em;text-transform:uppercase;color:var(--sub)}
.q .tx,.plain .tx{justify-content:center}
.plain h2{font-size:76px}
.story.big h2{font-size:80px;line-height:1.0;letter-spacing:-.03em}
.stat .tx{top:96px;justify-content:center}
.stat .num{font-family:"Inter Tight",sans-serif;font-weight:700;font-size:240px;line-height:.9;letter-spacing:-.04em;color:var(--accent);margin:0 0 30px}
.stat.withph .ph{height:1350px}
.stat.withph .ph img{filter:grayscale(1) contrast(1.05) brightness(.35)}
.stat.withph .ph:after{background:linear-gradient(180deg,rgba(0,0,0,.2),var(--bg) 92%)}
.stat .cred{top:auto;bottom:118px}
.stat .srcl{margin-top:28px}
.closing .tx{top:96px;justify-content:center}
.closing h2{font-size:72px;line-height:1.08}
.closing .where{font-size:30px;color:var(--ink);margin-top:56px}
.closing .creds{margin-top:auto;font-size:15px;line-height:1.55;color:var(--faint);border-top:1px solid var(--rule);padding-top:24px}
"""


def mark(text: str) -> str:
    """Escape, then turn [[key phrase]] into the gold mark."""
    out = html.escape(text or "", quote=False)
    out = re.sub(r"(?<=[A-Za-z])-(?=\d)", "‑", out)   # GPT-3, A-1: never break a name at its hyphen
    return re.sub(r"\[\[(.+?)\]\]", r'<span class="k">\1</span>', out).replace("\n", "<br>")


class Story:
    def __init__(self, spec: dict, base: Path, palette: str):
        self.spec, self.base = spec, base
        self.r = Render(palette)
        self.r.head = self.r.head.replace("</style>", CSS + "</style>" + FONTS, 1)

    # Where the face goes per frame: (frame w, h, face centre as fractions, face height share of the frame).
    FACE = {"photo": (1080, 820, (0.5, 0.46), 0.32), "full": (1080, 1350, (0.5, 0.32), 0.22)}

    def auto_focus(self, p: Path, frame: str) -> tuple[str, float]:
        """Place the largest face with Apple Vision via tools.shared.vision (tools.writing.posts.face_focus).
        No face found or unsupported platform: the default centre."""
        from tools.writing.posts import face_focus
        try:
            box = face_focus.find(str(p))
            w, h = face_focus.find.size
        except Exception:  # noqa: BLE001 - a Vision error falls back to the centre
            box, w, h = None, 0, 0
        if not box or not w or not h:
            return "50% 35%", 1
        fw, fh, at, share = self.FACE[frame]
        return face_focus.crop(w, h, box, fw, fh, at, share)

    def photo(self, ph: dict, frame: str = "photo") -> str:
        p = (self.base / ph["path"]).resolve()
        if not p.is_file():
            raise SystemExit(f"photo not found: {p}")
        if not ph.get("credit"):
            raise SystemExit(f"photo {ph['path']} has no credit; every photo carries its credit")
        if ph.get("highlight"):
            return self.doc(p, ph)
        if ph.get("focus", "auto") == "auto":
            focus, zoom = self.auto_focus(p, frame)
            zoom = ph.get("zoom", zoom)
        else:
            focus, zoom = ph["focus"], ph.get("zoom", 1)
        z = f";transform:scale({zoom});transform-origin:{focus}" if zoom != 1 else ""
        return (f'<div class="ph"><img src="{p.as_uri()}" style="object-position:{focus}{z}"></div>'
                f'<div class="cred">{html.escape(ph["credit"])}</div>')

    def doc(self, p: Path, ph: dict) -> str:
        """A document crop with the part to read boxed in gold and the rest dimmed (Sid, 2026-11-29, on the paper
        carousel: "what should i be looking at in those papers"). "highlight": [x, y, w, h] as fractions of the image.
        The image is scaled so the box fills most of the frame's width, then placed so the box sits in the frame's upper
        middle, clear of the fade."""
        try:
            from PIL import Image
            with Image.open(p) as img:
                iw, ih = img.size
        except Exception:  # noqa: BLE001
            import subprocess
            out = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(p)], capture_output=True, text=True).stdout
            iw, ih = (int(re.search(rf"{k}: (\d+)", out).group(1)) for k in ("pixelWidth", "pixelHeight"))
        x, y, w, h = ph["highlight"]
        fw, fh = 1080, 820
        sc = max(fw / iw, ph.get("fill", 0.84) * fw / (w * iw))
        sw, sh = iw * sc, ih * sc
        left = min(0.0, max(fw - sw, fw / 2 - (x + w / 2) * sw))
        top = min(0.0, max(fh - sh, 360 - (y + h / 2) * sh)) if sh > fh else (fh - sh) / 2
        pad = 14
        bx, by, bw, bh = left + x * sw - pad, top + y * sh - pad, w * sw + 2 * pad, h * sh + 2 * pad
        return (f'<div class="ph doc"><img src="{p.as_uri()}" style="position:absolute;left:{left:.1f}px;top:{top:.1f}px;'
                f'width:{sw:.1f}px;height:{sh:.1f}px;max-width:none;object-fit:fill">'
                f'<div class="hlbox" style="left:{bx:.1f}px;top:{by:.1f}px;width:{bw:.1f}px;height:{bh:.1f}px"></div></div>'
                f'<div class="cred">{html.escape(ph["credit"])}</div>')

    def foot(self, i: int, n: int) -> str:
        right = f"{i} / {n}" + (" &nbsp;→" if i == 1 else "")
        return f'<div class="ft"><div class="foot"><b>{html.escape(self.spec.get("byline") or default_byline())}</b><span>{right}</span></div></div>'

    def slide(self, s: dict, i: int, n: int) -> str:
        k, kick = s["kind"], f'<div class="kick">{html.escape(self.spec.get("kick", ""))}</div>'
        src = f'<div class="srcl">Source: {mark(s["source"])}</div>' if s.get("source") else ""
        if k == "cover":
            top = s.get("layout") == "top"  # a busy screenshot sits above the title instead of behind it
            return (f'<div class="page story cover{" top" if top else ""}">{self.photo(s["photo"], "photo" if top else "full")}<div class="tx">{kick}<h1>{mark(s["title"])}</h1>'
                    + (f'<div class="dek">{mark(s["dek"])}</div>' if s.get("dek") else "") + f'</div>{self.foot(i, n)}</div>')
        if k == "headline":  # headline chain: full-bleed press photo, one bold sentence, <=2 support lines, source
            return (f'<div class="page story cover hl">{self.photo(s["photo"], "full")}<div class="tx">{kick}<h1>{mark(s["title"])}</h1>'
                    + (f'<div class="dek">{mark(s["text"])}</div>' if s.get("text") else "") + f'{src}</div>{self.foot(i, n)}</div>')
        if k == "chart":  # one real chart (the render_explainer modules: bars, line, pairs, stat), the turn of a data story
            from tools.writing.posts.render_explainer import module
            return (f'<div class="page story chart"><div class="tx">{kick}<h2>{mark(s["title"])}</h2><div class="mod">{module(s["chart"], True)}</div>'
                    + (f'<p>{mark(s["text"])}</p>' if s.get("text") else "") + f'{src}</div>{self.foot(i, n)}</div>')
        if k == "photo":
            return (f'<div class="page story{" big" if s.get("big") else ""}">{self.photo(s["photo"])}<div class="tx"><h2>{mark(s["title"])}</h2>'
                    + (f'<p>{mark(s["text"])}</p>' if s.get("text") else "") + f'{src}</div>{self.foot(i, n)}</div>')
        if k in ("email", "command"):  # command: a mono card per step, header is just its label (no "from · when")
            msgs = "".join(f'<div class="msg"><div class="meta">{html.escape(m.get("from") or m.get("label", ""))}' + (f' → {html.escape(m["to"])}' if m.get("to") else "")
                           + (f' · {html.escape(m["when"])}' if m.get("when") else "") + '</div><div class="body">' + "<br>".join(mark(x) for x in m["lines"]) + "</div></div>"
                           for m in s["messages"])
            return (f'<div class="page story mail"><div class="tx">{kick}' + (f'<h2>{mark(s["title"])}</h2>' if s.get("title") else "")
                    + f'<div class="card">{msgs}</div>{src}</div>{self.foot(i, n)}</div>')
        if k == "quote":
            who = html.escape(s["who"]) + (f' · {html.escape(s["where"])}' if s.get("where") else "")
            return f'<div class="page story q"><div class="tx"><div class="mk">“</div><div class="qt">{mark(s["quote"])}</div><div class="who">{who}</div></div>{self.foot(i, n)}</div>'
        if k == "text":
            return (f'<div class="page story plain"><div class="tx"><h2>{mark(s["title"])}</h2>'
                    + (f'<p>{mark(s["text"])}</p>' if s.get("text") else "") + f'</div>{self.foot(i, n)}</div>')
        if k == "stat":
            bg = self.photo(s["photo"], "full") if s.get("photo") else ""
            return (f'<div class="page story stat{" withph" if bg else ""}">{bg}<div class="tx">{kick}<div class="num">{mark(s["number"])}</div>'
                    f'<h2>{mark(s["label"])}</h2>' + (f'<p>{mark(s["text"])}</p>' if s.get("text") else "")
                    + f'{src}</div>{self.foot(i, n)}</div>')
        if k == "close":
            creds = "".join(f"<div>{html.escape(c)}</div>" for c in self.spec.get("credits") or [])
            return (f'<div class="page story closing"><div class="tx">{kick}<h2>{mark(s["line"])}'
                    + (f'<br><span class="k">{mark(s["accent"])}</span>' if s.get("accent") else "") + "</h2>"
                    + (f'<div class="where">{mark(s["where"])}</div>' if s.get("where") else "")
                    + (f'<div class="creds">{creds}</div>' if creds else "") + f'</div>{self.foot(i, n)}</div>')
        raise SystemExit(f"unknown slide kind {k!r}")

    def render(self, out: Path, pdf: str | None) -> dict:
        slides = self.spec["slides"]
        if len(slides) > 10:
            raise SystemExit(f"{len(slides)} slides; our posting code caps carousels at 10")
        words = [(i, len(re.sub(r"\[\[|\]\]", "", (s.get("text") or "") + " " + (s.get("title") or "")).split()))
                 for i, s in enumerate(slides, 1) if s["kind"] in ("photo", "text")]
        pages = [self.slide(s, i, len(slides)) for i, s in enumerate(slides, 1)]
        (out / "source").mkdir(parents=True, exist_ok=True)
        problems = self.r.fit(pages, out / "source")
        problems += [{"page": i, "problem": f"{n} words; keep a photo slide to about 35"} for i, n in words if n > 42]
        problems += [{"page": i, "problem": f"{len(re.sub(r'[\[\]]', '', s['title']).split())}-word headline; a headline-chain slide is one sentence of about 12 words"}
                     for i, s in enumerate(slides, 1) if s["kind"] == "headline" and len(re.sub(r"[\[\]]", "", s["title"]).split()) > 14]
        problems += [{"page": i, "problem": f"photo credit is {len(s['photo']['credit'])} characters; keep it under 90 so it stays on one line"}
                     for i, s in enumerate(slides, 1) if s.get("photo") and len(s["photo"].get("credit", "")) > 90]
        files = self.r.shoot(pages, out, "slide", pdf)
        info = {"palette": self.r.palette, "slides": len(files), "fit_problems": problems,
                "files": [str(f.relative_to(out)) for f in files], "pdf": f"{pdf}.pdf" if pdf else None}
        (out / "render.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
        return info


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec"); ap.add_argument("--out", required=True); ap.add_argument("--palette"); ap.add_argument("--pdf")
    a = ap.parse_args()
    sp = Path(a.spec).resolve()
    spec = json.loads(sp.read_text(encoding="utf-8"))
    info = Story(spec, sp.parent, a.palette or spec.get("palette") or "gold").render(Path(a.out).resolve(), a.pdf)
    print(json.dumps({"ok": not info["fit_problems"], **info}, ensure_ascii=False, indent=1))
    return 1 if info["fit_problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
