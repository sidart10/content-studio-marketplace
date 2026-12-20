"""Publish content to YouTube.

Route (post_content --via): auto = direct Google OAuth client when configured, else configured transport;
own forces the own project, treg forces treg. Since Google's 2026-11-02 policy change, uploads from an unverified API
project are no longer locked private and cost 1 unit from a dedicated 100/day bucket per project; treg's "youtube-2"
shares treg's app quota with every treg user (it ran out Dec 1-2). A lock is still checked after every upload.

    python3 -m tools.posting.platforms.youtube.publish make-public <video id> --send-it "<creator's words>" \
        [--project VID-... --master exports/master/<promoted master>]   # records the release when both are given
"""

from __future__ import annotations

import argparse
import datetime
import io
import json
import mimetypes
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping

from tools.posting.shared.context import (
    check_publish_approval,
    check_publish_guard,
    history_path,
    open_direct_context,
    post_queue_path,
    record_release,
    require_file,
)
from tools.posting.shared.transport import active_transport, check_same_video, jpeg, tc
from tools.shared.creator_context import CreatorContext
from tools.shared.http_safety import (
    HttpSafetyError,
    http_request,
    redact_text,
    validate_trusted_upload_url,
)
from tools.shared.workspace_layout import creator_profile, is_split_mode


def _youtube_channels() -> dict[str, tuple[str, str]]:
    override = globals().get("CHANNELS")
    if override is not None:
        return override
    try:
        if is_split_mode():
            handle = ((creator_profile().get("handles") or {}).get("youtube") or "").strip()
            return {"main": ("youtube-2", handle)}
        p = creator_profile()
    except FileNotFoundError:
        return {"main": ("youtube-2", "")}
    handles = p.get("handles") or {}
    return {
        "main": ("youtube-2", str(handles.get("youtube") or "")),
        "vlogs": ("youtube-vlogs", str(p.get("youtube_vlogs_handle") or "")),
    }


def __getattr__(name: str):
    if name == "CHANNELS":
        return _youtube_channels()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

DAILY_CAP = 10   # uploads per Pacific day, well under the own project's 100-unit upload bucket (runaway guard)
UPLOAD_TRIES = 3
API = "https://www.googleapis.com/youtube/v3"
# videos.update status fields we may send back; read-only ones (uploadStatus, madeForKids, ...) are left out
SETTABLE_STATUS = ("embeddable", "license", "privacyStatus", "publicStatsViewable", "publishAt",
                   "selfDeclaredMadeForKids", "containsSyntheticMedia")


class YouTubeHTTPError(RuntimeError):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


def own_configured() -> bool:
    """True when the own project's client id/secret and refresh token are present (env or Keychain); no network call.
    post_content's --via auto then uploads through the own project instead of treg."""
    from tools.posting.platforms.youtube import comment_client as own
    try:
        own._client()
        return bool(own._refresh_token())
    except own.YouTubeError:
        return False


def use_own(a) -> bool:
    via = getattr(a, "via", "auto") or "auto"
    if via == "own":
        return True
    if via == "treg":
        return False
    if active_transport() == "direct":
        return True
    return own_configured()


_YT_RANGE_RE = re.compile(r"^bytes=0-(\d+)$", re.IGNORECASE)
_YT_THUMB_MAX_BYTES = 2 * 1024 * 1024


class _YouTubeResumableRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Do not auto-follow HTTP 308 (Resume Incomplete) or cross-origin redirects carrying auth."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if code == 308:
            return None
        target = urllib.parse.urljoin(req.full_url, newurl)
        old_split = urllib.parse.urlsplit(req.full_url)
        new_split = urllib.parse.urlsplit(target)
        if (old_split.scheme.lower(), old_split.netloc.lower()) != (new_split.scheme.lower(), new_split.netloc.lower()):
            try:
                fp.close()
            except Exception:
                pass
            raise HttpSafetyError(
                "cross_origin_auth_redirect_blocked",
                "youtube",
                hint="Refused cross-origin or scheme-downgrading redirect on an authenticated YouTube upload.",
                status_code=int(code),
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_YT_OPENER = urllib.request.build_opener(_YouTubeResumableRedirectHandler)


def youtube_access_token(ctx: Any, *, http_fn: Callable[..., Any] | None = None) -> str:
    """Exchange YOUTUBE_REFRESH_TOKEN for a short-lived Google OAuth access token."""
    client_id = ctx.require_key("YOUTUBE_CLIENT_ID", provider_hint="youtube")
    client_secret = ctx.require_key("YOUTUBE_CLIENT_SECRET", provider_hint="youtube")
    refresh_token = ctx.require_key("YOUTUBE_REFRESH_TOKEN", provider_hint="youtube")
    oauth2_base = ctx.base_url("oauth2", "https://oauth2.googleapis.com")
    req_fn = http_fn or http_request
    resp = req_fn(
        "POST",
        f"{oauth2_base}/token",
        form_body={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
    )
    data = resp.json()
    token = data.get("access_token") if isinstance(data, dict) else None
    if not token:
        raise HttpSafetyError(
            "oauth_refresh_failed",
            "YOUTUBE_REFRESH_TOKEN",
            hint="Google OAuth token refresh did not return an access_token.",
        )
    return str(token)


def auth_check_youtube(ctx: Any, *, http_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Verify YouTube OAuth credentials against channels.list?mine=true."""
    access_token = youtube_access_token(ctx, http_fn=http_fn)
    yt_base = ctx.base_url("youtube", "https://www.googleapis.com")
    req_fn = http_fn or http_request
    resp = req_fn(
        "GET",
        f"{yt_base}/youtube/v3/channels?part=snippet&mine=true",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    data = resp.json() if isinstance(resp.json(), dict) else {}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    first = items[0] if items and isinstance(items[0], dict) else {}
    snippet = first.get("snippet") if isinstance(first.get("snippet"), dict) else {}
    return {
        "ok": True,
        "platform": "youtube",
        "account": {
            "channel_id": first.get("id"),
            "title": snippet.get("title"),
            "custom_url": snippet.get("customUrl"),
        },
    }


def _ensure_safe_upload_url(upload_url: str, *, allowed_base_url: str | None = None) -> str:
    return validate_trusted_upload_url(
        upload_url,
        field="upload_url",
        allowed_host_suffixes=("googleapis.com",),
        allowed_base_url=allowed_base_url,
    )


def _parse_youtube_range_offset(headers: Mapping[str, str]) -> int | None:
    rng = {k.lower(): v for k, v in headers.items()}.get("range")
    if not rng:
        return None
    m = _YT_RANGE_RE.match(rng.strip())
    if not m:
        return None
    return int(m.group(1)) + 1


def _youtube_received_offset(headers: Mapping[str, str]) -> int:
    parsed = _parse_youtube_range_offset(headers)
    if parsed is not None:
        return parsed
    rng = {k.lower(): v for k, v in headers.items()}.get("range")
    if not rng or "-" not in rng:
        return 0
    try:
        return int(rng.rsplit("-", 1)[1]) + 1
    except ValueError:
        return 0


def _youtube_probe_offset(
    upload_url: str,
    access_token: str,
    size: int,
    *,
    allowed_base_url: str | None = None,
) -> tuple[dict[str, Any] | None, int]:
    _ensure_safe_upload_url(upload_url, allowed_base_url=allowed_base_url)
    req = urllib.request.Request(
        upload_url,
        data=b"",
        method="PUT",
        headers={
            "User-Agent": "content-studio-cli/0.1",
            "Authorization": f"Bearer {access_token}",
            "Content-Range": f"bytes */{size}",
            "Content-Length": "0",
        },
    )
    try:
        with _YT_OPENER.open(req, timeout=120.0) as resp:
            raw = resp.read()
            parsed = json.loads(raw.decode("utf-8")) if raw.strip() else {}
            return (parsed if isinstance(parsed, dict) else {}), size
    except HttpSafetyError:
        raise
    except urllib.error.HTTPError as exc:
        if exc.code == 308:
            hdrs = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else ())}
            exc.close()
            return None, _youtube_received_offset(hdrs)
        raw = exc.read() if exc.fp else b""
        exc.close()
        snippet = redact_text(raw.decode("utf-8", errors="replace").strip()[:300], (access_token,))
        raise HttpSafetyError(
            "http_error",
            "youtube",
            hint=f"HTTP {exc.code} probing YouTube resumable session: {snippet}",
            status_code=int(exc.code),
        ) from None


def _youtube_put_chunk(
    upload_url: str,
    headers: Mapping[str, str],
    chunk: bytes,
    *,
    allowed_base_url: str | None = None,
    http_fn: Callable[..., Any] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    _ensure_safe_upload_url(upload_url, allowed_base_url=allowed_base_url)
    if http_fn is not None:
        resp = http_fn("PUT", upload_url, headers=headers, data=chunk, timeout=3600.0)
        return resp.status, resp.headers, resp.body
    req_headers = {"User-Agent": "content-studio-cli/0.1", **headers}
    req = urllib.request.Request(upload_url, data=chunk, method="PUT", headers=req_headers)
    try:
        with _YT_OPENER.open(req, timeout=3600.0) as resp:
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return int(resp.status), resp_headers, resp.read()
    except HttpSafetyError:
        raise
    except urllib.error.HTTPError as exc:
        hdrs = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else ())}
        raw = exc.read() if exc.fp else b""
        exc.close()
        if exc.code == 308:
            return 308, hdrs, raw
        parsed = urllib.parse.urlsplit(upload_url)
        safe_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
        auth_val = str(headers.get("Authorization") or "")
        tok = auth_val.split(None, 1)[1] if " " in auth_val else auth_val
        snippet = redact_text(raw.decode("utf-8", errors="replace").strip()[:300], (tok,))
        raise HttpSafetyError(
            "http_error",
            safe_url,
            hint=f"HTTP {exc.code} from {safe_url}: {snippet}" if snippet else f"HTTP {exc.code} from {safe_url}",
            status_code=int(exc.code),
        ) from None
    except urllib.error.URLError as exc:
        parsed = urllib.parse.urlsplit(upload_url)
        safe_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
        raise HttpSafetyError("network_error", safe_url, hint=str(exc.reason)) from None


def _youtube_put_resumable(
    upload_url: str,
    access_token: str,
    video_bytes: bytes,
    content_type: str,
    *,
    tries: int = 5,
    allowed_base_url: str | None = None,
    http_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    _ensure_safe_upload_url(upload_url, allowed_base_url=allowed_base_url)
    size = len(video_bytes)
    offset = 0
    max_tries = max(1, tries)
    last_err: HttpSafetyError | None = None
    for attempt in range(1, max_tries + 1):
        if not (0 <= offset < size):
            raise HttpSafetyError(
                "youtube_upload_failed",
                "youtube",
                hint=f"Invalid YouTube resumable upload offset {offset} for {size}-byte video.",
            )
        chunk = video_bytes[offset:]
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": content_type,
            "Content-Length": str(len(chunk)),
        }
        if offset > 0 or attempt > 1:
            headers["Content-Range"] = f"bytes {offset}-{size - 1}/{size}"

        try:
            status, resp_headers, raw_body = _youtube_put_chunk(
                upload_url, headers, chunk, allowed_base_url=allowed_base_url, http_fn=http_fn
            )
            if status != 308:
                parsed = json.loads(raw_body.decode("utf-8")) if raw_body.strip() else {}
                return parsed if isinstance(parsed, dict) else {}

            last_err = HttpSafetyError(
                "http_error",
                "youtube",
                hint=f"YouTube resumable upload returned HTTP 308 (attempt {attempt}/{max_tries}).",
                status_code=308,
            )
            if attempt >= max_tries:
                break
            direct_offset = _parse_youtube_range_offset(resp_headers)
            if direct_offset is not None and 0 <= direct_offset < size:
                offset = direct_offset
                continue
            if direct_offset is not None and (direct_offset < 0 or direct_offset > size):
                raise HttpSafetyError(
                    "youtube_upload_failed",
                    "youtube",
                    hint=f"YouTube 308 Range offset {direct_offset} is out of bounds for {size}-byte video.",
                    status_code=308,
                )
            try:
                completed, new_offset = _youtube_probe_offset(
                    upload_url, access_token, size, allowed_base_url=allowed_base_url
                )
            except (HttpSafetyError, urllib.error.URLError, TimeoutError, OSError):
                continue
            if completed is not None:
                return completed
            if not (0 <= new_offset < size):
                raise HttpSafetyError(
                    "youtube_upload_failed",
                    "youtube",
                    hint=f"YouTube probe offset {new_offset} is out of bounds for {size}-byte video.",
                    status_code=308,
                )
            offset = new_offset
            continue
        except HttpSafetyError as err:
            resumable = (
                err.code == "network_error"
                or err.status_code == 308
                or (err.status_code is not None and err.status_code >= 500)
            )
            if not resumable:
                raise
            last_err = err
            if attempt >= max_tries:
                break
            try:
                completed, new_offset = _youtube_probe_offset(
                    upload_url, access_token, size, allowed_base_url=allowed_base_url
                )
            except (HttpSafetyError, urllib.error.URLError, TimeoutError, OSError):
                continue
            if completed is not None:
                return completed
            if not (0 <= new_offset < size):
                raise HttpSafetyError(
                    "youtube_upload_failed",
                    "youtube",
                    hint=f"YouTube probe offset {new_offset} is out of bounds for {size}-byte video.",
                    status_code=err.status_code,
                )
            offset = new_offset
    assert last_err is not None
    raise HttpSafetyError(
        "youtube_upload_failed",
        "youtube",
        hint=f"YouTube resumable upload failed after {max_tries} tries: {last_err.hint or last_err.code}",
        status_code=last_err.status_code,
    )


def _prepare_youtube_thumbnail(tpath: Path) -> tuple[bytes, str]:
    thumb_bytes = tpath.read_bytes()
    thumb_mime = mimetypes.guess_type(tpath.name)[0] or "image/jpeg"
    if (tpath.suffix.lower() == ".png" or thumb_mime == "image/png") and len(thumb_bytes) > _YT_THUMB_MAX_BYTES:
        try:
            from PIL import Image  # type: ignore[import-not-found]
        except ImportError:
            return thumb_bytes, thumb_mime
        try:
            with Image.open(io.BytesIO(thumb_bytes)) as img:
                buf = io.BytesIO()
                img.convert("RGB").save(buf, format="JPEG", quality=92)
                return buf.getvalue(), "image/jpeg"
        except OSError:
            return thumb_bytes, thumb_mime
    return thumb_bytes, thumb_mime


def publish_youtube(
    ctx: Any,
    video_path: Path,
    *,
    title: str,
    description: str = "",
    tags: tuple[str, ...] = (),
    privacy: str = "unlisted",
    publish_at: str | None = None,
    thumbnail_path: Path | None = None,
    category_id: str = "28",
    made_for_kids: bool = False,
    synthetic_media: bool = False,
    is_short: bool = False,
    project_id: str | None = None,
    confirm_publish: bool = False,
    dry_run: bool | None = None,
    master_path: Path | None = None,
    approval_id: str | None = None,
    piece: str | None = None,
    require_approval: bool = True,
    http_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Upload a video to YouTube Data API v3 via resumable upload (defaults to dry-run preview)."""
    vpath = require_file(video_path, "video_path")
    tpath = require_file(thumbnail_path, "thumbnail_path") if thumbnail_path is not None else None
    priv = "private" if publish_at else (privacy or "unlisted").strip().lower()
    if priv not in ("private", "unlisted", "public"):
        raise HttpSafetyError("invalid_privacy", "privacy", hint="Use one of: private, unlisted, public.")
    if not title or not title.strip():
        raise HttpSafetyError("empty_title", "title", hint="YouTube uploads require a non-empty title.")

    preview = {
        "video_path": str(vpath),
        "size_bytes": vpath.stat().st_size,
        "title": title.strip(),
        "description_chars": len(description),
        "tags": list(tags),
        "privacy": priv,
        "publish_at": publish_at,
        "category_id": str(category_id),
        "made_for_kids": bool(made_for_kids),
        "synthetic_media": bool(synthetic_media),
        "is_short": bool(is_short),
        "thumbnail_path": str(tpath) if tpath else None,
        "project_id": project_id,
    }
    guard = check_publish_guard(
        confirm_publish=confirm_publish,
        dry_run=dry_run,
        platform="youtube",
        payload=preview,
    )
    if guard is not None:
        return guard

    check_publish_approval(
        platform="youtube",
        payload=preview,
        approval_id=approval_id,
        piece=piece,
        project_id=project_id,
        require_approval=require_approval,
    )
    if master_path is not None and Path(master_path).resolve() != vpath:
        check_same_video(vpath, Path(master_path).resolve())

    missing = [k for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN") if not ctx.backend.has(k)]
    if missing:
        raise HttpSafetyError("missing_credential", missing[0], hint=f"Configure {missing[0]} for youtube.")

    req_fn = http_fn or http_request
    access_token = youtube_access_token(ctx, http_fn=req_fn)
    upload_base = ctx.base_url("youtube_upload", "https://www.googleapis.com")
    video_bytes = vpath.read_bytes()
    content_type = mimetypes.guess_type(vpath.name)[0] or "video/mp4"

    metadata = {
        "snippet": {
            "title": title.strip(),
            "description": description,
            "tags": list(tags),
            "categoryId": str(category_id),
        },
        "status": {
            "privacyStatus": priv,
            "selfDeclaredMadeForKids": bool(made_for_kids),
            "containsSyntheticMedia": bool(synthetic_media),
            **({"publishAt": publish_at} if publish_at else {}),
        },
    }
    init_resp = req_fn(
        "POST",
        f"{upload_base}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={
            "Authorization": f"Bearer {access_token}",
            "X-Upload-Content-Length": str(len(video_bytes)),
            "X-Upload-Content-Type": content_type,
        },
        json_body=metadata,
    )
    upload_url = init_resp.headers.get("location")
    if not upload_url:
        raise HttpSafetyError(
            "missing_upload_location",
            "youtube",
            hint="YouTube resumable upload initiation did not return a Location header.",
        )

    put_data = _youtube_put_resumable(
        upload_url, access_token, video_bytes, content_type, tries=5, allowed_base_url=upload_base, http_fn=http_fn
    )
    video_id = put_data.get("id")
    if not video_id:
        raise HttpSafetyError("publish_failed", "youtube", hint="YouTube upload response did not include a video id.")

    returned_status = put_data.get("status") if isinstance(put_data.get("status"), dict) else {}
    returned_privacy = returned_status.get("privacyStatus")
    privacy_locked_warning = bool(
        priv != "private" and isinstance(returned_privacy, str) and returned_privacy.lower() == "private"
    )
    effective_visibility = str(returned_privacy) if privacy_locked_warning else priv
    video_url = f"https://youtube.com/shorts/{video_id}" if is_short else f"https://youtu.be/{video_id}"
    base_meta = {
        "tags": list(tags),
        "category_id": str(category_id),
        "made_for_kids": bool(made_for_kids),
        "synthetic_media": bool(synthetic_media),
        "is_short": bool(is_short),
        "thumbnail_uploaded": False,
        "privacy_locked_warning": privacy_locked_warning,
    }

    # Persist immediately after remote video creation so thumbnail failures never lose video_id.
    release = record_release(
        ctx,
        platform="youtube",
        remote_id=str(video_id),
        url=video_url,
        project_id=project_id,
        title=title.strip(),
        visibility=effective_visibility,
        metadata=base_meta,
    )

    thumbnail_uploaded = False
    if tpath is not None:
        try:
            thumb_bytes, thumb_mime = _prepare_youtube_thumbnail(tpath)
            req_fn(
                "POST",
                f"{upload_base}/upload/youtube/v3/thumbnails/set?videoId={urllib.parse.quote(str(video_id))}&uploadType=media",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": thumb_mime,
                },
                data=thumb_bytes,
                timeout=300.0,
            )
            thumbnail_uploaded = True
            release = record_release(
                ctx,
                platform="youtube",
                remote_id=str(video_id),
                url=video_url,
                project_id=project_id,
                title=title.strip(),
                visibility=effective_visibility,
                metadata={**base_meta, "thumbnail_uploaded": True},
            )
        except (HttpSafetyError, OSError) as err:
            followup_error = (
                err.to_dict()
                if isinstance(err, HttpSafetyError)
                else {"ok": False, "error": "thumbnail_upload_failed", "field": "thumbnail_path", "hint": str(err)}
            )
            release = record_release(
                ctx,
                platform="youtube",
                remote_id=str(video_id),
                url=video_url,
                project_id=project_id,
                title=title.strip(),
                visibility=effective_visibility,
                metadata={
                    **base_meta,
                    "thumbnail_uploaded": False,
                    "partial_success": True,
                    "followup_error": followup_error,
                },
            )
            return {
                "ok": False,
                "partial_success": True,
                "dry_run": False,
                "platform": "youtube",
                "remote_id": str(video_id),
                "url": video_url,
                "visibility": effective_visibility,
                "requested_privacy": priv,
                "privacy_locked_warning": privacy_locked_warning,
                "thumbnail_uploaded": False,
                "followup_error": followup_error,
                "release": release,
            }

    return {
        "ok": True,
        "dry_run": False,
        "platform": "youtube",
        "remote_id": str(video_id),
        "url": video_url,
        "visibility": effective_visibility,
        "requested_privacy": priv,
        "privacy_locked_warning": privacy_locked_warning,
        "thumbnail_uploaded": thumbnail_uploaded,
        "release": release,
    }


def _own_call(method, url, *, query=None, body=None, content_type=None, headers=None, timeout=300, ok_codes=()):
    """Direct Google API call with the creator's OAuth client login; returns (status, headers, parsed body).
    A status in ok_codes (e.g. 308 from a resumable-session query) is returned instead of raised."""
    import urllib.error
    import urllib.parse
    import urllib.request
    from tools.posting.platforms.youtube import comment_client as own
    full = f"{url}?{urllib.parse.urlencode(query)}" if query else url
    h = {"Authorization": f"Bearer {own.access_token()}", **(headers or {})}
    if content_type:
        h["Content-Type"] = content_type
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    req = urllib.request.Request(full, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, dict(r.headers), (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        if e.code in ok_codes:
            return e.code, dict(e.headers or {}), {}
        raise YouTubeHTTPError(f"YouTube {method} {url.split('googleapis.com/')[-1].split('?')[0]} HTTP {e.code}: "
                               f"{e.read().decode('utf-8', 'replace')[:300]}", e.code) from None


def _transient(exc: BaseException) -> bool:
    import urllib.error
    if isinstance(exc, YouTubeHTTPError):
        return exc.code >= 500
    return isinstance(exc, (TimeoutError, ConnectionError, urllib.error.URLError))


def _received(hdrs: dict) -> int:
    """Bytes Google holds from a 308 reply's Range header ("bytes=0-N"); 0 when it has none."""
    rng = {k.lower(): v for k, v in (hdrs or {}).items()}.get("range")
    return int(rng.rsplit("-", 1)[1]) + 1 if rng else 0


def upload_resumable(session: str, data: bytes, *, call=None, tries: int = UPLOAD_TRIES, log=None) -> dict:
    """PUT the bytes to an open resumable session. On a timeout or 5xx, ask the session how much it has
    (Content-Range: bytes */size) and resume from there, at most `tries` PUTs. Only the session is retried: the
    initial POST that creates the video is never repeated, so a retry can't make a second video."""
    call = call or _own_call
    size, offset, last = len(data), 0, None
    for attempt in range(1, tries + 1):
        try:
            hdr = {"Content-Range": f"bytes {offset}-{size - 1}/{size}"} if offset else None
            _, _, out = call("PUT", session, body=data[offset:], content_type="video/mp4", headers=hdr, timeout=3600)
            return out
        except Exception as exc:  # noqa: BLE001
            if not _transient(exc):
                raise
            last = exc
            if log is not None:
                log.append(f"upload try {attempt} interrupted: {str(exc)[:120]}")
        if attempt == tries:
            break
        code, hdrs, out = call("PUT", session, body=b"", headers={"Content-Range": f"bytes */{size}"}, timeout=120,
                               ok_codes=(308,))
        if code in (200, 201):
            return out   # Google already had every byte
        offset = _received(hdrs)
        if log is not None:
            log.append(f"resuming upload at byte {offset} of {size}")
    raise RuntimeError(f"YouTube upload failed after {tries} tries ({str(last)[:200]}); the video was not completed")


def _pacific_today(now: datetime.datetime | None = None) -> datetime.date:
    from zoneinfo import ZoneInfo
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return now.astimezone(ZoneInfo("America/Los_Angeles")).date()


def _jsonl(path: Path):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        try:
            yield json.loads(line)
        except ValueError:
            continue


def _on_day(stamp: str | None, day: datetime.date) -> bool:
    try:
        t = datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return False
    return _pacific_today(t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)) == day


def uploads_today(now=None, queue: Path | None = None, history: Path | None = None) -> set[str]:
    """YouTube uploads today (Pacific): queue `sent` events plus releases recorded today, deduplicated by URL."""
    queue = queue or post_queue_path()
    history = history or history_path()
    day, seen = _pacific_today(now), set()
    for e in _jsonl(queue):
        res = e.get("result") or {}
        if e.get("event") == "sent" and res.get("platform") == "youtube" and _on_day(e.get("logged_at"), day):
            seen.add(res.get("url") or e.get("id"))
    for e in _jsonl(history):
        row = e.get("row") or {}
        if e.get("event") == "record" and e.get("change") == "added" and e.get("platform") == "youtube" \
                and _on_day(e.get("at"), day):
            seen.add(row.get("url") or e.get("release_id"))
    return seen


def check_daily_cap(now=None, queue: Path | None = None, history: Path | None = None, cap: int = DAILY_CAP) -> int:
    n = len(uploads_today(now, queue, history))
    if n >= cap:
        raise RuntimeError(f"YouTube daily cap: {n} uploads already today (Pacific), the cap is {cap}; nothing was uploaded. "
                           "Raise DAILY_CAP in tools/posting/platforms/youtube/publish.py only with creator approval.")
    return n


def _status(a) -> dict:
    status = {"privacyStatus": getattr(a, "privacy", None) or "public", "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": a.ai_generated == "yes"}
    if a.publish_at:
        status.update(privacyStatus="private", publishAt=a.publish_at)
    return status


def check_lock(vid: str, asked: dict, got: dict, log: list) -> None:
    """Log what Google kept; a public (or unlisted) upload that came back private is a lock: raise before anything else
    (thumbnail, release) happens."""
    log.append(f"upload {vid}: privacyStatus={got.get('privacyStatus')} uploadStatus={got.get('uploadStatus')}")
    if asked.get("privacyStatus") != "private" and got.get("privacyStatus") == "private":
        raise RuntimeError(f"YouTube locked video {vid} to private (asked {asked.get('privacyStatus')}); nothing else "
                           "was posted. Check the API project's audit status before uploading again.")


def _own_handle_check(handle: str, call) -> dict:
    _, _, me = call("GET", f"{API}/channels", query={"part": "snippet", "mine": "true"})
    item = me["items"][0]
    got = item["snippet"].get("customUrl", "")
    if got.lower() != handle.lower():
        raise RuntimeError(f"the configured YouTube login is {got}, not {handle}; nothing was changed")
    return item


def send_youtube_own(s, a, log, call=None):
    """Upload through the creator's own Google project (--via own, or --via auto when its login is configured)."""
    call = call or _own_call
    _own_handle_check(_youtube_channels()[a.channel][1], call)
    status = _status(a)
    size = s["media"].stat().st_size
    _, hdrs, _ = call("POST", "https://www.googleapis.com/upload/youtube/v3/videos",
                      query={"part": "snippet,status", "uploadType": "resumable"}, content_type="application/json",
                      body={"snippet": {"title": s["title"], "description": s["caption"], "categoryId": "28"},
                            "status": status},
                      headers={"X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    session = {k.lower(): v for k, v in hdrs.items()}.get("location")
    if not session:
        raise RuntimeError("YouTube gave no upload session; nothing was uploaded")
    out = upload_resumable(session, s["media"].read_bytes(), call=call, log=log)
    vid = out["id"]
    got = out.get("status") or {}
    try:   # read back what YouTube kept (1 unit); the upload's own reply is the fallback
        _, _, back = call("GET", f"{API}/videos", query={"part": "status", "id": vid})
        got = (back.get("items") or [{}])[0].get("status") or got
    except Exception as e:  # noqa: BLE001
        log.append(f"status read-back failed: {str(e)[:120]}")
    check_lock(vid, status, got, log)
    if s.get("cover"):
        try:
            call("POST", "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                 query={"videoId": vid, "uploadType": "media"}, body=jpeg(s["cover"]).read_bytes(), content_type="image/jpeg")
        except Exception as e:  # noqa: BLE001
            log.append(f"thumbnail not set: {str(e)[:160]}")
    short = "9x16" in s["media"].name
    return f"https://youtube.com/shorts/{vid}" if short else f"https://youtu.be/{vid}"


def treg_path(tool: str, url: str) -> str:
    """A full Google URL as a treg path on one named connection: "youtube-2/upload/youtube/v3/videos?...". """
    from urllib.parse import urlsplit
    u = urlsplit(url)
    if not u.netloc.endswith("googleapis.com"):
        raise RuntimeError(f"unexpected YouTube upload host {u.netloc}; nothing was uploaded")
    return f"{tool}{u.path}" + (f"?{u.query}" if u.query else "")


def send_youtube(s, a, log, *, context: CreatorContext | None = None, transport=None):
    if context is not None:
        from tools.posting.shared.creator_routes import send_fixture_youtube
        return send_fixture_youtube(context, s, transport)
    if transport is not None:
        raise ValueError("fixture transport requires a selected context")
    n = check_daily_cap()
    log.append(f"youtube uploads today before this one: {n}")
    via = getattr(a, "via", "auto") or "auto"
    if via != "treg" and active_transport() == "direct":
        ctx = open_direct_context()
        publish_at = getattr(a, "publish_at", None)
        privacy = "private" if publish_at else (getattr(a, "privacy", None) or "public")
        res = publish_youtube(
            ctx,
            s["media"],
            title=s["title"],
            description=s.get("caption") or "",
            privacy=privacy,
            publish_at=publish_at,
            thumbnail_path=s.get("cover"),
            synthetic_media=(getattr(a, "ai_generated", None) == "yes"),
            is_short=("9x16" in s["media"].name),
            project_id=s.get("project"),
            confirm_publish=True,
            approval_id=getattr(a, "approval_id", None),
            piece=getattr(a, "piece", None),
        )
        log.append(f"youtube-direct:{res['remote_id']}")
        if res.get("privacy_locked_warning"):
            raise RuntimeError(
                f"YouTube locked video {res['remote_id']} to private (asked {privacy}); "
                "check the API project's audit status before uploading again."
            )
        if res.get("partial_success"):
            log.append(f"thumbnail not set: {res.get('followup_error')}")
        return str(res["url"])
    if use_own(a):
        return send_youtube_own(s, a, log)
    tool, handle = _youtube_channels()[a.channel]
    ch = tc(f"{tool}/youtube/v3/channels", method="GET", query={"part": "snippet", "mine": "true"}).output["items"][0]["snippet"]
    if ch.get("customUrl", "").lower() != handle.lower():
        raise RuntimeError(f"the {a.channel} connection is {ch.get('customUrl')}, not {handle}; nothing was uploaded")
    status = _status(a)
    size = s["media"].stat().st_size
    r = tc(f"{tool}/upload/youtube/v3/videos", method="POST", query={"part": "snippet,status", "uploadType": "resumable"},
           data={"snippet": {"title": s["title"], "description": s["caption"], "categoryId": "28"}, "status": status},
           extra_headers={"X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    log.append(r.call_id)
    session = r.headers.get("location")
    if not session:
        raise RuntimeError("YouTube gave no upload session; nothing was uploaded")
    # The upload session is a full googleapis URL; treg matches a bare URL by host, and four YouTube connections share
    # that host, so it refused with 409 "ambiguous" (2026-12-03, which stalled the agents series). Name the connection.
    out = tc(treg_path(tool, session), method="PUT", raw_body=s["media"].read_bytes(), content_type="video/mp4",
             timeout=3600)
    vid = out.output["id"]
    check_lock(vid, status, out.output.get("status") or {}, log)
    if s.get("cover"):
        try:   # custom thumbnails need a verified channel; a refusal leaves YouTube's own frame and is logged, not fatal
            t = tc(f"{tool}/upload/youtube/v3/thumbnails/set", method="POST", query={"videoId": vid, "uploadType": "media"},
                   raw_body=jpeg(s["cover"]).read_bytes(), content_type="image/jpeg", timeout=300)
            log.append(t.call_id)
        except Exception as e:  # noqa: BLE001
            log.append(f"thumbnail not set: {str(e)[:160]}")
    short = "9x16" in s["media"].name
    return f"https://youtube.com/shorts/{vid}" if short else f"https://youtu.be/{vid}"


def set_public(video_id: str, *, channel: str = "main", call=None) -> dict:
    """Make one of the creator's own uploads public (videos.update, part=status only, so the snippet is untouched; every other
    settable status field is sent back as it was, and a pending publishAt is cleared). Returns before/after."""
    call = call or _own_call
    channels = _youtube_channels()
    me = _own_handle_check(channels[channel][1], call)
    _, _, got = call("GET", f"{API}/videos", query={"part": "snippet,status", "id": video_id})
    items = got.get("items") or []
    if not items:
        raise RuntimeError(f"no video {video_id} on the own login; nothing was changed")
    video = items[0]
    if video["snippet"].get("channelId") != me.get("id"):
        raise RuntimeError(f"video {video_id} is not on {channels[channel][1]}; nothing was changed")
    before = video.get("status") or {}
    result = {"id": video_id, "title": video["snippet"].get("title"), "before": before.get("privacyStatus")}
    if before.get("privacyStatus") == "public":
        return {**result, "after": "public", "changed": False}
    status = {k: v for k, v in before.items() if k in SETTABLE_STATUS and k != "publishAt"}
    status["privacyStatus"] = "public"
    _, _, out = call("PUT", f"{API}/videos", query={"part": "status"}, content_type="application/json",
                     body={"id": video_id, "status": status})
    after = (out.get("status") or {}).get("privacyStatus")
    if after != "public":
        raise RuntimeError(f"YouTube kept video {video_id} {after} after the update (a lock?); it is not public")
    return {**result, "after": after, "changed": True}


def record_command(project: str, master: str, url: str, send_it: str) -> list[str]:
    """The releases.py record call post_content makes for a YouTube upload, for a video made public later."""
    note = f"Made public by youtube publish make-public through our own client; creator said: {send_it}"
    account = str((creator_profile(required=("handles.youtube",)) if is_split_mode() else creator_profile()).get("handles", {}).get("youtube") or "")
    return [sys.executable, "-m", "tools.posting.releases", "record", project, "--platform", "youtube",
            "--account", account, "--url", url,
            "--posted-at", datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "--posted-by", "claude", "--note", note, "--master", master]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    mp = sub.add_parser("make-public", help="make one of the creator's private uploads public (own project)")
    mp.add_argument("video_id")
    mp.add_argument("--send-it", help="the creator's exact words authorizing it (required)")
    mp.add_argument("--channel", choices=list(_youtube_channels()), default="main")
    mp.add_argument("--project", help="VID-... folder name, to record the release")
    mp.add_argument("--master", help="the promoted master, relative to the project (exports/master/...)")
    a = ap.parse_args(argv)
    if not (a.send_it or "").strip():
        print(json.dumps({"ok": False, "error": "make-public needs --send-it with the creator's exact words; nothing was changed"}))
        return 2
    try:
        res = set_public(a.video_id, channel=a.channel)
    except RuntimeError as exc:
        print(json.dumps({"ok": False, "error": str(exc)[:500]}))
        return 2
    short = not a.master or "9x16" in a.master
    url = f"https://youtube.com/shorts/{a.video_id}" if short else f"https://youtu.be/{a.video_id}"
    res.update(ok=True, url=url)
    if a.project and a.master:
        import subprocess
        from tools.shared.paths import checkout_python_env
        out = subprocess.run(record_command(a.project, a.master, url, a.send_it), capture_output=True, text=True,
                             env=checkout_python_env())
        res.update(recorded=out.returncode == 0, record_output=(out.stdout or out.stderr).strip()[-300:])
    else:
        res.update(recorded=False, record_with=record_command("<VID-...>", "<exports/master/...mp4>", url, a.send_it))
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
