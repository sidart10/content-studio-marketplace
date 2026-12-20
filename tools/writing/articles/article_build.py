#!/usr/bin/env python3
"""Turn an X Article draft (x.md) into paste segments for building it in X's editor from the in-app browser.

    article_build.py POST_DIR --out DIR            writes DIR/segments.json and DIR/load.js
    article_build.py --self-test

segments.json is the draft in order, as {"t": "html", "v": ...} (text: paragraphs, headings, lists, bold, inline
code) and {"t": "code", "lang": ..., "v": ...} (each fenced block). Image slots `[IMAGE n: ... Ready: media/f]` become
a visible marker paragraph ">>> IMAGE n GOES HERE: ... <<<" for Sid to replace with the upload. load.js is
window.__segs plus the page helpers in assets/x-article-builder.js; run it once in the editor tab with the browser's
javascript tool, then follow the loop at the top of that file (x-article-guide.md "The post that carries it").
The title line (`# Title`) is not a segment: type it into the title field.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

HELPERS = Path(__file__).resolve().parent.parent / "assets/x-article-builder.js"
SLOT = re.compile(r"\[IMAGE (\d+): (.*?)(?:\.\s*)?(?:Ready: media/\S+|Screenshot needed[^\]]*)\]$")


def inline(t: str) -> str:
    t = html.escape(t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)


def segments(md: str) -> tuple[str, list[dict]]:
    lines = md.split("\n")
    title = lines[0][2:].strip() if lines and lines[0].startswith("# ") else ""
    segs, buf, para, ul, ol = [], [], [], [], []

    def flush():
        if para:
            buf.append("<p>" + inline(" ".join(para)) + "</p>")
        if ul:
            buf.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in ul) + "</ul>")
        if ol:
            buf.append("<ol>" + "".join(f"<li>{inline(x)}</li>" for x in ol) + "</ol>")
        para.clear(); ul.clear(); ol.clear()

    def push():
        flush()
        if buf:
            segs.append({"t": "html", "v": "\n".join(buf)})
            buf.clear()

    i = 1 if title else 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            lang, j = line[3:].strip() or "text", i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            push()
            segs.append({"t": "code", "lang": lang, "v": "\n".join(lines[i + 1:j])})
            i = j + 1
            continue
        m = SLOT.match(line.strip())
        if m:
            flush()
            buf.append(f"<p>&gt;&gt;&gt; IMAGE {m.group(1)} GOES HERE: {html.escape(m.group(2).strip(' .'))} &lt;&lt;&lt;</p>")
        elif line.startswith("## "):
            flush(); buf.append(f"<h2>{inline(line[3:])}</h2>")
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
    push()
    return title, segs


def self_test() -> int:
    md = ("# How I set it up\n\nIntro **bold** and `code`.\n\n## Step 1\n\n- one\n- two\n\n```bash\nrun it\n```\n\n"
          "[IMAGE 1: the dialog. Ready: media/a.png]\n\nAfter.\n\n```json\n{\"a\": 1}\n```\n\nEnd.\n")
    title, segs = segments(md)
    checks = {
        "title": title == "How I set it up",
        "order": [s["t"] for s in segs] == ["html", "code", "html", "code", "html"],
        "inline": "<b>bold</b>" in segs[0]["v"] and "<code>code</code>" in segs[0]["v"],
        "list": "<ul><li>one</li><li>two</li></ul>" in segs[0]["v"],
        "code kept": segs[1] == {"t": "code", "lang": "bash", "v": "run it"},
        "image marker": "&gt;&gt;&gt; IMAGE 1 GOES HERE: the dialog &lt;&lt;&lt;" in segs[2]["v"],
        "helpers exist": HELPERS.is_file() and "__fillCode" in HELPERS.read_text(),
    }
    print(json.dumps({"ok": all(checks.values()), "checks": checks}, indent=1))
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("post", nargs="?", type=Path, help="the post folder holding x.md")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.post or not a.out:
        ap.error("POST_DIR and --out are required")
    title, segs = segments((a.post / "x.md").read_text(encoding="utf-8"))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "segments.json").write_text(json.dumps({"title": title, "segments": segs}, indent=1), encoding="utf-8")
    (a.out / "load.js").write_text("window.__segs=" + json.dumps(segs) + ";\n" + HELPERS.read_text(encoding="utf-8"),
                                   encoding="utf-8")
    kinds = [s["t"] for s in segs]
    print(json.dumps({"ok": True, "title": title, "segments": len(segs), "code_blocks": kinds.count("code"),
                      "image_markers": sum(s["v"].count("IMAGE ") for s in segs if s["t"] == "html"),
                      "out": str(a.out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
