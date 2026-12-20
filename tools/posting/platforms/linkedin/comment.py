#!/usr/bin/env python3
"""Comment on Sid's own LinkedIn posts, or reply to a comment under them, through our own LinkedIn client.

Sid, 2026-11-17: "our workflow does involve us commenting on our own posts on many occasions" (a link or sources in the
first comment, a follow-up, answering a comment). So this tool posts those, under the same gate as a post: his exact
words in --send-it. It only works on posts in releases.yaml (his own, live); other people's posts stay drafts he
sends himself (social-comment). Every comment, sent or failed, is one line in
comments.jsonl beside releases.yaml.

    P=tools.posting.platforms.linkedin.comment
    python3 -m $P plan --platform linkedin --on <post link | release_id> --text-file <draft.md> [--reply-to <comment link>]
    tools/workspace/with-secrets.sh python3 -m $P send ... --send-it "<Sid's words>"
    tools/workspace/with-secrets.sh python3 -m $P delete --platform linkedin --on <post> --comment <comment link> --send-it "<words>"

The text goes through the caption lint (no em dashes, hashtags or invisible characters) and the platform's length
limit. A reply needs the comment's link (LinkedIn: the comment's "…" > Copy link to comment): LinkedIn's API can
write comments but not list them. X self-replies under a new post stay on post_content.py --reply-file.
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")

from tools.posting.platforms.linkedin import client as li  # noqa: E402
from tools.shared.paths import repo_root  # noqa: E402
from tools.shared.workspace_layout import resolve_layout  # noqa: E402
from tools.writing.posts.social_text import lint_caption  # noqa: E402

def _root_dir() -> Path:
    override = globals().get("ROOT")
    if override is not None:
        return Path(override)
    layout = resolve_layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def _releases_path() -> Path:
    override = globals().get("RELEASES")
    return Path(override) if override is not None else resolve_layout().releases_path


def _log_path() -> Path:
    override = globals().get("LOG")
    return Path(override) if override is not None else (resolve_layout().releases_path.parent / "comments.jsonl")


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "RELEASES":
        return _releases_path()
    if name == "LOG":
        return _log_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
LIMITS = {"linkedin": 1250}   # LinkedIn's comment limit
PLATFORMS = ("linkedin",)


class Refused(SystemExit):
    pass


def own_post(platform: str, ref: str) -> dict:
    """The releases.yaml row for this post (by release_id or link). Refuses anything not Sid's own live post."""
    import yaml
    rows = (yaml.safe_load(_releases_path().read_text(encoding="utf-8")) or {}).get("rows") or []
    if platform == "linkedin":
        try:
            want = li.post_urn(ref)
        except li.LIError:
            want = None
        for r in rows:
            if r.get("platform") != "linkedin" or r.get("status") not in ("live", "unmatched"):
                continue
            if r.get("release_id") == ref or (want and want in (r.get("url") or "")):
                return r
    raise Refused(f"{ref} is not one of Sid's own live {platform} posts in releases.yaml; comments on other people's "
                  "posts are drafts he sends himself (social-comment). Record the post first if it is his.")


def text_of(a) -> str:
    text = (Path(a.text_file).read_text(encoding="utf-8") if a.text_file else (a.text or "")).strip()
    if not text:
        raise Refused("no comment text: give --text-file (a draft) or --text")
    if len(text) > LIMITS[a.platform]:
        raise Refused(f"comment is {len(text)} characters; {a.platform} allows {LIMITS[a.platform]}")
    failed = [c for c in lint_caption(text, a.platform)["checks"]
              if c["status"] == "FAIL" and c["check"] in ("DASHES", "HASHTAGS", "INVISIBLE")]
    if failed:
        raise Refused("comment fails the caption lint: " + "; ".join(f"{c['check'].lower()} {c['detail']}" for c in failed)
                      + ". Fix it (python3 -m tools.writing.clean_text), then send")
    return text


def log(event: dict) -> None:
    log_p = _log_path()
    log_p.parent.mkdir(parents=True, exist_ok=True)
    with log_p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"logged_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                            **event}, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["plan", "send", "delete"])
    ap.add_argument("--platform", default="linkedin", choices=PLATFORMS, help="always linkedin here (kept so older commands still work)")
    ap.add_argument("--on", required=True, help="the post: its link or its release_id in releases.yaml")
    ap.add_argument("--text-file")
    ap.add_argument("--text")
    ap.add_argument("--reply-to", help="reply under this comment (its link or URN) instead of a top-level comment")
    ap.add_argument("--comment", help="delete: the comment to remove (its link or URN)")
    ap.add_argument("--send-it", help="Sid's exact words authorizing this (required for send and delete)")
    a = ap.parse_args()

    row = own_post(a.platform, a.on)
    post = li.post_urn(row["url"])
    if a.action == "delete":
        if not a.comment:
            raise Refused("delete needs --comment")
        if not (a.send_it or "").strip():
            raise Refused("delete needs --send-it with Sid's exact words; nothing was deleted")
        li.delete_comment(post, a.comment, li.me()["author"])
        log({"event": "deleted", "platform": a.platform, "post": row["url"], "comment": li.comment_urn(a.comment), "sid_said": a.send_it})
        print(json.dumps({"ok": True, "deleted": li.comment_urn(a.comment)}))
        return 0

    text = text_of(a)
    parent = li.comment_urn(a.reply_to) if a.reply_to else None
    plan = {"platform": a.platform, "post": row["url"], "release_id": row.get("release_id"), "reply_to": parent,
            "chars": len(text), "text": text if len(text) <= 200 else text[:200] + "…"}
    if a.action == "plan":
        print(json.dumps({"ok": True, "plan": plan, "would_send": True}, indent=1, ensure_ascii=False))
        return 0
    if not (a.send_it or "").strip():
        raise Refused("send needs --send-it with Sid's exact words; nothing was sent")
    try:
        cid = li.comment(post, text, li.me()["author"], parent)
    except li.LIError as e:
        log({"event": "failed", **{k: v for k, v in plan.items() if k != "text"}, "error": str(e)[:300], "sid_said": a.send_it})
        print(json.dumps({"ok": False, "error": str(e)[:300]}))
        return 2
    url = li.comment_link(post, cid) if cid else row["url"]
    log({"event": "sent", **{k: v for k, v in plan.items() if k != "text"}, "comment": cid, "url": url, "text": text,
         "sid_said": a.send_it})
    print(json.dumps({"ok": True, "comment": cid, "url": url}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
