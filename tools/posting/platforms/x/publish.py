"""Publish content to X (direct OAuth 2.0/1.0a API or treg in embedded mode)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from tools.posting.platforms.x import client as x_client
from tools.posting.platforms.x.client import _x_auth_mode, _x_oauth1_creds, x_request, x_upload_media
from tools.posting.shared.context import (
    Refused,
    check_publish_approval,
    check_publish_guard,
    open_direct_context,
    record_release,
    require_file,
)
from tools.posting.shared.transport import active_transport, check_same_video, tc
from tools.shared.http_safety import HttpSafetyError
from tools.shared.workspace_layout import creator_profile, is_split_mode

__all__ = [
    "_x_auth_mode",
    "_x_oauth1_creds",
    "publish_x",
    "send_x",
    "send_x_own",
    "x_own",
    "x_request",
]


def _x_status_url(post_id: str) -> str:
    handle = ((creator_profile().get("handles") or {}).get("x") or "").lstrip("@").strip()
    return f"https://x.com/{handle}/status/{post_id}" if handle else f"https://x.com/i/status/{post_id}"


def x_own(a) -> bool:
    """Our own X client instead of treg: direct transport, --via own, or --via auto with X_* keys."""
    v = getattr(a, "via", "auto") or "auto"
    if v == "own":
        return True
    if v == "treg":
        return False
    if active_transport() == "direct":
        return True
    return x_client.configured()


def publish_x(
    ctx: Any,
    text: str,
    *,
    media_paths: tuple[Path, ...] = (),
    thread_texts: tuple[str, ...] = (),
    reply_to: str | None = None,
    project_id: str | None = None,
    confirm_publish: bool = False,
    dry_run: bool | None = None,
    poll_interval: float = 5.0,
    max_polls: int = 180,
    master_path: Path | None = None,
    approval_id: str | None = None,
    piece: str | None = None,
    require_approval: bool = True,
    http_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Publish a post (and optional thread + native v2 media uploads) to X API v2."""
    if not text or not text.strip():
        raise HttpSafetyError("empty_post_text", "text", hint="X posts require non-empty text.")
    resolved_media = tuple(require_file(p, "media_paths") for p in media_paths)
    clean_thread = tuple(t for t in thread_texts if t and t.strip())

    preview = {
        "text_chars": len(text),
        "media_paths": [str(p) for p in resolved_media],
        "thread_count": 1 + len(clean_thread),
        "project_id": project_id,
    }
    guard = check_publish_guard(
        confirm_publish=confirm_publish,
        dry_run=dry_run,
        platform="x",
        payload=preview,
    )
    if guard is not None:
        return guard

    check_publish_approval(
        platform="x",
        payload=preview,
        approval_id=approval_id,
        piece=piece,
        project_id=project_id,
        require_approval=require_approval,
    )
    if master_path is not None:
        master_resolved = Path(master_path).resolve()
        for mpath in resolved_media:
            if mpath != master_resolved:
                check_same_video(mpath, master_resolved)

    resolved_media = tuple(require_file(p, "media_paths") for p in resolved_media)
    mode = _x_auth_mode(ctx)
    if mode == "oauth1a":
        _x_oauth1_creds(ctx)
    else:
        ctx.require_key("X_ACCESS_TOKEN", provider_hint="x")

    media_ids = [
        x_upload_media(ctx, mpath, poll_interval=poll_interval, max_polls=max_polls, http_fn=http_fn)
        for mpath in resolved_media
    ]

    root_body: dict[str, Any] = {"text": text}
    if media_ids:
        root_body["media"] = {"media_ids": media_ids}
    if reply_to:
        root_body["reply"] = {"in_reply_to_tweet_id": str(reply_to)}
    # Never retry POST /2/tweets to avoid duplicate posts on timeouts.
    root_resp = x_request(ctx, "POST", "/2/tweets", json_body=root_body, retry=False, http_fn=http_fn)
    root_raw = root_resp.json() if isinstance(root_resp.json(), dict) else {}
    root_data = root_raw.get("data") if isinstance(root_raw.get("data"), dict) else root_raw
    root_id = root_data.get("id")
    if not root_id:
        raise HttpSafetyError("publish_failed", "x", hint="X /2/tweets did not return a tweet id.")

    tweet_ids = [str(root_id)]
    tweet_url = _x_status_url(str(root_id))
    # Persist immediately after root tweet creation; skip release ledger for replies under an existing post.
    release = None
    if not reply_to:
        release = record_release(
            ctx,
            platform="x",
            remote_id=str(root_id),
            url=tweet_url,
            project_id=project_id,
            title=text.splitlines()[0][:80],
            visibility="public",
            metadata={"tweet_ids": list(tweet_ids), "thread_ids": list(tweet_ids), "media_ids": media_ids},
        )

    prev_id = str(root_id)
    for reply_idx, reply_text in enumerate(clean_thread, start=1):
        try:
            reply_resp = x_request(
                ctx,
                "POST",
                "/2/tweets",
                json_body={"text": reply_text, "reply": {"in_reply_to_tweet_id": prev_id}},
                retry=False,
                http_fn=http_fn,
            )
            reply_raw = reply_resp.json() if isinstance(reply_resp.json(), dict) else {}
            reply_data = reply_raw.get("data") if isinstance(reply_raw.get("data"), dict) else reply_raw
            next_id = reply_data.get("id")
            if not next_id:
                raise HttpSafetyError("publish_failed", "x", hint="X thread reply did not return a tweet id.")
        except HttpSafetyError as err:
            followup_error = err.to_dict()
            if not reply_to:
                release = record_release(
                    ctx,
                    platform="x",
                    remote_id=str(root_id),
                    url=tweet_url,
                    project_id=project_id,
                    title=text.splitlines()[0][:80],
                    visibility="public",
                    metadata={
                        "tweet_ids": list(tweet_ids),
                        "thread_ids": list(tweet_ids),
                        "media_ids": media_ids,
                        "partial_success": True,
                        "failed_index": reply_idx,
                        "followup_error": followup_error,
                    },
                )
            return {
                "ok": False,
                "partial_success": True,
                "dry_run": False,
                "platform": "x",
                "remote_id": str(root_id),
                "tweet_ids": list(tweet_ids),
                "posted_ids": list(tweet_ids),
                "media_ids": media_ids,
                "url": tweet_url,
                "failed_index": reply_idx,
                "followup_error": followup_error,
                "release": release,
            }
        prev_id = str(next_id)
        tweet_ids.append(prev_id)
        if not reply_to:
            release = record_release(
                ctx,
                platform="x",
                remote_id=str(root_id),
                url=tweet_url,
                project_id=project_id,
                title=text.splitlines()[0][:80],
                visibility="public",
                metadata={"tweet_ids": list(tweet_ids), "thread_ids": list(tweet_ids), "media_ids": media_ids},
            )

    return {
        "ok": True,
        "dry_run": False,
        "platform": "x",
        "remote_id": str(root_id),
        "tweet_ids": tweet_ids,
        "media_ids": media_ids,
        "url": tweet_url,
        "release": release,
    }


def send_x_own(s, a, log, publish: bool = True):
    media = []
    if s["media"]:
        media = [x_client.upload_video(s["media"])]
        log.append(f"x-media:{media[0]}")
    for img in s.get("images") or []:
        media.append(x_client.upload_image(img))
        log.append(f"x-image:{media[-1]}")
    if not publish:
        return f"staged:{media[0] if media else 'text-only'}"
    post = x_client.post(s["caption"], media_ids=media, **({"reply_to": s["in_reply_to"]} if s.get("in_reply_to") else {}))
    log.append(f"x-{'reply' if s.get('in_reply_to') else 'post'}:{post['id']}")
    if s.get("reply"):
        try:
            log.append(f"x-reply:{x_client.post(s['reply'], reply_to=post['id'])['id']}")
        except x_client.XError as e:
            log.append(f"x-reply failed: {str(e)[:160]}")
    return _x_status_url(post["id"])


def send_x(s, a, log, publish: bool = True):
    via = getattr(a, "via", "auto") or "auto"
    if via != "treg" and active_transport() == "direct":
        if not publish:
            log.append("x-direct:dry-run")
            return "staged:dry-run"
        ctx = open_direct_context()
        media_paths = tuple(([s["media"]] if s.get("media") else []) + list(s.get("images") or []))
        thread_texts = (s["reply"],) if s.get("reply") else ()
        res = publish_x(
            ctx,
            s["caption"],
            media_paths=media_paths,
            thread_texts=thread_texts,
            reply_to=s.get("in_reply_to"),
            project_id=s.get("project"),
            confirm_publish=True,
            approval_id=getattr(a, "approval_id", None),
            piece=getattr(a, "piece", None),
        )
        log.append(f"x-{'reply' if s.get('in_reply_to') else 'post'}:{res['remote_id']}")
        if res.get("partial_success"):
            log.append(f"x-reply failed: {res.get('followup_error')}")
        elif len(res.get("tweet_ids") or []) > 1:
            for tid in res["tweet_ids"][1:]:
                log.append(f"x-reply:{tid}")
        return str(res["url"])
    if x_own(a):
        return send_x_own(s, a, log, publish)
    if not publish:
        raise Refused("X through treg has no stage step")
    r = tc("x.x.post.create", method="POST", data={"text": s["caption"]})
    pid = r.output["data"]["id"]
    log.append(r.call_id)
    return _x_status_url(pid)
