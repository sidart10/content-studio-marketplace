"""Direct X client: posts text, images, and video through the creator's X developer app (OAuth 2.0 PKCE or OAuth 1.0a).

Credentials are read from the environment (never printed):
  - OAuth 2.0 PKCE: X_CLIENT_ID, optional X_CLIENT_SECRET, X_ACCESS_TOKEN, X_REFRESH_TOKEN
  - OAuth 1.0a: X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET

Cost: pay-per-use; place links in a self-reply when preferred. Video uses chunked upload to /2/media/upload.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import mimetypes
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping

from tools.shared.creator_context import ConfigError
from tools.shared.http_safety import HttpSafetyError, encode_multipart, http_request

API = "https://api.x.com/2"
CHUNK = 4 * 1024 * 1024
_X_OAUTH1_TOKEN_RE = re.compile(r"^\d+-[A-Za-z0-9]+$")


def _x_auth_mode(ctx: Any) -> str:
    """Resolve X auth mode ('oauth1a' or 'oauth2'), honoring explicit X_AUTH_MODE first."""
    explicit = (ctx.get_key("X_AUTH_MODE") or "").strip().lower()
    if explicit:
        if explicit in ("oauth1a", "oauth2"):
            return explicit
        raise HttpSafetyError(
            "invalid_auth_mode",
            "X_AUTH_MODE",
            hint=f"Unsupported X_AUTH_MODE {explicit!r}; set to 'oauth1a' or 'oauth2'.",
        )
    api_key = ctx.get_key("X_API_KEY")
    api_secret = ctx.get_key("X_API_SECRET")
    access_token = ctx.get_key("X_ACCESS_TOKEN")
    access_secret = ctx.get_key("X_ACCESS_SECRET")
    if api_key and api_secret and access_token and access_secret:
        has_client_id = bool(ctx.get_key("X_CLIENT_ID"))
        has_refresh = bool(ctx.get_key("X_REFRESH_TOKEN"))
        if not has_client_id or (not has_refresh and _X_OAUTH1_TOKEN_RE.match(access_token)):
            return "oauth1a"
    return "oauth2"


def _x_oauth1_creds(ctx: Any) -> tuple[str, str, str, str] | None:
    if _x_auth_mode(ctx) != "oauth1a":
        return None
    api_key = ctx.get_key("X_API_KEY")
    api_secret = ctx.get_key("X_API_SECRET")
    access_token = ctx.get_key("X_ACCESS_TOKEN")
    access_secret = ctx.get_key("X_ACCESS_SECRET")
    for key_name, val in (
        ("X_API_KEY", api_key),
        ("X_API_SECRET", api_secret),
        ("X_ACCESS_TOKEN", access_token),
        ("X_ACCESS_SECRET", access_secret),
    ):
        if not val:
            raise HttpSafetyError(
                "missing_credential",
                key_name,
                hint="X OAuth 1.0a mode requires X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, and X_ACCESS_SECRET.",
            )
    return (api_key, api_secret, access_token, access_secret)  # type: ignore[return-value]


def _x_oauth1_header(
    method: str,
    url_without_query: str,
    *,
    api_key: str,
    api_secret: str,
    access_token: str,
    access_secret: str,
    query: Mapping[str, str] | None = None,
) -> str:
    oauth = {
        "oauth_consumer_key": api_key,
        "oauth_nonce": secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_token": access_token,
        "oauth_version": "1.0",
    }
    params: dict[str, str] = {}
    if query:
        for k, v in query.items():
            params[str(k)] = str(v)
    params.update(oauth)
    param_str = "&".join(f"{_q(k)}={_q(v)}" for k, v in sorted(params.items()))
    base = "&".join((method.upper(), _q(url_without_query), _q(param_str)))
    signing_key = f"{_q(api_secret)}&{_q(access_secret)}"
    digest = hmac.new(signing_key.encode("utf-8"), base.encode("utf-8"), hashlib.sha1).digest()
    oauth["oauth_signature"] = base64.b64encode(digest).decode("ascii")
    return "OAuth " + ", ".join(f'{_q(k)}="{_q(v)}"' for k, v in sorted(oauth.items()))


def x_request(
    ctx: Any,
    method: str,
    path: str,
    *,
    query: Mapping[str, str] | None = None,
    json_body: Any = None,
    data: bytes | None = None,
    content_type: str | None = None,
    timeout: float = 60.0,
    retry: bool = False,
    retry_waits: tuple[float, ...] = (3.0, 10.0),
    allow_refresh: bool = True,
    http_fn: Callable[..., Any] | None = None,
) -> Any:
    """Send an authenticated X API v2 request (OAuth 1.0a or OAuth 2.0 Bearer with optional 401 refresh)."""
    x_base = ctx.base_url("x", "https://api.x.com")
    raw_url = f"{x_base}{path}"
    split = urllib.parse.urlsplit(raw_url)
    base_no_query = urllib.parse.urlunsplit((split.scheme, split.netloc, split.path, "", ""))
    merged_query: dict[str, str] = {}
    for k, v in urllib.parse.parse_qsl(split.query, keep_blank_values=True):
        merged_query[k] = v
    if query:
        for k, v in query.items():
            merged_query[str(k)] = str(v)
    full_url = f"{base_no_query}?{urllib.parse.urlencode(merged_query)}" if merged_query else base_no_query

    # Creating/deleting tweets is never retried so a timeout never double-posts.
    allow_retry = bool(retry and not split.path.startswith("/2/tweets"))
    mode = _x_auth_mode(ctx)
    oauth1 = _x_oauth1_creds(ctx) if mode == "oauth1a" else None
    bearer_token = None if oauth1 else ctx.require_key("X_ACCESS_TOKEN", provider_hint="x")
    req_fn = http_fn or http_request

    extra_headers: dict[str, str] = {}
    if content_type:
        extra_headers["Content-Type"] = content_type

    max_attempts = 1 + (len(retry_waits) if allow_retry else 0)
    refreshed_once = False
    attempt = 0
    while True:
        if oauth1 is not None:
            auth_header = _x_oauth1_header(
                method,
                base_no_query,
                api_key=oauth1[0],
                api_secret=oauth1[1],
                access_token=oauth1[2],
                access_secret=oauth1[3],
                query=merged_query,
            )
        else:
            auth_header = f"Bearer {bearer_token}"
        headers = {**extra_headers, "Authorization": auth_header}
        try:
            return req_fn(
                method,
                full_url,
                headers=headers,
                json_body=json_body,
                data=data,
                timeout=timeout,
            )
        except HttpSafetyError as err:
            if (
                allow_refresh
                and mode == "oauth2"
                and oauth1 is None
                and not refreshed_once
                and err.status_code == 401
                and ctx.get_key("X_REFRESH_TOKEN")
                and ctx.get_key("X_CLIENT_ID")
            ):
                refreshed_once = True
                try:
                    from tools.workspace.creator.oauth import refresh_oauth_token
                    refreshed = refresh_oauth_token("x", ctx.backend, token_url=f"{x_base}/2/oauth2/token")
                except ConfigError:
                    raise err from None
                bearer_token = refreshed["access_token"]
                continue

            is_transient = err.code == "network_error" or (err.status_code is not None and err.status_code >= 500)
            if allow_retry and is_transient and attempt < max_attempts - 1:
                wait_s = retry_waits[attempt]
                attempt += 1
                if wait_s > 0:
                    time.sleep(wait_s)
                continue
            raise


def x_upload_media(
    ctx: Any,
    path: Path,
    *,
    poll_interval: float = 5.0,
    max_polls: int = 180,
    http_fn: Callable[..., Any] | None = None,
) -> str:
    data = path.read_bytes()
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if mime.startswith("video/"):
        category = "amplify_video"
    elif mime == "image/gif":
        category = "tweet_gif"
    else:
        category = "tweet_image"

    retry_waits = (0.0, 0.0) if poll_interval < 1.0 else (3.0, 10.0)
    init_resp = x_request(
        ctx,
        "POST",
        "/2/media/upload/initialize",
        json_body={"total_bytes": len(data), "media_type": mime, "media_category": category},
        timeout=120.0,
        retry=True,
        retry_waits=retry_waits,
        http_fn=http_fn,
    )
    init_raw = init_resp.json() if isinstance(init_resp.json(), dict) else {}
    init_obj = init_raw.get("data") if isinstance(init_raw.get("data"), dict) else init_raw
    media_id = init_obj.get("id") or init_obj.get("media_id_string")
    if not media_id:
        raise HttpSafetyError("x_media_init_failed", "media_paths", hint="X /2/media/upload/initialize returned no id.")

    segment_index = 0
    for offset in range(0, len(data), CHUNK):
        chunk = data[offset : offset + CHUNK]
        body, ctype = encode_multipart({"segment_index": str(segment_index)}, {"media": (path.name, chunk, mime)})
        x_request(
            ctx,
            "POST",
            f"/2/media/upload/{urllib.parse.quote(str(media_id))}/append",
            data=body,
            content_type=ctype,
            timeout=600.0,
            retry=True,
            retry_waits=retry_waits,
            http_fn=http_fn,
        )
        segment_index += 1

    fin_resp = x_request(
        ctx,
        "POST",
        f"/2/media/upload/{urllib.parse.quote(str(media_id))}/finalize",
        data=b"",
        timeout=600.0,
        retry=True,
        retry_waits=retry_waits,
        http_fn=http_fn,
    )
    fin_raw = fin_resp.json() if fin_resp.body and isinstance(fin_resp.json(), dict) else {}
    fin_obj = fin_raw.get("data") if isinstance(fin_raw.get("data"), dict) else fin_raw
    proc = fin_obj.get("processing_info") if isinstance(fin_obj, dict) else None

    if isinstance(proc, dict):
        state = str(proc.get("state") or "").lower()
        for attempt in range(max(1, max_polls)):
            if state in ("succeeded", ""):
                break
            if state == "failed":
                raise HttpSafetyError(
                    "x_media_processing_failed",
                    "media_id",
                    hint=f"X media processing failed for {media_id}: {proc.get('error') or 'unknown'}",
                )
            check_after = proc.get("check_after_secs")
            if poll_interval < 1.0:
                wait_s = poll_interval
            elif isinstance(check_after, (int, float)) and check_after > 0:
                wait_s = max(2.0, float(check_after))
            else:
                wait_s = poll_interval
            if wait_s > 0:
                time.sleep(wait_s)
            st_resp = x_request(
                ctx,
                "GET",
                "/2/media/upload",
                query={"command": "STATUS", "media_id": str(media_id)},
                timeout=60.0,
                retry=True,
                retry_waits=retry_waits,
                http_fn=http_fn,
            )
            st_raw = st_resp.json() if isinstance(st_resp.json(), dict) else {}
            st_obj = st_raw.get("data") if isinstance(st_raw.get("data"), dict) else st_raw
            proc = st_obj.get("processing_info") if isinstance(st_obj, dict) else {}
            state = str(proc.get("state") or "").lower() if isinstance(proc, dict) else "succeeded"
            if state == "succeeded":
                break
            if state == "failed":
                raise HttpSafetyError(
                    "x_media_processing_failed",
                    "media_id",
                    hint=f"X media processing failed for {media_id}: {proc.get('error') or 'unknown'}",
                )
            if attempt + 1 >= max_polls:
                raise HttpSafetyError(
                    "x_media_processing_timeout",
                    "media_id",
                    hint=f"X media {media_id} did not finish processing (last state: {state}).",
                )

    return str(media_id)


class XError(RuntimeError):
    pass


def creds() -> dict:
    keys = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")
    got = {k: os.environ.get(k, "").strip() for k in keys}
    missing = [k for k, v in got.items() if not v]
    if missing:
        raise XError(f"missing {', '.join(missing)}: configure them with `cs connect x --oauth1` (or `cs keys set x`) "
                     "or in your workspace `.env` / environment")
    return got


def configured() -> bool:
    try:
        creds()
        return True
    except XError:
        return False


def _q(s: str) -> str:
    return urllib.parse.quote(str(s), safe="~-._")


def _auth(method: str, url: str, query: dict | None = None) -> str:
    """OAuth 1.0a HMAC-SHA1 header. JSON and multipart bodies are not part of the signature; query params are."""
    c = creds()
    oauth = {"oauth_consumer_key": c["X_API_KEY"], "oauth_nonce": secrets.token_hex(16), "oauth_signature_method": "HMAC-SHA1",
             "oauth_timestamp": str(int(time.time())), "oauth_token": c["X_ACCESS_TOKEN"], "oauth_version": "1.0"}
    params = {**(query or {}), **oauth}
    base = "&".join([method.upper(), _q(url), _q("&".join(f"{_q(k)}={_q(v)}" for k, v in sorted(params.items())))])
    key = f"{_q(c['X_API_SECRET'])}&{_q(c['X_ACCESS_SECRET'])}"
    oauth["oauth_signature"] = base64.b64encode(hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{_q(k)}="{_q(v)}"' for k, v in sorted(oauth.items()))


RETRY_WAITS = (3, 10)   # seconds before the 2nd and 3rd try of a call that hit a 5xx, a timeout or a dropped connection
NET_ERRORS = (TimeoutError, urllib.error.URLError, ConnectionError, http.client.HTTPException)


def _call(method: str, path: str, query: dict | None = None, js: dict | None = None, body: bytes | None = None,
          ctype: str | None = None, timeout: int = 300, retry: bool = True) -> dict:
    """One API call, retried up to twice on a 5xx, a timeout or a dropped connection (2026-12-10). A 4xx answer is
    never retried: a 403 (account locked) or 429 (rate limit) must surface at once, not be hammered.

    Creating or deleting a post (/tweets) is never retried: after a timeout the post may already exist, and a second
    try would post it twice. Media calls are safe to repeat: an append re-sends one chunk at the same segment_index,
    and a retried initialize at worst leaves an unused upload behind; only the id of the answer we got is ever
    finalized and attached to a post, and X expires an upload that is never finalized."""
    if path.startswith("/tweets"):
        retry = False
    url = f"{API}{path}"
    data, base_headers = None, {}
    if js is not None:
        data, base_headers["Content-Type"] = json.dumps(js).encode(), "application/json"
    elif body is not None:
        data, base_headers["Content-Type"] = body, ctype or "application/octet-stream"
    full = url + ("?" + urllib.parse.urlencode(query) if query else "")
    tries = 1 + (len(RETRY_WAITS) if retry else 0)
    for n in range(tries):
        headers = {**base_headers, "Authorization": _auth(method, url, query)}   # a fresh nonce and timestamp per try
        try:
            with urllib.request.urlopen(urllib.request.Request(full, data=data, method=method, headers=headers), timeout=timeout) as r:
                raw = r.read()
            return json.loads(raw or b"{}")
        except urllib.error.HTTPError as e:
            msg = f"X {method} {path} -> HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:400]}"
            if e.code < 500 or n == tries - 1:
                raise XError(msg + (f" (after {n + 1} tries)" if n else "")) from None
        except NET_ERRORS as e:
            if n == tries - 1:
                hint = " (the post may have gone out: check the account before sending again)" if path.startswith("/tweets") and method == "POST" else ""
                raise XError(f"X {method} {path} -> {type(e).__name__}: {str(e)[:200]}{f' (after {n + 1} tries)' if n else ''}{hint}") from None
        time.sleep(RETRY_WAITS[n])
    raise AssertionError("unreachable")


def me() -> dict:
    """{'id', 'username'} of the account the token posts as (a read; billed as one read on pay-per-use)."""
    return _call("GET", "/users/me")["data"]


IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def upload_video(path: Path) -> str:
    """Chunked upload; returns the media id once X has processed the video."""
    return _upload(path, "video/mp4", "amplify_video")


def upload_image(path: Path) -> str:
    """An image for a post (PNG, JPEG or WebP, up to 5 MB), through the same chunked upload as video."""
    kind = IMAGE_TYPES.get(Path(path).suffix.lower())
    if not kind:
        raise XError(f"X takes PNG, JPEG or WebP images, not {Path(path).name}")
    if Path(path).stat().st_size > 5 * 1024 * 1024:
        raise XError(f"{Path(path).name} is over X's 5 MB image limit")
    return _upload(path, kind, "tweet_image")


def _upload(path: Path, media_type: str, category: str) -> str:
    data = Path(path).read_bytes()
    init = _call("POST", "/media/upload/initialize",
                 js={"media_type": media_type, "total_bytes": len(data), "media_category": category})
    mid = init["data"]["id"]
    for i, off in enumerate(range(0, len(data), CHUNK)):
        boundary = uuid.uuid4().hex
        part = data[off:off + CHUNK]
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"segment_index\"\r\n\r\n{i}\r\n"
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"media\"; filename=\"chunk\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n").encode() + part + f"\r\n--{boundary}--\r\n".encode()
        _call("POST", f"/media/upload/{mid}/append", body=body, ctype=f"multipart/form-data; boundary={boundary}", timeout=600)
    fin = _call("POST", f"/media/upload/{mid}/finalize")
    info = (fin.get("data") or {}).get("processing_info")
    end = time.time() + 15 * 60
    while info and info.get("state") in ("pending", "in_progress") and time.time() < end:
        time.sleep(max(2, int(info.get("check_after_secs", 5))))
        info = (_call("GET", "/media/upload", query={"command": "STATUS", "media_id": mid}).get("data") or {}).get("processing_info")
    if info and info.get("state") != "succeeded":
        raise XError(f"X could not process the {media_type.split('/')[0]}: {info}")
    return mid


def post(text: str, media_ids: list[str] | None = None, reply_to: str | None = None) -> dict:
    """Create a post; returns {'id', 'url'}. Billed per post on pay-per-use."""
    js: dict = {"text": text}
    if media_ids:
        js["media"] = {"media_ids": media_ids}
    if reply_to:
        js["reply"] = {"in_reply_to_tweet_id": reply_to}
    # never retried: a timeout may come after X created the post, and a second try would post it twice
    pid = _call("POST", "/tweets", js=js, retry=False)["data"]["id"]
    return {"id": pid, "url": f"https://x.com/i/status/{pid}"}


def delete(post_id: str) -> bool:
    """Delete one of Sid's own posts (only on his explicit OK for that post); True when X confirms it."""
    return bool(_call("DELETE", f"/tweets/{post_id}").get("data", {}).get("deleted"))


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["me"]:
        print(json.dumps(me()))
    else:
        sys.exit("usage: python3 -m tools.posting.platforms.x.client me")
