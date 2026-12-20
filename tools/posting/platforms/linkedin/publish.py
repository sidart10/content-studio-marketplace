"""Publish content to LinkedIn."""

from __future__ import annotations

import datetime
import mimetypes
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Sequence

from tools.posting.platforms.linkedin import client as li
from tools.posting.shared.context import (
    check_publish_approval,
    check_publish_guard,
    open_direct_context,
    record_release,
    require_file,
)
from tools.posting.shared.transport import active_transport, check_same_video, tc
from tools.shared.http_safety import HttpSafetyError, http_request


DEFAULT_LINKEDIN_API_VERSION = "202601"
LINKEDIN_HEADERS = {"LinkedIn-Version": DEFAULT_LINKEDIN_API_VERSION, "X-Restli-Protocol-Version": "2.0.0"}

LINKEDIN_AUTHOR = "urn:li:person:A-dTjvxS7-"   # linkedin.user.profile "sub", read 2026-10-18
_LI_ESCAPE_RE = re.compile(r"\\([()\[\]{}<>@|~_*\\])|([()\[\]{}<>@|~_*\\])")


def li_escape(text: str) -> str:
    """Escape LinkedIn little-text special characters without double-escaping."""
    return _LI_ESCAPE_RE.sub(lambda m: m.group(0) if m.group(1) is not None else f"\\{m.group(2)}", text)


def linkedin_headers(ctx: Any, token: str) -> dict[str, str]:
    """Build standard LinkedIn REST API headers with configurable Linkedin-Version."""
    version = ctx.get_key("LINKEDIN_API_VERSION", default=DEFAULT_LINKEDIN_API_VERSION) or DEFAULT_LINKEDIN_API_VERSION
    return {
        "Authorization": f"Bearer {token}",
        "X-Restli-Protocol-Version": "2.0.0",
        "Linkedin-Version": version,
    }


def _infer_linkedin_media_kind(path: Path, explicit: str | None) -> str:
    if explicit:
        kind = explicit.strip().lower()
        if kind not in ("image", "document", "video"):
            raise HttpSafetyError("invalid_media_kind", "media_kind", hint="Use image, document, or video.")
        return kind
    suffix = path.suffix.lower()
    if suffix in (".pdf", ".ppt", ".pptx", ".doc", ".docx"):
        return "document"
    if suffix in (".mp4", ".mov", ".mkv", ".webm"):
        return "video"
    return "image"


def _linkedin_put_part(
    url: str,
    data: bytes,
    content_type: str,
    token: str,
    *,
    http_fn: Callable[..., Any] | None = None,
) -> Any:
    """PUT one media part to LinkedIn's signed upload URL: bare first, Bearer retry only on 401/403."""
    req_fn = http_fn or http_request
    try:
        return req_fn("PUT", url, headers={"Content-Type": content_type}, data=data, timeout=120.0)
    except HttpSafetyError as err:
        if err.status_code not in (401, 403):
            raise
    return req_fn(
        "PUT",
        url,
        headers={"Authorization": f"Bearer {token}", "Content-Type": content_type},
        data=data,
        timeout=120.0,
    )


def publish_linkedin(
    ctx: Any,
    text: str,
    *,
    media_path: Path | None = None,
    media_kind: str | None = None,
    image_paths: Sequence[Path] = (),
    first_comment: str | None = None,
    author_urn: str | None = None,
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
    """Publish a LinkedIn REST post with optional image/document/video upload and first comment."""
    if not text or not text.strip():
        raise HttpSafetyError("empty_post_text", "text", hint="LinkedIn posts require non-empty text.")
    mpath = require_file(media_path, "media_path") if media_path is not None else None
    resolved_images = tuple(require_file(p, "image_paths") for p in image_paths)
    if mpath is not None and resolved_images:
        raise HttpSafetyError("conflicting_media", "media_path", hint="Pass either media_path or image_paths, not both.")
    mkind = _infer_linkedin_media_kind(mpath, media_kind) if mpath is not None else ("multi_image" if resolved_images else None)
    api_version = ctx.get_key("LINKEDIN_API_VERSION", default=DEFAULT_LINKEDIN_API_VERSION) or DEFAULT_LINKEDIN_API_VERSION

    preview = {
        "text_chars": len(text),
        "media_path": str(mpath) if mpath else None,
        "image_paths": [str(p) for p in resolved_images] if resolved_images else None,
        "media_kind": mkind,
        "has_first_comment": bool(first_comment and first_comment.strip()),
        "author_urn": author_urn or ctx.get_key("LINKEDIN_PERSON_URN"),
        "api_version": api_version,
        "project_id": project_id,
    }
    guard = check_publish_guard(
        confirm_publish=confirm_publish,
        dry_run=dry_run,
        platform="linkedin",
        payload=preview,
    )
    if guard is not None:
        return guard

    check_publish_approval(
        platform="linkedin",
        payload=preview,
        approval_id=approval_id,
        piece=piece,
        project_id=project_id,
        require_approval=require_approval,
    )
    if master_path is not None and mpath is not None and Path(master_path).resolve() != mpath:
        check_same_video(mpath, Path(master_path).resolve())

    req_fn = http_fn or http_request
    token = ctx.require_key("LINKEDIN_ACCESS_TOKEN", provider_hint="linkedin")
    li_base = ctx.base_url("linkedin", "https://api.linkedin.com")
    headers = linkedin_headers(ctx, token)

    resolved_author = author_urn or ctx.get_key("LINKEDIN_PERSON_URN")
    if not resolved_author:
        ui_resp = req_fn("GET", f"{li_base}/v2/userinfo", headers={"Authorization": f"Bearer {token}"})
        ui_data = ui_resp.json() if isinstance(ui_resp.json(), dict) else {}
        sub = ui_data.get("sub")
        if not sub:
            raise HttpSafetyError(
                "missing_author_urn",
                "LINKEDIN_PERSON_URN",
                hint="Could not resolve author URN from /v2/userinfo; pass author_urn or set LINKEDIN_PERSON_URN.",
            )
        resolved_author = f"urn:li:person:{sub}"

    media_urn: str | None = None
    image_urns: list[str] = []
    if resolved_images:
        for img_path in resolved_images:
            img_bytes = img_path.read_bytes()
            img_mime = mimetypes.guess_type(img_path.name)[0] or "image/jpeg"
            init_resp = req_fn(
                "POST",
                f"{li_base}/rest/images?action=initializeUpload",
                headers=headers,
                json_body={"initializeUploadRequest": {"owner": resolved_author}},
            )
            init_raw = init_resp.json() if isinstance(init_resp.json(), dict) else {}
            val = init_raw.get("value") if isinstance(init_raw.get("value"), dict) else init_raw
            urn = val.get("image") or val.get("asset") or val.get("urn")
            upload_url = val.get("uploadUrl")
            if not urn or not upload_url:
                raise HttpSafetyError(
                    "linkedin_media_init_failed",
                    "image_paths",
                    hint="LinkedIn /rest/images?action=initializeUpload did not return uploadUrl and image URN.",
                )
            _linkedin_put_part(str(upload_url), img_bytes, img_mime, token, http_fn=req_fn)
            image_urns.append(str(urn))
    elif mpath is not None and mkind is not None:
        file_bytes = mpath.read_bytes()
        mime = mimetypes.guess_type(mpath.name)[0] or "application/octet-stream"
        endpoint_map = {
            "image": ("images", "image"),
            "document": ("documents", "document"),
            "video": ("videos", "video"),
        }
        plural, urn_key = endpoint_map[mkind]
        init_req: dict[str, Any] = {"owner": resolved_author}
        if mkind == "video":
            init_req.update({
                "fileSizeBytes": len(file_bytes),
                "uploadCaptions": False,
                "uploadThumbnail": False,
            })
        init_resp = req_fn(
            "POST",
            f"{li_base}/rest/{plural}?action=initializeUpload",
            headers=headers,
            json_body={"initializeUploadRequest": init_req},
        )
        init_raw = init_resp.json() if isinstance(init_resp.json(), dict) else {}
        val = init_raw.get("value") if isinstance(init_raw.get("value"), dict) else init_raw
        media_urn = val.get(urn_key) or val.get("asset") or val.get("urn")

        if mkind == "video":
            instructions = val.get("uploadInstructions")
            if isinstance(instructions, list) and instructions:
                uploaded_part_ids: list[str] = []
                for inst in instructions:
                    if not isinstance(inst, dict) or not inst.get("uploadUrl"):
                        raise HttpSafetyError(
                            "linkedin_media_init_failed",
                            "media_path",
                            hint="LinkedIn video uploadInstructions entry missing uploadUrl.",
                        )
                    first_b = int(inst.get("firstByte", 0))
                    last_b = int(inst.get("lastByte", len(file_bytes) - 1))
                    part_resp = _linkedin_put_part(
                        str(inst["uploadUrl"]),
                        file_bytes[first_b : last_b + 1],
                        "application/octet-stream",
                        token,
                        http_fn=req_fn,
                    )
                    etag = part_resp.headers.get("etag")
                    if etag is not None:
                        uploaded_part_ids.append(etag)
            elif val.get("uploadUrl"):
                part_resp = _linkedin_put_part(str(val["uploadUrl"]), file_bytes, "application/octet-stream", token, http_fn=req_fn)
                etag = part_resp.headers.get("etag")
                uploaded_part_ids = [etag] if etag is not None else []
            else:
                raise HttpSafetyError(
                    "linkedin_media_init_failed",
                    "media_path",
                    hint="LinkedIn /rest/videos?action=initializeUpload did not return uploadInstructions or uploadUrl.",
                )
            if not media_urn:
                raise HttpSafetyError(
                    "linkedin_media_init_failed",
                    "media_path",
                    hint="LinkedIn /rest/videos?action=initializeUpload did not return a video URN.",
                )
            req_fn(
                "POST",
                f"{li_base}/rest/videos?action=finalizeUpload",
                headers=headers,
                json_body={
                    "finalizeUploadRequest": {
                        "video": str(media_urn),
                        "uploadToken": str(val.get("uploadToken") or ""),
                        "uploadedPartIds": uploaded_part_ids,
                    }
                },
            )
            encoded_video_urn = urllib.parse.quote(str(media_urn), safe="")
            vid_status = "WAITING_UPLOAD"
            for attempt in range(max(1, max_polls)):
                st_resp = req_fn("GET", f"{li_base}/rest/videos/{encoded_video_urn}", headers=headers, timeout=60.0)
                st_data = st_resp.json() if isinstance(st_resp.json(), dict) else {}
                vid_status = str(st_data.get("status") or "").upper()
                if vid_status == "AVAILABLE":
                    break
                if vid_status == "PROCESSING_FAILED":
                    raise HttpSafetyError(
                        "linkedin_video_processing_failed",
                        "media_path",
                        hint=f"LinkedIn video processing failed: {st_data.get('processingFailureReason') or st_data}",
                    )
                if attempt + 1 < max_polls and poll_interval > 0:
                    time.sleep(poll_interval)
            else:
                raise HttpSafetyError(
                    "linkedin_video_timeout",
                    "media_path",
                    hint=f"LinkedIn video {media_urn} did not become AVAILABLE (last status: {vid_status}).",
                )
        else:
            upload_url = val.get("uploadUrl")
            if not media_urn or not upload_url:
                raise HttpSafetyError(
                    "linkedin_media_init_failed",
                    "media_path",
                    hint=f"LinkedIn /rest/{plural}?action=initializeUpload did not return uploadUrl and {urn_key} URN.",
                )
            _linkedin_put_part(str(upload_url), file_bytes, mime, token, http_fn=req_fn)

    post_body: dict[str, Any] = {
        "author": resolved_author,
        "commentary": li_escape(text),
        "visibility": "PUBLIC",
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    if image_urns:
        if len(image_urns) == 1:
            post_body["content"] = {"media": {"id": image_urns[0], "altText": ""}}
        else:
            post_body["content"] = {"multiImage": {"images": [{"id": urn, "altText": ""} for urn in image_urns]}}
    elif media_urn and mpath is not None:
        post_body["content"] = {"media": {"id": str(media_urn), "title": mpath.stem}}

    post_resp = req_fn("POST", f"{li_base}/rest/posts", headers=headers, json_body=post_body)
    post_data = post_resp.json() if post_resp.body and isinstance(post_resp.json(), dict) else {}
    post_urn = post_resp.headers.get("x-restli-id") or post_resp.headers.get("x-linkedin-id") or post_data.get("id")
    if not post_urn:
        raise HttpSafetyError("publish_failed", "linkedin", hint="LinkedIn /rest/posts did not return a post URN.")

    post_url = f"https://www.linkedin.com/feed/update/{post_urn}/"
    base_meta = {
        "author_urn": resolved_author,
        "media_urn": str(media_urn) if media_urn else None,
        "media_kind": mkind,
        "comment_urn": None,
        "api_version": headers["Linkedin-Version"],
    }
    # Persist immediately after post creation so comment failures never lose post_urn.
    release = record_release(
        ctx,
        platform="linkedin",
        remote_id=str(post_urn),
        url=post_url,
        project_id=project_id,
        title=text.splitlines()[0][:80],
        visibility="public",
        metadata=base_meta,
    )

    comment_urn: str | None = None
    if first_comment and first_comment.strip():
        try:
            encoded_urn = urllib.parse.quote(str(post_urn), safe="")
            # /v2/socialActions accepts standard member tokens (w_member_social) WITHOUT REST version headers.
            c_resp = req_fn(
                "POST",
                f"{li_base}/v2/socialActions/{encoded_urn}/comments",
                headers={"Authorization": f"Bearer {token}"},
                json_body={
                    "actor": resolved_author,
                    "object": str(post_urn),
                    "message": {"text": first_comment.strip()},
                },
            )
            c_data = c_resp.json() if c_resp.body and isinstance(c_resp.json(), dict) else {}
            comment_urn = (
                c_resp.headers.get("x-restli-id")
                or c_data.get("$URN")
                or c_data.get("commentUrn")
                or c_data.get("id")
            )
            release = record_release(
                ctx,
                platform="linkedin",
                remote_id=str(post_urn),
                url=post_url,
                project_id=project_id,
                title=text.splitlines()[0][:80],
                visibility="public",
                metadata={**base_meta, "comment_urn": str(comment_urn) if comment_urn else None},
            )
        except HttpSafetyError as err:
            followup_error = err.to_dict()
            release = record_release(
                ctx,
                platform="linkedin",
                remote_id=str(post_urn),
                url=post_url,
                project_id=project_id,
                title=text.splitlines()[0][:80],
                visibility="public",
                metadata={**base_meta, "partial_success": True, "followup_error": followup_error},
            )
            return {
                "ok": False,
                "partial_success": True,
                "dry_run": False,
                "platform": "linkedin",
                "remote_id": str(post_urn),
                "url": post_url,
                "author_urn": resolved_author,
                "media_urn": str(media_urn) if media_urn else None,
                "comment_urn": None,
                "followup_error": followup_error,
                "release": release,
            }

    return {
        "ok": True,
        "dry_run": False,
        "platform": "linkedin",
        "remote_id": str(post_urn),
        "url": post_url,
        "author_urn": resolved_author,
        "media_urn": str(media_urn) if media_urn else None,
        "comment_urn": str(comment_urn) if comment_urn else None,
        "release": release,
    }


def _put_part(url: str, data: bytes, content_type: str) -> dict:
    """The treg route's direct PUT of one part to LinkedIn's signed URL (what transport.put_bytes did with
    through_treg=False), with our client's bounded retry: 120 s per try, three tries on a timeout or dropped
    connection, HTTP errors not retried (2026-12-10)."""
    return li._put_once(url, data, {"Content-Type": content_type})


def li_upload(kind: str, path: Path, log) -> str:
    size = path.stat().st_size
    body = {"initializeUploadRequest": {"owner": LINKEDIN_AUTHOR}}
    if kind == "videos":
        body["initializeUploadRequest"].update({"fileSizeBytes": size, "uploadCaptions": False, "uploadThumbnail": False})
    r = tc(f"linkedin/rest/{kind}", method="POST", query={"action": "initializeUpload"}, data=body, extra_headers=LINKEDIN_HEADERS)
    v = r.output["value"]
    log.append(r.call_id)
    data = path.read_bytes()
    if kind != "videos":
        _put_part(v["uploadUrl"], data, mimetypes.guess_type(path.name)[0] or "application/octet-stream")   # signed LinkedIn upload URL; treg has no route to www.linkedin.com
        return v.get("image") or v.get("document")
    etags = []
    for part in v["uploadInstructions"]:
        h = _put_part(part["uploadUrl"], data[part["firstByte"]:part["lastByte"] + 1], "application/octet-stream")
        etags.append(h.get("etag"))
    tc("linkedin/rest/videos", method="POST", query={"action": "finalizeUpload"}, extra_headers=LINKEDIN_HEADERS,
       data={"finalizeUploadRequest": {"video": v["video"], "uploadToken": v.get("uploadToken", ""), "uploadedPartIds": etags}})
    for _ in range(60):
        st = tc(f"linkedin/rest/videos/{urllib.request.quote(v['video'], safe='')}", method="GET", extra_headers=LINKEDIN_HEADERS).output
        if st.get("status") == "AVAILABLE":
            break
        if st.get("status") == "PROCESSING_FAILED":
            raise RuntimeError(f"LinkedIn could not process the video: {st}")
        time.sleep(10)
    return v["video"]


def li_own(a) -> bool:
    """Our own LinkedIn client instead of treg: direct transport, --via own, or --via auto with a token."""
    v = getattr(a, "via", "auto") or "auto"
    if v == "own":
        return True
    if v == "treg":
        return False
    if active_transport() == "direct":
        return True
    return li.configured()


def _readback_post(s: dict, url: str, log: list) -> None:
    """Confirm the new post's public page without login. Never fails or retries the send: the post is already out."""
    try:
        res = li.check_post(url)
    except Exception as e:
        res = {"state": "unverified", "url": url, "evidence": f"check failed: {str(e)[:160]}"}
    s["readback"] = res
    if res.get("state") == "live":
        s["verified_at"] = res.get("checked_at") or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        log.append("li-check:live")
    else:
        s.pop("verified_at", None)
        log.append(f"li-check:{res.get('state', 'unverified')}")


def send_linkedin_own(s, a, log, publish: bool = True):
    author = li.me()["author"]
    content = None
    if s["media"]:
        content = {"media": {"id": li.upload("videos", s["media"], author), "title": s["title"] or ""}}
    elif s["document"]:
        content = {"media": {"id": li.upload("documents", s["document"], author),
                             "title": s["title"] or s["document"].stem.replace("-", " ")}}
    elif len(s["images"]) == 1:
        content = {"media": {"id": li.upload("images", s["images"][0], author), "altText": getattr(a, "alt_text", None) or ""}}
    elif s["images"]:
        content = {"multiImage": {"images": [{"id": li.upload("images", p, author), "altText": ""} for p in s["images"]]}}
    if content:
        log.append("li-media:" + (content.get("media", {}).get("id") or ",".join(i["id"] for i in content["multiImage"]["images"])))
    if not publish:
        return "staged:" + (log[-1].split(":", 1)[1] if content else "text-only (nothing to upload)")
    url = li.create_post(li_escape(s["caption"]), author, content)
    log.append("li-post:" + url.rstrip("/").rsplit("/", 1)[-1])
    if s.get("reply"):
        try:   # the first comment (links, sources); the post is already live, so a failure is logged, not fatal
            log.append("li-comment:" + li.comment(url, s["reply"], author))
        except li.LIError as e:
            log.append(f"li-comment failed: {str(e)[:160]}")
    _readback_post(s, url, log)
    return url


def send_linkedin(s, a, log, publish: bool = True):
    via = getattr(a, "via", "auto") or "auto"
    if via != "treg" and active_transport() == "direct":
        if not publish:
            log.append("li-direct:dry-run")
            return "staged:dry-run"
        ctx = open_direct_context()
        media_path = None
        media_kind = None
        image_paths: tuple[Path, ...] = ()
        if s.get("media"):
            media_path = s["media"]
            media_kind = "video"
        elif s.get("document"):
            media_path = s["document"]
            media_kind = "document"
        elif len(s.get("images") or []) == 1:
            media_path = s["images"][0]
            media_kind = "image"
        elif s.get("images"):
            image_paths = tuple(s["images"])
        res = publish_linkedin(
            ctx,
            s["caption"],
            media_path=media_path,
            media_kind=media_kind,
            image_paths=image_paths,
            first_comment=s.get("reply"),
            project_id=s.get("project"),
            confirm_publish=True,
            approval_id=getattr(a, "approval_id", None),
            piece=getattr(a, "piece", None),
        )
        log.append(f"li-post:{res['remote_id']}")
        if res.get("comment_urn"):
            log.append(f"li-comment:{res['comment_urn']}")
        elif res.get("partial_success"):
            log.append(f"li-comment failed: {res.get('followup_error')}")
        return str(res["url"])
    if li_own(a):
        return send_linkedin_own(s, a, log, publish)
    if not publish:
        raise RuntimeError("stage on LinkedIn needs our own client (a LinkedIn token); treg has no upload-only step")
    post = {"author": LINKEDIN_AUTHOR, "commentary": li_escape(s["caption"]), "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
    if s["media"]:
        post["content"] = {"media": {"id": li_upload("videos", s["media"], log), "title": s["title"] or ""}}
    elif s["document"]:
        post["content"] = {"media": {"id": li_upload("documents", s["document"], log), "title": s["title"] or s["document"].stem.replace("-", " ")}}
    elif len(s["images"]) == 1:
        post["content"] = {"media": {"id": li_upload("images", s["images"][0], log), "altText": getattr(a, "alt_text", None) or ""}}
    elif s["images"]:
        post["content"] = {"multiImage": {"images": [{"id": li_upload("images", p, log), "altText": ""} for p in s["images"]]}}
    r = tc("linkedin.linkedin.user.post.create", method="POST", data=post, extra_headers=LINKEDIN_HEADERS)
    log.append(r.call_id)
    urn = r.headers.get("x-restli-id") or r.headers.get("x-linkedin-id")
    if not urn:
        raise RuntimeError("LinkedIn accepted the post but returned no post id; check the feed and record it with releases.py")
    url = f"https://www.linkedin.com/feed/update/{urn}/"
    _readback_post(s, url, log)
    return url
