#!/usr/bin/env python3
"""The weekly post batch: every stand-alone draft due in a week, laid out in each platform's look (X, LinkedIn,
Instagram with the carousel slides), with its three hooks, claims, validator notes and how it goes out, plus
Approve / Changes / Drop buttons and a note per piece. Published with `capabilities: {"db": {}, "user": {}}`, the page
saves each piece's decision to the artifact database, collection `decisions`, doc `<POST id>--<platform>`, fields
post, platform, format, draft_rev, verdict (approve|changes|drop|null), note, updated_at (and `earlier`, the note left
on a previous draft). Each piece shows "Saved" only after the write resolves; localStorage is the backup and "Copy my
decisions" the fallback. The page marks nothing ready: `standalone_post.py status ... ready --sid-said "<his words>"`
does, only from his words.

Reading Sid's decisions (Claude): ArtifactData action "list", collection "decisions", on the published page URL; save
the result to a file and run `decisions` to match each one to the current draft. A verdict counts only when its
draft_rev equals the current draft's rev; anything else is a note on an earlier draft (context, never a verdict).

  B=tools.writing.posts.post_batch
  python3 -m $B list --week 2026-10-26                       # the week's pieces (Monday date), JSON
  python3 -m $B page --week 2026-10-26 --out .state/review-pages/posts-2026-10-26.html [--all-drafts] [--posts POST ...]
  python3 -m $B decisions --from decisions.json [--posts POST ...]   # ArtifactData list output -> current vs earlier-draft
  python3 -m $B --self-test

A piece belongs to the week of its calendar slot date, else the post's `date`, else the day it was created.
`--all-drafts` adds every piece still in draft whatever its date. The page uses the review page kit
(tools.review.review_page build + check); images are inlined as small JPEGs so the artifact stands alone.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import datetime
import json
import os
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

HERE = Path(__file__).resolve().parent
PLUGIN = plugin_root()
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402
from tools.writing.posts import validate_post as vp  # noqa: E402
from tools.writing.posts.social_text import post_body  # noqa: E402
from tools.shared.workspace_layout import resolve_layout

ROOT = PLUGIN.parent
TEMPLATE = (plugin_root() / "skills/write-social-posts") / "assets/batch-page.html"


def standalone_project() -> Path:
    override = globals().get("PROJECT")
    if override is not None:
        return Path(override)
    env = os.environ.get("STANDALONE_POSTS_PROJECT")
    if env:
        return Path(env)
    layout = resolve_layout()
    if layout.mode == "split":
        return layout.projects_dir / "standalone-posts"
    return layout.projects_dir / "PROJ-2026-10-standalone-posts"


def __getattr__(name: str):
    if name == "PROJECT":
        return standalone_project()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def post_date(d: dict) -> str:
    return str((d.get("slot") or {}).get("date") or d.get("date") or d.get("created") or "")


def pieces_for(week: str | None, all_drafts: bool, only: list[str] | None) -> list[tuple[Path, dict, str, dict]]:
    start = datetime.date.fromisoformat(week) if week else None
    out = []
    for path in sorted((standalone_project() / "posts").glob("POST-*/post.yaml")) if (standalone_project() / "posts").is_dir() else []:
        d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if only and d.get("id") not in only:
            continue
        day = post_date(d)
        in_week = bool(start and day and start <= datetime.date.fromisoformat(day[:10]) < start + datetime.timedelta(days=7))
        for p, v in (d.get("platforms") or {}).items():
            if only or in_week or (all_drafts and v.get("status") == "draft"):
                out.append((path.parent, d, p, v))
    return out


def jpeg_uri(png: Path) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "x.jpg"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(png), "-vf", "scale=432:-1", "-q:v", "5", str(out)], capture_output=True)
        data = out.read_bytes() if r.returncode == 0 and out.is_file() else png.read_bytes()
        kind = "jpeg" if r.returncode == 0 else "png"
    return f"data:image/{kind};base64," + base64.b64encode(data).decode()


def piece_data(folder: Path, d: dict, p: str, v: dict) -> dict:
    from tools.writing.posts import standalone_post as sp
    draft = folder / v.get("draft", f"{p}.md")
    text = draft.read_text(encoding="utf-8") if draft.is_file() else "(no draft yet)"
    fmt = v.get("format")
    pc = {"platform": p, "format": fmt, "ask": v.get("ask"), "route": v.get("route"), "hook": v.get("hook"),
          "hook_options": v.get("hook_options") or [], "reply": v.get("reply") or v.get("first_comment"), "status": v.get("status")}
    if fmt == "x-thread":
        pc["posts"] = vp.split_thread(text)
    elif fmt == "x-article":
        lines = text.strip().splitlines()
        pc["article_title"] = lines[0][2:] if lines and lines[0].startswith("# ") else d.get("title")
        pc["text"] = "\n".join(lines[1:]).strip()
    else:
        pc["text"] = post_body(text)
    media = standalone_project() / v["media"] if v.get("media") else None
    if media and media.is_dir():
        pc["images"] = [jpeg_uri(x) for x in sorted((media / "png").glob("*.png"))]
        info = media / "render.json"
        pc["alt"] = json.loads(info.read_text(encoding="utf-8")).get("alt") if info.is_file() else []
    reports = [r for r in vp.check_post(folder, p) if r.label.startswith(p)]
    pc["verdict"] = reports[0].verdict if reports else "FIX"
    pc["checks"] = [f"{c['status']} {c['check']}: {c['detail']}" for r in reports for c in r.checks if c["status"] != "PASS"]
    pc["plan"] = sp.plan_line(d["id"], p, v)
    # the draft's revision: the page keys saved picks and notes by it, so a redrafted piece starts blank
    # (a v1 note resurfaced on the redone batch, 2026-10-18)
    pc["rev"] = draft_rev(text)
    if draft.is_file():
        sp.archive_rev(folder, text)   # <POST>/_revs/<rev>.md: the text this verdict will be about
    return pc


def draft_rev(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


def current_revs(only: list[str] | None) -> dict[str, str]:
    """`<POST id>--<platform>` -> the rev of the draft on disk now (the same hash the page shows)."""
    out = {}
    proj = standalone_project()
    for folder, d, p, v in pieces_for(None, False, only) if only else [
            (path.parent, dd, pp, vv) for path in sorted((proj / "posts").glob("POST-*/post.yaml"))
            for dd in [yaml.safe_load(path.read_text(encoding="utf-8")) or {}] for pp, vv in (dd.get("platforms") or {}).items()]:
        draft = folder / v.get("draft", f"{p}.md")
        out[f"{d['id']}--{p}"] = draft_rev(draft.read_text(encoding="utf-8") if draft.is_file() else "(no draft yet)")
        if draft.is_file():
            from tools.writing.posts import standalone_post as sp
            sp.archive_rev(folder, draft.read_text(encoding="utf-8"))
    return out


def load_decisions(raw) -> list[dict]:
    """Accept ArtifactData list output in any of its plain shapes: a list, {docs|documents|items: [...]}, each entry
    either the body itself or {id, data: body}."""
    if isinstance(raw, dict):
        raw = next((raw[k] for k in ("docs", "documents", "items", "results") if isinstance(raw.get(k), list)), [raw])
    out = []
    for e in raw or []:
        if not isinstance(e, dict):
            continue
        body = e.get("data") if isinstance(e.get("data"), dict) else e
        doc = str(e.get("id") or e.get("doc_id") or "").split("/")[-1] or f"{body.get('post')}--{body.get('platform')}"
        out.append({**body, "doc": doc})
    return out


def match_decisions(decisions: list[dict], revs: dict[str, str]) -> dict:
    current, stale, unknown = [], [], []
    for x in decisions:
        row = {k: x.get(k) for k in ("doc", "post", "platform", "draft_rev", "verdict", "note", "updated_at")}
        if x["doc"] not in revs:
            unknown.append(row)
        elif x.get("draft_rev") == revs[x["doc"]]:
            current.append(row)
        else:
            stale.append({**row, "current_rev": revs[x["doc"]]})
        if isinstance(x.get("earlier"), dict) and (x["earlier"].get("verdict") or x["earlier"].get("note")):
            stale.append({"doc": x["doc"], **x["earlier"], "current_rev": revs.get(x["doc"]), "kept_as": "earlier"})
    return {"record": current, "earlier_draft_notes_only": stale, "not_a_current_piece": unknown,
            "rule": "record a verdict only from 'record' (draft_rev matches the draft on disk), in Sid's words; "
                    "earlier-draft notes are context, never a verdict"}


def sid_picks(decisions: list[dict], revs: dict[str, str]) -> list[dict]:
    """Sid's pairs from the batch, for the writing critic's calibration (agents/writing-critic.md): an approve on the
    current draft (rev Y) whose `earlier` holds a changes or drop verdict on rev X, with X's text kept in _revs/, means
    he picked Y over X. Appends each new pair once to <POST>/critic.jsonl and returns the lines it appended."""
    from tools.shared.io import now_local_seconds
    added = []
    for x in decisions:
        e = x.get("earlier") if isinstance(x.get("earlier"), dict) else {}
        y, old = x.get("draft_rev"), e.get("draft_rev")
        if (x["doc"] not in revs or y != revs[x["doc"]] or x.get("verdict") != "approve"
                or e.get("verdict") not in ("changes", "drop") or not old or old == y):
            continue
        post, _, platform = x["doc"].rpartition("--")
        folder = standalone_project() / "posts" / (x.get("post") or post)
        if not (folder / "_revs" / f"{old}.md").is_file():
            continue
        log = folder / "critic.jsonl"
        seen = [json.loads(s) for s in log.read_text(encoding="utf-8").splitlines() if s.strip()] if log.is_file() else []
        platform = x.get("platform") or platform
        if any(s.get("event") == "sid_pick" and s.get("platform") == platform and s.get("pick") == y and s.get("over") == [old]
               for s in seen):
            continue
        line = {"event": "sid_pick", "at": now_local_seconds(), "post": folder.name, "platform": platform, "pick": y,
                "over": [old], "sid_said": x.get("note") or "", "over_verdict": e.get("verdict"),
                "over_said": e.get("note") or "", "source": "batch"}
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
        added.append(line)
    return added


def c_decisions(a) -> int:
    raw = json.loads(Path(a.from_).read_text(encoding="utf-8"))
    decisions, revs = load_decisions(raw), current_revs(a.posts)
    out = match_decisions(decisions, revs)
    out["sid_picks_logged"] = sid_picks(decisions, revs)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


def build_data(week: str | None, all_drafts: bool, only: list[str] | None) -> dict:
    posts: dict[str, dict] = {}
    for folder, d, p, v in pieces_for(week, all_drafts, only):
        post = posts.setdefault(d["id"], {"id": d["id"], "title": d.get("title"), "angle": d.get("angle"), "stage": d.get("stage"),
                                          "pillar": d.get("pillar"), "date": post_date(d), "claims": d.get("claims") or [],
                                          "spin_offs": d.get("spin_offs") or [], "pieces": []})
        post["pieces"].append(piece_data(folder, d, p, v))
    n = sum(len(x["pieces"]) for x in posts.values())
    label = f"week of {week}" if week else "drafts"
    return {"week": week, "batch": week or ("posts-" + hashlib.sha256(" ".join(sorted(posts)).encode()).hexdigest()[:8]),
            "title": f"Posts for the {label}" if week else "Post drafts",
            "lede": f"{n} piece(s) in {len(posts)} post(s). Each is shown the way the feed shows it, folded where the platform folds it. "
                    "Pick Approve, Changes or Drop and add a note; each piece says Saved once Claude can read it.",
            "meta": f"Built {datetime.datetime.now().astimezone():%Y-%m-%d %H:%M}. Drafts only; nothing posts without your send it.",
            "posts": sorted(posts.values(), key=lambda x: (x["date"], x["id"]))}


def c_list(a) -> int:
    print(json.dumps([{"post": d["id"], "platform": p, "format": v.get("format"), "status": v.get("status"), "date": post_date(d)}
                      for _, d, p, v in pieces_for(a.week, a.all_drafts, a.posts)], indent=1))
    return 0


def write_page(data: dict, out: Path) -> Path:
    src = out.with_suffix(".src.html")
    src.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    src.write_text(TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/{}", payload), encoding="utf-8")
    for cmd in (["check", str(src)], ["build", str(src), "--out", str(out)]):
        r = subprocess.run([sys.executable, "-m", "tools.review.review_page", *cmd], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(ROOT)})
        if r.returncode:
            sys.exit(f"review_page.py {cmd[0]} failed: {(r.stdout or r.stderr).strip()[:400]}")
    return out


def c_page(a) -> int:
    data = build_data(a.week, a.all_drafts, a.posts)
    out = write_page(data, Path(a.out))
    print(json.dumps({"ok": True, "out": str(out), "posts": len(data["posts"]),
                      "pieces": sum(len(p["pieces"]) for p in data["posts"]), "size_kb": out.stat().st_size // 1024}))
    return 0


def self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "PROJ"
        folder = proj / "posts/POST-2026-10-demo"
        folder.mkdir(parents=True)
        (folder / "x.md").write_text(vp.GOOD["x-long-post"] + "\n", encoding="utf-8")
        (folder / "linkedin.md").write_text(vp.GOOD["linkedin-post"] + "\n", encoding="utf-8")
        yaml.safe_dump({"id": "POST-2026-10-demo", "title": "Demo", "created": "2026-10-27", "stage": "tofu", "pillar": "2", "claims": [],
                        "spin_offs": [{"type": "quote-card", "line_or_angle": "One page. Not even full.", "why": "a line worth keeping"}],
                        "platforms": {"x": {"format": "x-long-post", "draft": "x.md", "status": "draft", "ask": "thesis", "route": "treg",
                                            "hook_options": vp.HOOKS, "hook": 1},
                                      "linkedin": {"format": "linkedin-post", "draft": "linkedin.md", "status": "draft", "ask": "thesis", "route": "treg"}}},
                       (folder / "post.yaml").open("w"))
        global PROJECT
        PROJECT = proj
        os.environ["STANDALONE_POSTS_PROJECT"] = str(proj)
        vp.PROJECT = proj
        data = build_data("2026-10-26", False, None)
        empty = build_data("2026-11-02", False, None)
        out = write_page(data, Path(tmp) / "page.html")
        html = out.read_text(encoding="utf-8")
        ok = (len(data["posts"]) == 1 and len(data["posts"][0]["pieces"]) == 2 and not empty["posts"]
              and "POST-2026-10-demo" in html and "/* @kit */" not in html
              and data["posts"][0]["spin_offs"][0]["type"] == "quote-card" and "Spin-offs to pick" in html)
        # the page saves to the artifact database and shows the real save state per piece
        db_path = all(k in html for k in ('claude.use("db")', 'collection("decisions")', ".doc(id).set(body)", "draft_rev",
                                          '"Saved"', "Not saved — retrying", "Not saved — copy below", "localStorage",
                                          "Copy my decisions", "Note on an earlier draft"))
        # saved only after the write resolves: the "saved" state is set after the awaited set()
        js = html[html.index(".doc(id).set(body)"):]
        db_path = db_path and js.index('saveState[id] = "saved"') < js.index("catch (e)")
        revs = current_revs(None)
        rx = data["posts"][0]["pieces"][0]
        m = match_decisions(load_decisions({"docs": [
            {"id": "decisions/POST-2026-10-demo--" + rx["platform"], "data": {"post": "POST-2026-10-demo", "platform": rx["platform"], "draft_rev": rx["rev"], "verdict": "approve", "note": "ok"}},
            {"id": "POST-2026-10-demo--linkedin", "data": {"draft_rev": "0000000000", "verdict": "changes", "note": "old"}}]}), revs)
        matched = len(m["record"]) == 1 and m["record"][0]["verdict"] == "approve" and len(m["earlier_draft_notes_only"]) == 1
        # draft history: every rev the page showed is kept in _revs/, never overwritten; a changes-then-approve pair
        # becomes one sid_pick line in critic.jsonl (logged once), and a pair whose old text is missing logs nothing
        from tools.writing.posts import standalone_post as sp
        sp.PROJECT, sp.POSTS = proj, proj / "posts"
        revs_dir = folder / "_revs"
        r1 = next(p["rev"] for p in data["posts"][0]["pieces"] if p["platform"] == "linkedin")
        kept = all((revs_dir / f"{p['rev']}.md").is_file() for p in data["posts"][0]["pieces"])
        (revs_dir / "0123456789.md").write_text("first text\n", encoding="utf-8")
        kept = kept and sp.archive_rev(folder, "other text\n") != "0123456789" and \
            (revs_dir / "0123456789.md").read_text(encoding="utf-8") == "first text\n"
        (folder / "linkedin.md").write_text(vp.GOOD["linkedin-post"] + "\n\nOne more short line.\n", encoding="utf-8")
        exported = sp.export_piece("POST-2026-10-demo", folder, "linkedin",
                                   yaml.safe_load((folder / "post.yaml").read_text())["platforms"]["linkedin"], False)
        r2 = current_revs(None)["POST-2026-10-demo--linkedin"]
        kept = kept and exported.get("rev") == r2 and (revs_dir / f"{r2}.md").is_file() and r1 != r2
        verdicts = load_decisions([
            {"id": "POST-2026-10-demo--linkedin", "data": {"post": "POST-2026-10-demo", "platform": "linkedin", "draft_rev": r2,
             "verdict": "approve", "note": "better, shorter", "earlier": {"draft_rev": r1, "verdict": "changes", "note": "too long"}}},
            {"id": "POST-2026-10-demo--x", "data": {"post": "POST-2026-10-demo", "platform": "x", "draft_rev": rx["rev"],
             "verdict": "approve", "earlier": {"draft_rev": "ffffffffff", "verdict": "changes", "note": "no text kept"}}}])
        first, again = sid_picks(verdicts, current_revs(None)), sid_picks(verdicts, current_revs(None))
        log = [json.loads(s) for s in (folder / "critic.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
        picks = (len(first) == 1 and not again and len(log) == 1 and log[0]["pick"] == r2 and log[0]["over"] == [r1]
                 and log[0]["sid_said"] == "better, shorter" and log[0]["source"] == "batch" and log[0]["event"] == "sid_pick")
        ok = ok and db_path and matched and kept and picks
        print(json.dumps({"passed": ok, "db_path": db_path, "decisions_match": matched, "revs_kept": kept, "sid_picks": picks,
                          "pieces": [(p["platform"], p["verdict"]) for p in data["posts"][0]["pieces"]]}))
        return 0 if ok else 1


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp_ = ap.add_subparsers(dest="cmd", required=True)
    dp = sp_.add_parser("decisions", help="match saved page decisions (ArtifactData list output) to the current drafts")
    dp.add_argument("--from", dest="from_", required=True)
    dp.add_argument("--posts", nargs="+")
    for name in ("list", "page"):
        s = sp_.add_parser(name)
        s.add_argument("--week", help="Monday of the week, YYYY-MM-DD")
        s.add_argument("--all-drafts", action="store_true")
        s.add_argument("--posts", nargs="+")
        if name == "page":
            s.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "decisions":
        return c_decisions(a)
    if not (a.week or a.all_drafts or a.posts):
        sys.exit("give --week, --all-drafts or --posts")
    return {"list": c_list, "page": c_page}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
