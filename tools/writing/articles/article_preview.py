#!/usr/bin/env python3
"""Render an X Article draft (x.md) as a review-kit page with its images in place, so Sid reads it as a reader would.

    article_preview.py POST_DIR --out .state/review-pages/<name>.src.html
    article_preview.py POST_DIR --kit --cover cover-1500x600.png --out .state/review-pages/<name>-kit.src.html
    python3 -m tools.review.review_page build <that file> --out .state/review-pages/<name>.html

--kit makes the posting kit Sid pastes from (X Articles have no API): the title and text in blocks with Copy buttons
(rich text, so headings, bold and lists paste as formatting), each image shown where it is uploaded, the cover first,
and a closing line holding a [link] set apart as optional until that link exists.

Image slots in the draft are lines of the form `[IMAGE n: what it shows. Ready: media/<file>]` (embedded from the
post's media/ folder as JPEG) or `[IMAGE n: what it shows. Screenshot needed ...]` (drawn as a dashed box).
`[Sid's take?]` markers show as tags. Handles the Markdown an Article uses: headings, paragraphs, lists, fenced code,
**bold** and `code`. Needs Pillow (run with the workspace .venv).
"""

from __future__ import annotations

import argparse
import base64
import html
import io
import re
import sys
from pathlib import Path


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

reexec_in_workspace_venv("PIL")
from PIL import Image  # noqa: E402

SLOT = re.compile(r"\[IMAGE (\d+): (.*?)(?:Ready: media/(\S+?)|(Screenshot needed.*))\]$")
STYLE = """/* @kit */
.page { padding-block: 28px 64px; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.page > *, article, article > * { min-width: 0; max-width: 100%; }
article h1 { font-family: var(--f-title); font-weight: 800; font-size: 1.9rem; line-height: 1.15; margin: 8px 0 18px; }
article h2 { font-family: var(--f-title); font-weight: 700; font-size: 1.25rem; margin: 30px 0 8px; }
article p, article li { line-height: 1.6; }
article pre { background: var(--field); border: 1px solid var(--line); border-radius: var(--r-card); padding: 12px 14px; overflow-x: auto; font-family: var(--f-mono); font-size: .8rem; }
article code { font-family: var(--f-mono); font-size: .85em; }
article figure { margin: 16px 0; }
article figure img { width: 100%; height: auto; display: block; border-radius: var(--r-card); }
article figcaption { color: var(--quiet); font-size: .85rem; margin-top: 6px; }
.slot { border: 1px dashed var(--line-strong); border-radius: var(--r-card); padding: 14px; margin: 16px 0; color: var(--quiet); }"""


def data_uri(path: Path) -> str:
    im = Image.open(path).convert("RGB")
    im.thumbnail((1400, 1400))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def inline(t: str) -> str:
    t = html.escape(t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)


def render(post: Path) -> tuple[str, int, int]:
    lines = (post / "x.md").read_text(encoding="utf-8").split("\n")
    out, para, ul, ol = [], [], [], []
    ready = needed = 0

    def flush():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
        if ul:
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in ul) + "</ul>")
        if ol:
            out.append("<ol>" + "".join(f"<li>{inline(x)}</li>" for x in ol) + "</ol>")
        para.clear(); ul.clear(); ol.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre>" + html.escape("\n".join(lines[i + 1:j])) + "</pre>")
            i = j + 1
            continue
        m = SLOT.match(line.strip())
        if m:
            flush()
            n, desc, f, need = m.groups()
            desc = html.escape(desc.strip(" ."))
            if f:
                ready += 1
                out.append(f'<figure><img src="{data_uri(post / "media" / f)}" alt="{desc}">'
                           f"<figcaption>Image {n}: {desc}</figcaption></figure>")
            else:
                needed += 1
                out.append(f'<div class="slot"><b>Image {n}</b> · {desc}<br>'
                           f'<span class="tag warn">{html.escape(need)}</span></div>')
        elif line.startswith("# "):
            flush(); out.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.startswith("## "):
            flush(); out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("- "):
            if para:
                flush()
            ul.append(line[2:])
        elif re.match(r"\d+\. ", line):
            ol.append(re.sub(r"^\d+\. ", "", line))
        elif not line.strip():
            flush()
        else:
            para.append(line)
        i += 1
    flush()
    body = "\n".join(out).replace("[Sid&#x27;s take?]", '<span class="tag warn">your wording?</span>')
    return body, ready, needed


KIT_STYLE = """
.chunk { position: relative; border: 1px solid var(--line); border-radius: var(--r-card); padding: 4px 16px 12px; margin: 14px 0; }
.chunk .btn { position: sticky; top: 8px; float: right; margin-top: 10px; }
.drop { border: 1px solid var(--accent); border-radius: var(--r-card); padding: 12px; margin: 14px 0; }
.drop img { width: 100%; height: auto; display: block; border-radius: var(--r-card); margin-top: 8px; }
.optional { border-style: dashed; }
ol.steps li { margin: 6px 0; }"""
KIT_JS = """<script>
document.querySelectorAll('[data-copy]').forEach(b => b.addEventListener('click', () => {
  const el = document.getElementById(b.dataset.copy); const r = document.createRange(); r.selectNodeContents(el);
  const s = getSelection(); s.removeAllRanges(); s.addRange(r);
  let ok = false; try { ok = document.execCommand('copy'); } catch (e) {}
  s.removeAllRanges(); b.textContent = ok ? 'Copied' : 'Select and copy by hand'; setTimeout(() => b.textContent = 'Copy', 1800);
}));
</script>"""


def kit(post: Path, label: str, cover: str | None) -> str:
    """The posting kit: title and text chunks with copy buttons, each image where it goes, and the cover."""
    body, ready, needed = render(post)
    parts = re.split(r"(<figure>.*?</figure>|<div class=\"slot\">.*?</div>)", body, flags=re.S)
    m = re.match(r"\s*<h1>(.*?)</h1>", parts[0], re.S)
    title = m.group(1) if m else ""
    parts[0] = parts[0][m.end():] if m else parts[0]
    out, n = [], 0
    for p in parts:
        if not p.strip():
            continue
        if p.startswith("<figure>"):
            name = re.search(r"<figcaption>(.*?)</figcaption>", p).group(1)
            out.append(f'<div class="drop"><span class="tag accent">Upload here</span> <b>{name}</b>'
                       + p[len("<figure>"):].split("<figcaption>")[0] + "</div>")
            continue
        if p.startswith('<div class="slot">'):
            out.append(p)
            continue
        optional = ""
        if "[link]" in p:
            head, _, tail = p.rpartition("<p>")
            if "[link]" in tail:
                p, optional = head, "<p>" + tail
        for chunk, extra in ((p, ""), (optional, " optional")):
            if chunk.strip():
                n += 1
                note = ('<p class="meta">Only once the starter skill is public: replace [link] with its URL, '
                        "or leave this line out.</p>") if extra else ""
                out.append(f'<div class="chunk{extra}"><button class="btn" data-copy="c{n}">Copy</button>{note}'
                           f'<div id="c{n}">{chunk}</div></div>')
    cover_html = (f'<div class="drop"><span class="tag accent">Cover</span> <b>1500×600, upload first</b>'
                  f'<img src="{data_uri(post / "media" / cover)}" alt="cover"></div>') if cover else ""
    steps = ("<ol class=\"steps\"><li>On X: Articles, then Write (needs Premium).</li>"
             "<li>Upload the cover.</li><li>Copy the title into the title field.</li>"
             "<li>Work down this page: Copy a text block, paste it, then upload the image under it.</li>"
             "<li>Check every code block came through as code, and the headings as headings.</li>"
             "<li>Publish, then send Claude the link to record it.</li></ol>")
    return (f"<title>Article Posting Kit</title>\n<style>\n{STYLE}\n{KIT_STYLE}\n</style>\n<main class=\"page read\">\n"
            f"<header class=\"kit-head\"><div class=\"caps\">{html.escape(label)}</div><h1>Posting kit</h1>"
            f"<p class=\"meta\">{n} text blocks, {ready} images"
            + (f", {needed} missing" if needed else "") + f".</p>{steps}</header>\n{cover_html}"
            f'<div class="chunk"><button class="btn" data-copy="title">Copy</button><p class="meta">Title</p>'
            f'<div id="title"><h1>{title}</h1></div></div>\n<article>{"".join(out)}</article>\n</main>\n{KIT_JS}\n')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("post", type=Path, help="the post folder holding x.md and media/")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--label", default="X Article · draft · not posted")
    ap.add_argument("--kit", action="store_true", help="the posting kit: copy buttons, upload spots, the cover")
    ap.add_argument("--cover", help="cover file in media/ (with --kit)")
    a = ap.parse_args()
    if a.kit:
        a.out.write_text(kit(a.post, a.label, a.cover), encoding="utf-8")
        print(f'{{"ok": true, "out": "{a.out}", "kit": true}}')
        return 0
    body, ready, needed = render(a.post)
    note = (f"How it will read, with the images in place: {ready} ready"
            + (f", {needed} still to make (dashed boxes)" if needed else "")
            + ". Orange tags are lines waiting on Sid's wording.")
    a.out.write_text(f"<title>Article Preview</title>\n<style>\n{STYLE}\n</style>\n<main class=\"page read\">\n"
                     f"<header class=\"kit-head\"><div class=\"caps\">{html.escape(a.label)}</div>"
                     f"<p class=\"meta\">{note}</p></header>\n<article>{body}</article>\n</main>\n", encoding="utf-8")
    print(f'{{"ok": true, "out": "{a.out}", "images_ready": {ready}, "images_needed": {needed}}}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
