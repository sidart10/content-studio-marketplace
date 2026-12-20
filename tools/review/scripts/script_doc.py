#!/usr/bin/env python3
"""Show a video's script as a Claude Doc, read Sid's edits back, and apply only what he accepts.

    script_doc.py render PROJECT [--script FILE]      doc markdown for the script (stdout)
    script_doc.py sections PROJECT                    JSON: section ids, headings, visuals, spoken words
    script_doc.py pull PROJECT --doc-md FILE          JSON: per-section diff of the doc against script.md
                                                      (FILE: markdown, the Docs read XML, or the saved read response)
    script_doc.py apply PROJECT --doc-md FILE --sections B2,B4 --sid-said "Sid's exact words"
    script_doc.py link PROJECT --doc-id ID --url URL  record the linked doc in reviews/review-docs.json
    script_doc.py artifact PROJECT --out FILE.html    the script as one self-contained page (review page kit inlined) to publish as a Claude Code
                                                      artifact (Sid comments on it natively and sends them to Claude)

Every command takes --script FILE (relative to PROJECT) for a project whose script isn't script.md, such as a working
draft. `link --script FILE` remembers it as the doc's `source`, so later commands, script_notes.py and script_review.py
find it without the flag. Without either, the script is script.md.

script.md stays the source of truth (it owns locked wording). The doc is a view of it: one `##` per beat or section,
the bracketed visual notes in italics, the spoken words as paragraphs. In script.md a section starts at a `## Heading`
or at a line that is only a bold label (`**1. Hook**`); a bold label ending in a colon (`**Sid VO:**`) is not a heading.
Sections named Fact notes, Notes, Sources or References are kept in the doc but marked `notes` and never counted as
spoken words. A script with no spoken section is an error, never an empty doc. `pull` reads the doc text back with the same
parser and reports which sections' spoken words differ, word by word. `apply` writes only the spoken words of the
sections named with --sections, keeps headings, visual notes and comments as they are, snapshots the old script to
_snapshots/, and, when the script was locked, records a new lock version with Sid's words in the manifest `script:`
block (and, for Shorts, in short-script.json: beats[].text, sid_edits, approvals.script_lock). Nothing is applied
without --sid-said. Section ids: Shorts use their B1... ids; long-form headings get S0 (first unnumbered section),
S1... (numbered "## 1. ..."), close ("## Close"), else a slug of the heading.
"""
from __future__ import annotations

import argparse
import datetime
import difflib
import json
import re
import sys
from pathlib import Path

from tools.shared.hashing import sha256_file  # noqa: E402
from tools.shared.io import atomic_write_json, now_local_seconds  # noqa: E402
from tools.review import review_page, review_server  # noqa: E402

FRONT = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
BOLD_LABEL = re.compile(r"^\*\*([^*]*[^*:\s][^*]*?)\*\*$")       # a line that is only **1. Hook**, not **Sid VO:**
NOTES_HEADING = re.compile(r"^(fact[- ]?notes?|notes|sources?|source notes|references|citations)\b", re.IGNORECASE)


class NoSpokenSections(ValueError):
    """The script parsed into zero sections with spoken words."""


def heading_text(line: str) -> str | None:
    """The heading of a cleaned line that starts a section (`## X` or a bold-only label `**X**`), else None."""
    if line.startswith("## "):
        return line[3:].strip()
    m = BOLD_LABEL.match(line)
    if m and not m.group(1).rstrip().endswith(":"):
        return m.group(1).strip()
    return None


def is_notes(heading: str) -> bool:
    return bool(NOTES_HEADING.match(heading.strip()))


def front_matter(text: str) -> dict:
    m = FRONT.match(text)
    out = {}
    for line in (m.group(1).splitlines() if m else []):
        if ":" in line and not line.startswith((" ", "\t")):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def section_id(heading: str, seen: set) -> str:
    m = re.match(r"(B\d+)\b", heading)
    if m:
        sid = m.group(1)
    elif heading.strip().lower() == "close":
        sid = "close"
    elif re.match(r"\d+\.", heading):
        sid = "S" + heading.split(".", 1)[0]
    elif "S0" not in seen:
        sid = "S0"
    else:
        sid = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")[:40] or "section"
    base, n = sid, 2
    while sid in seen:
        sid = f"{base}-{n}"; n += 1
    seen.add(sid)
    return sid


def clean_line(line: str) -> str:
    """Strip the doc's markdown decoration so a doc line and a script.md line compare equal."""
    s = line.strip()
    s = s.replace("\\[", "[").replace("\\]", "]").replace("\\*", "*").replace("\\_", "_")
    s = re.sub(r"^\*(\[.*\])\*$", r"\1", s)            # *[visual]* -> [visual]
    s = re.sub(r"^_(\[.*\])_$", r"\1", s)
    return s


def parse(text: str, source: str = "script", require_spoken: bool = True) -> dict:
    """{title, preamble[], sections:[{id, heading, notes, visuals[], spoken, lines[]}]} from script.md or doc markdown.

    Raises NoSpokenSections when no non-notes section has spoken words (pass require_spoken=False to allow it)."""
    body = FRONT.sub("", text, count=1)
    title, preamble, sections, seen, cur = "", [], [], set(), None
    in_comment = False
    for raw in body.splitlines():
        line = clean_line(raw)
        if in_comment or line.startswith("<!--"):
            in_comment = "-->" not in line
            (cur["lines"] if cur else preamble).append(("comment", raw))
            continue
        heading = heading_text(line)
        if heading is not None:
            cur = dict(id=section_id(heading, seen), heading=heading, notes=is_notes(heading), visuals=[], spoken_lines=[], lines=[])
            sections.append(cur)
            continue
        if line.startswith("# ") and not title and cur is None:
            title = line[2:].strip(); continue
        if cur is None:
            preamble.append(("text", raw)); continue
        if not line:
            cur["lines"].append(("blank", raw))
        elif line.startswith("[") and line.endswith("]"):
            cur["visuals"].append(line); cur["lines"].append(("visual", raw))
        elif line.startswith(">") or line.startswith("|"):
            cur["lines"].append(("other", raw))               # doc-only callouts or tables are not spoken words
        else:
            cur["spoken_lines"].append(line); cur["lines"].append(("spoken", raw))
    for s in sections:
        s["paragraphs"] = s.pop("spoken_lines")
        s["spoken"] = " ".join(s["paragraphs"])
    if require_spoken and not any(s["spoken"] and not s["notes"] for s in sections):
        found = ", ".join(repr(s["heading"]) for s in sections) or "none"
        raise NoSpokenSections(
            f"{source}: no spoken sections found (sections: {found}). Sections start at a '## Heading' line or a line that "
            "is only a bold label like '**1. Hook**'; Fact notes / Sources sections don't count as spoken.")
    return dict(title=title, preamble=preamble, sections=sections)


def spoken_words(doc: dict) -> int:
    return sum(len(words(s["spoken"])) for s in doc["sections"] if not s["notes"])


def doc_text(path: str) -> str:
    """The doc as markdown, from a markdown file, the Docs `read` XML, or the whole saved `read` response (JSON)."""
    raw = Path(path).read_text(encoding="utf-8")
    if raw.lstrip().startswith("{"):
        d = json.loads(raw)
        raw = (d.get("data") or d).get("xml", "")
    if not raw.lstrip().startswith("<doc"):
        return raw
    import xml.etree.ElementTree as ET
    out = []
    for para in ET.fromstring(raw).iter("paragraph"):
        parts = []
        for t in para.iter("text"):
            it = t.find("italic")
            txt = "".join(t.itertext())
            parts.append(f"*{txt}*" if it is not None and txt.strip() else txt)
        text = "".join(parts).strip()
        level = para.get("heading")
        if level:
            text = "#" * int(level) + " " + text
        out += [text, ""]
    return "\n".join(out)


def words(s: str) -> list[str]:
    return s.split()


def word_diff(a: str, b: str) -> list[dict]:
    wa, wb = words(a), words(b)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=wa, b=wb, autojunk=False).get_opcodes():
        if op != "equal":
            out.append(dict(op=op, before=" ".join(wa[i1:i2]), after=" ".join(wb[j1:j2]),
                            context=" ".join(wa[max(0, i1 - 4):i1])))
    return out


def script_path(project: str | Path, script: str | None = None) -> Path:
    """The script file: --script FILE, else the `source` remembered by `link --script`, else script.md."""
    p = Path(project).resolve()
    if not script:
        try:
            docs = review_server.resolve_contained(p, "reviews/review-docs.json")
        except ValueError:
            docs = None
        if docs is not None and docs.is_file():
            script = (json.loads(docs.read_text(encoding="utf-8")).get("script") or {}).get("source")
    target = script or "script.md"
    try:
        return review_server.resolve_contained(p, target)
    except ValueError:
        raise SystemExit(f"--script must be inside the project: {target}")


def project_paths(project: str, script: str | None = None) -> dict:
    p = Path(project).resolve()
    return dict(root=p, script=script_path(p, script), packet=p / "short-script.json", manifest=p / "content-manifest.yaml",
                docs=p / "reviews" / "review-docs.json")


def lock_state(paths: dict) -> dict:
    text = paths["script"].read_text(encoding="utf-8")
    fm = front_matter(text)
    st = dict(status=fm.get("status", "draft"), version=None)
    if paths["packet"].is_file():
        pk = json.loads(paths["packet"].read_text(encoding="utf-8"))
        lock = (pk.get("approvals") or {}).get("script_lock") or {}
        st.update(status=pk.get("status", st["status"]), version=lock.get("version"), target_seconds=pk.get("target_seconds"))
    if paths["manifest"].is_file():
        block = manifest_script_block(paths["manifest"].read_text(encoding="utf-8"))
        st["version"] = st["version"] or block.get("version")
        st["locked_at"] = block.get("locked_at")
    return st


def manifest_script_block(text: str) -> dict:
    m = re.search(r"^script:\n((?:[ \t]+.*\n|\n)*)", text, re.MULTILINE)
    out = {}
    for line in (m.group(1).splitlines() if m else []):
        mm = re.match(r"^  ([a-z_]+): (.*)$", line)
        if mm:
            out[mm.group(1)] = mm.group(2).strip().strip('"')
    return out


# ---------- render ----------

def cmd_render(a) -> int:
    paths = project_paths(a.project, a.script)
    doc = parse(paths["script"].read_text(encoding="utf-8"), str(paths["script"]))
    st = lock_state(paths)
    lines = [f"# {doc['title'] or paths['root'].name}", ""]
    state = "Locked" if st["status"] == "locked" else st["status"].title()
    bits = [state + (f" {st['version']}" if st.get("version") else "")]
    if st.get("locked_at"):
        bits.append(f"locked {st['locked_at'][:10]}")
    if st.get("target_seconds"):
        bits.append(f"target {st['target_seconds']} s")
    bits.append(f"{spoken_words(doc)} spoken words")
    lines += [" · ".join(bits) + ". Highlight words and comment; Claude proposes changes in the thread and edits"
              " the script only after you say yes.", ""]
    for s in doc["sections"]:
        lines += [f"## {s['heading']}", ""]
        for kind, raw in s["lines"]:
            line = clean_line(raw)
            if kind == "visual":
                lines += [f"*{line.replace('[', chr(92) + '[').replace(']', chr(92) + ']')}*", ""]
            elif kind == "spoken":
                lines += [line, ""]
    sys.stdout.write("\n".join(lines).rstrip() + "\n")
    return 0


def cmd_sections(a) -> int:
    path = project_paths(a.project, a.script)["script"]
    doc = parse(path.read_text(encoding="utf-8"), str(path))
    print(json.dumps([dict(id=s["id"], heading=s["heading"], visuals=s["visuals"], spoken=s["spoken"], words=len(words(s["spoken"])),
                           **({"notes": True} if s["notes"] else {})) for s in doc["sections"]],
                     indent=1, ensure_ascii=False))
    print(f"{spoken_words(doc)} spoken words in {sum(1 for s in doc['sections'] if not s['notes'])} sections", file=sys.stderr)
    return 0


# ---------- pull ----------

def compare(script_text: str, doc_text: str) -> list[dict]:
    sa, sb = parse(script_text, "script")["sections"], parse(doc_text, "doc")["sections"]
    by_doc = {s["id"]: s for s in sb}
    out = []
    for s in sa:
        d = by_doc.pop(s["id"], None)
        if d is None:
            out.append(dict(id=s["id"], heading=s["heading"], status="missing_in_doc")); continue
        same = words(s["spoken"]) == words(d["spoken"])
        row = dict(id=s["id"], heading=s["heading"], status="same" if same else "changed")
        if d["heading"] != s["heading"]:
            row["doc_heading"] = d["heading"]
        if not same:
            row.update(script=s["spoken"], doc=d["spoken"], diff=word_diff(s["spoken"], d["spoken"]))
        if d["visuals"] != s["visuals"]:
            row["visuals_changed"] = dict(script=s["visuals"], doc=d["visuals"])
        out.append(row)
    for d in by_doc.values():
        out.append(dict(id=d["id"], heading=d["heading"], status="added_in_doc", doc=d["spoken"]))
    return out


def cmd_pull(a) -> int:
    paths = project_paths(a.project, a.script)
    rows = compare(paths["script"].read_text(encoding="utf-8"), doc_text(a.doc_md))
    link = json.loads(paths["docs"].read_text(encoding="utf-8")).get("script", {}) if paths["docs"].is_file() else {}
    now = sha256_file(paths["script"])
    result = dict(project=paths["root"].name, script_sha256=now,
                  script_changed_since_sync=bool(link.get("synced_sha256")) and link.get("synced_sha256") != now,
                  changed=[r["id"] for r in rows if r["status"] != "same"], sections=rows)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


# ---------- apply ----------

def rewrite(script_text: str, doc_text: str, ids: set) -> tuple[str, list[dict]]:
    """Replace the spoken lines of the named sections with the doc's spoken words; everything else stays byte for byte.

    Paragraph by paragraph: the i-th spoken line takes the doc's i-th paragraph, so paragraph breaks and the visual notes
    between them stay where they are. Extra doc paragraphs go after the section's last spoken line; missing ones drop
    that script line and the blank line before it."""
    doc = {s["id"]: s for s in parse(doc_text, "doc")["sections"]}
    head = FRONT.match(script_text)
    prefix = head.group(0) if head else ""
    lines = script_text[len(prefix):].split("\n")
    out, edits, seen, cur = [], [], set(), None
    old_spoken: dict = {}
    used, anchor = 0, None          # doc paragraphs written in this section; out index to add leftovers after
    in_comment = False

    def flush():
        if cur in ids and used < len(doc[cur]["paragraphs"]):
            extra = []
            for para in doc[cur]["paragraphs"][used:]:
                extra += ["", para]
            at = anchor + 1 if anchor is not None else len(out)
            out[at:at] = extra

    for raw in lines:
        line = clean_line(raw)
        if in_comment or line.startswith("<!--"):
            in_comment = "-->" not in line; out.append(raw); continue
        heading = heading_text(line)
        if heading is not None:
            flush()
            cur = section_id(heading, seen); used = 0; out.append(raw); anchor = len(out) - 1; continue
        is_spoken = cur is not None and line and not (line.startswith("[") and line.endswith("]")) and not line.startswith(("#", ">", "|"))
        if cur in ids and is_spoken:
            old_spoken.setdefault(cur, []).append(line)
            paras = doc[cur]["paragraphs"]
            if used < len(paras):
                out.append(paras[used]); anchor = len(out) - 1
            elif out and not out[-1].strip():
                out.pop()
            used += 1
            continue
        out.append(raw)
    flush()
    for sid in ids:
        before = " ".join(old_spoken.get(sid, []))
        edits.append(dict(beat=sid, before=before, after=doc[sid]["spoken"]))
    return prefix + "\n".join(out), edits


def bump_manifest(text: str, new_version: str, new_sha: str, at: str, sid_said: str, old: dict) -> str:
    m = re.search(r"^script:\n((?:[ \t]+.*\n|\n)*)", text, re.MULTILINE)
    if not m:
        return text
    block = m.group(1)
    q = lambda s: json.dumps(s, ensure_ascii=False)  # noqa: E731
    for key, val in (("sha256", q(new_sha)), ("version", new_version), ("locked_at", q(at)), ("locked_by", "Sid"), ("sid_said", q(sid_said))):
        if re.search(rf"^  {key}: .*$", block, re.MULTILINE):
            block = re.sub(rf"^  {key}: .*$", lambda _m, k=key, v=val: f"  {k}: {v}", block, count=1, flags=re.MULTILINE)
    prev = f"    - {{version: {old.get('version')}, sha256: {q(old.get('sha256'))}, at: {q(old.get('locked_at'))}, sid_said: {q(old.get('sid_said', ''))}}}\n"
    if re.search(r"^  previous_locks:\n", block, re.MULTILINE):
        block = re.sub(r"^  previous_locks:\n", lambda _m: "  previous_locks:\n" + prev, block, count=1, flags=re.MULTILINE)
    elif re.search(r"^  previous_locks: \[\]", block, re.MULTILINE):
        block = re.sub(r"^  previous_locks: \[\]\n?", lambda _m: "  previous_locks:\n" + prev, block, count=1, flags=re.MULTILINE)
    else:
        trail = len(block) - len(block.rstrip("\n"))
        block = block.rstrip("\n") + "\n  previous_locks:\n" + prev + "\n" * max(0, trail - 1)
    return text[: m.start(1)] + block + text[m.end(1):]


def next_version(v: str | None) -> str:
    m = re.match(r"v(\d+)", v or "")
    return f"v{int(m.group(1)) + 1}" if m else "v1"


def cmd_apply(a) -> int:
    paths = project_paths(a.project, a.script)
    ids = {x.strip() for x in a.sections.split(",") if x.strip()}
    script_text = paths["script"].read_text(encoding="utf-8")
    doc_md = doc_text(a.doc_md)
    rows = {r["id"]: r for r in compare(script_text, doc_md)}
    bad = sorted(i for i in ids if i not in rows or rows[i]["status"] not in ("changed", "same"))
    if bad:
        raise SystemExit(f"cannot apply {', '.join(bad)}: not a section present in both the script and the doc")
    unchanged = sorted(i for i in ids if rows[i]["status"] == "same")
    ids -= set(unchanged)
    if not ids:
        print(json.dumps(dict(applied=[], unchanged=unchanged, note="nothing to apply")))
        return 0
    new_text, edits = rewrite(script_text, doc_md, ids)
    st = lock_state(paths)
    old_sha = sha256_file(paths["script"])
    today = datetime.date.today().isoformat()
    at = now_local_seconds()
    locked = st["status"] == "locked"
    new_version = next_version(st.get("version")) if locked else st.get("version")
    snap = paths["root"] / "_snapshots" / f"{today}-before-{new_version or 'edit'}-{paths['script'].stem}.md"
    n = 2
    while snap.exists():
        snap = snap.with_name(f"{today}-before-{new_version or 'edit'}-{paths['script'].stem}-{n}.md"); n += 1
    snap.parent.mkdir(parents=True, exist_ok=True)
    snap.write_text(script_text, encoding="utf-8")
    if locked:
        new_text = re.sub(r"Locked \d{4}-\d{2}-\d{2} \(v\d+\)", f"Locked {today} ({new_version})", new_text, count=1)
    paths["script"].write_text(new_text, encoding="utf-8")
    new_sha = sha256_file(paths["script"])
    if paths["packet"].is_file():
        pk = json.loads(paths["packet"].read_text(encoding="utf-8"))
        by_id = {b.get("id"): b for b in pk.get("beats", [])}
        for e in edits:
            if e["beat"] in by_id:
                by_id[e["beat"]]["text"] = e["after"]
            pk.setdefault("sid_edits", []).append(dict(e, at=at, sid_said=a.sid_said, via="review-video-script doc"))
        if locked:
            lock = pk.setdefault("approvals", {}).get("script_lock") or {}
            pk["approvals"]["script_lock"] = dict(status="approved", approved_by="Sid", at=at, script_sha256=new_sha,
                                                  version=new_version, sid_said=a.sid_said,
                                                  previous=dict(sha256=lock.get("script_sha256", old_sha), at=lock.get("at"), version=lock.get("version")))
        atomic_write_json(paths["packet"], pk, ensure_ascii=False)
    if locked and paths["manifest"].is_file():
        mtext = paths["manifest"].read_text(encoding="utf-8")
        old = manifest_script_block(mtext)
        old.setdefault("sha256", old_sha)
        paths["manifest"].write_text(bump_manifest(mtext, new_version, new_sha, at, a.sid_said, old), encoding="utf-8")
    print(json.dumps(dict(applied=sorted(ids), unchanged=unchanged, edits=edits, snapshot=str(snap.relative_to(paths["root"])),
                          old_sha256=old_sha, new_sha256=new_sha, relocked_as=new_version if locked else None,
                          next=("re-run the script validator; anything rendered from the old script (narration, timing, cuts) "
                                "is now bound to the old hash")), indent=1, ensure_ascii=False))
    return 0


def cmd_artifact(a) -> int:
    paths = project_paths(a.project)
    doc = parse(paths["script"].read_text(encoding="utf-8"), str(paths["script"]))
    st = lock_state(paths)
    led = paths["root"] / "reviews" / "script-notes.json"
    notes = []
    for n in (json.loads(led.read_text(encoding="utf-8"))["notes"] if led.is_file() else []):
        prop = next((h for h in reversed(n["history"]) if h["event"] == "proposed"), None)
        said = n["creator_said"] if n.get("creator_said") is not None else (n.get("sid_said") or "")
        notes.append(dict(id=n["id"], beat=n["anchor"]["beat"], quote=n["anchor"].get("quote", ""), creator_said=said, sid_said=said,
                          status=n["status"], before=(prop or {}).get("before"), after=(prop or {}).get("after")))
    data = dict(title=doc["title"] or paths["root"].name, status=st["status"], version=st.get("version"),
                as_of=datetime.date.today().isoformat(), script_sha256=sha256_file(paths["script"]),
                sections=[dict(id=s["id"], heading=s["heading"], visuals=s["visuals"], spoken=s["spoken"], notes=s["notes"]) for s in doc["sections"]],
                notes=notes)
    tpl = (Path(__file__).resolve().parents[1] / "resources" / "script-artifact.html").read_text(encoding="utf-8")
    html = tpl.replace("__TITLE__", paths["root"].name).replace(
        "<script>", "<script>window.__SCRIPT__ = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";</script>\n<script>", 1)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    review_page.build(out, out)   # inline the review page kit (references/review-pages/kit.css)
    print(f"wrote {a.out} ({len(html.encode()) // 1024} KiB) from script.md {data['script_sha256'][:12]}: publish it as an artifact")
    return 0


def cmd_link(a) -> int:
    paths = project_paths(a.project, a.script)
    d = json.loads(paths["docs"].read_text(encoding="utf-8")) if paths["docs"].is_file() else {}
    d[a.surface] = dict(doc_id=a.doc_id, url=a.url, synced_sha256=sha256_file(paths["script"]) if a.surface == "script" else None,
                        synced_at=now_local_seconds())
    if a.surface == "script" and paths["script"].name != "script.md":
        d[a.surface]["source"] = paths["script"].relative_to(paths["root"]).as_posix()
    atomic_write_json(paths["docs"], d, ensure_ascii=False)
    print(f"linked {a.surface} doc {a.doc_id}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("render", "sections"):
        p = sub.add_parser(name); p.add_argument("project")
    p = sub.add_parser("pull"); p.add_argument("project"); p.add_argument("--doc-md", required=True)
    p = sub.add_parser("apply"); p.add_argument("project"); p.add_argument("--doc-md", required=True)
    p.add_argument("--sections", required=True); p.add_argument("--sid-said", required=True)
    p = sub.add_parser("artifact"); p.add_argument("project"); p.add_argument("--out", required=True)
    p = sub.add_parser("link"); p.add_argument("project"); p.add_argument("--doc-id", required=True); p.add_argument("--url", required=True)
    p.add_argument("--surface", default="script", choices=["script", "cut"])
    for p in sub.choices.values():
        p.add_argument("--script", help="script file relative to PROJECT (default: the linked doc's source, else script.md)")
    a = ap.parse_args()
    try:
        return dict(render=cmd_render, sections=cmd_sections, pull=cmd_pull, apply=cmd_apply, link=cmd_link, artifact=cmd_artifact)[a.cmd](a)
    except NoSpokenSections as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
