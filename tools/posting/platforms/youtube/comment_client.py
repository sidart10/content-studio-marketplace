"""YouTube comments via the creator's own Google OAuth Desktop app client.

For the YouTube leg of Comment to DM: read comments on the creator's videos and, later, reply to keyword comments.
YouTube has no DM API, so a DM offer's YouTube delivery is a public reply.

Credentials: YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET in the environment. `login` runs Google's loopback OAuth
with scopes youtube.force-ssl (comments) and yt-analytics.readonly (YouTube Analytics and Reporting APIs, read-only),
and keeps the refresh token in Keychain item "content-agent-youtube:refresh_token". Nothing secret is printed.

    python3 -m tools.posting.platforms.youtube.comment_client login
    python3 -m tools.posting.platforms.youtube.comment_client login --for worker
    python3 -m tools.posting.platforms.youtube.comment_client status
    python3 -m tools.posting.platforms.youtube.comment_client copy-token
    python3 -m tools.posting.platforms.youtube.comment_client comments [<video id>]

Quota: listing comment threads costs 1 unit; a reply (comments.insert) costs 50 of the 10,000 a day.
"""
from __future__ import annotations

import argparse
import hashlib
import base64
import http.server
import json
import os
import secrets
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

# force-ssl for comments; yt-analytics.readonly for retention (Analytics API) and impressions/CTR (Reporting API), #45.
# The monetary scope is not asked for: no revenue report is read.
SCOPES = ("https://www.googleapis.com/auth/youtube.force-ssl", "https://www.googleapis.com/auth/yt-analytics.readonly")
SCOPE = " ".join(SCOPES)
KEYCHAIN = "content-agent-youtube:refresh_token"
API = "https://www.googleapis.com/youtube/v3"


class YouTubeError(RuntimeError):
    pass


WORKER_KEYCHAIN = "content-agent-youtube:worker_refresh_token"
WORKER_DIR = os.path.expanduser("~/Desktop/ig-comment-dm")


def _worker_client() -> tuple[str, str, bool]:
    """The Worker's own OAuth client when YOUTUBE_WORKER_CLIENT_ID/SECRET exist (its login is then independent of the
    Mac's, so a Mac re-login can't break the Worker: 2026-11-20), else the shared client. Returns (id, secret, own)."""
    cid = os.environ.get("YOUTUBE_WORKER_CLIENT_ID", "").strip()
    sec = os.environ.get("YOUTUBE_WORKER_CLIENT_SECRET", "").strip()
    if cid and sec:
        return cid, sec, True
    return (*_client(), False)


def _client() -> tuple[str, str]:
    cid, sec = os.environ.get("YOUTUBE_CLIENT_ID", "").strip(), os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    if not cid or not sec:
        raise YouTubeError("YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET missing: configure them with "
                           "`cs connect youtube` (or `cs keys set youtube`) or in your workspace `.env` / environment.")
    return cid, sec


def _post_form(url: str, data: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise YouTubeError(f"token endpoint HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from None


def _refresh_token() -> str:
    """YOUTUBE_REFRESH_TOKEN when set (cloud sessions have no Keychain, 2026-11-19), else the Mac Keychain item."""
    env = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()
    if env:
        return env
    try:
        out = subprocess.run(["security", "find-generic-password", "-a", os.environ.get("USER", ""), "-s", KEYCHAIN, "-w"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        raise YouTubeError("No YouTube refresh token: run `comment_client login` on the Mac, or set "
                           "YOUTUBE_REFRESH_TOKEN (the cloud environment has no Keychain).") from None


def access_token() -> str:
    cid, sec = _client()
    tok = _post_form("https://oauth2.googleapis.com/token", {"client_id": cid, "client_secret": sec,
                                                             "refresh_token": _refresh_token(), "grant_type": "refresh_token"})
    return tok["access_token"]


_TOKEN: dict = {}


def fetch(url: str, query: dict | None = None, raw: bool = False):
    """GET any Google API URL with this client's access token (cached for the process). raw=True returns bytes."""
    if "token" not in _TOKEN:
        _TOKEN["token"] = access_token()
    full = f"{url}?{urllib.parse.urlencode(query)}" if query else url
    req = urllib.request.Request(full, headers={"Authorization": f"Bearer {_TOKEN['token']}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        raise YouTubeError(f"GET {url.split('googleapis.com/')[-1]} HTTP {e.code}: "
                           f"{e.read().decode('utf-8', 'replace')[:300]}") from None
    return body if raw else json.loads(body)


def get(path: str, query: dict) -> dict:
    return fetch(f"{API}/{path}", query)


def login(wait_seconds: int = 300, *, client: tuple[str, str] | None = None, scope: str = SCOPE,
          keychain: str = KEYCHAIN) -> str:
    """Loopback OAuth with PKCE on a free 127.0.0.1 port; saves the refresh token to the Keychain and returns it."""
    import webbrowser
    cid, sec = client or _client()
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h3>YouTube connected. You can close this tab.</h3>".encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    auth = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": scope, "access_type": "offline",
        "prompt": "consent", "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})
    print("Opening Google sign-in. Choose the account that owns your YouTube channel, then the channel if asked.")
    webbrowser.open(auth)
    srv.timeout = wait_seconds
    srv.handle_request()
    if got.get("state") != state or "code" not in got:
        raise YouTubeError(f"sign-in did not finish ({got.get('error', 'no code returned')}).")
    tok = _post_form("https://oauth2.googleapis.com/token", {
        "client_id": cid, "client_secret": sec, "code": got["code"], "code_verifier": verifier,
        "redirect_uri": redirect, "grant_type": "authorization_code"})
    if "refresh_token" not in tok:
        raise YouTubeError("Google returned no refresh token; run login again.")
    subprocess.run(["security", "add-generic-password", "-U", "-a", os.environ.get("USER", ""), "-s", keychain, "-l",
                    keychain, "-T", "/usr/bin/security", "-w", tok["refresh_token"]], check=True, capture_output=True)
    print(f"Saved the refresh token to the Keychain ({keychain}).")
    return tok["refresh_token"]


def _put_worker_secret(name: str, value: str) -> None:
    """`wrangler secret put` in the Worker's checkout, the value on stdin (never printed or put in argv)."""
    r = subprocess.run(["npx", "wrangler", "secret", "put", name], cwd=WORKER_DIR, input=value, text=True,
                       capture_output=True)
    if r.returncode:
        raise YouTubeError(f"wrangler secret put {name} failed: {(r.stderr or r.stdout)[-300:]}")


def login_worker() -> None:
    """Sign the comment-to-DM Worker in to YouTube and hand it the login directly (comments scope only).

    Uses the Worker's own OAuth client when YOUTUBE_WORKER_CLIENT_ID/SECRET are in the Environment; then signing the
    Mac in again never touches the Worker's login. Without them it falls back to the shared client and says so."""
    cid, sec, own = _worker_client()
    if not own:
        print("Note: no YOUTUBE_WORKER_CLIENT_ID/SECRET yet, so the Worker shares the Mac's client. A later Mac "
              "sign-in on that client may break the Worker again; add the Worker's own client to fix that.")
    token = login(client=(cid, sec), scope=SCOPES[0], keychain=WORKER_KEYCHAIN)
    # Prove the login works before handing it over.
    tok = _post_form("https://oauth2.googleapis.com/token", {"client_id": cid, "client_secret": sec,
                                                             "refresh_token": token, "grant_type": "refresh_token"})
    if "access_token" not in tok:
        raise YouTubeError("the new login didn't give an access token; nothing was sent to the Worker.")
    for name, value in (("YOUTUBE_CLIENT_ID", cid), ("YOUTUBE_CLIENT_SECRET", sec), ("YOUTUBE_REFRESH_TOKEN", token)):
        _put_worker_secret(name, value)
    print("Handed the new login to the Worker (YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN). "
          "Google accepted it here, and the Worker stops reporting the old error at once (it was recorded against the "
          "previous login); `python3 -m tools.posting.shared.dm_health` confirms.")


def granted_scopes() -> list[str]:
    """Scopes on the current refresh token (Google's tokeninfo), to tell an old comments-only login from the new one."""
    info = fetch("https://oauth2.googleapis.com/tokeninfo", {"access_token": access_token()})
    return sorted(info.get("scope", "").split())


def channel() -> dict:
    items = get("channels", {"part": "snippet", "mine": "true"}).get("items", [])
    if not items:
        raise YouTubeError("This sign-in has no YouTube channel; log in again and pick the right channel.")
    return {"id": items[0]["id"], "handle": items[0]["snippet"].get("customUrl")}


def comments(video_id: str | None = None, limit: int = 20) -> list[dict]:
    q = {"part": "snippet", "maxResults": str(limit), "order": "time", "textFormat": "plainText"}
    if video_id:
        q["videoId"] = video_id
    else:
        q["allThreadsRelatedToChannelId"] = channel()["id"]
    out = []
    for t in get("commentThreads", q).get("items", []):
        s = t["snippet"]["topLevelComment"]["snippet"]
        out.append({"thread_id": t["id"], "video_id": t["snippet"].get("videoId"), "at": s.get("publishedAt"),
                    "author": s.get("authorDisplayName"), "text": s.get("textDisplay", ""),
                    "replies": t["snippet"].get("totalReplyCount", 0), "can_reply": t["snippet"].get("canReply")})
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="comment_client", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("login")
    lg.add_argument("--for", dest="target", choices=["mac", "worker"], default="mac",
                    help="worker: sign the comment-to-DM Worker in and hand it the login directly")
    sub.add_parser("status")
    sub.add_parser("copy-token", help="put the Keychain refresh token on the clipboard (never printed) for 1Password")
    c = sub.add_parser("comments")
    c.add_argument("video", nargs="?")
    c.add_argument("--limit", type=int, default=20)
    a = p.parse_args(argv)
    try:
        if a.cmd == "login" and a.target == "worker":
            login_worker()
        elif a.cmd == "login":
            login()
            print(json.dumps(channel() | {"scopes": granted_scopes()}))
        elif a.cmd == "copy-token":
            out = subprocess.run(["security", "find-generic-password", "-a", os.environ.get("USER", ""), "-s", KEYCHAIN,
                                  "-w"], capture_output=True, text=True, check=True).stdout.strip()
            subprocess.run(["pbcopy"], input=out, text=True, check=True)
            print("Copied the Keychain refresh token to the clipboard: save it as YOUTUBE_REFRESH_TOKEN in your "
                  "workspace `.env` or secret manager, then clear the clipboard.")
        elif a.cmd == "status":
            have = granted_scopes()
            print(json.dumps(channel() | {"scopes": have, "missing_scopes": [x for x in SCOPES if x not in have]}))
        else:
            for x in comments(a.video, a.limit):
                print(f"{x['at']}  {x['video_id']}  {x['author']}: {x['text'][:100]}  (replies {x['replies']})")
    except YouTubeError as e:
        print(f"comment_client: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
