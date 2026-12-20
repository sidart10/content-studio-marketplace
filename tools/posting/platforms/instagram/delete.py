#!/usr/bin/env python3
"""Delete one of Sid's own Instagram posts or Reels through our own Instagram client, and record it.

Sid, 2026-11-17: reels posted without their covers and music had to come down so they could be reposted; deleting
in the app one by one is slow. Deleting is permanent (the views, likes and comments go with it), so:
  - only posts in releases.yaml (his own, live or unmatched) can be deleted;
  - `plan` shows the post, its age and its likes and comments, and deletes nothing;
  - `send` needs his exact words in --send-it, naming this deletion;
  - after the delete the post is checked gone, its releases row is set to `deleted` with the evidence, and one line
    goes to deletions.jsonl beside releases.yaml (with the counts it had).

    D=tools.posting.platforms.instagram.delete
    tools/workspace/with-secrets.sh python3 -m $D plan --on <reel link | release_id>
    tools/workspace/with-secrets.sh python3 -m $D send --on <reel link | release_id> --send-it "<Sid's words>"

2026-11-17, first real run: Meta refused every delete with code 10 ("Insufficient permissions") on our system-user
token, so for now `send` fails safely and changes nothing. What worked: the Instagram web app in the in-app browser
(Sid is signed in there): the post's "More options" > Delete > Delete, then check the post is gone from the media list
(client.find_media) and set the row with `releases.py verify --status deleted`, logging to deletions.jsonl.
2026-11-23: Sid made a new system-user token ("Social-Media-Team") that carries instagram_manage_contents and
instagram_manage_insights, and stored it as IG_ACCESS_TOKEN. `plan` and insights work on it. `send` hasn't been
run on it yet: the first real delete is its proof. If it is refused again, use the web route above.
"""
from __future__ import annotations

from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")

import argparse  # noqa: E402
import datetime  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402

from tools.posting.platforms.instagram import client as ig  # noqa: E402
from tools.shared.paths import checkout_python_env, repo_root  # noqa: E402
from tools.shared.workspace_layout import resolve_layout  # noqa: E402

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
    return Path(override) if override is not None else (resolve_layout().releases_path.parent / "deletions.jsonl")


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "RELEASES":
        return _releases_path()
    if name == "LOG":
        return _log_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


class Refused(SystemExit):
    pass


def own_post(ref: str) -> dict:
    import yaml
    rows = (yaml.safe_load(_releases_path().read_text(encoding="utf-8")) or {}).get("rows") or []
    code = ref.rstrip("/").rsplit("/", 1)[-1]
    for r in rows:
        if r.get("platform") != "instagram" or r.get("status") not in ("live", "unmatched"):
            continue
        if r.get("release_id") == ref or (r.get("url") or "").rstrip("/").endswith("/" + code):
            return r
    raise Refused(f"{ref} is not one of the creator's own live Instagram posts in releases.yaml; nothing was deleted")


def log(event: dict) -> None:
    log_p = _log_path()
    log_p.parent.mkdir(parents=True, exist_ok=True)
    with log_p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"logged_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                            **event}, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["plan", "send"])
    ap.add_argument("--on", required=True, help="the post: its link or its release_id")
    ap.add_argument("--send-it", help="Sid's exact words authorizing this deletion (required for send)")
    a = ap.parse_args()

    row = own_post(a.on)
    media = ig.find_media(row["url"])
    if not media:
        raise Refused(f"{row['url']} is not on the account any more (already deleted?); set the row with "
                      "releases.py verify --status deleted if so")
    info = {"release_id": row["release_id"], "url": row["url"], "media_id": media["id"], "posted": media.get("timestamp"),
            "likes": media.get("like_count"), "comments": media.get("comments_count")}
    if a.action == "plan":
        print(json.dumps({"ok": True, "would_delete": info, "permanent": True}, indent=1))
        return 0
    if not (a.send_it or "").strip():
        raise Refused("send needs --send-it with the creator's exact authorization words; nothing was deleted")
    try:
        ig.delete_media(media["id"])
    except ig.IGError as e:
        log({"event": "failed", **info, "error": str(e)[:300], "sid_said": a.send_it})
        print(json.dumps({"ok": False, "error": str(e)[:300], "deleted": False}))
        return 2
    gone = ig.find_media(row["url"]) is None
    log({"event": "deleted" if gone else "delete-unconfirmed", **info, "sid_said": a.send_it})
    note = (f"Deleted through our own Instagram client on the creator's words: {a.send_it}. Had {info['likes']} likes, "
            f"{info['comments']} comments; no longer in the account's media list.")
    rec = None
    if gone:
        rec = subprocess.run([sys.executable, "-m", "tools.posting.releases", "verify", "--release-id", row["release_id"],
                              "--status", "deleted", "--note", note], capture_output=True, text=True, env=checkout_python_env())
    print(json.dumps({"ok": gone, **info, "deleted": gone,
                      "recorded": bool(rec and rec.returncode == 0)}))
    return 0 if gone else 2


if __name__ == "__main__":
    sys.exit(main())
