"""Shared stdlib HTTPS helpers for direct provider adapters (no third-party SDKs)."""
from __future__ import annotations

from dataclasses import dataclass
import json
import mimetypes
from pathlib import Path
import re
import secrets
from typing import Any, Mapping, Sequence
import urllib.error
import urllib.parse
import urllib.request

from tools.shared.creator_context import ConfigError

SENSITIVE_HEADERS: frozenset[str] = frozenset({
    "authorization",
    "x-api-key",
    "xi-api-key",
    "x-goog-api-key",
    "cookie",
})

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})

_FALLBACK_MIME: dict[str, str] = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

_REDACT_AUTH_SCHEME_RE = re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{4,}")
_REDACT_TOKEN_PREFIX_RE = re.compile(
    r"\b(?:"
    + "sk" + r"-(?:proj-)?[A-Za-z0-9_-]{8,}|"
    + "gh" + r"[pousr]_[A-Za-z0-9]{8,}|"
    + "xox" + r"[baprs]-[A-Za-z0-9-]{6,}|"
    + "AKIA" + r"[0-9A-Z]{16}"
    + r")\b"
)
_REDACT_PARAM_RE = re.compile(
    r"(?i)\b("
    r"X-Amz-Signature|X-Amz-Security-Token|X-Amz-Credential|"
    r"access_token|refresh_token|client_secret|api_key|token|key|sig|signature"
    r")=([^&\s\"'<>]+)"
)


class AdapterError(ConfigError):
    """Structured adapter error that never leaks secrets."""

    def __init__(
        self,
        code: str,
        field_name: str,
        *,
        hint: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(code, field_name)
        self.hint = hint
        self.status_code = status_code

    def __str__(self) -> str:
        base = super().__str__()
        return f"{base}: {self.hint}" if self.hint else base


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        if not self.body:
            return {}
        return json.loads(self.body.decode("utf-8"))


def guess_mime(path: Path, default: str = "application/octet-stream") -> str:
    ext = path.suffix.lower()
    if ext in _FALLBACK_MIME:
        return _FALLBACK_MIME[ext]
    return mimetypes.guess_type(path.name)[0] or default


def strip_url_query(url: str) -> str:
    """Return scheme://netloc/path without query string, fragment, or userinfo."""
    if not isinstance(url, str) or not url:
        return ""
    parsed = urllib.parse.urlsplit(url)
    if not parsed.scheme and not parsed.netloc:
        return url.split("?", 1)[0].split("#", 1)[0]
    netloc = parsed.netloc
    if parsed.username is not None or parsed.password is not None:
        host = parsed.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        try:
            port = parsed.port
        except ValueError:
            port = None
        netloc = f"{host}:{port}" if port is not None else host
    return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))


def redact_text(text: str, secret_values: Sequence[str] = ()) -> str:
    if not text:
        return text
    cleaned = str(text)
    variants: set[str] = set()
    for secret in secret_values:
        if not isinstance(secret, str):
            continue
        trimmed = secret.strip()
        if len(trimmed) < 4:
            continue
        variants.add(trimmed)
        variants.add(urllib.parse.quote(trimmed, safe=""))
        variants.add(urllib.parse.quote_plus(trimmed))
    for item in sorted(variants, key=len, reverse=True):
        if item in cleaned:
            cleaned = cleaned.replace(item, "[REDACTED]")
    cleaned = _REDACT_AUTH_SCHEME_RE.sub(r"\1 [REDACTED]", cleaned)
    cleaned = _REDACT_TOKEN_PREFIX_RE.sub("[REDACTED]", cleaned)
    cleaned = _REDACT_PARAM_RE.sub(r"\1=[REDACTED]", cleaned)
    return cleaned


def _origin_tuple(url: str) -> tuple[str, str, int]:
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    try:
        port = parsed.port
    except ValueError:
        port = None
    if port is None:
        port = 443 if scheme == "https" else (80 if scheme == "http" else 0)
    return (scheme, host, port)


def same_origin(url_a: str, url_b: str) -> bool:
    return _origin_tuple(url_a) == _origin_tuple(url_b)


def resolve_url(base: str, candidate: str) -> str:
    if candidate.startswith(("http://", "https://")):
        return candidate
    if candidate.startswith("/"):
        return f"{base.rstrip('/')}{candidate}"
    return f"{base.rstrip('/')}/{candidate}"


def validate_base_url(url: str | None, *, default: str, field: str = "base_url") -> str:
    """Validate an explicit API base URL (https:// required, or loopback http:// for local tests)."""
    cleaned = (url or default).strip()
    if not cleaned or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise AdapterError("invalid_url", field, hint=f"{field} must be a clean https:// URL.")
    parsed = urllib.parse.urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").strip().lower()
    if not host or parsed.username is not None or parsed.password is not None:
        raise AdapterError("invalid_url", field, hint=f"{field} must have a valid host and no embedded credentials.")
    if parsed.query or parsed.fragment:
        raise AdapterError("invalid_url", field, hint=f"{field} must not include query parameters or fragments.")
    if scheme != "https" and not (scheme == "http" and host in _LOOPBACK_HOSTS):
        raise AdapterError("insecure_base_url", field, hint=f"{field} must use https:// (got {strip_url_query(cleaned)}).")
    return cleaned.rstrip("/")


def validate_media_url(url: str, *, base: str, field: str = "url") -> str:
    """Validate a returned upload/download URL (https:// required unless same-origin loopback test base)."""
    cleaned = url.strip()
    if not cleaned or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise AdapterError("invalid_url", field, hint=f"{field} must be a clean https:// URL.")
    parsed = urllib.parse.urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").strip().lower()
    if not host or parsed.username is not None or parsed.password is not None:
        raise AdapterError("invalid_url", field, hint=f"{field} must have a valid host and no embedded credentials.")
    base_host = (urllib.parse.urlsplit(base).hostname or "").strip().lower()
    if scheme == "https" or (scheme == "http" and base_host in _LOOPBACK_HOSTS and same_origin(cleaned, base)):
        return cleaned
    raise AdapterError("insecure_url", field, hint=f"Refusing non-HTTPS {field}: {strip_url_query(cleaned)}.")


def _sanitize_header_param(value: str) -> str:
    return value.replace("\r", "").replace("\n", "").replace('"', "_")


def encode_multipart(
    fields: Mapping[str, str],
    files: Sequence[tuple[str, str, bytes, str | None]],
) -> tuple[bytes, str]:
    """Encode multipart/form-data payload using pure stdlib."""
    boundary = f"----ContentStudio{secrets.token_hex(12)}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        safe_name = _sanitize_header_param(name)
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{safe_name}"\r\n\r\n'.encode("utf-8"))
        chunks.append(str(value).encode("utf-8"))
        chunks.append(b"\r\n")
    for name, filename, content, ctype in files:
        safe_name = _sanitize_header_param(name)
        safe_file = _sanitize_header_param(filename)
        mime = ctype or mimetypes.guess_type(filename)[0] or "application/octet-stream"
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{safe_name}"; filename="{safe_file}"\r\n'.encode("utf-8")
        )
        chunks.append(f"Content-Type: {mime}\r\n\r\n".encode("utf-8"))
        chunks.append(content)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _extract_header_secrets(headers: Mapping[str, str]) -> list[str]:
    values: list[str] = []
    for key, raw_val in headers.items():
        if key.lower() not in SENSITIVE_HEADERS or not raw_val:
            continue
        val = str(raw_val).strip()
        if not val:
            continue
        values.append(val)
        parts = val.split(None, 1)
        if len(parts) == 2 and len(parts[1].strip()) >= 4:
            values.append(parts[1].strip())
    return values


def _has_sensitive_headers(headers: Mapping[str, str]) -> bool:
    return any(k.lower() in SENSITIVE_HEADERS and bool(str(v).strip()) for k, v in headers.items())


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block cross-origin and scheme-downgrading redirects when credentials are present."""

    def __init__(self, *, has_sensitive: bool = False) -> None:
        self._has_sensitive = has_sensitive

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        parsed_target = urllib.parse.urlsplit(target)
        is_sensitive = self._has_sensitive or _has_sensitive_headers(dict(req.header_items()))

        if parsed_target.scheme.lower() not in ("http", "https") or not parsed_target.hostname:
            try:
                fp.close()
            except Exception:
                pass
            raise AdapterError(
                "cross_origin_auth_redirect_blocked" if is_sensitive else "invalid_redirect",
                "http",
                hint="Refused redirect to an invalid URL scheme.",
                status_code=int(code),
            )

        if is_sensitive and _origin_tuple(target) != _origin_tuple(req.full_url):
            try:
                fp.close()
            except Exception:
                pass
            raise AdapterError(
                "cross_origin_auth_redirect_blocked",
                "http",
                hint="Refused cross-origin or scheme-downgrading redirect on an authenticated request.",
                status_code=int(code),
            )

        return super().redirect_request(req, fp, code, msg, headers, newurl)


def http_request(
    method: str,
    url: str,
    *,
    headers: Mapping[str, str] | None = None,
    json_body: Any = None,
    data: bytes | None = None,
    timeout: float = 60.0,
) -> HttpResponse:
    """Execute a stdlib HTTP request with safe redirects and secret-redacted errors."""
    req_headers = {"User-Agent": "content-studio/generation"}
    if headers:
        req_headers.update(headers)

    safe_url = strip_url_query(url)
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme not in ("http", "https") or not host:
        raise AdapterError("invalid_url", safe_url or "url", hint="URL must use http:// or https:// with a host.")

    has_sensitive = _has_sensitive_headers(req_headers)
    if has_sensitive and scheme != "https" and host not in _LOOPBACK_HOSTS:
        raise AdapterError(
            "insecure_http_with_credentials",
            safe_url,
            hint="Refusing to send sensitive headers over plaintext http://. Use https://.",
        )

    payload = data
    if json_body is not None:
        payload = json.dumps(json_body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")

    header_secrets = _extract_header_secrets(req_headers)
    req = urllib.request.Request(url, data=payload, headers=req_headers, method=method.upper())
    opener = urllib.request.build_opener(_SafeRedirectHandler(has_sensitive=has_sensitive))
    try:
        with opener.open(req, timeout=timeout) as resp:
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return HttpResponse(status=int(resp.status), headers=resp_headers, body=resp.read())
    except AdapterError:
        raise
    except urllib.error.HTTPError as err:
        raw = err.read() if err.fp else b""
        snippet = redact_text(raw.decode("utf-8", errors="replace").strip()[:300], header_secrets)
        raise AdapterError(
            "http_error",
            safe_url,
            hint=f"HTTP {err.code} from {safe_url}: {snippet}" if snippet else f"HTTP {err.code} from {safe_url}",
            status_code=int(err.code),
        ) from None
    except urllib.error.URLError as err:
        raise AdapterError(
            "network_error",
            safe_url,
            hint=redact_text(str(err.reason), header_secrets),
        ) from None
