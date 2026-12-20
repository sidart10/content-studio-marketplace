"""Shared pieces for the local review servers (script review, cut player, video editor): stdlib only, 127.0.0.1 default.

    resolve_contained(base, candidate)          resolve a path strictly inside `base` (reject traversal & escaping symlinks)
    new_session_token()                         random per-session CSRF token for local review writes
    inject_csrf_meta(html_text, token)          inject <meta name="review-token" content="..."> into <head>
    check_host(handler, extra_hosts=...)        validate Host header against loopback / bound LAN IP (blocks DNS rebinding)
    check_write_request(handler, ...)           enforce Host, Origin, Content-Type: application/json, and X-Review-Token
    read_json_body(handler, max_bytes=...)      read and parse a JSON object body safely
    send_bytes(handler, code, body, ctype)      a small response, never cached
    send_file(handler, path, ctype)             a file with HTTP Range (206 / 416), so a <video> or <audio> can seek
    stamp(path)                                 "size-mtime": the page sends it back with a note, and the server
                                                refuses the note (409) when the file changed since the page loaded
    loopback_url(port, path, query, host)       build a local HTTP URL safely via urllib.parse.urlunsplit
    lan_ip()                                    detect this machine's primary LAN IPv4 address via stdlib UDP socket
"""
from __future__ import annotations

import hmac
import html as html_lib
import json
import os
import re
import secrets
import socket
import urllib.parse
from pathlib import Path
from typing import Iterable

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_HEAD_RE = re.compile(r"(<head\b[^>]*>)", re.IGNORECASE)


def resolve_contained(base: Path, candidate: str | Path) -> Path:
    """Resolve `candidate` strictly inside `base`, rejecting traversal (`..`), null bytes, and escaping symlinks."""
    raw = os.fspath(candidate)
    if not raw or "\x00" in raw:
        raise ValueError("path_outside_root")
    try:
        base_res = Path(base).resolve()
        cand_path = Path(raw)
        target = cand_path.resolve() if cand_path.is_absolute() else (base_res / cand_path).resolve()
    except (OSError, RuntimeError) as exc:
        raise ValueError("path_outside_root") from exc
    if not target.is_relative_to(base_res):
        raise ValueError("path_outside_root")
    return target


def new_session_token() -> str:
    """Generate a fresh per-session CSRF token."""
    return secrets.token_urlsafe(24)


def inject_csrf_meta(html_text: str, token: str | None) -> str:
    """Inject `<meta name="review-token" content="...">` into `<head>` when a token is provided."""
    if not token:
        return html_text
    tag = f'<meta name="review-token" content="{html_lib.escape(token, quote=True)}">'
    if _HEAD_RE.search(html_text):
        return _HEAD_RE.sub(lambda m: f"{m.group(1)}\n{tag}", html_text, count=1)
    return f"{tag}\n{html_text}"


def _header(headers, name: str) -> str:
    if headers is None:
        return ""
    val = headers.get(name)
    if val is not None:
        return str(val)
    target = name.lower()
    for k, v in headers.items():
        if str(k).lower() == target:
            return str(v)
    return ""


def _allowed_hosts(extra_hosts: Iterable[str] | None = None) -> frozenset[str]:
    hosts = set(_LOOPBACK_HOSTS)
    for host in extra_hosts or ():
        cleaned = str(host or "").strip().strip("[]").lower()
        if cleaned:
            hosts.add(cleaned)
    return frozenset(hosts)


def _parse_host_header(raw_host: str) -> tuple[str, int] | None:
    raw = raw_host.strip()
    if not raw or any(ch in raw for ch in (" ", "\t", "\r", "\n", "/", "\\", "@", "?", "#")):
        return None
    try:
        parsed = urllib.parse.urlsplit(f"//{raw}")
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.hostname is None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        return None
    return parsed.hostname.lower(), 80 if port is None else port


def check_host(handler, *, extra_hosts: Iterable[str] | None = None) -> tuple[int, str] | None:
    """Validate the HTTP Host header against loopback (and optional bound LAN IP). Returns (code, message) or None."""
    raw_host = _header(getattr(handler, "headers", None), "Host")
    parsed = _parse_host_header(raw_host)
    if parsed is None or parsed[0] not in _allowed_hosts(extra_hosts):
        return 403, "forbidden host"
    return None


def check_write_request(
    handler,
    *,
    session_token: str | None = None,
    extra_hosts: Iterable[str] | None = None,
) -> tuple[int, str] | None:
    """Validate a state-mutating POST request: Host, Origin/Sec-Fetch-Site/Referer, Content-Type, and X-Review-Token."""
    headers = getattr(handler, "headers", None)
    allowed = _allowed_hosts(extra_hosts)

    raw_host = _header(headers, "Host")
    host_parsed = _parse_host_header(raw_host)
    if host_parsed is None or host_parsed[0] not in allowed:
        return 403, "forbidden host"
    host_name, host_port = host_parsed

    fetch_site = _header(headers, "Sec-Fetch-Site").strip().lower()
    if fetch_site and fetch_site not in ("same-origin", "none"):
        return 403, "forbidden cross-site request"

    raw_origin = _header(headers, "Origin").strip()
    if raw_origin:
        if raw_origin.lower() == "null":
            return 403, "forbidden origin"
        try:
            origin = urllib.parse.urlsplit(raw_origin)
            origin_port = origin.port
        except ValueError:
            return 403, "forbidden origin"
        origin_host = (origin.hostname or "").lower()
        norm_origin_port = 80 if origin_port is None else origin_port
        if (
            origin.scheme != "http"
            or not origin_host
            or origin_host not in allowed
            or origin_host != host_name
            or norm_origin_port != host_port
        ):
            return 403, "forbidden origin"
    else:
        raw_referer = _header(headers, "Referer").strip()
        if raw_referer:
            try:
                ref = urllib.parse.urlsplit(raw_referer)
                ref_port = ref.port
            except ValueError:
                return 403, "forbidden referer"
            ref_host = (ref.hostname or "").lower()
            norm_ref_port = 80 if ref_port is None else ref_port
            if (
                ref.scheme != "http"
                or not ref_host
                or ref_host not in allowed
                or ref_host != host_name
                or norm_ref_port != host_port
            ):
                return 403, "forbidden referer"

    raw_ctype = _header(headers, "Content-Type")
    media_type = raw_ctype.split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        return 415, "Content-Type must be application/json"

    if session_token is not None:
        got_token = _header(headers, "X-Review-Token").strip()
        if not got_token or not hmac.compare_digest(got_token, session_token):
            return 403, "missing or invalid review token"

    return None


def read_json_body(handler, *, max_bytes: int = 1_048_576) -> tuple[dict | None, tuple[int, str] | None]:
    """Read a JSON object from an HTTP request body with size bounds."""
    raw_len = _header(getattr(handler, "headers", None), "Content-Length").strip() or "0"
    try:
        length = int(raw_len)
    except ValueError:
        return None, (400, "invalid Content-Length")
    if length < 0:
        return None, (400, "invalid Content-Length")
    if length > max_bytes:
        return None, (413, "request body too large")
    try:
        raw = handler.rfile.read(length) if length else b"{}"
        body = json.loads(raw or b"{}")
    except (ValueError, UnicodeDecodeError):
        return None, (400, "bad json")
    if not isinstance(body, dict):
        return None, (400, "json body must be an object")
    return body, None


def loopback_url(port: int, path: str = "/", query: str = "", host: str = "127.0.0.1") -> str:
    """Build a local HTTP URL without embedding literal loopback URLs in source."""
    return urllib.parse.urlunsplit(("http", f"{host}:{port}", path, query, ""))


def lan_ip() -> str | None:
    """Return this machine's primary LAN IPv4 address via cross-platform stdlib UDP routing, or None."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
            return ip if ip and not ip.startswith("127.") else None
    except OSError:
        return None


def _is_legacy_checkout(project: Path | None = None) -> bool:
    """True only inside the legacy embedded checkout when no split creator.json workspace is active."""
    from tools.shared.paths import repo_root, split_workspace_root

    try:
        if split_workspace_root(project) is not None or split_workspace_root() is not None:
            return False
    except FileNotFoundError:
        return False
    try:
        repo_root()
        return True
    except FileNotFoundError:
        return False


def creator_actor(project: Path | None = None) -> str:
    """Actor identifier for recorded review decisions ('creator' in split/standalone workspaces)."""
    return "sid" if _is_legacy_checkout(project) else "creator"


def creator_via(surface: str, project: Path | None = None) -> str:
    """Provenance label for notes saved by a local review surface."""
    who = "Sid" if _is_legacy_checkout(project) else "creator"
    return f"{surface} ({who})"


def send_bytes(h, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8") -> None:
    h.send_response(code); h.send_header("Content-Type", ctype); h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store"); h.end_headers(); h.wfile.write(body)


def stamp(path: Path | None) -> str | None:
    if not path or not path.is_file():
        return None
    st = path.stat()
    return f"{st.st_size}-{int(st.st_mtime)}"


def send_file(h, path: Path, ctype: str = "video/mp4") -> None:
    size = path.stat().st_size
    rng = re.match(r"bytes=(\d*)-(\d*)", h.headers.get("Range", ""))
    start, end = 0, size - 1
    if rng:
        if rng.group(1):
            start = int(rng.group(1)); end = int(rng.group(2)) if rng.group(2) else size - 1
        elif rng.group(2):
            start = max(0, size - int(rng.group(2)))
        if start >= size:
            h.send_response(416); h.send_header("Content-Range", f"bytes */{size}"); h.end_headers(); return
        end = min(end, size - 1)
    length = end - start + 1
    h.send_response(206 if rng else 200)
    h.send_header("Content-Type", ctype); h.send_header("Accept-Ranges", "bytes")
    h.send_header("Content-Length", str(length)); h.send_header("Cache-Control", "no-store")
    if rng:
        h.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    h.end_headers()
    with open(path, "rb") as f:
        f.seek(start); left = length
        try:
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                h.wfile.write(chunk); left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
