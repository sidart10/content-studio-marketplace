#!/usr/bin/env python3
"""Stand-alone posts: a written piece that is its own post, not cut from a video (X post, X long post, X thread, X Article,
LinkedIn post, carousel, quote card). Each one is a folder under
workspace/1-Projects/PROJ-2026-10-standalone-posts/posts/<POST id>/ holding post.yaml and one draft per platform. The
content calendar and Studio read post.yaml, so a stand-alone post shows there like any other post.

Run from the workspace root:

  P=tools.writing.posts.standalone_post
  python3 -m $P new <idea id> --sid-said "his words" [--format x-long-post linkedin-post carousel ...] [--slot PLAN.json:S7]
  python3 -m $P set <POST id> --platform x --format x-long-post [--ask thesis]        # change a piece's format or ask
  python3 -m $P set <POST id> --platform linkedin --video exports/master/<scene>--publish-master--<aspect>--r001.mp4
      # the post goes out with this video (a promoted master in the project; X video posts go by hand)
  python3 -m $P export <POST id> [--render]   # posting-clean bodies (and rendered slides/cards) under the project's publish/social/
  python3 -m $P plan <POST id> --platform x   # the exact publish-video command for this piece, or why it goes out by hand
  python3 -m $P status <POST id> --platform x --status draft|ready|posted [--url URL] [--sid-said "his words"]
  python3 -m $P list

Formats and the platforms they go to (one piece per platform per post):
  x-post, x-long-post, x-thread, x-article -> x        linkedin-post -> linkedin
  carousel -> instagram and linkedin (a PDF document; X and TikTok copies by hand or Muse, as month_plan.py tree)
  quote-card -> linkedin and instagram (x by hand)

post.yaml (written by `new`; the writer fills hook_options, claims and the ask while drafting):
  id, idea, title, angle, sid_said, created, pillar, stage, point (the idea's point in one sentence), slot, resource
  (BOFU only: the real resource), claims:
  [{id, text, source, kind: url|idea-evidence|own-post|sid}], platforms: {<platform>: {format, draft, status, ask,
  hook_options: [{theme, line, curiosity, identification}] x3, hook (1-3, the chosen option), reply (X self-reply
  link), first_comment (LinkedIn link), slides (carousel copy spec), card (quote-card copy spec), video (a promoted
  master the post carries), body, body_sha256, route: treg|paste}}.

Drafts are plain text (no frontmatter). A thread's posts are separated by a line holding only `---`; an Article starts
with `# Title` and uses `## ` section headings. `export` writes what publish-video posts: the body with comments and
headings removed, under <project>/publish/social/<POST id>/, because post_content.py only takes files from publish/.
`export` (and post_batch.py) also keep each draft revision's text at <POST>/_revs/<rev>.md, never overwritten.
`ready` and `posted` are Sid's calls (`--sid-said`); `ready` also needs validate_post.py to pass and a fresh export.
Posting itself stays with publish-video (only on his send it, verified live).

Env (fixtures and evals only): STANDALONE_POSTS_PROJECT moves the container project, IDEA_BANK_DIR the idea bank.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root
from tools.shared.workspace_layout import creator_profile, resolve_layout
from tools.posting.shared.transport import active_transport

PLUGIN = plugin_root()
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402
from tools.writing.posts.social_text import lint_caption, post_body, render_caption_lint, strip_invisible  # noqa: E402
from tools.planning.calendar import content_types as ct  # noqa: E402

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402

ROOT = PLUGIN.parent
HERE = Path(__file__).resolve().parent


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


def posts_dir() -> Path:
    override = globals().get("POSTS")
    if override is not None:
        return Path(override)
    return standalone_project() / "posts"


def default_accounts() -> dict[str, str]:
    profile = creator_profile()
    defaults = profile.get("default_accounts") or {}
    handles = profile.get("handles") or {}
    fallback = str(profile.get("handle") or profile.get("brand_name") or "")
    return {
        "x": str(defaults.get("x") or handles.get("x") or fallback),
        "linkedin": str(defaults.get("linkedin") or handles.get("linkedin") or fallback),
        "instagram": str(defaults.get("instagram") or handles.get("instagram") or fallback),
    }


def __getattr__(name: str):
    if name == "PROJECT":
        return standalone_project()
    if name == "POSTS":
        return posts_dir()
    if name == "ACCOUNTS":
        return default_accounts()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

FORMAT_PLATFORMS = {
    "x-post": ["x"], "x-long-post": ["x"], "x-thread": ["x"], "x-article": ["x"],
    "linkedin-post": ["linkedin"], "carousel": ["instagram", "linkedin"], "quote-card": ["linkedin", "instagram"],
}
FORMATS = list(FORMAT_PLATFORMS)
PLATFORMS = ["x", "linkedin", "instagram"]
# idea-bank format tags -> the default written format for a stand-alone post (the writer may change it with `set`)
IDEA_FORMATS = {t: t for t in ct.WRITTEN}
# calendar slot formats (plan-content-month) -> written formats: the new type names one to one; legacy ("x", "post") is an
# x-post (as month_plan.normalize_format) and "thread" an x-thread. A thread slot in a plan Sid approved is his ask
# (weekly targets: x-thread 0.5 a week), so it stays a thread.
SLOT_FORMATS = {**{(p, t): t for t, ps in FORMAT_PLATFORMS.items() for p in ps},
                ("x", "post"): "x-post", ("x", "thread"): "x-thread", ("linkedin", "post"): "linkedin-post"}


def slot_format(slot: dict) -> str | None:
    """The written format for a plan slot, or None when it isn't one this platform takes (pass --format)."""
    p, f = slot.get("platform"), str(slot.get("format") or "").lower()
    if slot.get("article") and p == "x":
        return "x-article"
    t = SLOT_FORMATS.get((p, f)) or ct.normalize(f, p)
    return t if (p, t) in SLOT_FORMATS else None
STATUSES = ["draft", "ready", "posted"]
STAGE_ASK = {"tofu": "thesis", "mofu": "thesis", "bofu": "comment-resource"}

AGENTS_MD = """---
status: active
created: {today}
project-type: content
stakeholders: [Sid]
parent_hq: content-creation
last_doc_audit: {today}
---

# PROJ-2026-10-standalone-posts

Sid's stand-alone written posts (X posts, long posts, threads, Articles, LinkedIn posts, carousels, quote cards): ideas
from the idea bank that are a post on their own, not cut from a video. One folder per post under `posts/`, made by
`tools.writing.posts.standalone_post`; posting-clean bodies under `publish/social/`.

## Project-specific rules

- A post folder exists only after Sid picks the idea (or approves the calendar slot) and says to make it;
  `standalone_post.py new` links it back to the idea bank.
- Drafts follow `write-social-posts`, the format guides in `studio-plugin/references/post-formats/` and `VOICE.md`;
  one topic and one clear point per post.
- `ready` and `posted` are Sid's calls. Nothing posts without his send it; posted links are verified live.
- Posts cut from a video stay in that video's `publish/social/`, not here.
"""

MEMORY_MD = """# Memory — PROJ-2026-10-standalone-posts

Append-only decision log. Never rewrite entries — only add new ones below.

---

## {today} — Stand-alone posts get their own home
Decision: ideas routed to a stand-alone post (no video) live here, one folder per post.
Why: Sid, 2026-10-18, asked to split the picked ideas into what goes through video and what is a post on its own.

---
"""


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archive_rev(folder: Path, text: str) -> str:
    """Keep one draft revision's text at <post>/_revs/<rev>.md and return the rev (post_batch.draft_rev: the first 10 hex
    of the draft file's sha256, the key Sid's batch verdicts carry). Drafts are edited in place, so this is the only copy
    of a draft he asked to change; an existing rev file is never overwritten. _revs/ is git-ignored."""
    rev = hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]
    out = folder / "_revs" / f"{rev}.md"
    if not out.exists():
        out.parent.mkdir(exist_ok=True)
        out.write_text(text, encoding="utf-8")
    return rev


def bank(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "tools.research.ideas.idea_bank", *args], capture_output=True, text=True, cwd=ROOT)


def bank_idea(idea: str) -> dict:
    out = bank("show", idea)
    if out.returncode:
        sys.exit(out.stderr.strip() or out.stdout.strip())
    return json.loads(out.stdout)


def load(post: str) -> tuple[Path, dict]:
    path = posts_dir() / post / "post.yaml"
    if not path.is_file():
        sys.exit(f"no stand-alone post {post}; `list` shows them")
    return path, yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def save(path: Path, data: dict) -> None:
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")


def slug(post: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", post.lower()).strip("-")


def slot_spec(spec: str) -> str:
    return spec.rpartition(":")[0]


def read_slot(spec: str) -> dict:
    plan, _, sid = spec.rpartition(":")
    if not plan or not Path(plan).is_file():
        sys.exit(f"--slot needs PLAN.json:S<n>; no plan file '{plan}'")
    data = json.loads(Path(plan).read_text(encoding="utf-8"))
    slot = next((s for s in data.get("slots", []) if s.get("id") == sid), None)
    if not slot:
        sys.exit(f"no slot {sid} in {plan}")
    if data.get("status") != "approved":
        sys.exit(f"{plan} is '{data.get('status')}'; only a slot in a plan Sid approved becomes a post")
    return {"plan": rel(Path(plan).resolve()), **slot}


def piece(fmt: str, platform: str, stage: str | None, ask: str | None) -> dict:
    p = {"format": fmt, "draft": f"{platform}.md", "status": "draft", "ask": ask or STAGE_ASK.get(stage or "", "thesis"),
         "hook_options": [], "hook": None}
    if fmt == "carousel":
        p["slides"] = "carousel/slides.json"
    if fmt == "quote-card":
        p["card"] = "card/card.json"
    p["route"] = route(fmt, platform)
    return p


def route(fmt: str, platform: str, video: str | None = None) -> str:
    """'direct' or 'treg' when post_content.py can post it, 'paste' when manual posting is required."""
    if fmt == "quote-card":           # one image: X is text only, LinkedIn takes 2-20 images, Instagram only carousels
        return "paste"
    if platform == "x" and (video or fmt in ("x-thread", "x-article", "carousel")):   # treg's X connection is text only
        return "paste"
    return "direct" if active_transport() == "direct" else "treg"


def check_video(rel_path: str) -> str:
    """A post's video is a promoted master in the container project's exports/master/ (post_content.py uploads nothing else)."""
    proj = standalone_project()
    m = (proj / rel_path).resolve()
    if not m.is_file() or not m.is_relative_to((proj / "exports/master").resolve()) or "--publish-master--" not in m.name:
        sys.exit(f"{rel_path}: a post's video is a promoted master under {rel(proj)}/exports/master/ (promote_master.py)")
    if not m.with_suffix(".verify.json").is_file():
        sys.exit(f"{rel_path} has no verify.json beside it; promote it with promote_master.py")
    return str(m.relative_to(proj))


def c_new(a) -> int:
    i = bank_idea(a.idea)
    slot = read_slot(a.slot) if a.slot else None
    if i["status"] not in ("make", "shortlisted") and not slot:
        sys.exit(f"{a.idea} is '{i['status']}'; only an idea Sid picked (or an approved calendar slot) becomes a post")
    if slot and slot.get("idea") not in (None, a.idea):
        sys.exit(f"slot {slot['id']} is for idea {slot.get('idea')}, not {a.idea}")
    pieces: dict[str, dict] = {}
    if a.format:
        for f in a.format:
            for p in (a.platform or FORMAT_PLATFORMS[f]):
                if p in pieces:
                    sys.exit(f"two formats for {p}; a post has one piece per platform")
                pieces[p] = {"format": f}
    elif slot:
        f = slot_format(slot)
        if not f:
            sys.exit(f"slot {slot['id']} is a {slot['platform']} {slot['format']}; pass --format")
        pieces[slot["platform"]] = {"format": f}
    else:
        for tag in i.get("formats") or []:
            if tag in IDEA_FORMATS:
                f = IDEA_FORMATS[tag]
                for p in (a.platform or FORMAT_PLATFORMS[f]):
                    pieces.setdefault(p, {"format": f})
    if not pieces:
        sys.exit(f"{a.idea} has no written format; pass --format")
    stage = (slot or {}).get("stage") or i.get("stage")
    pillar = (slot or {}).get("pillar") or i.get("pillar")
    today = datetime.date.today()
    post = f"POST-{today:%Y-%m}-" + "-".join(re.sub(r"[^a-z0-9]+", "-", a.idea.lower()).strip("-").split("-")[:8])
    proj_dir, pdir = standalone_project(), posts_dir()
    if (pdir / post).exists():
        sys.exit(f"{post} already exists")
    if not proj_dir.exists():
        pdir.mkdir(parents=True)
        (proj_dir / "AGENTS.md").write_text(AGENTS_MD.format(today=today), encoding="utf-8")
        (proj_dir / "memory.md").write_text(MEMORY_MD.format(today=today), encoding="utf-8")
        print(f"created {rel(proj_dir)} (run /reindex to list it)", file=sys.stderr)
    (pdir / post).mkdir(parents=True)
    data = {"id": post, "idea": a.idea, "title": i["title"], "angle": i.get("angle"), "sid_said": a.sid_said,
            "created": today.isoformat(), "pillar": pillar, "stage": stage, "point": None,
            "slot": {k: slot.get(k) for k in ("plan", "id", "date", "platform", "format", "hook_theme", "ask")} if slot else None,
            "resource": None, "claims": [],
            "platforms": {p: piece(v["format"], p, stage, (slot or {}).get("ask") if slot and slot["platform"] == p else None)
                          for p, v in pieces.items()}}
    save(pdir / post / "post.yaml", data)
    done = bank("promote", a.idea, "--post", post, *(["--slot", str(Path(slot_spec(a.slot)).resolve()) + ":" + slot["id"]] if slot else []))
    if done.returncode:   # the bank refused: take back the folder made above, so no half-made post is left
        shutil.rmtree(pdir / post)
        sys.exit(done.stderr.strip() or done.stdout.strip())
    bank("catalog")
    print(json.dumps({"ok": True, "post": post, "folder": rel(pdir / post), "platforms": list(pieces),
                      "formats": {p: v["format"] for p, v in pieces.items()}, "stage": stage, "pillar": pillar,
                      "next": "write the drafts with write-social-posts, fill hook_options, claims and ask in post.yaml, "
                              "then validate_post.py"}))
    return 0


def c_set(a) -> int:
    path, data = load(a.post)
    plats = data.setdefault("platforms", {})
    old = plats.get(a.platform) or {}
    if a.format:
        if a.platform not in FORMAT_PLATFORMS[a.format] and not (a.format == "quote-card" and a.platform == "x"):
            sys.exit(f"{a.format} doesn't go to {a.platform} ({', '.join(FORMAT_PLATFORMS[a.format])})")
        new = piece(a.format, a.platform, data.get("stage"), a.ask or old.get("ask"))
        new.update({k: v for k, v in old.items() if k in ("hook_options", "hook", "status", "sid_said", "video")})
        plats[a.platform] = new
    elif a.ask:
        if a.platform not in plats:
            sys.exit(f"{a.post} has no {a.platform} piece")
        plats[a.platform]["ask"] = a.ask
    if a.video is not None:
        if a.platform not in plats:
            sys.exit(f"{a.post} has no {a.platform} piece")
        if a.video == "none":
            plats[a.platform].pop("video", None)
        else:
            plats[a.platform]["video"] = check_video(a.video)
    if a.platform in plats:
        v = plats[a.platform]
        v["route"] = route(v["format"], a.platform, v.get("video"))
    if a.drop:
        plats.pop(a.platform, None)
    save(path, data)
    print(json.dumps({"ok": True, "post": a.post, "platforms": {p: v["format"] for p, v in plats.items()}}))
    return 0


def export_piece(post: str, folder: Path, p: str, v: dict, render: bool) -> dict:
    """Write the posting-clean body for one piece under <project>/publish/social/<post>/ and return what changed."""
    proj_dir = standalone_project()
    out_dir = proj_dir / "publish/social" / post
    out_dir.mkdir(parents=True, exist_ok=True)
    draft = folder / v["draft"]
    if not draft.is_file():
        return {"platform": p, "skipped": f"no draft {v['draft']}"}
    raw = draft.read_text(encoding="utf-8")
    rev = archive_rev(folder, raw)   # the batch page keys Sid's verdict by this rev
    text = strip_invisible(raw)[0]
    fmt = v["format"]
    base = f"{slug(post)}-{p}"
    if fmt == "x-thread":
        posts = [post_body(x) for x in re.split(r"(?m)^---\s*$", text) if post_body(x)]
        body = "\n\n".join(f"===== post {n} of {len(posts)}{' (reply to the one above)' if n > 1 else ''} =====\n\n{t}"
                           for n, t in enumerate(posts, 1)) + "\n"
        target = out_dir / f"{base}-thread.paste.txt"
    elif fmt == "x-article":
        body = re.sub(r"<!--.*?-->", "", re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S), flags=re.S).strip() + "\n"
        target = out_dir / f"{base}-article.paste.md"
    else:
        body = post_body(text) + "\n"
        target = out_dir / (f"{base}.paste.txt" if v.get("route") == "paste" else f"{base}.txt")
    target.write_text(body, encoding="utf-8")
    res = {"platform": p, "body": rel(target), "rev": rev}
    # The link goes out under the post (X self-reply, LinkedIn first comment): Studio and post_content.py send this file.
    link = v.get("reply" if p == "x" else "first_comment") if p in ("x", "linkedin") else None
    if link and v.get("route") != "paste" and fmt not in ("x-thread", "x-article"):
        reply = out_dir / f"{p}-reply.txt"
        reply.write_text(str(link).strip() + "\n", encoding="utf-8")
        res["reply"] = rel(reply)
    v["body"] = str(target.relative_to(proj_dir))
    v["body_sha256"] = sha256(target)
    if render and fmt in ("carousel", "quote-card"):
        spec = folder / v.get("slides" if fmt == "carousel" else "card", "")
        if not spec.is_file():
            res["render"] = f"no {spec.name}"
        else:
            kind = "carousel" if fmt == "carousel" else "card"
            media = out_dir / f"{slug(post)}-{kind}"
            cmd = [sys.executable, "-m", "tools.writing.posts.render_slides", str(spec), "--out", str(media)]
            if fmt == "carousel":
                cmd += ["--pdf", f"{slug(post)}-carousel"]
            r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
            res["render"] = (r.stdout or r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr).strip() else r.returncode
            if r.returncode == 0:
                v["media"] = str(media.relative_to(proj_dir))
    return res


def c_export(a) -> int:
    path, data = load(a.post)
    results = [export_piece(a.post, path.parent, p, v, a.render) for p, v in (data.get("platforms") or {}).items()
               if not a.platform or p == a.platform]
    save(path, data)
    print(json.dumps({"ok": True, "post": a.post, "exported": results}, ensure_ascii=False))
    return 0


def plan_line(post: str, p: str, v: dict, data: dict | None = None) -> str:
    fmt = v["format"]
    proj_dir = standalone_project()
    proj = proj_dir.name
    accounts = default_accounts()
    if not v.get("body"):
        return f"run `standalone_post.py export {post}` first"
    if v.get("route") == "paste" and v.get("video") and p == "x":
        return (f"X video posts can't go through treg (its X connection is text only): post {v['body']} by hand "
                f"with the video {v['video']} attached, then `releases.py record {proj} --master {v['video']} "
                f"--platform x --account {accounts[p]} --url <live url> --posted-at <iso> --posted-by creator`")
    if v.get("route") == "paste":
        what = {"x-thread": "X threads (post_content.py has no reply chaining)", "x-article": "X Articles",
                "carousel": "X images (treg's X connection is text only)",
                "quote-card": {"x": "X images (treg's X connection is text only)",
                               "linkedin": "Single LinkedIn images (post_content.py takes 2-20)",
                               "instagram": "Single Instagram images (post_content.py takes carousels of 2-10)"}[p]}[fmt]
        kind = {"x-thread": "thread", "x-article": "article", "carousel": "carousel"}.get(fmt, "image")
        tags = "".join(f" --{k} {(data or {})[k]}" for k in ("pillar", "stage") if (data or {}).get(k))
        return (f"{what} can't post through treg: paste {v['body']} by hand, then "
                f"`releases.py record {proj} --draft {v['body']} --kind {kind} --format {fmt}{tags} "
                f"--platform {p} --account {accounts[p]} --url <live url> --posted-at <iso> --posted-by creator`")
    cmd = f"python3 -m tools.posting.post_content plan --project {proj} --platform {p} --caption-file {v['body']}"
    media = proj_dir / v["media"] if v.get("media") else None
    if fmt == "carousel" and media:
        if p == "linkedin":
            pdf = next(media.glob("*.pdf"), None)
            cmd += f" --document {pdf.relative_to(proj_dir)}" if pdf else "  # render the PDF first (export --render)"
        else:
            pngs = sorted((media / "png").glob("*.png"))
            cmd += " --images " + " ".join(str(x.relative_to(proj_dir)) for x in pngs)
    elif fmt == "carousel":
        cmd += "  # render first: export --render"
    elif v.get("video"):
        cmd += f" --master {v['video']}"
    return cmd


def c_plan(a) -> int:
    _, data = load(a.post)
    v = (data.get("platforms") or {}).get(a.platform)
    if not v:
        sys.exit(f"{a.post} has no {a.platform} piece")
    print(plan_line(a.post, a.platform, v, data))
    if v.get("reply") or v.get("first_comment"):
        print(f"then, by hand: {'self-reply' if a.platform == 'x' else 'first comment'} with {v.get('reply') or v.get('first_comment')}")
    return 0


def c_status(a) -> int:
    path, data = load(a.post)
    plat = (data.get("platforms") or {}).get(a.platform)
    if plat is None:
        sys.exit(f"{a.post} has no {a.platform} draft")
    if a.status in ("ready", "posted") and not (a.sid_said or "").strip():
        sys.exit(f"'{a.status}' is Sid's call: --sid-said needs his words")
    if a.status == "posted" and not a.url:
        sys.exit("posted needs the live --url")
    if a.status != "draft" and not (path.parent / plat["draft"]).is_file():
        sys.exit(f"no draft {plat['draft']} yet")
    if a.status == "ready":
        draft = path.parent / plat["draft"]
        cleaned, _ = strip_invisible(draft.read_text(encoding="utf-8"))
        draft.write_text(cleaned, encoding="utf-8")
        result = lint_caption(post_body(cleaned), a.platform)
        print(render_caption_lint(result), file=sys.stderr)
        if result["verdict"] == "FIX":
            sys.exit(f"{plat['draft']} fails the caption lint; fix it before marking ready")
        check = subprocess.run([sys.executable, "-m", "tools.writing.posts.validate_post", a.post, "--platform", a.platform], capture_output=True, text=True, cwd=ROOT)
        print(check.stdout.strip(), file=sys.stderr)
        if check.returncode:
            sys.exit(f"{a.post} {a.platform} fails validate_post.py; fix it before marking ready")
    plat.update({k: v for k, v in (("status", a.status), ("url", a.url), ("sid_said", a.sid_said)) if v})
    if a.status == "ready":
        plat["ready_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    save(path, data)
    print(a.post, a.platform, a.status)
    return 0


def c_list(a) -> int:
    pdir = posts_dir()
    for path in sorted(pdir.glob("*/post.yaml")) if pdir.is_dir() else []:
        d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        plats = ", ".join(f"{p} {v.get('format', '')} {v.get('status')}{'' if (path.parent / v['draft']).is_file() else ' (no draft yet)'}"
                          for p, v in (d.get("platforms") or {}).items())
        print(f"{d.get('id')}  {d.get('stage') or '-'}  {d.get('title')}  [{plats}]")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("new"); s.add_argument("idea"); s.add_argument("--sid-said", required=True)
    s.add_argument("--format", nargs="+", choices=FORMATS)
    s.add_argument("--platform", nargs="+", choices=PLATFORMS, help="limit the formats to these platforms")
    s.add_argument("--slot", help="PLAN.json:S7, a slot in a plan Sid approved (plan-content-month)")
    s = sp.add_parser("set"); s.add_argument("post"); s.add_argument("--platform", required=True, choices=PLATFORMS)
    s.add_argument("--format", choices=FORMATS); s.add_argument("--ask"); s.add_argument("--drop", action="store_true")
    s.add_argument("--video", help="a promoted master (exports/master/...) the post goes out with, or 'none'; on X it goes by hand")
    s = sp.add_parser("export"); s.add_argument("post"); s.add_argument("--platform", choices=PLATFORMS)
    s.add_argument("--render", action="store_true", help="also render carousel slides and quote cards (local Chrome)")
    s = sp.add_parser("plan"); s.add_argument("post"); s.add_argument("--platform", required=True, choices=PLATFORMS)
    s = sp.add_parser("status"); s.add_argument("post"); s.add_argument("--platform", required=True, choices=PLATFORMS)
    s.add_argument("--status", required=True, choices=STATUSES); s.add_argument("--url"); s.add_argument("--sid-said")
    sp.add_parser("list")
    a = ap.parse_args()
    return {"new": c_new, "set": c_set, "export": c_export, "plan": c_plan, "status": c_status, "list": c_list}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
