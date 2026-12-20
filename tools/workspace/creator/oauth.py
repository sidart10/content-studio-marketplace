"""Local OAuth 2.0 loopback callback helper for BYO platform credentials.

Reads client credentials from the selected credential backend, launches the
provider's authorization URL with PKCE + CSRF state, listens on 127.0.0.1 for
the redirect code, exchanges it for tokens, and stores the tokens directly into
the backend without printing any token values.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import secrets
import threading
from typing import Any, Callable
import urllib.parse
import webbrowser

from tools.shared.creator_context import ConfigError
from tools.workspace.creator.credentials import CredentialBackend
from tools.shared.http_safety import HttpSafetyError, http_request


@dataclass(frozen=True)
class OAuthProviderConfig:
    platform: str
    authorize_url: str
    token_url: str
    scopes: tuple[str, ...]
    client_id_key: str
    client_secret_key: str
    refresh_token_key: str | None
    access_token_key: str | None
    extra_authorize_params: tuple[tuple[str, str], ...] = ()
    client_id_param: str = "client_id"
    client_secret_required: bool = True
    token_basic_auth: bool = False
    scope_separator: str = " "
    use_pkce: bool = True
    default_port: int = 0


OAUTH_PROVIDERS: dict[str, OAuthProviderConfig] = {
    "youtube": OAuthProviderConfig(
        platform="youtube",
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        scopes=(
            "https://www.googleapis.com/auth/youtube.readonly",
            "https://www.googleapis.com/auth/yt-analytics.readonly",
            "https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube.force-ssl",
        ),
        client_id_key="YOUTUBE_CLIENT_ID",
        client_secret_key="YOUTUBE_CLIENT_SECRET",
        refresh_token_key="YOUTUBE_REFRESH_TOKEN",
        access_token_key=None,
        extra_authorize_params=(("access_type", "offline"), ("prompt", "consent")),
    ),
    "linkedin": OAuthProviderConfig(
        platform="linkedin",
        authorize_url="https://www.linkedin.com/oauth/v2/authorization",
        token_url="https://www.linkedin.com/oauth/v2/accessToken",
        scopes=("openid", "profile", "w_member_social"),
        client_id_key="LINKEDIN_CLIENT_ID",
        client_secret_key="LINKEDIN_CLIENT_SECRET",
        refresh_token_key=None,
        access_token_key="LINKEDIN_ACCESS_TOKEN",
        use_pkce=False,
        default_port=8080,
    ),
    "tiktok": OAuthProviderConfig(
        platform="tiktok",
        authorize_url="https://www.tiktok.com/v2/auth/authorize/",
        token_url="https://open.tiktokapis.com/v2/oauth/token/",
        scopes=("user.info.basic", "video.list", "video.upload"),
        client_id_key="TIKTOK_CLIENT_KEY",
        client_secret_key="TIKTOK_CLIENT_SECRET",
        refresh_token_key="TIKTOK_REFRESH_TOKEN",
        access_token_key="TIKTOK_ACCESS_TOKEN",
        client_id_param="client_key",
        scope_separator=",",
        default_port=8899,
    ),
    "x": OAuthProviderConfig(
        platform="x",
        authorize_url="https://x.com/i/oauth2/authorize",
        token_url="https://api.x.com/2/oauth2/token",
        scopes=("tweet.read", "tweet.write", "users.read", "offline.access", "media.write"),
        client_id_key="X_CLIENT_ID",
        client_secret_key="X_CLIENT_SECRET",
        refresh_token_key="X_REFRESH_TOKEN",
        access_token_key="X_ACCESS_TOKEN",
        client_secret_required=False,
        token_basic_auth=True,
        default_port=8765,
    ),
}


def make_pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_authorize_url(
    cfg: OAuthProviderConfig,
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    code_challenge: str | None = None,
    scopes: tuple[str, ...] | None = None,
) -> str:
    params: list[tuple[str, str]] = [
        (cfg.client_id_param, client_id),
        ("redirect_uri", redirect_uri),
        ("response_type", "code"),
        ("scope", cfg.scope_separator.join(scopes or cfg.scopes)),
        ("state", state),
    ]
    if cfg.use_pkce and code_challenge:
        params.extend((
            ("code_challenge", code_challenge),
            ("code_challenge_method", "S256"),
        ))
    params.extend(cfg.extra_authorize_params)
    return f"{cfg.authorize_url}?{urllib.parse.urlencode(params)}"


def default_token_exchanger(
    token_url: str,
    payload: dict[str, str],
    *,
    use_basic_auth: bool = False,
) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    body_payload = dict(payload)
    should_basic = use_basic_auth or token_url.startswith("https://api.x.com/")
    if should_basic and body_payload.get("client_id") and body_payload.get("client_secret"):
        raw_basic = f"{body_payload['client_id']}:{body_payload.pop('client_secret')}".encode("utf-8")
        headers["Authorization"] = "Basic " + base64.b64encode(raw_basic).decode("ascii")
    try:
        resp = http_request(
            "POST",
            token_url,
            headers=headers,
            form_body=body_payload,
            timeout=30.0,
            sensitive_request=True,
        )
        return resp.json()
    except HttpSafetyError as exc:
        if exc.code == "http_error" and exc.status_code is not None:
            raise ConfigError(f"oauth_exchange_http_{exc.status_code}", "oauth") from None
        if exc.code in ("cross_origin_auth_redirect_blocked", "insecure_http_with_credentials"):
            raise
        raise ConfigError("oauth_exchange_failed", "oauth") from None
    except (OSError, ValueError):
        raise ConfigError("oauth_exchange_failed", "oauth") from None


def refresh_oauth_token(
    platform: str,
    backend: CredentialBackend,
    *,
    token_exchanger: Callable[[str, dict[str, str]], dict[str, Any]] | None = None,
    token_url: str | None = None,
    previous_access_token: str | None = None,
) -> dict[str, Any]:
    """Exchange a stored refresh token for a fresh access token and persist rotated tokens atomically."""
    if platform not in OAUTH_PROVIDERS:
        raise ConfigError("unsupported_oauth_platform", "platform")
    cfg = OAUTH_PROVIDERS[platform]
    if not cfg.refresh_token_key:
        raise ConfigError("oauth_refresh_unsupported", "platform")

    # Capture observed token prior to acquiring the lock so concurrent callers
    # detect an already-completed rotation and do not burn single-use refresh tokens.
    observed_access = (
        previous_access_token
        if previous_access_token is not None
        else (backend.get(cfg.access_token_key) if cfg.access_token_key else None)
    )

    with backend.lock():
        if cfg.access_token_key:
            current_access = backend.get(cfg.access_token_key)
            if current_access and observed_access is not None and current_access != observed_access:
                return {
                    "ok": True,
                    "platform": platform,
                    "access_token": current_access,
                    "stored_keys": [],
                    "reused_refreshed_token": True,
                }

        client_id = backend.get(cfg.client_id_key)
        client_secret = backend.get(cfg.client_secret_key)
        refresh_token = backend.get(cfg.refresh_token_key)
        required_pairs: list[tuple[str, str | None]] = [
            (cfg.client_id_key, client_id),
            (cfg.refresh_token_key, refresh_token),
        ]
        if cfg.client_secret_required:
            required_pairs.append((cfg.client_secret_key, client_secret))
        missing = [k for k, v in required_pairs if not v]
        if missing:
            raise ConfigError("missing_oauth_refresh_credentials:" + ",".join(missing), "oauth")

        payload: dict[str, str] = {
            cfg.client_id_param: client_id,  # type: ignore[dict-item]
            "refresh_token": refresh_token,  # type: ignore[dict-item]
            "grant_type": "refresh_token",
        }
        if client_secret:
            payload["client_secret"] = client_secret

        resolved_url = token_url or cfg.token_url
        if token_exchanger is not None:
            token_data = token_exchanger(resolved_url, payload)
        else:
            token_data = default_token_exchanger(resolved_url, payload, use_basic_auth=cfg.token_basic_auth)

        if not isinstance(token_data, dict):
            raise ConfigError("oauth_refresh_failed", "oauth")
        err = token_data.get("error")
        if isinstance(err, dict):
            err_code = str(err.get("code") or "").strip()
            if err_code and err_code.lower() != "ok":
                raise ConfigError(f"oauth_refresh_failed:{err_code}", "oauth")
        elif isinstance(err, str) and err.strip():
            raise ConfigError(f"oauth_refresh_failed:{err.strip()}", "oauth")

        access_token = token_data.get("access_token")
        if not access_token:
            raise ConfigError("oauth_refresh_no_access_token", "oauth")

        updates: dict[str, str] = {}
        if cfg.access_token_key:
            updates[cfg.access_token_key] = str(access_token)
        rotated_refresh = token_data.get("refresh_token")
        if rotated_refresh:
            updates[cfg.refresh_token_key] = str(rotated_refresh)
        if updates:
            backend.set_many(updates)

        return {
            "ok": True,
            "platform": platform,
            "access_token": str(access_token),
            "stored_keys": list(updates.keys()),
        }


def run_oauth_flow(
    platform: str,
    backend: CredentialBackend,
    *,
    port: int | None = None,
    timeout_s: float = 180.0,
    open_browser: bool = True,
    opener: Callable[[str], Any] | None = None,
    token_exchanger: Callable[[str, dict[str, str]], dict[str, Any]] | None = None,
    on_authorize_url: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Run local loopback OAuth flow and store tokens directly in `backend`."""
    if platform not in OAUTH_PROVIDERS:
        raise ConfigError("unsupported_oauth_platform", "platform")
    cfg = OAUTH_PROVIDERS[platform]
    client_id = backend.get(cfg.client_id_key)
    client_secret = backend.get(cfg.client_secret_key)
    required_pairs: list[tuple[str, str | None]] = [(cfg.client_id_key, client_id)]
    if cfg.client_secret_required:
        required_pairs.append((cfg.client_secret_key, client_secret))
    missing = [k for k, v in required_pairs if not v]
    if missing:
        raise ConfigError("missing_oauth_client_credentials:" + ",".join(missing), "oauth")

    state = secrets.token_urlsafe(24)
    verifier: str | None = None
    challenge: str | None = None
    if cfg.use_pkce:
        verifier, challenge = make_pkce_pair()
    result: dict[str, str | None] = {"code": None, "state": None, "error": None}
    done = threading.Event()

    class CallbackHandler(BaseHTTPRequestHandler):
        def _send_html(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            incoming_code = (qs.get("code") or [None])[0]
            incoming_state = (qs.get("state") or [None])[0]
            incoming_error = (qs.get("error") or [None])[0]

            if incoming_error:
                result["code"] = None
                result["state"] = incoming_state
                result["error"] = incoming_error
                self._send_html(
                    400,
                    b"<html><body><h2>Authorization failed</h2>"
                    b"<p>Check your terminal for details.</p></body></html>",
                )
                done.set()
                return

            if not incoming_state or not secrets.compare_digest(incoming_state, state):
                result["code"] = None
                result["state"] = incoming_state
                result["error"] = "state_mismatch"
                self._send_html(
                    400,
                    b"<html><body><h2>Authorization failed (state mismatch)</h2>"
                    b"<p>State did not match this authorization session. Check your terminal.</p></body></html>",
                )
                done.set()
                return

            if not incoming_code:
                result["code"] = None
                result["state"] = incoming_state
                result["error"] = None
                self._send_html(
                    400,
                    b"<html><body><h2>Authorization failed</h2>"
                    b"<p>Missing authorization code. Check your terminal for details.</p></body></html>",
                )
                done.set()
                return

            result["code"] = incoming_code
            result["state"] = incoming_state
            result["error"] = None
            self._send_html(
                200,
                b"<html><body><h2>Authorization received</h2>"
                b"<p>You can close this tab and return to your terminal.</p></body></html>",
            )
            done.set()

        def log_message(self, format, *args):  # noqa: A002
            return

    loopback_host = "127.0.0.1"
    bind_port = cfg.default_port if port is None else port
    server = HTTPServer((loopback_host, bind_port), CallbackHandler)
    actual_port = server.server_address[1]
    redirect_uri = urllib.parse.urlunsplit(("http", f"{loopback_host}:{actual_port}", "/callback", "", ""))
    auth_url = build_authorize_url(
        cfg,
        client_id=client_id,  # type: ignore[arg-type]
        redirect_uri=redirect_uri,
        state=state,
        code_challenge=challenge,
    )

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        if on_authorize_url is not None:
            on_authorize_url(auth_url)
        if open_browser:
            (opener or webbrowser.open)(auth_url)
        if not done.wait(timeout=timeout_s):
            raise ConfigError("oauth_timeout", "oauth")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    if result["error"] == "state_mismatch" or result["state"] != state:
        raise ConfigError("oauth_state_mismatch", "oauth")
    if result["error"]:
        raise ConfigError(f"oauth_denied:{result['error']}", "oauth")
    if not result["code"]:
        raise ConfigError("oauth_missing_code", "oauth")

    exchange_payload: dict[str, str] = {
        cfg.client_id_param: client_id,  # type: ignore[dict-item]
        "code": result["code"],
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
    }
    if cfg.use_pkce and verifier:
        exchange_payload["code_verifier"] = verifier
    if client_secret:
        exchange_payload["client_secret"] = client_secret
    if token_exchanger is not None:
        token_data = token_exchanger(cfg.token_url, exchange_payload)
    else:
        token_data = default_token_exchanger(cfg.token_url, exchange_payload, use_basic_auth=cfg.token_basic_auth)

    updates: dict[str, str] = {}
    if cfg.refresh_token_key and token_data.get("refresh_token"):
        updates[cfg.refresh_token_key] = str(token_data["refresh_token"])
    if cfg.access_token_key and token_data.get("access_token"):
        updates[cfg.access_token_key] = str(token_data["access_token"])
    if not updates:
        raise ConfigError("oauth_no_storable_token", "oauth")
    with backend.lock():
        backend.set_many(updates)
    return {
        "ok": True,
        "platform": platform,
        "backend": backend.name,
        "stored_keys": list(updates.keys()),
        "scopes": list(cfg.scopes),
    }
