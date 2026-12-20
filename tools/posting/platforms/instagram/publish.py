"""Publish content to Instagram."""

from __future__ import annotations

import hashlib
import http.client
import json
import mimetypes
import os
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from tools.posting.platforms.instagram import client as ig
from tools.posting.shared.context import (
    check_publish_approval,
    check_publish_guard,
    is_https_url,
    open_direct_context,
    posting_state_dir,
    record_release,
    require_file,
)
from tools.posting.shared.transport import (
    ShareUnavailable,
    active_transport,
    cache_name,
    check_same_video,
    end_share,
    host,
    jpeg,
    share_link,
    tc,
)
from tools.shared.http_safety import (
    HttpSafetyError,
    LOOPBACK_HOSTS,
    encode_multipart,
    http_request,
    validate_companion_https_url,
    validate_trusted_upload_url,
)

IG_API_VERSION = ig.IG_API_VERSION
_IG_RESUMABLE_CHUNK_BYTES = 4 * 1024 * 1024
_VIDEO_SUFFIXES = frozenset({".mp4", ".mov", ".m4v", ".mkv", ".webm"})


def _posting_state_dir() -> Path:
    return globals().get("POSTING_STATE") or posting_state_dir()


def __getattr__(name: str):
    if name == "POSTING_STATE":
        return posting_state_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# Instagram Graph API Reels spec (developers.facebook.com, IG User media, checked 2026-12-02): MP4/MOV, moov atom
# first, H.264 or HEVC, closed GOP, 4:2:0, 23-60 fps, at most 1920 px wide, VBR at most 25 Mb/s, AAC at most 48 kHz,
# 3 s to 15 min, at most 300 MB. Instagram fetches the file from a public video_url.
IG_MAX_BYTES = 290 * 1024 * 1024    # under the 300 MB cap with room for rounding
IG_MAX_VIDEO_KBPS = 25000
IG_HOST_MAX = 30 * 1024 * 1024      # treg host's own cap (small files only; everything else uses Studio's share link)
IG_URL_MAX = 29 * 1024 * 1024
COPY_MAX_KBPS = 16000               # a derived copy never goes above the master's own delivery rate

TRIAL_STRATEGY = {"manual": "MANUAL", "auto": "SS_PERFORMANCE"}


def _probe(path: Path) -> dict:
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                   "format=duration,bit_rate:stream=codec_type,codec_name,pix_fmt,width,height,"
                                   "avg_frame_rate,bit_rate,sample_rate", "-of", "json", str(path)],
                                  capture_output=True, text=True, check=True).stdout)
    v = next((x for x in d["streams"] if x["codec_type"] == "video"), {})
    a = next((x for x in d["streams"] if x["codec_type"] == "audio"), {})
    num, _, den = (v.get("avg_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    dur = float(d["format"].get("duration") or 0)
    total = int(d["format"].get("bit_rate") or 0)
    vk = int(v.get("bit_rate") or 0) or max(0, total - int(a.get("bit_rate") or 0))
    return {"vcodec": v.get("codec_name"), "pix_fmt": v.get("pix_fmt"), "w": int(v.get("width") or 0),
            "h": int(v.get("height") or 0), "fps": fps, "video_kbps": vk // 1000, "duration": dur,
            "acodec": a.get("codec_name"), "sample_rate": int(a.get("sample_rate") or 0)}


def ig_problems(path: Path, max_bytes: int | None = None) -> list[str]:
    """Why Instagram's Reels API would refuse this file as is (empty: send the file itself)."""
    max_bytes = max_bytes or IG_MAX_BYTES
    p, out = _probe(path), []
    if path.stat().st_size > max_bytes:
        out.append(f"{path.stat().st_size / 1048576:.0f} MB over {max_bytes / 1048576:.0f} MB")
    if p["vcodec"] not in ("h264", "hevc"):
        out.append(f"video codec {p['vcodec']}")
    if p["pix_fmt"] not in ("yuv420p", "yuvj420p"):
        out.append(f"pixel format {p['pix_fmt']}")
    if p["video_kbps"] > IG_MAX_VIDEO_KBPS:
        out.append(f"video {p['video_kbps']} kb/s over {IG_MAX_VIDEO_KBPS}")
    if p["w"] > 1920:
        out.append(f"{p['w']} px wide")
    if not 23 <= p["fps"] <= 60.01:
        out.append(f"{p['fps']:.2f} fps")
    if p["acodec"] and (p["acodec"] != "aac" or p["sample_rate"] > 48000):
        out.append(f"audio {p['acodec']} {p['sample_rate']} Hz")
    return out


def ig_copy(path: Path, max_bytes: int | None = None) -> Path:
    """The file Instagram fetches: the master itself whenever it is inside Instagram's spec (2026-12-02: always the
    case for a master promoted at the delivery spec, up to about 2.5 minutes at 16 Mb/s), else a full-resolution copy
    sized to fit, kept outside exports/master/ (the master itself is never changed).

    History: until 2026-12-02 every Reel over 29 MB went out as a <=1.8 Mb/s copy, 720x1280 below 1.4 Mb/s (treg
    host's 30 MB cap), and Instagram compressed it again; Sid: "the ones published on these platforms are also of
    poor quality". The copy now keeps the master's resolution (never 720p), uses x264 -preset slow at the highest
    rate that fits max_bytes (at most 16 Mb/s), and copies the master's AAC audio untouched."""
    small = max_bytes is not None   # the treg-host fallback size, cached apart from the full-size copy
    max_bytes = max_bytes or IG_MAX_BYTES
    if not ig_problems(path, max_bytes):
        return path
    # New names: the old "--ig.mp4" copies in .state/posting/ are the 1 Mb/s 720p ones and must never be reused.
    out = _posting_state_dir() / cache_name(path, f"--ig-{max_bytes // 1048576}mb.mp4" if small else "--ig-full.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    p = _probe(path)
    if not out.exists() or out.stat().st_size > max_bytes or _probe(out)["w"] != min(p["w"], 1920):
        audio_k = 0 if not p["acodec"] else (256 if p["acodec"] != "aac" or p["sample_rate"] > 48000 else 320)
        vk = int(min(COPY_MAX_KBPS, p["video_kbps"] or COPY_MAX_KBPS, max_bytes * 8 * 0.94 / p["duration"] / 1000 - audio_k))
        if vk < 300:
            raise RuntimeError(f"{path.name} can't fit {max_bytes // 1048576} MB at a watchable rate ({vk} kb/s)")
        scale = ["-vf", "scale=1920:-2"] if p["w"] > 1920 else []
        fps = ["-r", "60"] if p["fps"] > 60.01 else (["-r", "30"] if p["fps"] < 23 else [])
        audio = (["-c:a", "copy"] if p["acodec"] == "aac" and p["sample_rate"] <= 48000
                 else ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"]) if p["acodec"] else ["-an"]
        with tempfile.TemporaryDirectory() as tmp:
            log = str(Path(tmp) / "x264")
            common = ["-c:v", "libx264", "-preset", "slow", "-profile:v", "high", "-b:v", f"{vk}k",
                      "-maxrate", f"{min(int(vk * 1.5), IG_MAX_VIDEO_KBPS)}k", "-bufsize", f"{vk * 2}k",
                      "-pix_fmt", "yuv420p", *scale, *fps, "-passlogfile", log]
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), *common, "-pass", "1", "-an", "-f", "mp4",
                            os.devnull], check=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), *common, "-pass", "2", *audio,
                            "-movflags", "+faststart", str(out)], check=True)
    if out.stat().st_size > max_bytes:
        raise RuntimeError(f"Instagram copy is still {out.stat().st_size // 1048576} MB; over {max_bytes // 1048576} MB")
    # The copy must be this master, by length and picture (2026-11-23: Parts 3/4/6/7 went out as Part 2's copy).
    check_same_video(out, path)
    return out


def ig_video_url(path: Path, log: list) -> tuple[str, "callable"]:
    """(video_url, done) for a Reel. A file under treg host's 30 MB goes through treg host as before; anything bigger
    gets a short-lived Studio share link to the full master (or its in-spec copy); `done()` ends the link once
    Instagram has fetched it. If the share link can't be made (content-studio-share not deployed), the post still
    goes, as a copy under 29 MB for treg host at full resolution, and the log says DEGRADED so it is seen."""
    media = ig_copy(path)
    if media.stat().st_size <= IG_URL_MAX:
        return host(media), lambda: None
    try:
        url, token, derived = share_link(media)
        log.append(f"ig-video: Studio share link to {media.name} ({media.stat().st_size // 1048576} MB)")
        return url, lambda: end_share(token, derived)
    except ShareUnavailable as e:
        small = ig_copy(path, IG_URL_MAX)
        log.append(f"DEGRADED ig-video: share link unavailable ({str(e)[:160]}); sent a {small.stat().st_size // 1048576} MB "
                   f"copy through treg host instead")
        return host(small), lambda: None


def transient_ig(err: str) -> bool:
    """A container Instagram failed to fetch or process (status ERROR, codes 2207xxx such as 2207077 "Media upload has
    failed"). 2026-12-05: Where instructions live failed once with 2207077 while same-size mono masters before and
    after it posted fine, and the failure held every later series Reel. A new container is tried once."""
    return "could not process" in err and ("2207" in err or "ERROR" in err)


def ig_wait(container: str):
    for _ in range(90):
        st = tc(f"instagram/{container}", method="GET", query={"fields": "status_code,status"}).output
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the media: {st}")
        time.sleep(10)
    raise RuntimeError("Instagram is still processing after 15 minutes; nothing was published")


def via_meta(a) -> bool:
    """Our own Instagram client instead of treg: direct transport, --via meta/own, or --via auto with IG_ACCESS_TOKEN."""
    v = getattr(a, "via", "auto") or "auto"
    if v in ("meta", "own"):
        return True
    if v == "treg":
        return False
    if active_transport() == "direct":
        return True
    return bool(os.environ.get("IG_ACCESS_TOKEN"))


def _has_studio_r2(ctx: Any) -> bool:
    return (
        ctx.backend.has("STUDIO_URL")
        and ctx.backend.has("STUDIO_ACCESS_CLIENT_ID")
        and ctx.backend.has("STUDIO_ACCESS_CLIENT_SECRET")
    )


def _upload_public_media_via_studio(ctx: Any, media_path: Path, *, http_fn: Callable[..., Any] | None = None) -> str:
    studio_url = ctx.get_key("STUDIO_URL")
    client_id = ctx.get_key("STUDIO_ACCESS_CLIENT_ID")
    client_secret = ctx.get_key("STUDIO_ACCESS_CLIENT_SECRET")
    if not (studio_url and client_id and client_secret):
        raise HttpSafetyError(
            "public_media_url_required",
            "media_url",
            hint=(
                "Configure STUDIO_URL + STUDIO_ACCESS_CLIENT_ID + STUDIO_ACCESS_CLIENT_SECRET "
                "for Studio R2 store+share uploads, or pass --media-url https://...."
            ),
        )
    req_fn = http_fn or http_request
    studio_base = validate_companion_https_url(ctx.base_url("studio", studio_url), "STUDIO_URL")
    raw = media_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    mime = mimetypes.guess_type(media_path.name)[0] or "application/octet-stream"
    store_key = f"jobs/share-{digest[:12]}/{media_path.name}"
    encoded_key = "/".join(urllib.parse.quote(part, safe="") for part in store_key.split("/"))
    cf_headers = {
        "CF-Access-Client-Id": client_id,
        "CF-Access-Client-Secret": client_secret,
    }
    req_fn(
        "PUT",
        f"{studio_base}/api/store/object/{encoded_key}",
        headers={
            **cf_headers,
            "X-Content-SHA256": digest,
            "Content-Type": mime,
            "Content-Length": str(len(raw)),
        },
        data=raw,
        timeout=600.0,
    )
    share_resp = req_fn(
        "POST",
        f"{studio_base}/api/store/shares",
        headers=cf_headers,
        json_body={"key": store_key, "minutes": 180},
    )
    share_data = share_resp.json() if isinstance(share_resp.json(), dict) else {}
    public_url = share_data.get("url") or share_data.get("public_url")
    if not public_url or not isinstance(public_url, str):
        raise HttpSafetyError(
            "studio_upload_failed",
            "media_url",
            hint="Studio /api/store/shares did not return a public url.",
        )
    return public_url


def _upload_public_media_via_custom_url(
    media_path: Path,
    upload_url: str,
    *,
    http_fn: Callable[..., Any] | None = None,
) -> str:
    safe_url = validate_companion_https_url(upload_url, "IG_MEDIA_UPLOAD_URL")
    parsed = urllib.parse.urlsplit(safe_url)
    allow_loopback_http = parsed.scheme.lower() == "http" and (parsed.hostname or "").lower() in LOOPBACK_HOSTS
    req_fn = http_fn or http_request
    raw = media_path.read_bytes()
    mime = mimetypes.guess_type(media_path.name)[0] or "application/octet-stream"
    body, ctype = encode_multipart({}, {"file": (media_path.name, raw, mime)})
    if http_fn is None:
        resp = http_request(
            "POST",
            safe_url,
            headers={"Content-Type": ctype},
            data=body,
            timeout=600.0,
            allow_insecure_http=allow_loopback_http,
        )
    else:
        resp = req_fn("POST", safe_url, headers={"Content-Type": ctype}, data=body, timeout=600.0)
    data = resp.json() if isinstance(resp.json(), dict) else {}
    public_url = data.get("url") or data.get("public_url")
    if not public_url or not isinstance(public_url, str):
        raise HttpSafetyError(
            "media_upload_failed",
            "media_url",
            hint="IG_MEDIA_UPLOAD_URL did not return a JSON object with a public url.",
        )
    return public_url


def _instagram_resumable_upload(
    upload_uri: str,
    token: str,
    media_path: Path,
    *,
    chunk_size: int = _IG_RESUMABLE_CHUNK_BYTES,
    allowed_base_url: str | None = None,
) -> None:
    """Upload a local video to Instagram's rupload endpoint using exact lowercase `offset`/`file_size` headers."""
    safe_uri = validate_trusted_upload_url(
        upload_uri,
        field="upload_uri",
        allowed_host_suffixes=("rupload.facebook.com",),
        allowed_base_url=allowed_base_url,
    )
    data = media_path.read_bytes()
    total = len(data)
    parsed = urllib.parse.urlsplit(safe_uri)
    target = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    conn_cls = http.client.HTTPSConnection if parsed.scheme.lower() == "https" else http.client.HTTPConnection
    offset = 0
    while offset < total:
        part = data[offset : offset + chunk_size]
        conn = conn_cls(parsed.netloc, timeout=600)
        try:
            conn.putrequest("POST", target, skip_accept_encoding=True)
            for k, v in (
                ("Authorization", f"OAuth {token}"),
                ("offset", str(offset)),
                ("file_size", str(total)),
                ("Content-Length", str(len(part))),
            ):
                conn.putheader(k, v)
            conn.endheaders()
            conn.send(part)
            resp = conn.getresponse()
            body = resp.read().decode("utf-8", errors="replace")
            status = resp.status
        except (OSError, http.client.HTTPException) as exc:
            raise HttpSafetyError(
                "instagram_resumable_upload_failed",
                "media_path",
                hint=f"Instagram resumable upload failed at byte {offset}/{total}: {exc}",
            ) from None
        finally:
            conn.close()
        is_last = offset + len(part) >= total
        partial_ok = status == 206 and not is_last and "PartialRequestError" in body
        if not partial_ok and (status != 200 or "debug_info" in body):
            raise HttpSafetyError(
                "instagram_resumable_upload_failed",
                "media_path",
                hint=f"Instagram resumable upload at byte {offset}/{total} returned HTTP {status}: {body[:300]}",
                status_code=status,
            )
        offset += len(part)


def _instagram_poll_container(
    api_base: str,
    container_id: str,
    auth_headers: Mapping[str, str],
    *,
    poll_interval: float,
    max_polls: int,
    http_fn: Callable[..., Any] | None = None,
) -> str:
    req_fn = http_fn or http_request
    status_code = "IN_PROGRESS"
    for attempt in range(max(1, max_polls)):
        poll_resp = req_fn(
            "GET",
            f"{api_base}/{urllib.parse.quote(str(container_id))}?fields=status_code,status",
            headers=auth_headers,
        )
        poll_data = poll_resp.json() if isinstance(poll_resp.json(), dict) else {}
        status_code = str(poll_data.get("status_code") or "").upper()
        if status_code in ("FINISHED", "PUBLISHED"):
            return status_code
        if status_code in ("ERROR", "EXPIRED"):
            raise HttpSafetyError(
                "instagram_container_failed",
                "container_id",
                hint=f"Instagram container processing failed: {poll_data.get('status') or status_code}",
            )
        if attempt + 1 < max_polls and poll_interval > 0:
            time.sleep(poll_interval)
    raise HttpSafetyError(
        "instagram_container_timeout",
        "container_id",
        hint=f"Instagram container {container_id} did not finish processing (last status: {status_code}).",
    )


def publish_instagram(
    ctx: Any,
    *,
    media_url: str | None = None,
    media_urls: Sequence[str] = (),
    media_path: Path | None = None,
    caption: str = "",
    media_type: str = "REELS",
    cover_url: str | None = None,
    share_to_feed: bool = True,
    trial_strategy: str | None = None,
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
    """Publish a Reel/Image/Video/Story/Carousel to Instagram Graph API v23.0 (defaults to dry-run preview)."""
    mtype = (media_type or "REELS").strip().upper()
    if mtype not in ("REELS", "IMAGE", "VIDEO", "STORIES", "CAROUSEL"):
        raise HttpSafetyError("invalid_media_type", "media_type", hint="Use REELS, IMAGE, VIDEO, STORIES, or CAROUSEL.")

    clean_urls = tuple(u.strip() for u in media_urls if isinstance(u, str) and u.strip())
    resolved_path = require_file(media_path, "media_path") if media_path is not None else None

    if mtype == "CAROUSEL":
        if not (2 <= len(clean_urls) <= 10):
            raise HttpSafetyError(
                "invalid_carousel_items",
                "media_urls",
                hint="Instagram carousels require between 2 and 10 public HTTPS media URLs.",
            )
        for u in clean_urls:
            if not is_https_url(u):
                raise HttpSafetyError("invalid_media_url", "media_urls", hint=f"Carousel URL must start with https://: {u}")
    else:
        if media_url is not None and not is_https_url(media_url):
            raise HttpSafetyError("invalid_media_url", "media_url", hint="Instagram media_url must start with https://.")
        if media_url is None and resolved_path is None:
            raise HttpSafetyError(
                "public_media_url_required",
                "media_url",
                hint="Provide --media-url https://... or --media-path (video resumable upload or Studio R2).",
            )

    preview = {
        "media_type": mtype,
        "media_url": media_url,
        "media_urls": list(clean_urls) if clean_urls else None,
        "media_path": str(resolved_path) if resolved_path else None,
        "caption_chars": len(caption),
        "cover_url": cover_url,
        "share_to_feed": bool(share_to_feed) if mtype == "REELS" else None,
        "project_id": project_id,
    }
    guard = check_publish_guard(
        confirm_publish=confirm_publish,
        dry_run=dry_run,
        platform="instagram",
        payload=preview,
    )
    if guard is not None:
        return guard

    check_publish_approval(
        platform="instagram",
        payload=preview,
        approval_id=approval_id,
        piece=piece,
        project_id=project_id,
        require_approval=require_approval,
    )
    if master_path is not None and resolved_path is not None and Path(master_path).resolve() != resolved_path:
        check_same_video(resolved_path, Path(master_path).resolve())

    token = ctx.require_key("IG_ACCESS_TOKEN", "INSTAGRAM_ACCESS_TOKEN", provider_hint="instagram")
    req_fn = http_fn or http_request
    account = ig.resolve_instagram_account(ctx, token, http_fn=req_fn, live=True)
    api_base = str(account["api_base"])
    ig_user_id = str(account["user_id"])
    auth_headers = {"Authorization": f"Bearer {token}"}
    child_ids: list[str] = []

    if mtype == "CAROUSEL":
        for item_url in clean_urls:
            item_path = urllib.parse.urlsplit(item_url).path.lower()
            is_vid_item = any(item_path.endswith(ext) for ext in _VIDEO_SUFFIXES)
            item_payload: dict[str, Any] = {"is_carousel_item": True}
            if is_vid_item:
                item_payload["media_type"] = "VIDEO"
                item_payload["video_url"] = item_url
            else:
                item_payload["image_url"] = item_url
            c_resp = req_fn(
                "POST",
                f"{api_base}/{urllib.parse.quote(ig_user_id)}/media",
                headers=auth_headers,
                json_body=item_payload,
            )
            c_data = c_resp.json() if isinstance(c_resp.json(), dict) else {}
            cid = c_data.get("id")
            if not cid:
                raise HttpSafetyError("instagram_container_failed", "instagram", hint="Graph API did not return carousel item id.")
            _instagram_poll_container(api_base, str(cid), auth_headers, poll_interval=poll_interval, max_polls=max_polls, http_fn=req_fn)
            child_ids.append(str(cid))

        parent_resp = req_fn(
            "POST",
            f"{api_base}/{urllib.parse.quote(ig_user_id)}/media",
            headers=auth_headers,
            json_body={
                "media_type": "CAROUSEL",
                "children": ",".join(child_ids),
                "caption": caption,
            },
        )
        parent_data = parent_resp.json() if isinstance(parent_resp.json(), dict) else {}
        container_id = parent_data.get("id")
        if not container_id:
            raise HttpSafetyError("instagram_container_failed", "instagram", hint="Graph API did not return carousel container id.")
    else:
        final_media_url = media_url
        use_resumable = False
        if final_media_url is None:
            assert resolved_path is not None
            custom_upload_url = ctx.get_key("IG_MEDIA_UPLOAD_URL")
            if _has_studio_r2(ctx):
                final_media_url = _upload_public_media_via_studio(ctx, resolved_path, http_fn=req_fn)
            elif custom_upload_url:
                final_media_url = _upload_public_media_via_custom_url(resolved_path, custom_upload_url, http_fn=req_fn)
            elif mtype in ("REELS", "VIDEO", "STORIES"):
                use_resumable = True
            else:
                raise HttpSafetyError(
                    "public_media_url_required",
                    "media_url",
                    hint=(
                        "Instagram IMAGE posts require a public HTTPS media_url, IG_MEDIA_UPLOAD_URL, "
                        "or Studio R2 credentials."
                    ),
                )

        if use_resumable:
            assert resolved_path is not None
            container_payload: dict[str, Any] = {
                "media_type": mtype,
                "upload_type": "resumable",
                "caption": caption,
            }
            if mtype == "REELS":
                if trial_strategy:
                    container_payload["trial_params"] = {"graduation_strategy": trial_strategy}
                else:
                    container_payload["share_to_feed"] = bool(share_to_feed)
            if cover_url:
                container_payload["cover_url"] = cover_url
            create_resp = req_fn(
                "POST",
                f"{api_base}/{urllib.parse.quote(ig_user_id)}/media",
                headers=auth_headers,
                json_body=container_payload,
            )
            create_data = create_resp.json() if isinstance(create_resp.json(), dict) else {}
            container_id = create_data.get("id")
            if not container_id:
                raise HttpSafetyError("instagram_container_failed", "instagram", hint="Graph API did not return container id.")
            rupload_base = ctx.base_url("instagram_rupload", "https://rupload.facebook.com")
            upload_uri = create_data.get("uri") or f"{rupload_base}/ig-api-upload/{IG_API_VERSION}/{urllib.parse.quote(str(container_id), safe='')}"
            _instagram_resumable_upload(
                str(upload_uri), token, resolved_path, allowed_base_url=rupload_base
            )
        else:
            if mtype == "IMAGE":
                container_payload = {"image_url": final_media_url, "caption": caption}
            else:
                container_payload = {"media_type": mtype, "video_url": final_media_url, "caption": caption}
                if mtype == "REELS":
                    if trial_strategy:
                        container_payload["trial_params"] = {"graduation_strategy": trial_strategy}
                    else:
                        container_payload["share_to_feed"] = bool(share_to_feed)
                if cover_url:
                    container_payload["cover_url"] = cover_url
            create_resp = req_fn(
                "POST",
                f"{api_base}/{urllib.parse.quote(ig_user_id)}/media",
                headers=auth_headers,
                json_body=container_payload,
            )
            create_data = create_resp.json() if isinstance(create_resp.json(), dict) else {}
            container_id = create_data.get("id")
            if not container_id:
                raise HttpSafetyError("instagram_container_failed", "instagram", hint="Graph API did not return container id.")

    _instagram_poll_container(api_base, str(container_id), auth_headers, poll_interval=poll_interval, max_polls=max_polls, http_fn=req_fn)

    pub_resp = req_fn(
        "POST",
        f"{api_base}/{urllib.parse.quote(ig_user_id)}/media_publish",
        headers=auth_headers,
        json_body={"creation_id": str(container_id)},
    )
    pub_data = pub_resp.json() if isinstance(pub_resp.json(), dict) else {}
    media_id = pub_data.get("id")
    if not media_id:
        raise HttpSafetyError("publish_failed", "instagram", hint="Instagram media_publish did not return a media id.")

    permalink = pub_data.get("permalink")
    try:
        perm_resp = req_fn(
            "GET",
            f"{api_base}/{urllib.parse.quote(str(media_id))}?fields=permalink",
            headers=auth_headers,
        )
        perm_data = perm_resp.json() if isinstance(perm_resp.json(), dict) else {}
        if isinstance(perm_data.get("permalink"), str) and perm_data["permalink"].strip():
            permalink = perm_data["permalink"].strip()
    except HttpSafetyError:
        pass

    release = record_release(
        ctx,
        platform="instagram",
        remote_id=str(media_id),
        url=permalink,
        project_id=project_id,
        title=caption.splitlines()[0][:80] if caption.strip() else None,
        visibility="public",
        metadata={
            "media_type": mtype,
            "container_id": str(container_id),
            "ig_user_id": ig_user_id,
            **({"children": child_ids} if child_ids else {}),
        },
    )
    return {
        "ok": True,
        "dry_run": False,
        "platform": "instagram",
        "remote_id": str(media_id),
        "container_id": str(container_id),
        "media_type": mtype,
        "url": permalink,
        **({"children": child_ids} if child_ids else {}),
        "release": release,
    }


def send_instagram_meta(s, a, log, publish: bool = True):
    if s["images"]:
        container = ig.create_carousel(s["caption"], [host(jpeg(p)) for p in s["images"]])
        log.append(f"ig-carousel:{container}")
        ig.wait(container)
        if not publish:
            return f"staged:{container}"
        return ig.publish(container)
    cover = None
    if s.get("cover"):
        # A requested cover is part of the approved package. If hosting fails,
        # stop before creating a container instead of silently using a video frame.
        cover = host(jpeg(s["cover"]))
    for attempt in (1, 2):   # one fresh container after a processing failure: nothing was published, so it is safe
        video_url, done = ig_video_url(s["media"], log)
        try:
            container = ig.create_reel(s["caption"], video_url=video_url, cover_url=cover, trial=getattr(a, "trial", None))
            log.append(f"ig-container:{container}")
            ig.wait(container)   # FINISHED: Instagram has fetched and processed the file, so the link can go
            break
        except ig.IGError as e:
            if attempt == 2 or not transient_ig(str(e)):
                raise
            log.append(f"ig retry: {str(e)[:160]}")
        finally:
            done()
    if not publish:
        return f"staged:{container}"
    link = ig.publish(container)
    verify_live(link, s["media"], log)
    return link


def verify_live(link: str, master: Path, log: list) -> None:
    """Download what Instagram now serves for the post and check it is this master (length and picture). Added
    2026-11-23, after How AI Learns Parts 3, 4, 6 and 7 played Part 2's video and nothing noticed for five days.
    A mismatch raises with the link: the post is live but wrong, so the queue records a failure Sid sees and never
    resends it. A check that can't run (no media_url yet, a download error) is logged, not raised."""
    import tempfile
    import urllib.request
    try:
        m = ig.find_media(link)
        url = m and ig._req("GET", f"{ig.graph()}/{m['id']}", {"fields": "media_url"}).get("media_url")
        if not url:
            log.append("live check skipped: no media_url yet")
            return
        with tempfile.TemporaryDirectory() as tmp:
            got = Path(tmp) / "live.mp4"
            urllib.request.urlretrieve(url, got)
            check_same_video(got, Path(master))
        log.append("live check: the posted video is this master")
    except RuntimeError as e:
        if "is not" in str(e):
            raise RuntimeError(f"POSTED BUT WRONG VIDEO at {link}: {e}. Delete it and repost.") from None
        log.append(f"live check skipped: {str(e)[:120]}")
    except Exception as e:  # noqa: BLE001 - network trouble must not turn a good post into a failure
        log.append(f"live check skipped: {str(e)[:120]}")


def send_instagram(s, a, log, publish: bool = True):
    via = getattr(a, "via", "auto") or "auto"
    if via != "treg" and active_transport() == "direct":
        if not publish:
            log.append("ig-direct:dry-run")
            return "staged:dry-run"
        ctx = open_direct_context()
        custom_url = ctx.get_key("IG_MEDIA_UPLOAD_URL")

        def _host_media(path: Path) -> str:
            if _has_studio_r2(ctx):
                return _upload_public_media_via_studio(ctx, path)
            if custom_url:
                return _upload_public_media_via_custom_url(path, custom_url)
            raise HttpSafetyError(
                "public_media_url_required",
                "media_url",
                hint="Configure STUDIO_URL + Studio Access keys or IG_MEDIA_UPLOAD_URL to upload images/covers.",
            )

        if s.get("images"):
            urls = [_host_media(jpeg(p)) for p in s["images"]]
            res = publish_instagram(
                ctx,
                media_urls=urls,
                caption=s["caption"],
                media_type="CAROUSEL",
                project_id=s.get("project"),
                confirm_publish=True,
                approval_id=getattr(a, "approval_id", None),
                piece=getattr(a, "piece", None),
            )
        else:
            cover_url = _host_media(jpeg(s["cover"])) if s.get("cover") else None
            trial_key = getattr(a, "trial", None)
            trial_strategy = TRIAL_STRATEGY.get(trial_key) if trial_key else None
            res = publish_instagram(
                ctx,
                media_path=s["media"],
                caption=s["caption"],
                media_type="REELS",
                cover_url=cover_url,
                share_to_feed=(trial_strategy is None),
                trial_strategy=trial_strategy,
                project_id=s.get("project"),
                confirm_publish=True,
                approval_id=getattr(a, "approval_id", None),
                piece=getattr(a, "piece", None),
            )
        log.append(f"ig-container:{res['container_id']}")
        log.append(f"ig-media:{res['remote_id']}")
        return str(res.get("url") or f"instagram:{res['remote_id']}")
    if via_meta(a):
        return send_instagram_meta(s, a, log, publish)
    me = tc("instagram/me", method="GET", query={"fields": "user_id"}).output["user_id"]
    # A Trial Reel carries trial_params and no share_to_feed (it goes to non-followers first).
    reel = ({"trial_params": json.dumps({"graduation_strategy": TRIAL_STRATEGY[a.trial]})} if getattr(a, "trial", None)
            else {"share_to_feed": "true"})
    if s["images"]:
        children = []
        for p in s["images"]:
            r = tc("instagram.instagram.media.container.create", method="POST",
                   query={"ig_user_id": me, "image_url": host(jpeg(p)), "is_carousel_item": "true"})
            children.append(r.output["id"])
        for c in children:
            ig_wait(c)
        r = tc("instagram.instagram.media.container.create", method="POST",
               query={"ig_user_id": me, "media_type": "CAROUSEL", "children": ",".join(children), "caption": s["caption"]})
    else:
        cover = {"cover_url": host(jpeg(s["cover"]))} if s.get("cover") else {}
        video_url, done = ig_video_url(s["media"], log)
        try:
            r = tc("instagram.instagram.media.container.create", method="POST",
                   query={"ig_user_id": me, "media_type": "REELS", "video_url": video_url, "caption": s["caption"], **reel,
                          **cover})
            ig_wait(r.output["id"])
        finally:
            done()
    container = r.output["id"]
    log.append(r.call_id)
    if s["images"]:
        ig_wait(container)   # a Reel already waited above, before its link was ended
    if not publish:
        return f"staged:{container}"
    pub = tc("instagram.instagram.post.publish", method="POST", query={"ig_user_id": me, "creation_id": container})
    log.append(pub.call_id)
    return tc(f"instagram/{pub.output['id']}", method="GET", query={"fields": "permalink"}).output["permalink"]
