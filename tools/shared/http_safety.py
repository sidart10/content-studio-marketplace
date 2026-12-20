"""Stdlib HTTPS safety, origin validation, safe redirects, and secret redaction helpers.

Scoped to social publishing, analytics, OAuth, and companion-service HTTP calls.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import mimetypes
import os
import re
import secrets
from typing import Any, Mapping, Sequence
import urllib.error
import urllib.parse
import urllib.request

from tools.shared.creator_context import ConfigError

TRUSTED_PROVIDER_ORIGINS: dict[str, tuple[str, ...]] = {
    "openai": ("https://api.openai.com",),
    "elevenlabs": ("https://api.elevenlabs.io",),
    "gemini": ("https://generativelanguage.googleapis.com",),
    "heygen": ("https://api.heygen.com",),
    "freesound": ("https://freesound.org",),
    "fal": ("https://api.fal.ai",),
    "fal_api": ("https://api.fal.ai",),
    "github": ("https://api.github.com",),
    "oauth2": ("https://oauth2.googleapis.com",),
    "youtube": ("https://www.googleapis.com", "https://youtubeanalytics.googleapis.com"),
    "youtube_upload": ("https://www.googleapis.com",),
    "youtube_analytics": ("https://youtubeanalytics.googleapis.com",),
    "instagram": ("https://graph.instagram.com", "https://graph.facebook.com", "https://rupload.facebook.com"),
    "instagram_rupload": ("https://rupload.facebook.com",),
    "linkedin": ("https://api.linkedin.com",),
    "x": ("https://api.x.com",),
    "tiktok": ("https://open.tiktokapis.com",),
}

SENSITIVE_HEADERS: frozenset[str] = frozenset({
    "authorization",
    "x-api-key",
    "xi-api-key",
    "x-goog-api-key",
    "cf-access-client-secret",
    "cf-access-client-id",
    "cookie",
})

LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})

# Token redaction patterns assembled without embedding literal secret-like prefixes in source.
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


class HttpSafetyError(ConfigError):
    """Structured HTTP or URL-safety error that never leaks credential values."""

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

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"ok": False, "error": self.code, "field": self.field}
        if self.hint:
            payload["hint"] = self.hint
        if self.status_code is not None:
            payload["status_code"] = self.status_code
        return payload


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


def strip_url_query(url: str) -> str:
    """Return `scheme://netloc/path` with query string, fragment, and embedded userinfo stripped."""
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
        port_part = f":{port}" if port is not None else ""
        netloc = f"{host}{port_part}"
    return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))


def redact_text(text: str, secret_values: Sequence[str] = ()) -> str:
    """Scrub explicit secret values (raw + URL-encoded) and common token patterns from text."""
    if not text:
        return text
    cleaned = str(text)
    variants: set[str] = set()
    for secret in secret_values:
        if not secret or not isinstance(secret, str):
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


def origin_tuple(url: str) -> tuple[str, str, int]:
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


def host_matches_suffix(host: str, suffix: str) -> bool:
    h = host.lower().rstrip(".")
    s = suffix.lower().strip().rstrip(".")
    if not h or not s:
        return False
    if s.startswith("."):
        return h.endswith(s) and len(h) > len(s)
    return h == s or h.endswith("." + s)


def validate_https_url(
    url: str,
    *,
    field: str = "url",
    allowed_host_suffixes: tuple[str, ...] | None = None,
) -> str:
    """Validate that `url` is a clean `https://` URL without embedded credentials."""
    if not isinstance(url, str) or not url.strip():
        raise HttpSafetyError("invalid_url", field, hint=f"{field} must be a non-empty https:// URL.")
    cleaned = url.strip()
    if any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise HttpSafetyError("invalid_url", field, hint=f"{field} contains invalid whitespace or control characters.")
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme.lower() != "https":
        raise HttpSafetyError(
            "invalid_url",
            field,
            hint=f"{field} must use https:// (got {parsed.scheme or 'missing scheme'}).",
        )
    if parsed.username is not None or parsed.password is not None:
        raise HttpSafetyError("invalid_url", field, hint=f"{field} must not contain embedded URL credentials.")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise HttpSafetyError("invalid_url", field, hint=f"{field} must include a valid hostname.")
    try:
        _ = parsed.port
    except ValueError:
        raise HttpSafetyError("invalid_url", field, hint=f"{field} contains an invalid port.") from None
    if allowed_host_suffixes is not None:
        if not any(host_matches_suffix(host, suffix) for suffix in allowed_host_suffixes):
            raise HttpSafetyError(
                "untrusted_url",
                field,
                hint=f"{field} host '{host}' is not in the allowed host list.",
            )
    return cleaned


def validate_companion_https_url(url: str, field_name: str) -> str:
    """Allow https:// companion endpoints (or loopback http:// for local testing)."""
    cleaned = url.strip().rstrip("/")
    parsed = urllib.parse.urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if not host or parsed.username or parsed.password:
        raise HttpSafetyError(
            "insecure_companion_url",
            field_name,
            hint=f"{field_name} must be a valid https:// URL.",
        )
    if scheme == "https" or (scheme == "http" and host in LOOPBACK_HOSTS):
        return cleaned
    raise HttpSafetyError(
        "insecure_companion_url",
        field_name,
        hint=f"Refusing to send credentials over plaintext {scheme or 'non-https'}:// to {host!r}; use https://.",
    )


def validate_trusted_upload_url(
    url: str,
    *,
    field: str = "upload_url",
    allowed_host_suffixes: tuple[str, ...] | None = None,
    allowed_base_url: str | None = None,
) -> str:
    """Validate an upload URL (https:// on trusted hosts, or exact allowed_base_url origin)."""
    if not isinstance(url, str) or not url.strip():
        raise HttpSafetyError("invalid_url", field, hint=f"{field} must be a non-empty https:// URL.")
    cleaned = url.strip()
    if any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise HttpSafetyError("invalid_url", field, hint=f"{field} contains invalid whitespace or control characters.")
    parsed = urllib.parse.urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").strip().lower()
    if not host or parsed.username is not None or parsed.password is not None:
        raise HttpSafetyError("invalid_url", field, hint=f"{field} must be a valid URL without embedded credentials.")
    try:
        _ = parsed.port
    except ValueError:
        raise HttpSafetyError("invalid_url", field, hint=f"{field} contains an invalid port.") from None
    if allowed_base_url and allowed_base_url.strip():
        base_parsed = urllib.parse.urlsplit(allowed_base_url.strip())
        if origin_tuple(cleaned) == origin_tuple(allowed_base_url):
            if scheme == "https" or (
                scheme == "http" and host in LOOPBACK_HOSTS and base_parsed.scheme.lower() == "http"
            ):
                return cleaned
    if scheme != "https":
        raise HttpSafetyError(
            "insecure_http_with_credentials",
            field,
            hint=f"Refusing to upload over plaintext {scheme or 'non-https'}:// URL for {field}.",
        )
    if allowed_host_suffixes is not None:
        if not any(host_matches_suffix(host, suffix) for suffix in allowed_host_suffixes):
            raise HttpSafetyError(
                "untrusted_upload_url",
                field,
                hint=f"{field} host '{host}' is not in the trusted upload host list.",
            )
    return cleaned


def resolve_trusted_base_url(
    service: str,
    default: str,
    *,
    base_urls: Mapping[str, str] | None = None,
    allow_process_env: bool = True,
) -> str:
    """Resolve an API base URL, validating any process-env override against TRUSTED_PROVIDER_ORIGINS."""
    raw_key = service.lower()
    norm_key = raw_key.replace("-", "_")
    if base_urls:
        if base_urls.get(raw_key):
            return base_urls[raw_key].rstrip("/")
        if base_urls.get(norm_key):
            return base_urls[norm_key].rstrip("/")
    if allow_process_env:
        env_var = f"CS_BASE_URL_{service.upper().replace('-', '_')}"
        override = os.environ.get(env_var)
        if override and override.strip():
            candidate = override.strip()
            try:
                validate_https_url(candidate, field=env_var)
            except HttpSafetyError:
                raise HttpSafetyError(
                    "untrusted_provider_origin",
                    env_var,
                    hint=f"{env_var} must be an https:// origin in TRUSTED_PROVIDER_ORIGINS for '{service}'.",
                ) from None
            parsed_cand = urllib.parse.urlsplit(candidate)
            if parsed_cand.query or parsed_cand.fragment:
                raise HttpSafetyError(
                    "untrusted_provider_origin",
                    env_var,
                    hint=f"{env_var} must not contain query parameters or fragments.",
                )
            trusted = TRUSTED_PROVIDER_ORIGINS.get(norm_key) or TRUSTED_PROVIDER_ORIGINS.get(raw_key) or ()
            if origin_tuple(candidate) not in {origin_tuple(origin) for origin in trusted}:
                raise HttpSafetyError(
                    "untrusted_provider_origin",
                    env_var,
                    hint=f"{env_var} points to an untrusted origin for provider '{service}'.",
                )
            return candidate.rstrip("/")
    return default.rstrip("/")


def encode_multipart(
    fields: Mapping[str, str],
    files: Mapping[str, tuple[str, bytes, str | None]],
) -> tuple[bytes, str]:
    """Encode multipart/form-data payload using pure stdlib."""
    boundary = f"----ContentStudio{secrets.token_hex(12)}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        chunks.append(str(value).encode("utf-8"))
        chunks.append(b"\r\n")
    for name, (filename, content, ctype) in files.items():
        mime = ctype or mimetypes.guess_type(filename)[0] or "application/octet-stream"
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'.encode("utf-8")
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
        for match in re.finditer(r'oauth_(?:token|signature)="([^"]+)"', val):
            if len(match.group(1)) >= 4:
                values.append(match.group(1))
    return values


def _has_sensitive_headers(headers: Mapping[str, str]) -> bool:
    return any(k.lower() in SENSITIVE_HEADERS and bool(str(v).strip()) for k, v in headers.items())


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block cross-origin and scheme-downgrading redirects when sensitive credentials are present."""

    def __init__(self, *, has_sensitive: bool = False) -> None:
        self._has_sensitive = has_sensitive

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        parsed_target = urllib.parse.urlsplit(target)
        req_headers = dict(req.header_items())
        is_sensitive = self._has_sensitive or _has_sensitive_headers(req_headers)

        if parsed_target.scheme.lower() not in ("http", "https") or not parsed_target.hostname:
            try:
                fp.close()
            except Exception:
                pass
            raise HttpSafetyError(
                "cross_origin_auth_redirect_blocked" if is_sensitive else "invalid_redirect",
                "http",
                hint="Refused redirect to an invalid or unsupported URL scheme.",
                status_code=int(code),
            )

        if is_sensitive and origin_tuple(target) != origin_tuple(req.full_url):
            try:
                fp.close()
            except Exception:
                pass
            raise HttpSafetyError(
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
    form_body: Mapping[str, str] | None = None,
    data: bytes | None = None,
    timeout: float = 60.0,
    allow_insecure_http: bool = False,
    sensitive_request: bool = False,
) -> HttpResponse:
    """Perform an HTTP request via stdlib urllib with safe redirects and redacted errors."""
    req_headers = {"User-Agent": "content-studio-cli/0.1"}
    if headers:
        req_headers.update(headers)

    safe_url = strip_url_query(url)
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme not in ("http", "https") or not host:
        raise HttpSafetyError(
            "invalid_url",
            safe_url or "url",
            hint="URL must use http:// or https:// with a valid hostname.",
        )

    has_sensitive = sensitive_request or _has_sensitive_headers(req_headers)
    if has_sensitive and scheme != "https" and not allow_insecure_http and host not in LOOPBACK_HOSTS:
        raise HttpSafetyError(
            "insecure_http_with_credentials",
            safe_url,
            hint="Refusing to send sensitive headers over plaintext http://. Use https://.",
        )

    payload: bytes | None = data
    if json_body is not None:
        payload = json.dumps(json_body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    elif form_body is not None:
        payload = urllib.parse.urlencode(form_body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")

    header_secrets = _extract_header_secrets(req_headers)
    if form_body:
        for k, v in form_body.items():
            if any(tok in k.lower() for tok in ("secret", "token", "password", "key")):
                if v and len(str(v).strip()) >= 4:
                    header_secrets.append(str(v).strip())

    req = urllib.request.Request(url, data=payload, headers=req_headers, method=method.upper())
    opener = urllib.request.build_opener(_SafeRedirectHandler(has_sensitive=has_sensitive))
    try:
        with opener.open(req, timeout=timeout) as resp:
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return HttpResponse(status=int(resp.status), headers=resp_headers, body=resp.read())
    except HttpSafetyError:
        raise
    except urllib.error.HTTPError as err:
        raw = err.read() if err.fp else b""
        err.close()
        snippet = redact_text(raw.decode("utf-8", errors="replace").strip()[:300], header_secrets)
        raise HttpSafetyError(
            "http_error",
            safe_url,
            hint=f"HTTP {err.code} from {safe_url}: {snippet}" if snippet else f"HTTP {err.code} from {safe_url}",
            status_code=int(err.code),
        ) from None
    except urllib.error.URLError as err:
        reason = redact_text(str(err.reason), header_secrets)
        raise HttpSafetyError("network_error", safe_url, hint=reason) from None
