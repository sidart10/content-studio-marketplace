#!/usr/bin/env python3
"""Post a finished piece straight to Sid's own accounts through treg, then record it. Replaces pasting Muse prompts
(Sid, 2026-10-18: "build direct posting through treg ... replacing Muse").

    P=tools.posting.post_content
    python3 -m $P plan --project VID-... --platform tiktok --master exports/master/short--publish-master--9x16--r004.mp4 \
        --caption-file publish/muse/tiktok.txt --ai-generated yes
    tools/workspace/with-secrets.sh python3 -m $P send <same arguments> --send-it "<Sid's exact words>"

Platforms (all through treg's connections to Sid's accounts; credentials stay server-side):
  youtube    a video from --master (Short or long-form) with --title-file and --caption-file as the description;
             --channel main (default) or vlogs is checked against the connection before
             any upload; --publish-at <ISO> uploads private and lets YouTube publish it at that time; --cover sets
             the custom thumbnail after the upload (a refusal keeps YouTube's frame and is logged). Through Sid's
             own Google OAuth project when its
             login is configured, else treg's youtube-2 (shared app quota); --via own|treg forces one. --privacy
             private uploads private and records no release (make it public later with
             `python3 -m tools.posting.platforms.youtube.publish make-public <id> --send-it ...`). A public upload that
             comes back private (a lock) fails; more than 10 YouTube uploads in one Pacific day are refused.
  tiktok     a video from --master; --ai-generated yes|no is required (TikTok's AI label). Public posts are refused
             until TikTok approves treg's developer app (unaudited apps may post to private accounts only), so
             TikTok goes through Muse or by hand for now.
  instagram  a Reel from --master, or a carousel from --images (2 to 10, PNG or JPEG). --trial manual|auto posts the
             Reel as an Instagram Trial Reel (shown to non-followers first; Meta added trial_params to the Content
             Publishing API in Nov 2025): manual = Sid shares it to followers in the app, auto = Instagram shares it
             if it performs (SS_PERFORMANCE). A hook-variant / trial-reel master must say --trial. `stage` makes and
             checks the Instagram container (with --trial if given) and stops before publishing: a no-publish test.
  linkedin   text alone, a video (--master), images (--images, 1 to 20; one is a single-image post) or a PDF carousel (--document).
             Through our own LinkedIn client (the platforms.linkedin client, Sid's "social-media-manager" app, member
             token from its `login`, 60 days) when a token is set, else treg. `stage` uploads the media (a video is
             processed until AVAILABLE) and stops: nothing is posted. --reply-file posts the first comment
             under the new post (links and sources go there, never in the body). Later comments and replies on
             Sid's own posts: tools.posting.platforms.linkedin.comment.
  x          a video post from --master, or a text post from publish/social/ with 1 to 4 --images, through our own X client (the X client, Sid's own X
             developer app (pay-per-use); about
             $0.015 a post). --reply-file posts a self-reply under it (sources and links go there, never in the
             body). Without the X_* keys, --via treg, or for text: one text post from publish/social/ through treg
             (no media permission there). A video's caption is never posted without its video (Sid, 2026-10-18).
             `stage` uploads the video and lets X process it, then stops: nothing is posted. --in-reply-to <post
             id or x.com URL> posts the caption file (any file under publish/) as a text reply under that post and
             records no release; the post queue uses it for a reply sent later (post_queue add --reply-to, #74).

`plan` checks everything and sends nothing. `stage` (Instagram, X and LinkedIn) uploads and builds the container, waits until
Instagram has processed it, prints its id and stops: nothing is published, and an unpublished container expires. `send` needs --send-it with Sid's own words (AGENTS.md rule 8: nothing
goes out without his explicit authorization; a Studio "Post now" or "Schedule" press is recorded as
"[Studio] ..."). After the platform confirms, it records the release (releases.py record, tied to the master or
draft, posted_by claude, with the planner's --format / --pillar / --stage when post.yaml, the manifest or --format
says them) and prints the live URL. Media must come from the project's exports/master/ (a promoted
master with its verify.json) or publish/social/ (carousels, documents); nothing else is uploaded.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
import urllib.error
from pathlib import Path

from tools.planning.calendar import content_types
from tools.posting.platforms.instagram import client as ig_client
from tools.posting.platforms.instagram.publish import (
    IG_HOST_MAX, IG_URL_MAX, TRIAL_STRATEGY, ig_copy, ig_wait,
    send_instagram, send_instagram_meta, via_meta,
)
from tools.posting.platforms.linkedin.publish import (
    LINKEDIN_AUTHOR, LINKEDIN_HEADERS, li_escape, li_upload, send_linkedin,
)
from tools.posting.platforms.tiktok.publish import send_tiktok
from tools.posting.platforms.linkedin.publish import li_own
from tools.posting.platforms.x.publish import send_x, send_x_own, x_own
from tools.posting.platforms.youtube.publish import CHANNELS, send_youtube, uploads_today, use_own as yt_own
from tools.posting.shared.context import Refused, archive_dir, projects_dir, workspace_root
from tools.posting.shared.transport import CALLER, active_transport, host, jpeg, put_bytes, tc
from tools.shared import treg_client
from tools.shared.creator_context import ConfigError
from tools.shared.http_safety import HttpSafetyError
from tools.shared.paths import checkout_python_env
from tools.shared.workspace_layout import creator_profile, is_split_mode
from tools.writing.posts.social_text import lint_caption

def _default_accounts() -> dict[str, str]:
    if is_split_mode():
        return {}
    h = creator_profile().get("handles") or {}
    return {k: str(h[k]) for k in ("youtube", "tiktok", "instagram", "linkedin", "x") if h.get(k)}


ACCOUNTS = _default_accounts()


def _account_for(platform: str) -> str | None:
    if is_split_mode():
        return (creator_profile().get("handles") or {}).get(platform)
    return ACCOUNTS.get(platform)


def _projects_dir() -> Path:
    return globals().get("PROJECTS") or projects_dir()


def _root_dir() -> Path:
    return globals().get("ROOT") or (workspace_root() if is_split_mode() else workspace_root().parent)


def __getattr__(name: str):
    if name == "PROJECTS":
        return projects_dir()
    if name == "ROOT":
        return workspace_root() if is_split_mode() else workspace_root().parent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
LIMITS = {"x": 25000, "linkedin": 3000, "instagram": 2200, "tiktok": 2200, "youtube": 5000}
# A hook-variant master (write-short-script variants V1-V3, rendered by edit-vertical-short / compose-editorial-short) is
# an Instagram Trial Reel. The API has no trial-reel switch, so a variant posted here would land on the main feed.
# Detected by its scene-id (<scene>-hook-v1, <scene>-v2, <scene>-trial[-reel]) or its verify.json (variant, hook_variant,
# trial_reel, format trial-reel).
VARIANT_SCENE_RE = re.compile(r"(?:^|-)(?:hook-?v\d+|v[1-9]|trial(?:-reel)?)$")
TRIAL_REEL_REFUSAL = "post it as a Trial Reel with --trial manual|auto (or Sid posts it in the Instagram app)"
# A Hinglish language version (2026-11-23): its master's scene-id carries -hinglish. It posts to the same page as the
# English one (single Instagram page); `language: hinglish` is recorded on the post.
HINGLISH_SCENE_RE = re.compile(r"(?:^|-)hinglish(?:-|$)")


def master_language(master: Path | None) -> str | None:
    if not master:
        return None
    return "hinglish" if HINGLISH_SCENE_RE.search(master.name.split("--publish-master--")[0]) else "en"


def account_guard(a, s: dict) -> None:
    """Single Instagram page for every language: both masters post to main,
    as a Reel or a Trial Reel. This replaces the 2026-11-23 separate-page rule and its 2026-11-24 trial exception."""
    acct = getattr(a, "account", "main") or "main"
    if acct == "hinglish":
        raise Refused(ig_client.NO_HINGLISH_PAGE)
    if acct != "main" and a.platform != "instagram":
        raise Refused(f"--account {acct} is an Instagram page; {a.platform} posts from its one account")
    if a.platform != "instagram":
        return
    lang = master_language(s.get("media"))
    if lang and lang not in ig_client.INSTAGRAM_ACCOUNTS[acct]["languages"]:
        raise Refused(f"{s['media'].name} is a {lang} master; --account {acct} doesn't post that language")


# ---------- inputs ----------
def project_dir(name: str) -> Path:
    projects = _projects_dir()
    p = projects / name
    if not p.is_dir():
        archived = (projects.parent / "5-Archive" / name) if (projects.parent / "5-Archive").is_dir() else (archive_dir() / name)
        if archived.is_dir():
            raise Refused(f"{name} is archived. Bring it back first: python3 -m tools.workspace.archive_project restore {name} --sid-said \"...\"")
        raise Refused(f"no project {name} under {projects}")
    return p


def inside(proj: Path, rel: str, allowed: tuple[str, ...]) -> Path:
    path = (proj / rel).resolve()
    if not path.is_file():
        raise Refused(f"no file {rel} in {proj.name}")
    if not any(path.is_relative_to((proj / a).resolve()) for a in allowed):
        raise Refused(f"{rel}: only files under {' or '.join(allowed)} are posted")
    return path


def spec(a) -> dict:
    proj = project_dir(a.project)
    acct = getattr(a, "account", "main") or "main"
    if a.platform == "instagram":
        ig_client.use_account(acct)
        if acct != "main":
            a.via = "meta"   # treg holds one Instagram connection (the main page); other pages post through our own client
    s = {"project": proj.name, "platform": a.platform,
         "account": (ig_client.handle() if a.platform == "instagram" else _account_for(a.platform)),
         "instagram_account": acct if a.platform == "instagram" else None, "steps": [], "media": None,
         "images": [], "document": None}
    if a.master:
        m = inside(proj, a.master, ("exports/master",))
        if "--publish-master--" not in m.name:
            raise Refused(f"{a.master} is not a promoted publish master (promote_master.py names them <scene>--publish-master--<aspect>--rNNN.mp4)")
        if not m.with_suffix(".verify.json").is_file():
            raise Refused(f"{a.master} has no verify.json beside it; promote it with promote_master.py first")
        s["media"] = m
        s["variant"] = variant_marker(m)
    # posts/: a standalone post's own approved picture (PROJ-2026-10-standalone-posts/posts/POST-*/images/final/)
    s["images"] = [inside(proj, i, ("publish/social", "exports/master", "posts")) for i in a.images or []]
    if a.document:
        s["document"] = inside(proj, a.document, ("publish/social",))
    caption = inside(proj, a.caption_file, ("publish", "exports/master", "hinglish")).read_text(encoding="utf-8").strip() if a.caption_file else ""
    s["caption"] = caption
    s["title"] = inside(proj, a.title_file, ("publish", "exports/master")).read_text(encoding="utf-8").strip() if a.title_file else None
    # --cover (Sid 2026-10-18, cover A/B): Instagram Reel cover_url and YouTube custom thumbnail; TikTok takes only a frame
    s["cover"] = inside(proj, a.cover, ("exports/master",)) if getattr(a, "cover", None) else None
    if s["cover"] and a.platform not in ("instagram", "youtube"):
        raise Refused(f"--cover works on Instagram Reels and YouTube only; {a.platform} takes a frame of the video")
    p = a.platform
    if caption and len(caption) > LIMITS[p]:
        raise Refused(f"caption is {len(caption)} characters; {p} allows {LIMITS[p]}")
    # Same gate as lint_caption.py: no em/en dashes, hashtags or invisible characters ever go out (Sid 2026-10-18, after
    # the voice-clone Reel went live with three em dashes). Fix the caption file; social-humanize clean_text.py helps.
    for label, text in (("caption", caption), ("title", s["title"] or "")):
        failed = [c for c in lint_caption(text, p)["checks"] if c["status"] == "FAIL" and c["check"] in
                  ("DASHES", "HASHTAGS", "INVISIBLE")] if text else []
        if failed:
            raise Refused(f"{label} fails the caption lint: " + "; ".join(f"{c['check'].lower()} {c['detail']}" for c in failed)
                          + ". Fix the file (python3 -m tools.writing.clean_text), then post")
    if getattr(a, "reply_file", None) and p not in ("x", "linkedin"):
        raise Refused("--reply-file is an X self-reply or a LinkedIn first comment")
    if getattr(a, "reply_file", None) and p == "linkedin" and not li_own(a):
        raise Refused("LinkedIn: --reply-file (the first comment) needs our own LinkedIn client (run its login)")
    s["reply"] = inside(proj, a.reply_file, ("publish",)).read_text(encoding="utf-8").strip() if getattr(a, "reply_file", None) else None
    s["in_reply_to"] = reply_target(a)
    if p == "linkedin" and s["reply"]:
        failed = [c for c in lint_caption(s["reply"], p)["checks"] if c["status"] == "FAIL" and c["check"] in
                  ("DASHES", "HASHTAGS", "INVISIBLE")]
        if failed or len(s["reply"]) > 1250:
            raise Refused("LinkedIn first comment: " + ("; ".join(f"{c['check'].lower()} {c['detail']}" for c in failed)
                                                          or f"{len(s['reply'])} characters, over LinkedIn's 1,250"))
    if p == "x" and x_own(a):
        if s["document"]:
            raise Refused("X: our own client posts a video (--master), images (--images, 1 to 4) or text; not a document")
        if s["images"] and (s["media"] or len(s["images"]) > 4):
            raise Refused("X: one video, or 1 to 4 images, not both")
        if not caption:
            raise Refused("X: --caption-file is the post")
        if s["in_reply_to"]:   # a reply under a post that is already live: text, optionally with 1 to 4 images (the next
            # part of a carousel posted as an X thread, 2026-11-30); no video and no reply of its own
            if s["media"] or s["reply"]:
                raise Refused("X: --in-reply-to posts the caption file as a reply, with 1 to 4 --images at most; no --master or --reply-file")
        elif not s["media"] and not Path(a.caption_file).as_posix().lstrip("./").startswith("publish/social/"):
            raise Refused("X: this caption belongs to a video; give --master so the video goes with it (Sid, 2026-10-18)")
        for label, text in (("reply", s["reply"] or ""),):
            failed = [c for c in lint_caption(text, p)["checks"] if c["status"] == "FAIL" and c["check"] in
                      ("DASHES", "HASHTAGS", "INVISIBLE")] if text else []
            if failed:
                raise Refused(f"{label} fails the caption lint: " + "; ".join(f"{c['check'].lower()} {c['detail']}" for c in failed))
    elif p == "x":
        if s["reply"] or s["in_reply_to"]:
            raise Refused("X: --reply-file and --in-reply-to need our own X client (the X_* keys)")
        if s["media"] or s["images"] or s["document"]:
            raise Refused("X: treg's X connection can post text only (no media permission). Post the text, or reconnect X in treg with media.write")
        if not caption:
            raise Refused("X: --caption-file is the post")
        if not Path(a.caption_file).as_posix().lstrip("./").startswith("publish/social/"):
            raise Refused("X: only text posts from publish/social/ go to X through treg. This caption belongs to a video, "
                          "and X can't take the video (no media permission), so it is not posted as text alone (Sid, 2026-10-18)")
    elif p == "youtube":
        if getattr(a, "via", "auto") == "meta":
            raise Refused("YouTube: --via auto, own or treg")
        if not s["media"] or not s["title"]:
            raise Refused("YouTube needs --master and --title-file")
        if a.ai_generated not in ("yes", "no"):
            raise Refused("YouTube: say --ai-generated yes or no (YouTube's altered or synthetic content disclosure)")
        if len(s["title"]) > 100:
            raise Refused(f"YouTube title is {len(s['title'])} characters; the limit is 100")
    elif p == "tiktok":
        if not s["media"]:
            raise Refused("TikTok needs --master")
        if a.ai_generated not in ("yes", "no"):
            raise Refused("TikTok: say --ai-generated yes or no (TikTok's label for AI-generated content; it must be honest)")
    elif p == "instagram":
        fmt = planner_format(s, a)
        if (s.get("variant") or fmt.get("format") == "trial-reel") and not getattr(a, "trial", None):
            why = s.get("variant") or "its planner format is trial-reel"
            raise Refused(f"Instagram: {s['media'].name if s['media'] else 'this piece'} is a hook-variant / trial-reel master "
                          f"({why}); without --trial it would land on the main feed. {TRIAL_REEL_REFUSAL}")
        if getattr(a, "trial", None) and not s["media"]:
            raise Refused("Instagram: --trial is for a Reel (--master); a carousel can't be a Trial Reel")
        if bool(s["media"]) == bool(s["images"]):
            raise Refused("Instagram: give --master for a Reel or --images for a carousel, not both")
        if s["images"] and not 2 <= len(s["images"]) <= 10:
            raise Refused("Instagram carousels take 2 to 10 images")
    elif p == "linkedin":
        if sum(bool(x) for x in (s["media"], s["images"], s["document"])) > 1:
            raise Refused("LinkedIn: one of --master, --images or --document")
        if s["images"] and not 1 <= len(s["images"]) <= 20:
            raise Refused("LinkedIn image posts take 1 to 20 images")
        if not caption:
            raise Refused("LinkedIn: --caption-file is the post text")
    if getattr(a, "privacy", None) and p != "youtube":
        raise Refused("--privacy is a YouTube option")
    if a.publish_at and p != "youtube":
        raise Refused("--publish-at is YouTube's own scheduling; for other platforms queue the post with post_queue.py")
    if getattr(a, "trial", None) and p != "instagram":
        raise Refused("--trial is an Instagram Trial Reel option")
    if s["in_reply_to"] and p != "x":
        raise Refused("--in-reply-to is an X reply under one of Sid's posts")
    account_guard(a, s)
    return s


X_STATUS_RE = re.compile(r"^(?:https://(?:x|twitter)\.com/[^/]+/status/)?(\d{5,25})/?$")
QUEUED_PARENT_RE = re.compile(r"^queued:q-[0-9a-f]{10}$")


def reply_target(a) -> str | None:
    """--in-reply-to (#74): the X post id (or its x.com URL) a text reply goes under. `queued:<queue id>` stands in for
    a parent still in the post queue; only `plan` takes it (post_queue resolves it to the live post id when it sends)."""
    v = (getattr(a, "in_reply_to", None) or "").strip()
    if not v:
        return None
    if QUEUED_PARENT_RE.match(v):
        if a.action != "plan":
            raise Refused(f"--in-reply-to {v}: the parent post hasn't gone out yet; only `plan` takes a queued parent")
        return v
    m = X_STATUS_RE.match(v)
    if not m:
        raise Refused(f"--in-reply-to takes an X post id or its x.com status URL, not {v!r}")
    return m.group(1)


def variant_marker(master: Path) -> str | None:
    """Why this master is a hook variant / trial reel, or None. Reads the scene-id and the verify.json beside it."""
    scene = master.name.split("--publish-master--")[0]
    if VARIANT_SCENE_RE.search(scene):
        return f"scene-id {scene}"
    try:
        verify = json.loads(master.with_suffix(".verify.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for key in ("variant", "hook_variant", "trial_reel"):
        if verify.get(key):
            return f"verify.json {key}: {verify[key]}"
    if content_types.normalize(verify.get("format") if isinstance(verify.get("format"), str) else None) == "trial-reel":
        return "verify.json format: trial-reel"
    return None


def _yaml_load(path: Path):
    try:
        import yaml  # the workspace venv has it; without it the planner labels are just not passed
    except ImportError:
        return None
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None


def planner_format(s: dict, a) -> dict:
    """The planner's format (lib/content_types.py name), pillar and stage for the release row, when known: --format,
    else the stand-alone post's post.yaml (platforms.<p>.format, pillar, stage), else the manifest's format for a
    master (a 9:16 master of a long-form video is a cutdown-short), else carousel for 2+ images or a document. Never guessed."""
    if "planner" in s:
        return s["planner"]
    p, out = a.platform, {}
    proj = _projects_dir() / s["project"]
    caption = Path(a.caption_file).as_posix().lstrip("./") if a.caption_file else ""
    post_id = caption.split("/")[2] if caption.startswith("publish/social/POST-") and caption.count("/") >= 3 else None
    post = _yaml_load(proj / "posts" / post_id / "post.yaml") if post_id else None
    if isinstance(post, dict):
        piece = (post.get("platforms") or {}).get(p) or {}
        out["format"] = content_types.normalize(piece.get("format"), p)
        if post.get("pillar") not in (None, ""):
            out["pillar"] = str(post["pillar"])
        if str(post.get("stage") or "").lower() in ("tofu", "mofu", "bofu"):
            out["stage"] = str(post["stage"]).lower()
    if getattr(a, "format", None):
        out["format"] = content_types.normalize(a.format, p)
        if out["format"] is None:
            raise Refused(f"--format must be one of {', '.join(content_types.TYPES)}: {a.format}")
    if not out.get("format") and s.get("media"):
        manifest = _yaml_load(proj / "content-manifest.yaml")
        kind = content_types.normalize((manifest or {}).get("format")) if isinstance(manifest, dict) else None
        vertical = "--9x16--" in s["media"].name or "--3x4--" in s["media"].name
        if s.get("variant"):
            kind = "trial-reel"
        elif kind == "long-form" and vertical:
            kind = "cutdown-short"
        out["format"] = kind
    if not out.get("format") and (len(s.get("images") or []) > 1 or s.get("document")):
        out["format"] = "carousel"   # one image is a post's picture, not a carousel
    s["planner"] = {k: v for k, v in out.items() if v}
    return s["planner"]


SENDERS = {"x": send_x, "linkedin": send_linkedin, "instagram": send_instagram, "tiktok": send_tiktok, "youtube": send_youtube}


def record(s, a, url: str, log: list):
    proj = _projects_dir() / s["project"]
    route = "our own client" if ((s["platform"] == "x" and x_own(a)) or (s["platform"] == "instagram" and via_meta(a))
                                 or (s["platform"] == "linkedin" and li_own(a))
                                 or (s["platform"] == "youtube" and yt_own(a))) else "treg"
    note = f"Posted by post_content.py through {route} (calls {', '.join(c for c in log if c)}); Sid said: {a.send_it}"
    if getattr(a, "trial", None):   # which trial it was, for the 72h checkpoint and trial_hooks (2026-11-17)
        note = f"Instagram Trial Reel ({a.trial}: {'Instagram shares it with followers if it performs' if a.trial == 'auto' else 'Sid shares it in the app'}). " + note
    account = s["account"] or (ig_client.handle(resolve=True) if s["platform"] == "instagram" else None)
    cmd = [sys.executable, "-m", "tools.posting.releases", "record", s["project"], "--platform", s["platform"], "--account", account, "--url", url,
           "--posted-at", datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "--posted-by", "claude", "--note", note]
    if s.get("verified_at"):
        cmd += ["--verified-at", s["verified_at"]]
    if s["media"]:
        cmd += ["--master", str(s["media"].relative_to(proj))]
    elif s["document"] or len(s["images"]) > 1:   # one image is a text post's picture, recorded as the text post
        src = s["document"] or s["images"][0]
        folder = src.parent.parent if src.parent.name == "png" else src.parent
        cmd += ["--draft", str(folder.relative_to(proj)), "--kind", "carousel"]
    else:
        cmd += ["--draft", str(Path(a.caption_file)), "--kind", "text-post"]
    labels = dict(planner_format(s, a))
    if getattr(a, "trial", None):
        labels["format"] = "trial-reel"
    if s.get("instagram_account") == "hinglish" or master_language(s.get("media")) == "hinglish":
        labels["language"] = "hinglish"
    for key, value in labels.items():   # the planner's labels, for the weekly review's per-format medians
        cmd += [f"--{key}", value]
    out = subprocess.run(cmd, capture_output=True, text=True, env=checkout_python_env())
    return out.returncode == 0, (out.stdout or out.stderr).strip()[-300:]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["plan", "stage", "send"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--platform", required=True, choices=list(SENDERS))
    ap.add_argument("--master")
    ap.add_argument("--images", nargs="+")
    ap.add_argument("--alt-text", help="LinkedIn single-image post: the image's alt text")
    ap.add_argument("--document")
    ap.add_argument("--caption-file")
    ap.add_argument("--title-file")
    ap.add_argument("--channel", choices=list(CHANNELS), default="main")
    ap.add_argument("--account", choices=list(ig_client.INSTAGRAM_ACCOUNTS), default="main",
                    help="Instagram page: main (default page for all languages)")
    ap.add_argument("--publish-at", help="YouTube only: ISO time with zone; uploads private and YouTube publishes it then")
    ap.add_argument("--privacy", choices=["public", "private"], help="YouTube only: private uploads it private and records "
                                                                   "no release (default public)")
    ap.add_argument("--ai-generated", choices=["yes", "no"])
    ap.add_argument("--format", help="planner content type for the release row (lib/content_types.py TYPES); "
                                     "default: post.yaml platforms.<p>.format, else the manifest's format")
    ap.add_argument("--cover", help="Instagram Reel cover / YouTube thumbnail, a PNG or JPEG in exports/master/")
    ap.add_argument("--trial", choices=list(TRIAL_STRATEGY), help="Instagram: post the Reel as a Trial Reel; manual = Sid shares it to "
                                                              "followers in the app, auto = Instagram shares it if it performs")
    ap.add_argument("--via", choices=["auto", "own", "meta", "treg"], default="auto",
                    help="Instagram, X, LinkedIn and YouTube: own (meta is the same for Instagram) = our own client (with "
                         "IG_ACCESS_TOKEN for Instagram, X_* keys for X, the LinkedIn client's login token for LinkedIn, "
                         "Sid's own Google project login for YouTube); treg = treg's connection; "
                         "auto = our own client when its keys are set")
    ap.add_argument("--reply-file", help="X: a self-reply under the post; LinkedIn: the first comment on it (sources, "
                                         "links); a failed reply or comment is logged, the post stays up")
    ap.add_argument("--in-reply-to", help="X only: post the caption file as a text reply under this post (its id or x.com URL); "
                                          "the post queue uses it for a delayed self-reply, e.g. a repo episode's link an hour later")
    ap.add_argument("--send-it", help="Sid's exact words authorizing this post (required for send)")
    ap.add_argument("--approval-id", help="spend_gate approval ledger id covering this post (direct mode)")
    ap.add_argument("--piece", help="approval ledger piece id (defaults to --project in direct mode)")
    a = ap.parse_args()
    s = spec(a)
    root = _root_dir()
    summary = {k: (str(v.relative_to(root)) if isinstance(v, Path) and v.is_relative_to(root) else str(v) if isinstance(v, Path) else [str(x.relative_to(root)) if x.is_relative_to(root) else str(x) for x in v] if isinstance(v, list) and v and isinstance(v[0], Path) else v)
               for k, v in s.items() if k not in ("steps", "planner")}
    summary["transport"] = active_transport()
    summary["planner"] = planner_format(s, a)
    summary["caption"] = (s["caption"][:160] + "…") if len(s["caption"]) > 160 else s["caption"]
    if a.platform == "youtube":   # local checks only: no network call in plan
        summary["route"] = "own project" if yt_own(a) else "treg"
        summary["privacy"] = "private (scheduled)" if a.publish_at else (a.privacy or "public")
        summary["youtube_uploads_today"] = len(uploads_today())
    if a.action == "plan":
        print(json.dumps({"ok": True, "plan": summary, "would_send": True}, indent=1, ensure_ascii=False))
        return 0
    if a.action == "stage":
        if a.platform not in ("instagram", "x", "linkedin"):
            raise Refused("stage is Instagram, X and LinkedIn only (it uploads and stops before publishing)")
        log = []
        try:
            out = {"instagram": send_instagram, "x": send_x, "linkedin": send_linkedin}[a.platform](s, a, log, publish=False)
        except (treg_client.TregError, ConfigError, HttpSafetyError, RuntimeError, KeyError, urllib.error.URLError) as exc:  # IGError and XError are RuntimeErrors
            payload = {"ok": False, "stage": a.platform, "trial": a.trial, "error": (exc.hint or exc.code) if isinstance(exc, HttpSafetyError) else str(exc)[:500], "calls": log}
            if isinstance(exc, HttpSafetyError):
                payload["error_code"] = exc.code
            print(json.dumps(payload, ensure_ascii=False))
            return 2
        print(json.dumps({"ok": True, "stage": a.platform, "trial": a.trial, "staged": out.split(":", 1)[1], "published": False,
                          "calls": log}, ensure_ascii=False))
        return 0
    if not (a.send_it or "").strip():
        raise Refused("send needs --send-it with Sid's exact words; nothing was sent")
    log: list = []
    try:
        url = SENDERS[a.platform](s, a, log)
    except (treg_client.TregError, ConfigError, HttpSafetyError, RuntimeError, KeyError, urllib.error.URLError) as exc:
        payload = {"ok": False, "platform": a.platform, "error": (exc.hint or exc.code) if isinstance(exc, HttpSafetyError) else str(exc)[:500], "calls": log}
        if isinstance(exc, HttpSafetyError):
            payload["error_code"] = exc.code
        print(json.dumps(payload, ensure_ascii=False))
        return 2
    if s.get("in_reply_to"):   # a self-reply is not a release of the piece: the parent's row already records it
        ok, rec = False, f"a reply under X post {s['in_reply_to']}; not recorded as a release"
    elif a.platform == "youtube" and a.privacy == "private" and not a.publish_at:
        ok, rec = False, "uploaded private; recorded when made public (youtube publish make-public --project --master)"
    else:
        ok, rec = record(s, a, url, log) if url.startswith("http") else (False, "no public URL yet; the daily check records it")
    payload = {"ok": True, "platform": a.platform, "url": url, "recorded": ok, "record_output": rec, "calls": log}
    if s.get("verified_at"):
        payload["verified_at"] = s["verified_at"]
    if s.get("readback"):
        payload["readback"] = s["readback"]
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
