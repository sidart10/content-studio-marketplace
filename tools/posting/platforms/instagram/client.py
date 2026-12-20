"""Direct Instagram client: calls the Instagram API with Instagram Login using the creator's Meta app token.

A Meta app in Development mode can publish to accounts that hold a role on the app (as an Instagram tester),
so no App Review is needed for posting to your own account.

Credentials: IG_ACCESS_TOKEN (a long-lived Instagram User token, 60 days, refreshable with refresh()), read from the
environment. Never printed or logged.

INSTAGRAM_ACCOUNTS maps logical account names to their handle and environment key names, and use_account(name)
picks one for every later call (or IG_ACCOUNT=<name>). Modelled on YouTube's CHANNELS map (platforms/youtube/publish.py).

Trial Reels: create_reel(..., trial="manual"|"auto") sends trial_params {"graduation_strategy": MANUAL|SS_PERFORMANCE}
(Meta, Nov 2025). Video: a public URL (video_url) or Instagram's resumable upload of the local file (any size).
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from tools.shared.http_safety import HttpSafetyError, http_request
from tools.shared.workspace_layout import creator_profile, is_split_mode

IG_API_VERSION = "v23.0"
GRAPH_IG = f"https://graph.instagram.com/{IG_API_VERSION}"     # Instagram Login tokens ("IG...")
GRAPH_FB = f"https://graph.facebook.com/{IG_API_VERSION}"      # Facebook Login for Business / system-user tokens ("EAA...")
def _ig_defaults() -> tuple[str, str]:
    try:
        if is_split_mode():
            return "", ""
        p = creator_profile()
    except FileNotFoundError:
        return "", ""
    return str(p.get("instagram_user_id") or ""), str((p.get("handles") or {}).get("instagram") or "")


def _instagram_accounts() -> dict[str, dict]:
    override = globals().get("INSTAGRAM_ACCOUNTS")
    if override is not None:
        return override
    default_user_id, handle = _ig_defaults()
    return {
        "main": {"handle": handle, "token_env": "IG_ACCESS_TOKEN", "user_env": "IG_USER_ID",
                 "default_user_id": default_user_id, "languages": ("en", "hinglish")},
    }


def _no_hinglish_page() -> str:
    try:
        split = is_split_mode()
    except FileNotFoundError:
        split = True
    if split:
        return "there is no separate secondary Instagram page configured: post with --account main"
    _, handle = _ig_defaults()
    return f"no separate Hinglish page: {handle or 'main'} is the only Instagram account (post with --account main)"


def __getattr__(name: str):
    if name == "INSTAGRAM_ACCOUNTS":
        return _instagram_accounts()
    if name == "NO_HINGLISH_PAGE":
        return _no_hinglish_page()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


_ACTIVE = {"name": None}


def active_name() -> str:
    return _ACTIVE["name"] or (os.environ.get("IG_ACCOUNT") or "main").strip() or "main"


def use_account(name: str) -> dict:
    """Make `name` (main) the account every later call posts to and reads from."""
    if name == "hinglish":
        raise IGError(_no_hinglish_page())
    accts = _instagram_accounts()
    if name not in accts:
        raise IGError(f"unknown Instagram account {name!r}; one of {', '.join(accts)}")
    _ACTIVE["name"] = name
    return account()


def account() -> dict:
    name = active_name()
    accts = _instagram_accounts()
    if name not in accts:
        raise IGError(f"IG_ACCOUNT={name!r} is not one of {', '.join(accts)}")
    return {"name": name, **accts[name]}


def handle(resolve: bool = False) -> str | None:
    """The active account's @handle: the fixed one (embedded), profile handle (split), env key, or username."""
    acct = account()
    try:
        split = is_split_mode()
        profile_handle = (creator_profile().get("handles") or {}).get("instagram") if split else None
    except FileNotFoundError:
        split = True
        profile_handle = None
    if split:
        h = os.environ.get(acct.get("handle_env") or "", "").strip() or profile_handle or None
    else:
        h = acct.get("handle") or os.environ.get(acct.get("handle_env") or "", "").strip() or None
    if not h and resolve:
        h = me().get("username")
    if h and not h.startswith("@"):
        h = "@" + h
    return h


def ig_api_base(ctx: Any, tok: str) -> tuple[str, bool]:
    """Resolve effective Instagram Graph API v23.0 base URL (honoring ctx.base_url) and IG-login flag."""
    is_ig_login = tok.startswith("IG")
    default_host = "https://graph.instagram.com" if is_ig_login else "https://graph.facebook.com"
    host = ctx.base_url("instagram", default_host).rstrip("/")
    suffix = f"/{IG_API_VERSION}"
    api_base = host if host.endswith(suffix) else f"{host}{suffix}"
    return api_base, is_ig_login


def resolve_instagram_account(
    ctx: Any,
    tok: str,
    *,
    http_fn: Callable[..., Any] | None = None,
    live: bool = True,
) -> dict[str, Any]:
    """Dual-token Instagram account resolver for EAA... and IG... tokens.

    - Facebook Business / System User tokens (`EAA...`): require numeric `IG_USER_ID`
      in both preflight (`live=False`) and live calls; verify `/{IG_USER_ID}` when live.
    - Instagram Login tokens (`IG...`): validate numeric format if `IG_USER_ID` is stored,
      resolve `/me` when live, and reject any mismatch between stored `IG_USER_ID` and `/me`.
    """
    api_base, is_ig_login = ig_api_base(ctx, tok)
    configured_uid = ctx.get_key("IG_USER_ID", "INSTAGRAM_ACCOUNT_ID")
    token_family = "instagram_login" if is_ig_login else "facebook_business"
    req_fn = http_fn or http_request

    if not is_ig_login:
        if not configured_uid:
            raise HttpSafetyError(
                "missing_credential",
                "IG_USER_ID",
                hint=(
                    "Facebook Login for Business / System User tokens (EAA...) cannot query /me for Instagram. "
                    "Set numeric IG_USER_ID."
                ),
            )
        if not configured_uid.isdigit():
            raise HttpSafetyError(
                "invalid_credential",
                "IG_USER_ID",
                hint="IG_USER_ID must be a numeric Instagram Business/Creator account ID for EAA... tokens.",
            )
        if not live:
            return {
                "id": configured_uid,
                "user_id": configured_uid,
                "username": None,
                "account_type": None,
                "token_family": token_family,
                "configured_user_id": configured_uid,
                "api_base": api_base,
                "is_ig_login": False,
            }
        resp = req_fn(
            "GET",
            f"{api_base}/{urllib.parse.quote(configured_uid)}?fields=id,username",
            headers={"Authorization": f"Bearer {tok}"},
        )
        data = resp.json() if isinstance(resp.json(), dict) else {}
        remote_id = data.get("id")
        if remote_id is not None and str(remote_id) != configured_uid:
            raise HttpSafetyError(
                "instagram_account_mismatch",
                "IG_USER_ID",
                hint=(
                    f"Configured IG_USER_ID ({configured_uid}) does not match Graph API account id ({remote_id})."
                ),
            )
        uid = str(remote_id or configured_uid)
        return {
            "id": uid,
            "user_id": uid,
            "username": data.get("username"),
            "account_type": data.get("account_type"),
            "token_family": token_family,
            "configured_user_id": configured_uid,
            "api_base": api_base,
            "is_ig_login": False,
        }

    if configured_uid is not None and not configured_uid.isdigit():
        raise HttpSafetyError(
            "invalid_credential",
            "IG_USER_ID",
            hint="IG_USER_ID must be a numeric Instagram user ID when configured.",
        )
    if not live:
        return {
            "id": configured_uid,
            "user_id": configured_uid,
            "username": None,
            "account_type": None,
            "token_family": token_family,
            "configured_user_id": configured_uid,
            "api_base": api_base,
            "is_ig_login": True,
        }
    resp = req_fn(
        "GET",
        f"{api_base}/me?fields=user_id,username,account_type",
        headers={"Authorization": f"Bearer {tok}"},
    )
    data = resp.json() if isinstance(resp.json(), dict) else {}
    uid_val = data.get("user_id") or data.get("id")
    if not uid_val:
        raise HttpSafetyError(
            "missing_credential",
            "IG_USER_ID",
            hint=f"Set IG_USER_ID or ensure your token can query /{IG_API_VERSION}/me.",
        )
    uid = str(uid_val)
    if configured_uid is not None and configured_uid != uid:
        raise HttpSafetyError(
            "instagram_account_mismatch",
            "IG_USER_ID",
            hint=(
                f"Configured IG_USER_ID ({configured_uid}) does not match the Instagram Login account ({uid})."
            ),
        )
    return {
        "id": uid,
        "user_id": uid,
        "username": data.get("username"),
        "account_type": data.get("account_type"),
        "token_family": token_family,
        "configured_user_id": configured_uid,
        "api_base": api_base,
        "is_ig_login": True,
    }


def graph() -> str:
    return GRAPH_FB if token().startswith("EAA") else GRAPH_IG
TRIAL = {"manual": "MANUAL", "auto": "SS_PERFORMANCE"}


class IGError(RuntimeError):
    pass


def token() -> str:
    acct = account()
    t = os.environ.get(acct["token_env"], "").strip()
    if not t:
        if acct["name"] != "main":
            raise IGError(
                f"the {acct['name']} Instagram account has no credentials configured: set {acct['token_env']} and "
                f"{acct['user_env']} (via `cs connect` or your workspace `.env` / environment)"
            )
        raise IGError(
            f"{acct['token_env']} is not set: configure it via `cs connect`, your workspace `.env`, or the process environment"
        )
    return t


def _req(method: str, url: str, params: dict | None = None, data: bytes | None = None, headers: dict | None = None,
         timeout: int = 120) -> dict:
    q = dict(params or {})
    if "access_token" not in q and not (headers or {}).get("Authorization"):
        q["access_token"] = token()
    full = url + ("?" + urllib.parse.urlencode(q) if q else "")
    req = urllib.request.Request(full, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise IGError(f"Instagram {method} {url.split('?')[0].replace(GRAPH_FB, '').replace(GRAPH_IG, '')} -> HTTP {e.code}: {detail}") from None
    return json.loads(body or b"{}")


def me() -> dict:
    """{'user_id', 'username'} of the account this token posts to (a read-only check)."""
    if graph() == GRAPH_FB:
        # IG_USER_ID must be the numeric account id, not a handle.
        # cloud environment (cloud check, 2026-11-19), which made graph.facebook.com fail. Ignore a non-numeric value.
        acct = account()
        env_uid = os.environ.get(acct["user_env"], "").strip()
        try:
            split = is_split_mode()
        except FileNotFoundError:
            split = True
        uid = env_uid if env_uid.isdigit() else (None if split else acct.get("default_user_id"))
        if not uid:
            raise IGError(
                f"{acct['user_env']} must be the {acct['name']} account's numeric Instagram id "
                "(configure it via `cs connect` or your workspace `.env` / environment)"
            )
        r = _req("GET", f"{GRAPH_FB}/{uid}", {"fields": "id,username"})
        return {"user_id": r["id"], "username": r.get("username")}
    return _req("GET", f"{GRAPH_IG}/me", {"fields": "user_id,username,account_type"})


def create_reel(caption: str, video_url: str | None = None, video_path: Path | None = None, cover_url: str | None = None,
                trial: str | None = None, share_to_feed: bool = True) -> str:
    """Make a REELS container and return its id. Nothing is published. Give video_url (public) or video_path (uploaded
    with Instagram's resumable upload). A Trial Reel carries trial_params and no share_to_feed."""
    uid = me()["user_id"]
    p = {"media_type": "REELS", "caption": caption}
    if trial:
        p["trial_params"] = json.dumps({"graduation_strategy": TRIAL[trial]})
    elif share_to_feed:
        p["share_to_feed"] = "true"
    if cover_url:
        p["cover_url"] = cover_url
    if video_url:
        p["video_url"] = video_url
        return _req("POST", f"{graph()}/{uid}/media", p)["id"]
    if not video_path:
        raise IGError("create_reel needs video_url or video_path")
    p["upload_type"] = "resumable"
    r = _req("POST", f"{graph()}/{uid}/media", p)
    upload(r["uri"], Path(video_path))
    return r["id"]


def create_carousel(caption: str, image_urls: list[str]) -> str:
    """Make a CAROUSEL container from 2 to 10 public JPEG URLs and return its id (added 2026-11-29 for the
    story carousels). Each image is a carousel-item container, waited on, then the parent; nothing is published."""
    if not 2 <= len(image_urls) <= 10:
        raise IGError("an Instagram carousel takes 2 to 10 images")
    uid = me()["user_id"]
    children = [_req("POST", f"{graph()}/{uid}/media", {"image_url": u, "is_carousel_item": "true"})["id"] for u in image_urls]
    for c in children:
        wait(c, minutes=5)
    return _req("POST", f"{graph()}/{uid}/media", {"media_type": "CAROUSEL", "children": ",".join(children),
                                                   "caption": caption})["id"]


def upload(uri: str, path: Path, chunk: int = 4 * 1024 * 1024) -> None:
    """Instagram's resumable upload, in chunks. Sent with http.client so the header names go out exactly as written
    (urllib rewrites "file_size" to "File_size"). rupload.facebook.com answers ProcessingFailedError to one request
    much over ~6 MB (2026-11-14: 6.3 MB passed, 22 MB and the 47 MB master failed, with curl too), so the file goes up
    in 4 MB parts, each with the byte offset it starts at and the whole file's size."""
    import http.client
    data = path.read_bytes()
    total = len(data)
    u = urllib.parse.urlsplit(uri)
    target = u.path + (f"?{u.query}" if u.query else "")
    offset = 0
    while offset < total:
        part = data[offset:offset + chunk]
        conn = http.client.HTTPSConnection(u.netloc, timeout=600)
        try:
            conn.putrequest("POST", target, skip_accept_encoding=True)
            for k, v in (("Authorization", f"OAuth {token()}"), ("offset", str(offset)), ("file_size", str(total)),
                         ("Content-Length", str(len(part)))):
                conn.putheader(k, v)
            conn.endheaders()
            conn.send(part)
            resp = conn.getresponse()
            body = resp.read().decode("utf-8", "replace")
        finally:
            conn.close()
        last = offset + len(part) >= total
        partial_ok = resp.status == 206 and not last and "PartialRequestError" in body   # a non-final part
        if not partial_ok and (resp.status != 200 or "debug_info" in body):
            raise IGError(f"Instagram upload at byte {offset} of {total} -> HTTP {resp.status}: {body[:300]}")
        offset += len(part)


def wait(container: str, minutes: int = 15) -> str:
    """Poll until Instagram has processed the container; returns FINISHED or raises."""
    end = time.time() + minutes * 60
    while time.time() < end:
        st = _req("GET", f"{graph()}/{container}", {"fields": "status_code,status"})
        code = st.get("status_code")
        if code == "FINISHED":
            return code
        if code in ("ERROR", "EXPIRED"):
            raise IGError(f"Instagram could not process the container: {st}")
        time.sleep(10)
    raise IGError("Instagram is still processing after the wait; nothing was published")


def publish(container: str) -> str:
    """Publish a FINISHED container; returns the permalink."""
    uid = me()["user_id"]
    media = _req("POST", f"{graph()}/{uid}/media_publish", {"creation_id": container})["id"]
    return _req("GET", f"{graph()}/{media}", {"fields": "permalink"}).get("permalink") or f"media:{media}"


def find_media(permalink: str, limit: int = 200) -> dict | None:
    """The account's media item whose permalink matches (id, permalink, timestamp, like_count, comments_count)."""
    code = permalink.rstrip("/").rsplit("/", 1)[-1]
    uid, after, seen = me()["user_id"], None, 0
    while seen < limit:
        p = {"fields": "id,permalink,timestamp,like_count,comments_count,media_product_type", "limit": "50"}
        if after:
            p["after"] = after
        r = _req("GET", f"{graph()}/{uid}/media", p)
        for m in r.get("data", []):
            if m.get("permalink", "").rstrip("/").endswith("/" + code):
                return m
        seen += len(r.get("data", []))
        after = ((r.get("paging") or {}).get("cursors") or {}).get("after")
        if not (r.get("paging") or {}).get("next") or not after:
            return None
    return None


def delete_media(media_id: str) -> dict:
    """Delete one post, story or Reel (Meta's IG Media Deleting API, Dec 2025). Permanent."""
    return _req("DELETE", f"{graph()}/{media_id}")


def refresh() -> dict:
    """Only for Instagram Login tokens (a system-user token never expires). Extend the long-lived token (it must be at least 24 h old and still valid). Returns {'access_token', 'expires_in'}:
    store the new token in your configured credential backend or `.env`; it is not written anywhere here."""
    return _req("GET", "https://graph.instagram.com/refresh_access_token",
                {"grant_type": "ig_refresh_token", "access_token": token()})


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    if args[:1] == ["--account"] and len(args) >= 2:
        use_account(args[1])
        args = args[2:]
    if args == ["me"]:
        print(json.dumps(me()))
    else:
        sys.exit("usage: python3 -m tools.posting.platforms.instagram.client [--account main] me")
