"""Publish content to TikTok (direct Inbox FILE_UPLOAD API or treg in embedded mode)."""

from __future__ import annotations

from pathlib import Path
import time
from typing import Any, Callable

from tools.posting.shared.context import (
    check_publish_approval,
    check_publish_guard,
    open_direct_context,
    record_release,
    require_file,
)
from tools.posting.shared.transport import active_transport, check_same_video, put_bytes, tc
from tools.shared.creator_context import ConfigError
from tools.shared.http_safety import HttpSafetyError, http_request, validate_trusted_upload_url
from tools.shared.workspace_layout import creator_profile, is_split_mode

_TIKTOK_SINGLE_MAX = 64 * 1024 * 1024
_TIKTOK_CHUNK_BYTES = 10 * 1024 * 1024


def check_tiktok_error(payload: Any, field: str = "tiktok") -> dict[str, Any]:
    """Raise HttpSafetyError when TikTok returns HTTP 200 with a non-'ok' error object."""
    if not isinstance(payload, dict):
        return {}
    err = payload.get("error")
    if isinstance(err, dict):
        code = str(err.get("code") or "").strip()
        if code and code.lower() != "ok":
            message = str(err.get("message") or "").strip()
            log_id = str(err.get("log_id") or "").strip()
            detail = f"{code}: {message}" if message else code
            if log_id:
                detail = f"{detail} (log_id={log_id})"
            raise HttpSafetyError(f"tiktok_error:{code}", field, hint=f"TikTok API error: {detail}")
    return payload


def tiktok_request(
    ctx: Any,
    method: str,
    path: str,
    *,
    json_body: Any = None,
    timeout: float = 60.0,
    allow_refresh: bool = True,
    http_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Send a TikTok Open API request with optional 401 refresh and HTTP-200 error inspection."""
    tt_base = ctx.base_url("tiktok", "https://open.tiktokapis.com")
    token = ctx.require_key("TIKTOK_ACCESS_TOKEN", provider_hint="tiktok")
    url = f"{tt_base}{path}"
    req_fn = http_fn or http_request
    refreshed_once = False
    while True:
        try:
            resp = req_fn(
                method,
                url,
                headers={"Authorization": f"Bearer {token}"},
                json_body=json_body,
                timeout=timeout,
            )
            break
        except HttpSafetyError as err:
            if (
                allow_refresh
                and not refreshed_once
                and err.status_code == 401
                and ctx.get_key("TIKTOK_REFRESH_TOKEN")
                and ctx.get_key("TIKTOK_CLIENT_KEY")
                and ctx.get_key("TIKTOK_CLIENT_SECRET")
            ):
                refreshed_once = True
                try:
                    from tools.workspace.creator.oauth import refresh_oauth_token
                    refreshed = refresh_oauth_token("tiktok", ctx.backend, token_url=f"{tt_base}/v2/oauth/token/")
                except ConfigError:
                    raise err from None
                token = refreshed["access_token"]
                continue
            raise
    raw = resp.json() if resp.body else {}
    return check_tiktok_error(raw, field="tiktok")


def publish_tiktok(
    ctx: Any,
    video_path: Path,
    *,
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
    """Upload a video to TikTok Creator Inbox as a draft via FILE_UPLOAD."""
    vpath = require_file(video_path, "video_path")
    size = vpath.stat().st_size

    preview = {
        "video_path": str(vpath),
        "size_bytes": size,
        "visibility": "inbox_draft",
        "project_id": project_id,
    }
    guard = check_publish_guard(
        confirm_publish=confirm_publish,
        dry_run=dry_run,
        platform="tiktok",
        payload=preview,
    )
    if guard is not None:
        return guard

    check_publish_approval(
        platform="tiktok",
        payload=preview,
        approval_id=approval_id,
        piece=piece,
        project_id=project_id,
        require_approval=require_approval,
    )
    if master_path is not None and Path(master_path).resolve() != vpath:
        check_same_video(vpath, Path(master_path).resolve())

    ctx.require_key("TIKTOK_ACCESS_TOKEN", provider_hint="tiktok")
    req_fn = http_fn or http_request

    video_bytes = vpath.read_bytes()
    size = len(video_bytes)
    chunk_size = size if size <= _TIKTOK_SINGLE_MAX else _TIKTOK_CHUNK_BYTES
    total_chunk_count = 1 if chunk_size == size else max(1, size // chunk_size)

    init_raw = tiktok_request(
        ctx,
        "POST",
        "/v2/post/publish/inbox/video/init/",
        json_body={
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": chunk_size,
                "total_chunk_count": total_chunk_count,
            }
        },
        http_fn=req_fn,
    )
    init_data = init_raw.get("data") if isinstance(init_raw.get("data"), dict) else init_raw
    publish_id = init_data.get("publish_id")
    upload_url = init_data.get("upload_url")
    if not publish_id or not upload_url:
        raise HttpSafetyError(
            "tiktok_init_failed",
            "tiktok",
            hint="TikTok inbox video init did not return publish_id and upload_url.",
        )
    tt_base = ctx.base_url("tiktok", "https://open.tiktokapis.com")
    safe_upload_url = validate_trusted_upload_url(
        str(upload_url),
        field="upload_url",
        allowed_host_suffixes=("tiktokapis.com", "tiktokv.com", "tiktokcdn.com"),
        allowed_base_url=tt_base,
    )

    for i in range(total_chunk_count):
        start = i * chunk_size
        end = size - 1 if i == total_chunk_count - 1 else start + chunk_size - 1
        part = video_bytes[start : end + 1]
        req_fn(
            "PUT",
            safe_upload_url,
            headers={
                "Content-Type": "video/mp4",
                "Content-Length": str(len(part)),
                "Content-Range": f"bytes {start}-{end}/{size}",
            },
            data=part,
            timeout=900.0,
        )

    status = "PROCESSING_UPLOAD"
    for attempt in range(max(1, max_polls)):
        st_raw = tiktok_request(
            ctx,
            "POST",
            "/v2/post/publish/status/fetch/",
            json_body={"publish_id": str(publish_id)},
            http_fn=req_fn,
        )
        st_data = st_raw.get("data") if isinstance(st_raw.get("data"), dict) else st_raw
        status = str(st_data.get("status") or "").upper()
        if status in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
            break
        if status == "FAILED":
            raise HttpSafetyError(
                "tiktok_publish_failed",
                "publish_id",
                hint=f"TikTok publish failed: {st_data.get('fail_reason') or 'unknown'}",
            )
        if attempt + 1 < max_polls and poll_interval > 0:
            time.sleep(poll_interval)
    else:
        raise HttpSafetyError(
            "tiktok_publish_timeout",
            "publish_id",
            hint=f"TikTok publish {publish_id} did not complete (last status: {status}).",
        )

    release = record_release(
        ctx,
        platform="tiktok",
        remote_id=f"inbox:{publish_id}",
        url=None,
        project_id=project_id,
        title=vpath.stem,
        visibility="inbox_draft",
        metadata={"status": status, "upload_publish_id": str(publish_id)},
    )
    return {
        "ok": True,
        "dry_run": False,
        "platform": "tiktok",
        "upload_publish_id": str(publish_id),
        "status": status,
        "visibility": "inbox_draft",
        "release": release,
    }


def _tiktok_handle() -> str:
    handle = ((creator_profile().get("handles") or {}).get("tiktok") or "").strip()
    return handle if not handle or handle.startswith("@") else f"@{handle}"


def send_tiktok(s, a, log):
    via = getattr(a, "via", "auto") or "auto"
    if via == "own" or (via != "treg" and active_transport() == "direct"):
        ctx = open_direct_context()
        res = publish_tiktok(
            ctx,
            s["media"],
            project_id=s.get("project"),
            confirm_publish=True,
            approval_id=getattr(a, "approval_id", None),
            piece=getattr(a, "piece", None),
        )
        log.append(f"tiktok-inbox:{res['upload_publish_id']}")
        return f"tiktok-inbox:{res['upload_publish_id']}"

    info = tc("tiktok/v2/post/publish/creator_info/query/", method="POST", data={}).output["data"]
    if "PUBLIC_TO_EVERYONE" not in info.get("privacy_level_options", []):
        raise RuntimeError(f"TikTok won't post publicly from this connection: {info.get('privacy_level_options')}")
    size = s["media"].stat().st_size
    chunk = size if size <= _TIKTOK_SINGLE_MAX else _TIKTOK_CHUNK_BYTES
    count = 1 if chunk == size else size // chunk
    r = tc("tiktok/v2/post/publish/video/init/", method="POST", data={
        "post_info": {"title": s["caption"], "privacy_level": "PUBLIC_TO_EVERYONE", "disable_comment": False, "disable_duet": False,
                      "disable_stitch": False, "video_cover_timestamp_ms": 1000, "is_aigc": a.ai_generated == "yes"},
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}})
    log.append(r.call_id)
    d = r.output["data"]
    data = s["media"].read_bytes()
    for i in range(count):
        start = i * chunk
        end = size - 1 if i == count - 1 else start + chunk - 1
        put_bytes(d["upload_url"], data[start:end + 1], "video/mp4", False, {"Content-Range": f"bytes {start}-{end}/{size}"})
    handle = _tiktok_handle()
    for _ in range(90):
        st = tc("tiktok/v2/post/publish/status/fetch/", method="POST", data={"publish_id": d["publish_id"]}).output["data"]
        if st.get("status") == "PUBLISH_COMPLETE":
            ids = st.get("publicaly_available_post_id") or st.get("publicly_available_post_id") or []
            if ids and handle:
                return f"https://www.tiktok.com/{handle}/video/{ids[0]}"
            return f"tiktok-publish:{d['publish_id']}"
        if st.get("status") == "FAILED":
            raise RuntimeError(f"TikTok failed to publish: {st.get('fail_reason')}")
        time.sleep(10)
    raise RuntimeError("TikTok is still processing after 15 minutes; check the profile")
