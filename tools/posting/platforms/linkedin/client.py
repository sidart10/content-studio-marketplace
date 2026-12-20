"""Direct LinkedIn client: calls LinkedIn's REST API with a member token from the creator's LinkedIn developer app.

Requires Share on LinkedIn (w_member_social) and Sign In with LinkedIn using OpenID Connect, with the loopback
callback URL on port 8080 registered under Authorized redirect URLs.

Token: a 3-legged member token, valid 60 days; ordinary apps get no refresh token, so sign in again about every
two months with `login`. Read from LINKEDIN_ACCESS_TOKEN when set, else from Keychain item
"content-agent-linkedin:access_token" written by `login`. Never printed or logged. `status` reads the expiry
from linkedin/token.json (no secret in it).

    C=tools.posting.platforms.linkedin.client
    python3 -m $C login     # opens LinkedIn's Allow page; needs LINKEDIN_CLIENT_SECRET
    python3 -m $C status    # who the token posts as, days left
    python3 -m $C check <url-or-urn>                        # no-login public page check (live | gone | unverified)
"""
from __future__ import annotations

import datetime
import html.parser
import http.client
import json
import mimetypes
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from tools.posting.shared.context import posting_state_dir
from tools.shared.workspace_layout import creator_profile, is_split_mode

API = "https://api.linkedin.com"
VERSION = "202601"
HEADERS = {"LinkedIn-Version": VERSION, "X-Restli-Protocol-Version": "2.0.0"}
def _linkedin_defaults() -> tuple[str, str]:
    try:
        if is_split_mode():
            return "", ""
        p = creator_profile()
    except FileNotFoundError:
        return "", ""
    return str(p.get("linkedin_client_id") or ""), str(p.get("linkedin_profile_slug") or "")


def __getattr__(name: str):
    if name == "CLIENT_ID":
        return _linkedin_defaults()[0]
    if name == "PROFILE_SLUG":
        return _linkedin_defaults()[1]
    if name == "META":
        return _meta_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


REDIRECT = "http://localhost:8080/callback"
SCOPES = "openid profile w_member_social"
KEYCHAIN = "content-agent-linkedin:access_token"


def _meta_path() -> Path:
    return posting_state_dir().parent / "linkedin/token.json"


def _default_profile_slug() -> str:
    if is_split_mode():
        handle = (creator_profile().get("handles") or {}).get("linkedin") or ""
        return handle.removeprefix("in/").lstrip("@").strip()
    return globals()["PROFILE_SLUG"] if "PROFILE_SLUG" in globals() else _linkedin_defaults()[1]
PUBLIC_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CHECK_TIMEOUT = 15                    # seconds per socket wait
CHECK_DEADLINE = 40                   # seconds for the whole check, however slowly the page arrives
MAX_PAGE_BYTES = 4 * 1024 * 1024      # a public post page is about 300 KB
_KINDS = "activity|share|ugcPost"   # ids below: plain digits, 15 to 20 of them, no leading zero
_URN = re.compile(rf"urn:li:({_KINDS}):([1-9][0-9]{{14,19}})", re.I)
_ID_IN_PATH = re.compile(rf"(?:urn:li:|-)(?:{_KINDS})[:\-][1-9][0-9]{{14,19}}", re.I)
_FEED_PATH = re.compile(rf"/feed/update/urn:li:({_KINDS}):([1-9][0-9]{{14,19}})/?", re.I)
_POSTS_PATH = re.compile(rf"/posts/([^/_]+?)(?:_[^/]*)?-({_KINDS})-([1-9][0-9]{{14,19}})-[A-Za-z0-9_-]+/?", re.I)
_POST_TYPES = {"socialmediaposting", "videoobject"}   # what a public post page's JSON-LD calls its post
_AUTH_WALL_PATHS = ("/authwall", "/login", "/uas/login", "/checkpoint", "/signup", "/session_redirect", "/m/login")


class LIError(RuntimeError):
    pass


def _keychain_token() -> str:
    try:
        out = subprocess.run(["security", "find-generic-password", "-a", os.environ.get("USER", ""), "-s", KEYCHAIN, "-w"],
                             capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def token() -> str:
    t = os.environ.get("LINKEDIN_ACCESS_TOKEN", "").strip() or _keychain_token()
    if not t:
        raise LIError("no LinkedIn token: run `cs connect linkedin` (or `python3 -m tools.posting.platforms.linkedin.client login`), "
                      "or set LINKEDIN_ACCESS_TOKEN in your workspace `.env` / environment")
    return t


def configured() -> bool:
    """True when a token is available, so post_content's --via auto uses this client instead of treg."""
    try:
        return bool(token())
    except LIError:
        return False


def _req(method: str, path: str, body: dict | None = None, params: dict | None = None, raw: bytes | None = None,
         content_type: str = "application/json", rest: bool = True, timeout: int = 120):
    """Returns (json body or {}, lower-cased response headers)."""
    url = (path if path.startswith("http") else API + path) + ("?" + urllib.parse.urlencode(params, safe=":(),") if params else "")
    headers = {"Authorization": f"Bearer {token()}", **(HEADERS if rest else {})}
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    elif raw is not None:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = r.read()
            hdrs = {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        hint = " (the token expired or was revoked: run the client's `login` again)" if e.code == 401 else ""
        raise LIError(f"LinkedIn {method} {path.split('?')[0]} -> HTTP {e.code}: {detail}{hint}") from None
    try:
        return (json.loads(payload) if payload else {}), hdrs
    except ValueError:
        return {}, hdrs


def me() -> dict:
    """{'sub', 'name', 'author'} of the member this token posts as (OpenID userinfo; read only)."""
    info, _ = _req("GET", "/v2/userinfo", rest=False)
    return {"sub": info["sub"], "name": info.get("name"), "author": f"urn:li:person:{info['sub']}"}


def upload(kind: str, path: Path, author: str) -> str:
    """Upload an image, document or video and return its URN. A video is uploaded in LinkedIn's parts, finalized and
    waited on until AVAILABLE."""
    if kind not in ("images", "documents", "videos"):
        raise LIError(f"unknown upload kind {kind}")
    path = Path(path)
    data = path.read_bytes()
    init = {"initializeUploadRequest": {"owner": author}}
    if kind == "videos":
        init["initializeUploadRequest"].update({"fileSizeBytes": len(data), "uploadCaptions": False, "uploadThumbnail": False})
    v = _req("POST", f"/rest/{kind}", init, params={"action": "initializeUpload"})[0]["value"]
    if kind != "videos":
        _put(v["uploadUrl"], data, mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        return v.get("image") or v.get("document")
    etags = []
    for part in v["uploadInstructions"]:
        h = _put(part["uploadUrl"], data[part["firstByte"]:part["lastByte"] + 1], "application/octet-stream")
        etags.append(h.get("etag"))
    _req("POST", "/rest/videos", {"finalizeUploadRequest": {"video": v["video"], "uploadToken": v.get("uploadToken", ""),
                                                             "uploadedPartIds": etags}}, params={"action": "finalizeUpload"})
    wait_video(v["video"])
    return v["video"]


PART_TIMEOUT = 120   # seconds per part (2026-12-10: was 900; the Dec 9 upload hung 36 min before failing)
PUT_TRIES = 3
PUT_RETRY = (TimeoutError, urllib.error.URLError, ConnectionError, http.client.IncompleteRead, http.client.RemoteDisconnected)


def _put_once(url: str, data: bytes, headers: dict) -> dict:
    """One PUT, sent up to three times on a network timeout or a dropped connection (2026-12-09: the Subagents video
    upload died on a read timeout and held the rest of the series). Safe to repeat: a part is overwritten, and nothing
    is posted until create_post. An HTTP error answer is never retried here (`_put` decides)."""
    for tries in range(PUT_TRIES):
        try:
            req = urllib.request.Request(url, data=data, method="PUT", headers=headers)
            with urllib.request.urlopen(req, timeout=PART_TIMEOUT) as r:
                r.read()
                return {k.lower(): v for k, v in r.headers.items()}
        except urllib.error.HTTPError:
            raise
        except PUT_RETRY:
            if tries == PUT_TRIES - 1:
                raise
            time.sleep(15)
    raise AssertionError("unreachable")


def _put(url: str, data: bytes, content_type: str) -> dict:
    """PUT one part to LinkedIn's signed upload URL. Sent bare first (as the treg route has done since 2026-10-18);
    if LinkedIn asks for credentials, once more with the member token."""
    last = None
    for auth in (False, True):
        headers = {"Content-Type": content_type, **({"Authorization": f"Bearer {token()}"} if auth else {})}
        try:
            return _put_once(url, data, headers)
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (401, 403):
                break
    raise LIError(f"LinkedIn upload -> HTTP {last.code}: {last.read().decode('utf-8', 'replace')[:300]}")


def wait_video(urn: str, minutes: int = 15) -> None:
    end = time.time() + minutes * 60
    while time.time() < end:
        try:
            st = _req("GET", f"/rest/videos/{urllib.parse.quote(urn, safe='')}", timeout=60)[0]
        except (TimeoutError, urllib.error.URLError, ConnectionError):   # a slow status read is not a failed video
            time.sleep(10)
            continue
        if st.get("status") == "AVAILABLE":
            return
        if st.get("status") == "PROCESSING_FAILED":
            raise LIError(f"LinkedIn could not process the video: {st.get('processingFailureReason') or st}")
        time.sleep(10)
    raise LIError("LinkedIn is still processing the video after the wait; nothing was posted")


def create_post(commentary: str, author: str, content: dict | None = None) -> str:
    """Publish a post on the member's feed and return its URL. `commentary` must already be escaped for LinkedIn's
    little-text format (publish.li_escape)."""
    post = {"author": author, "commentary": commentary, "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
    if content:
        post["content"] = content
    _, h = _req("POST", "/rest/posts", post)
    urn = h.get("x-restli-id") or h.get("x-linkedin-id")
    if not urn:
        raise LIError("LinkedIn accepted the post but returned no post id; check the feed and record it with releases.py")
    return f"https://www.linkedin.com/feed/update/{urn}/"


# ---------------------------------------------------------------- comments (Sid's own posts; w_member_social)
# LinkedIn lets this token write comments and replies, but not read them: listing comments needs r_member_social,
# which LinkedIn keeps for approved partners. So a reply needs the comment's URN from somewhere else (the comment's
# link, copied from LinkedIn, carries it).

def post_urn(ref: str) -> str:
    """The share/ugcPost/activity URN inside a LinkedIn post link, or the URN itself."""
    import re
    m = re.search(r"urn:li:(?:share|ugcPost|activity):\d+", urllib.parse.unquote(ref or ""))
    if not m:
        raise LIError(f"no LinkedIn post id in {ref!r}: give the post's link (…/feed/update/urn:li:…) or its URN")
    return m.group(0)


def comment_urn(ref: str) -> str:
    """A comment URN, from the URN itself or a comment link (?commentUrn=urn:li:comment:(…,123))."""
    import re
    m = re.search(r"urn:li:comment:\((?:urn:li:(?:activity|ugcPost|share):\d+),\d+\)", urllib.parse.unquote(ref or ""))
    if not m:
        raise LIError(f"no LinkedIn comment id in {ref!r}: open the comment's '…' > Copy link to comment, and pass that")
    return m.group(0)


def comment(post: str, text: str, author: str, parent: str | None = None) -> str:
    """Comment on a post (or reply to `parent`, a comment URN) as `author`; returns the new comment's URN.
    `text` is plain: LinkedIn comments take no little-text escaping."""
    target = post_urn(post)
    body = {"actor": author, "object": target, "message": {"text": text}}
    if parent:
        body["parentComment"] = comment_urn(parent)
    on = urllib.parse.quote(body.get("parentComment") or target, safe="")
    # /rest/socialActions is the Community Management API (partner-only: 403 "partnerApiSocialActions.CREATE" on
    # 2026-11-17); the older /v2/socialActions takes a Share on LinkedIn member token (w_member_social).
    data, h = _req("POST", f"/v2/socialActions/{on}/comments", body, rest=False)
    return h.get("x-restli-id") or data.get("$URN") or data.get("commentUrn") or data.get("id") or ""


def delete_comment(post: str, comment: str, author: str) -> None:
    """Delete one of Sid's own comments (a mistake fix)."""
    cid = comment_urn(comment).rsplit(",", 1)[-1].rstrip(")")
    _req("DELETE", f"/v2/socialActions/{urllib.parse.quote(post_urn(post), safe='')}/comments/{cid}",
         params={"actor": author}, rest=False)


def comment_link(post: str, comment: str) -> str:
    return f"https://www.linkedin.com/feed/update/{post_urn(post)}/?commentUrn={urllib.parse.quote(comment, safe='')}"


# ---------------------------------------------------------------- public read-back (no login; issue #90)
# LinkedIn withholds r_member_social from ordinary apps, so GET /rest/posts returns 403. Fetching the public post URL
# without cookies or tokens lets us confirm a post is live (or gone) when LinkedIn serves the public page.

class _PublicPostParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.canonical: str | None = None            # the first canonical link
        self.canonicals: list[str] = []              # every canonical link; a real page has one
        self.ld_json: list[str] = []
        self.title: str = ""
        self.urn_pairs: list[tuple[str, str]] = []   # (data-activity-urn, data-attributed-urn) on one element
        self._in_ld = False
        self._in_title = False
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = tag.lower()
        attr = {k.lower(): (v or "") for k, v in attrs}
        if attr.get("data-activity-urn") and attr.get("data-attributed-urn"):
            self.urn_pairs.append((attr["data-activity-urn"].strip(), attr["data-attributed-urn"].strip()))
        if name == "link":
            rels = {r.lower() for r in attr.get("rel", "").split()}
            href = attr.get("href", "").strip()
            if "canonical" in rels and href:
                self.canonicals.append(href)
                self.canonical = self.canonical or href
        elif name == "script":
            ctype = attr.get("type", "").split(";", 1)[0].strip().lower()
            if ctype == "application/ld+json":
                self._in_ld = True
                self._buf = []
        elif name == "title":
            self._in_title = True
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_ld or self._in_title:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name == "script" and self._in_ld:
            self.ld_json.append("".join(self._buf).strip())
            self._in_ld = False
            self._buf = []
        elif name == "title" and self._in_title:
            if not self.title:
                self.title = "".join(self._buf).strip()
            self._in_title = False
            self._buf = []


def _is_linkedin_host(host: str | None) -> bool:
    h = (host or "").lower()
    return h == "linkedin.com" or h.endswith(".linkedin.com")


def _public_post_url(url_or_urn: str) -> str:
    ref = (url_or_urn or "").strip()
    if ref.startswith(("http://", "https://")):
        if _is_linkedin_host(urllib.parse.urlsplit(ref).hostname):
            return ref
        raise LIError(f"not a LinkedIn URL: {url_or_urn!r}")
    return f"https://www.linkedin.com/feed/update/{post_urn(ref)}/"


def _is_auth_wall_url(url: str) -> bool:
    path = urllib.parse.urlsplit(url or "").path.lower()
    return any(path == p or path.startswith(p + "/") for p in _AUTH_WALL_PATHS)


def _is_profile_url(url: str, slug: str) -> bool:
    try:
        parts = urllib.parse.urlsplit((url or "").strip())
        host = parts.hostname
    except ValueError:
        return False
    if parts.scheme.lower() not in ("http", "https") or not _is_linkedin_host(host):
        return False
    return urllib.parse.unquote(parts.path).rstrip("/").lower() == f"/in/{slug.lower()}"


def _post_ref(ref: str | None) -> tuple[str, int, str | None] | None:
    """What a LinkedIn post link or URN names: (kind, id, profile slug). kind is 'activity', 'share' or 'ugcpost'; the
    slug is set only for a /posts/<slug>_... link. Only three shapes count: a bare URN, /feed/update/<urn>, and
    /posts/<slug>_<text>-<kind>-<id>-<code>. The query is never read, and a path that carries two ids, or that hides
    a '?' or '#' behind percent-encoding, names nothing."""
    text = (ref or "").strip()
    m = _URN.fullmatch(text)
    if m:
        return m.group(1).lower(), int(m.group(2)), None
    try:
        parts = urllib.parse.urlsplit(text)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not _is_linkedin_host(host):
        return None
    path = urllib.parse.unquote(parts.path)
    if any(c in path for c in "?#%") or len(_ID_IN_PATH.findall(path)) != 1:
        return None
    m = _FEED_PATH.fullmatch(path)
    if m:
        return m.group(1).lower(), int(m.group(2)), None
    m = _POSTS_PATH.fullmatch(path)
    if m:
        return m.group(2).lower(), int(m.group(3)), m.group(1).lower()
    return None


def _same_id(a: tuple | None, b: tuple | None) -> bool:
    """Same kind of id and same number; and the same profile, where both addresses name one."""
    return bool(a and b and a[:2] == b[:2] and (a[2] is None or b[2] is None or a[2] == b[2]))


def _ld_types(item: dict) -> set[str]:
    kinds = item.get("@type")
    return {re.sub(r"^https?://schema\.org/", "", k.strip(), flags=re.I).lower()
            for k in (kinds if isinstance(kinds, list) else [kinds]) if isinstance(k, str)}


def _ld_authors(item: dict) -> list[str]:
    """Every link an entry gives for its authors and creators (url, @id and sameAs each count), and '' for an author
    it gives no link for. An entry by a company, one that names its author some other way, or one whose links for
    the same author disagree, therefore never reads as Sid's."""
    out: list[str] = []
    for key in ("author", "creator"):          # a video post names its poster as creator
        value = item.get(key)
        if value is None:
            continue
        for a in value if isinstance(value, list) else [value]:
            if isinstance(a, str):
                out.append(a.strip())
            elif isinstance(a, dict):
                links = [a[k].strip() if isinstance(a[k], str) else "" for k in ("url", "@id", "sameAs") if k in a]
                out.extend(links or [""])
            else:
                out.append("")
    return out


def _jsonld_posts(blocks: list[str]) -> list[dict]:
    """The posts a page's JSON-LD describes at its top level: [{'ref': what its @id names, 'authors': [...]}]. Only
    the two types LinkedIn uses for a post count (SocialMediaPosting, and VideoObject for a video post), and only @id
    identifies one, so a comment, a WebPage entry or a nested object is never taken for the post."""
    posts: list[dict] = []
    for raw in blocks:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        items: list = []
        if isinstance(data, dict):
            items.append(data)
            if isinstance(data.get("@graph"), list):
                items.extend(data["@graph"])
        elif isinstance(data, list):
            items.extend(data)
        for item in items:
            if isinstance(item, dict) and _ld_types(item) & _POST_TYPES and not _ld_types(item) & {"comment"}:
                link = item.get("@id")
                posts.append({"ref": _post_ref(link) if isinstance(link, str) else None, "authors": _ld_authors(item)})
    return posts


def _read_capped(resp, end: float, max_bytes: int) -> str:
    """Read a response body in pieces, stopping at max_bytes and raising TimeoutError once `end` has passed."""
    read = getattr(resp, "read1", None) or resp.read
    chunks: list[bytes] = []
    size = 0
    while size < max_bytes:
        if time.monotonic() > end:
            raise TimeoutError("the page did not finish in time")
        chunk = read(min(65536, max_bytes - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    return b"".join(chunks).decode("utf-8", "replace")


def _fetch_public(url: str, headers: dict[str, str], timeout: int, *, deadline: float = CHECK_DEADLINE,
                  max_bytes: int = MAX_PAGE_BYTES) -> tuple[int, str, str]:
    """GET a public LinkedIn page without cookies or auth headers. Returns (status, final_url, html). `timeout` bounds
    each socket wait, `deadline` the whole read, and no more than max_bytes of the page are kept. An error page's
    body is not read: nothing in it is used."""
    end = time.monotonic() + deadline
    req = urllib.request.Request(url, method="GET", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.geturl(), _read_capped(r, end, max_bytes)
    except urllib.error.HTTPError as e:
        e.close()
        return e.code, e.geturl() or url, ""


def _within(seconds: float, fn, *args):
    """Run fn(*args) and give up after `seconds` (TimeoutError), however slowly the other end answers. The abandoned
    call finishes on a daemon thread, so it never holds the caller or the process open."""
    box: dict = {}

    def run() -> None:
        try:
            box["value"] = fn(*args)
        except BaseException as e:  # noqa: BLE001 - handed to the caller below
            box["error"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        raise TimeoutError(f"no answer after {seconds:g} seconds")
    if "error" in box:
        raise box["error"]
    return box["value"]


def check_post(url_or_urn: str, fetch=None, *, slug: str | None = None, timeout: int = CHECK_TIMEOUT,
               deadline: float = CHECK_DEADLINE) -> dict:
    slug = _default_profile_slug() if slug is None else slug
    """Confirm whether a LinkedIn post is publicly live without login.

    Returns a dict with state ('live' | 'gone' | 'unverified') and the evidence it used. The evidence listed here
    has to be present and agree; anything else gives 'unverified':

    - LinkedIn must answer at an address that names the post asked about (same kind of id, same number).
    - 'gone' is that address answering HTTP 404 or 410.
    - 'live' is that address answering 200 with a page that (1) is not a sign-in page, (2) has a canonical link of the
      form /posts/<slug>_... , (3) names the post asked about: the canonical's id is the same, or, when the canonical
      carries the activity id and the request a share or ugcPost id (what the API returns), an element on the
      page pairs the two (data-activity-urn with data-attributed-urn) and no element pairs either with another id,
      and (4) has a JSON-LD post entry whose @id
      is that canonical link and whose every author is in/<slug>.
    """
    url = _public_post_url(url_or_urn)
    wanted = _post_ref(url)
    checked_at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    if wanted is None:
        return {"state": "unverified", "url": url, "final_url": None, "http_status": None, "checked_at": checked_at,
                "evidence": "not a post link: give /feed/update/urn:li:..., a /posts/ link or the post's URN"}
    headers = {
        "User-Agent": PUBLIC_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    fetcher = fetch or _fetch_public
    try:
        status, final_url, body = _within(deadline, fetcher, url, headers, timeout)
    except urllib.error.HTTPError as e:      # an injected fetch may raise it; the default one returns the status
        status, final_url, body = e.code, e.geturl() or url, ""
        e.close()
    except (TimeoutError, urllib.error.URLError, OSError, http.client.HTTPException) as e:
        return {
            "state": "unverified", "url": url, "final_url": None, "http_status": None,
            "checked_at": checked_at, "evidence": f"fetch failed: {type(e).__name__}: {str(e)[:200]}",
        }
    if isinstance(body, bytes):
        body = body.decode("utf-8", "replace")
    base = {"url": url, "final_url": final_url or None, "http_status": status, "checked_at": checked_at}

    def unverified(evidence: str, **extra) -> dict:
        return {"state": "unverified", **base, "evidence": evidence, **{k: v for k, v in extra.items() if v}}

    if not final_url or not isinstance(final_url, str):
        return unverified("the answer carried no address")
    try:
        final_host = urllib.parse.urlsplit(final_url).hostname
    except ValueError:
        final_host = None
    if not _is_linkedin_host(final_host):
        return unverified(f"redirected off LinkedIn ({final_url})")
    if _is_auth_wall_url(final_url):
        return unverified(f"auth-wall redirect ({final_url})")
    if status == 999:
        return unverified("HTTP 999 (LinkedIn request denied)")
    if not _same_id(wanted, _post_ref(final_url)):
        return unverified(f"HTTP {status} at an address that does not name this post ({final_url})")
    if status in (404, 410):
        return {"state": "gone", **base, "evidence": f"HTTP {status}"}
    if status != 200:
        return unverified(f"HTTP {status}")

    parser = _PublicPostParser()
    parser.feed(body or "")
    parser.close()
    canonical = parser.canonical
    title = re.sub(r"\s+", " ", parser.title).strip().lower()      # \s covers a no-break space too
    if re.match(r"(linkedin\W+)?(sign in|sign up|log in|login|join linkedin|join now)\b", title) \
            or "authwall" in (body or "")[:4000].lower():
        return unverified("login wall on HTTP 200", canonical=canonical)

    if len(set(parser.canonicals)) > 1:
        return unverified(f"the page has {len(set(parser.canonicals))} different canonical links", canonical=canonical)
    page = _post_ref(canonical)
    if page is None:
        return unverified("the page has no canonical post link" if not canonical
                          else f"the canonical link is not a post link ({canonical})", canonical=canonical)
    if page[2] != slug.lower():
        return unverified(f"canonical belongs to another account ({canonical})", canonical=canonical)
    tied = None
    if not _same_id(wanted, page):
        if page[0] == wanted[0]:
            return unverified(f"the page is about a different post ({canonical})", canonical=canonical)
        ours = {wanted[:2], page[:2]}
        pairs = [{a[:2], b[:2]} for a, b in ((_post_ref(a), _post_ref(b)) for a, b in parser.urn_pairs) if a and b]
        if ours not in pairs or any(pair & ours and pair != ours for pair in pairs):
            return unverified(f"the page does not tie {wanted[0]} {wanted[1]} to its own post ({canonical})",
                              canonical=canonical)
        tied = f"page pairs {wanted[0]} {wanted[1]} with {page[0]} {page[1]}"

    own = [p for p in _jsonld_posts(parser.ld_json) if p["ref"] == page]
    if not own:
        return unverified("no JSON-LD post entry for the canonical link", canonical=canonical)
    authors = [a for p in own for a in p["authors"]]
    stranger = next((a for a in authors if not _is_profile_url(a, slug)), None)
    if stranger is not None or not authors:
        named = stranger or ("an author it gives no link for" if authors else "no author")
        return unverified(f"JSON-LD author is {named}, not in/{slug}", author_url=stranger, canonical=canonical)

    reasons = [f"JSON-LD author {authors[0]}", f"canonical {canonical}"] + ([tied] if tied else [])
    return {"state": "live", **base, "evidence": "; ".join(reasons), "canonical": canonical, "author_url": authors[0]}


# ---------------------------------------------------------------- sign-in (Sid clicks Allow once every ~60 days)

def login(open_browser: bool = True, wait_seconds: int = 300) -> dict:
    """3-legged OAuth on localhost:8080. Needs LINKEDIN_CLIENT_SECRET (1Password 'AI Agents'). Saves the token to the
    Keychain item KEYCHAIN and its expiry to META; returns {'name', 'expires_at'} and never the token."""
    import http.server
    import webbrowser
    secret = os.environ.get("LINKEDIN_CLIENT_SECRET", "").strip()
    if not secret:
        raise LIError("LINKEDIN_CLIENT_SECRET is not set: copy your LinkedIn app's Primary Client Secret "
                      "(linkedin.com/developers > Auth) via `cs connect linkedin` or into your workspace `.env`, then retry")
    client_id = os.environ.get("LINKEDIN_CLIENT_ID", "").strip() or (
        globals()["CLIENT_ID"] if "CLIENT_ID" in globals() else _linkedin_defaults()[0]
    )
    state = secrets.token_urlsafe(16)
    auth = "https://www.linkedin.com/oauth/v2/authorization?" + urllib.parse.urlencode(
        {"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT, "state": state, "scope": SCOPES})
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if urllib.parse.urlsplit(self.path).path == "/callback":
                got.update({k: v[0] for k, v in q.items()})
            ok = got.get("state") == state and "code" in got
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(("Signed in. You can close this tab." if ok else "Sign-in did not finish; check the terminal.").encode())

        def log_message(self, *a):  # quiet
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 8080), Handler)
    srv.timeout = 2
    print(f"Open this link and click Allow (it waits {wait_seconds // 60} min):\n{auth}", flush=True)
    if open_browser:
        webbrowser.open(auth)
    end = time.time() + wait_seconds
    while time.time() < end and "code" not in got and "error" not in got:
        srv.handle_request()
    srv.server_close()
    if got.get("error"):
        raise LIError(f"LinkedIn sign-in refused: {got.get('error')}: {got.get('error_description', '')}")
    if got.get("state") != state or "code" not in got:
        raise LIError("no sign-in came back in time (or the state did not match); nothing was saved")
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": got["code"], "redirect_uri": REDIRECT,
                                   "client_id": client_id, "client_secret": secret}).encode()
    req = urllib.request.Request("https://www.linkedin.com/oauth/v2/accessToken", data=body, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            tok = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise LIError(f"LinkedIn token exchange -> HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from None
    subprocess.run(["security", "add-generic-password", "-U", "-a", os.environ.get("USER", ""), "-s", KEYCHAIN, "-l", KEYCHAIN,
                    "-T", "/usr/bin/security", "-w", tok["access_token"]], check=True, capture_output=True)
    os.environ.pop("LINKEDIN_ACCESS_TOKEN", None)   # check the token just saved, not an older one from the environment
    who = me()
    expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=int(tok.get("expires_in", 5184000)))
    meta = _meta_path()
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps({"name": who["name"], "author": who["author"], "scope": tok.get("scope", SCOPES),
                                "saved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                                "expires_at": expires.isoformat(timespec="seconds")}, indent=1) + "\n")
    return {"name": who["name"], "expires_at": expires.isoformat(timespec="seconds")}


def status() -> dict:
    """Who the token posts as and how many days are left (from the login record). Read only."""
    out: dict = {"configured": configured()}
    meta = _meta_path()
    if meta.exists():
        m = json.loads(meta.read_text())
        exp = datetime.datetime.fromisoformat(m["expires_at"])
        out.update(expires_at=m["expires_at"], days_left=(exp - datetime.datetime.now(datetime.timezone.utc)).days)
    if out["configured"]:
        try:
            out.update(posts_as=me()["name"], ok=True)
        except LIError as e:
            out.update(ok=False, error=str(e)[:300])
    return out


def main(argv: list[str] | None = None) -> int:
    import sys
    args = sys.argv[1:] if argv is None else list(argv)
    cmd = args[:1]
    if cmd == ["login"]:
        print(json.dumps(login()))
    elif cmd == ["status"]:
        print(json.dumps(status()))
    elif cmd == ["me"]:
        print(json.dumps(me()))
    elif cmd == ["check"]:
        if len(args) != 2:
            sys.exit("usage: python3 -m tools.posting.platforms.linkedin.client check <url-or-urn>")
        try:
            print(json.dumps(check_post(args[1]), ensure_ascii=False))
        except LIError as e:
            sys.exit(str(e))
    else:
        sys.exit("usage: python3 -m tools.posting.platforms.linkedin.client login|status|me|check <url-or-urn>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
