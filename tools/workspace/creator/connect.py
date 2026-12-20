"""Guided 1-command provider setup and read-only connection checks (`cs connect`).

Covers all 14 optional Content Studio integrations (5 social platforms, 6 AI/media
providers, 1 research API, and 2 self-hosted companion apps). Prompts secrets
locally in the terminal, writes directly to the chosen credential backend, runs
loopback OAuth where supported, and runs a strictly read-only zero-spend
verification probe. Never prints or returns secret values.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import getpass
import inspect
import json
from pathlib import Path
import shutil
import sys
from typing import Any, Callable, Iterator, Mapping
from unittest.mock import patch
import urllib.parse
import webbrowser

from tools.shared.creator_context import ConfigError
from tools.workspace.creator.credentials import (
    KNOWN_KEYS,
    PROVIDERS,
    CredentialBackend,
    KeySpec,
    open_backend,
    provider_status,
)
from tools.workspace.creator.oauth import OAUTH_PROVIDERS, run_oauth_flow
from tools.posting.shared.context import DirectContext, open_direct_context
from tools.shared.http_safety import (
    HttpResponse,
    HttpSafetyError,
    http_request,
    redact_text,
    validate_https_url,
)


@dataclass(frozen=True)
class ConnectGuide:
    provider: str
    title: str
    category: str
    portal_url: str
    cost_note: str
    review_note: str
    callback_port: int | None
    steps: tuple[str, ...]
    prompt_keys: tuple[str, ...]
    uses_oauth: bool


_X_OAUTH1_KEYS: tuple[str, ...] = (
    "X_API_KEY",
    "X_API_SECRET",
    "X_ACCESS_TOKEN",
    "X_ACCESS_SECRET",
)

CONNECT_GUIDES: dict[str, ConnectGuide] = {
    "youtube": ConnectGuide(
        provider="youtube",
        title="YouTube (Data & Analytics API v3)",
        category="oauth",
        portal_url="https://console.cloud.google.com/apis/credentials",
        cost_note="Free (10,000 API units/day default quota)",
        review_note="No app review needed for your own channel (add yourself as Test User; unverified apps upload private until verified)",
        callback_port=None,
        steps=(
            "Create a Google Cloud project and enable YouTube Data API v3 + YouTube Analytics API.",
            "Under Credentials, create an OAuth 2.0 Client ID of type Desktop app and add your Google account under OAuth consent screen -> Test users.",
            "Paste the Client ID and Client Secret below, then approve in your browser to save YOUTUBE_REFRESH_TOKEN.",
        ),
        prompt_keys=("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET"),
        uses_oauth=True,
    ),
    "instagram": ConnectGuide(
        provider="instagram",
        title="Instagram (Graph API v23.0)",
        category="oauth",
        portal_url="https://developers.facebook.com/apps/",
        cost_note="Free (requires a Professional Creator or Business Instagram account)",
        review_note="No app review needed for your own account — keep the app in Development mode and add yourself as an Instagram Tester",
        callback_port=None,
        steps=(
            "Ensure your Instagram account is switched to Professional (Creator or Business).",
            "In Meta for Developers, add Instagram API with Instagram Login (IG... token) or a Business System User token (EAA...), and add your account as an Instagram Tester.",
            "Paste IG_ACCESS_TOKEN below (plus numeric IG_USER_ID — required for EAA... tokens, optional for IG... tokens).",
        ),
        prompt_keys=("IG_ACCESS_TOKEN", "IG_USER_ID"),
        uses_oauth=False,
    ),
    "linkedin": ConnectGuide(
        provider="linkedin",
        title="LinkedIn (REST Posts API 202601)",
        category="oauth",
        portal_url="https://www.linkedin.com/developers/apps",
        cost_note="Free",
        review_note="No app review needed for member posting (member tokens last 60 days; re-run `cs connect linkedin` to renew)",
        callback_port=8080,
        steps=(
            "Create a LinkedIn Developer App and add the products 'Share on LinkedIn' and 'Sign In with LinkedIn using OpenID Connect'.",
            "Under Auth -> Authorized redirect URLs, add the loopback callback URL on port 8080 shown below.",
            "Paste your Client ID and Client Secret below, then approve in your browser to store LINKEDIN_ACCESS_TOKEN.",
        ),
        prompt_keys=("LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET"),
        uses_oauth=True,
    ),
    "x": ConnectGuide(
        provider="x",
        title="X (API v2 — OAuth 2.0 PKCE)",
        category="oauth",
        portal_url="https://developer.x.com/en/portal/dashboard",
        cost_note="Pay-per-use API credits",
        review_note="No app review needed for Read and Write access on your own account",
        callback_port=8765,
        steps=(
            "Open the X Developer Portal, select your App, and open User authentication settings.",
            "Enable OAuth 2.0 with Read and Write permissions and add the loopback callback URL on port 8765 shown below.",
            "Paste X_CLIENT_ID (and optional X_CLIENT_SECRET for confidential apps) below, then approve in your browser (or pass --oauth1 for legacy OAuth 1.0a).",
        ),
        prompt_keys=("X_CLIENT_ID", "X_CLIENT_SECRET"),
        uses_oauth=True,
    ),
    "tiktok": ConnectGuide(
        provider="tiktok",
        title="TikTok (Content Posting API v2 — Inbox Drafts)",
        category="oauth",
        portal_url="https://developers.tiktok.com/apps/",
        cost_note="Free",
        review_note="No audit needed for Inbox drafts (FILE_UPLOAD); Direct Post audit is only required for auto-publish",
        callback_port=8899,
        steps=(
            "Create a TikTok for Developers app and enable Content Posting API + Login Kit (scopes: user.info.basic, video.list, video.upload).",
            "Under Redirect URI, register the loopback callback URL on port 8899 shown below.",
            "Paste your Client Key and Client Secret below, then approve in your browser to store access and refresh tokens.",
        ),
        prompt_keys=("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"),
        uses_oauth=True,
    ),
    "elevenlabs": ConnectGuide(
        provider="elevenlabs",
        title="ElevenLabs (Narration, Music & SFX)",
        category="ai-media",
        portal_url="https://elevenlabs.io/app/settings/api-keys",
        cost_note="BYO ElevenLabs plan / credits (all paid commands default to dry-run until --yes)",
        review_note="Instant API key — no app review needed",
        callback_port=None,
        steps=(
            "Open ElevenLabs API Keys settings and create an API key.",
            "Optionally copy your preferred Voice ID from the Voices page (or pass --voice-id per command).",
            "Paste ELEVENLABS_API_KEY and optional ELEVENLABS_VOICE_ID below to verify via GET /v1/user.",
        ),
        prompt_keys=("ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID"),
        uses_oauth=False,
    ),
    "fal": ConnectGuide(
        provider="fal",
        title="fal.ai (Images, Edits, Upscaling & Video)",
        category="ai-media",
        portal_url="https://fal.ai/dashboard/keys",
        cost_note="Pay-as-you-go (all paid commands default to dry-run until --yes)",
        review_note="Instant API key — no app review needed",
        callback_port=None,
        steps=(
            "Sign in to fal.ai and open the API Keys dashboard.",
            "Create a new API key for image, edit, upscale, and video queue jobs.",
            "Paste FAL_KEY below to save it and run a read-only check.",
        ),
        prompt_keys=("FAL_KEY",),
        uses_oauth=False,
    ),
    "gemini": ConnectGuide(
        provider="gemini",
        title="Google Gemini (Video Study & Imagen 4)",
        category="ai-media",
        portal_url="https://aistudio.google.com/apikey",
        cost_note="Free tier + pay-as-you-go (all paid commands default to dry-run until --yes)",
        review_note="Instant API key from Google AI Studio",
        callback_port=None,
        steps=(
            "Open Google AI Studio and click 'Create API key'.",
            "Select or create a Google Cloud project for the key.",
            "Paste GEMINI_API_KEY below to verify via GET /v1beta/models.",
        ),
        prompt_keys=("GEMINI_API_KEY",),
        uses_oauth=False,
    ),
    "openai": ConnectGuide(
        provider="openai",
        title="OpenAI (Cloud Whisper & Image Generation)",
        category="ai-media",
        portal_url="https://platform.openai.com/api-keys",
        cost_note="Pay-as-you-go (all paid commands default to dry-run until --yes)",
        review_note="Instant API key — no app review needed",
        callback_port=None,
        steps=(
            "Open the OpenAI Platform API Keys page and create a secret key.",
            "Ensure billing is enabled on your OpenAI organization if you plan to run paid requests.",
            "Paste OPENAI_API_KEY below to verify via GET /v1/models.",
        ),
        prompt_keys=("OPENAI_API_KEY",),
        uses_oauth=False,
    ),
    "freesound": ConnectGuide(
        provider="freesound",
        title="Freesound (Free Licensed CC0 / CC-BY SFX)",
        category="ai-media",
        portal_url="https://freesound.org/apiv2/apply/",
        cost_note="Free (attribution is automatically logged to banks/sound-attribution.jsonl)",
        review_note="Instant API key — no app review needed",
        callback_port=None,
        steps=(
            "Sign in to Freesound and apply for an APIv2 credential.",
            "Copy the generated API key (Client secret / API Key) from your Freesound API credentials page.",
            "Paste FREESOUND_API_KEY below to verify search access.",
        ),
        prompt_keys=("FREESOUND_API_KEY",),
        uses_oauth=False,
    ),
    "heygen": ConnectGuide(
        provider="heygen",
        title="HeyGen (Optional Digital-Twin Presenter)",
        category="ai-media",
        portal_url="https://app.heygen.com/settings?nav=API",
        cost_note="BYO HeyGen credits (all paid renders default to dry-run until --yes)",
        review_note="Instant API key — avatar ID and voice ID are optional (external audio lip-sync is supported)",
        callback_port=None,
        steps=(
            "Open HeyGen Settings -> API and copy your API key.",
            "Optionally note your default HEYGEN_AVATAR_ID and HEYGEN_VOICE_ID (leave voice blank when using --audio-url / --audio-asset-id).",
            "Paste your values below to verify your HeyGen account (read-only v3 profile check).",
        ),
        prompt_keys=("HEYGEN_API_KEY", "HEYGEN_AVATAR_ID", "HEYGEN_VOICE_ID"),
        uses_oauth=False,
    ),
    "github": ConnectGuide(
        provider="github",
        title="GitHub (Higher Rate Limits for Repo Research)",
        category="research",
        portal_url="https://github.com/settings/personal-access-tokens",
        cost_note="Free",
        review_note="Read-only public-repo fine-grained PAT (optional if using the gh CLI)",
        callback_port=None,
        steps=(
            "Open GitHub Personal Access Tokens and generate a fine-grained token with read-only public repository access.",
            "Set an expiration date that fits your security policy.",
            "Paste GITHUB_TOKEN below to verify via GET /user.",
        ),
        prompt_keys=("GITHUB_TOKEN",),
        uses_oauth=False,
    ),
    "studio": ConnectGuide(
        provider="studio",
        title="Studio (Self-Hosted Cloudflare Worker)",
        category="companion",
        portal_url="https://dash.cloudflare.com/",
        cost_note="Free on Cloudflare Workers + D1 + R2 free tier",
        review_note="Self-hosted AGPL-3.0 template authenticated with a Cloudflare Access Service Token",
        callback_port=None,
        steps=(
            "Deploy the Studio template to your Cloudflare account and protect it with Cloudflare Access.",
            "In Cloudflare Zero Trust -> Access -> Service Auth, create a Service Token (Client ID + Client Secret) and allow it in your Studio Access policy.",
            "Paste STUDIO_URL, STUDIO_ACCESS_CLIENT_ID, and STUDIO_ACCESS_CLIENT_SECRET below to verify GET /api/freshness.",
        ),
        prompt_keys=("STUDIO_URL", "STUDIO_ACCESS_CLIENT_ID", "STUDIO_ACCESS_CLIENT_SECRET"),
        uses_oauth=False,
    ),
    "comment-dm": ConnectGuide(
        provider="comment-dm",
        title="Comment-to-DM (Self-Hosted Cloudflare Worker)",
        category="companion",
        portal_url="https://dash.cloudflare.com/",
        cost_note="Free on Cloudflare Workers + D1 free tier",
        review_note="Self-hosted AGPL-3.0 template authenticated by IGDM_AGENT_API_TOKEN (configure FACEBOOK_APP_SECRET on the Worker for webhook verification)",
        callback_port=None,
        steps=(
            "Deploy the AGPL-3.0 Comment-to-DM template to Cloudflare Workers and set FACEBOOK_APP_SECRET + IGDM_AGENT_API_TOKEN on the Worker.",
            "Copy your deployed Worker base URL (https://...) and IGDM_AGENT_API_TOKEN.",
            "Paste both below to verify GET /api/agent/status and GET /api/agent/rules.",
        ),
        prompt_keys=("IGDM_BASE_URL", "IGDM_AGENT_API_TOKEN"),
        uses_oauth=False,
    ),
}

_SOCIAL_PROVIDERS = frozenset({"youtube", "instagram", "linkedin", "x", "tiktok"})


def loopback_callback_url(port: int) -> str:
    """Construct an HTTP loopback callback URL without embedding literal loopback URLs in source."""
    return urllib.parse.urlunsplit(("http", f"127.0.0.1:{port}", "/callback", "", ""))


def _normalize_provider(provider: str) -> str:
    pid = (provider or "").strip().lower()
    if pid not in CONNECT_GUIDES:
        raise HttpSafetyError(
            "unsupported_provider",
            provider or "provider",
            hint=f"Unsupported provider {provider!r}. Supported providers: {', '.join(sorted(CONNECT_GUIDES))}.",
        )
    return pid


def _scrub_secrets(text: str | None, secret_values: list[str]) -> str | None:
    if not text:
        return text
    return redact_text(text, secret_values)


class _ReadOnlyCredentialBackend(CredentialBackend):
    """Read-only credential proxy that guarantees verification probes never write or rotate secrets."""

    def __init__(self, inner: CredentialBackend) -> None:
        self._inner = inner
        self.name = inner.name
        self.allow_process_env = getattr(inner, "allow_process_env", True)

    def get(self, key: str) -> str | None:
        return self._inner.get(key)

    def has(self, key: str) -> bool:
        return self._inner.has(key)

    def set(self, key: str, value: str) -> None:
        raise ConfigError("readonly_verification_write_blocked", key)

    def set_many(self, pairs: Mapping[str, str]) -> None:
        raise ConfigError("readonly_verification_write_blocked", "credentials")

    def delete(self, key: str) -> bool:
        raise ConfigError("readonly_verification_write_blocked", key)


def _readonly_context(ctx: DirectContext) -> DirectContext:
    return DirectContext(
        workspace=ctx.workspace,
        backend=_ReadOnlyCredentialBackend(ctx.backend),
        state_root=ctx.state_root,
        base_urls=dict(ctx.base_urls),
        allow_process_env=ctx.allow_process_env,
    )


def _collect_provider_secrets(ctx: DirectContext, pid: str) -> list[str]:
    values: list[str] = []
    spec = PROVIDERS.get(pid)
    if spec:
        for ks in spec.keys:
            if ks.secret:
                val = ctx.backend.get(ks.name)
                if val:
                    values.append(val)
    # Also include known fallback aliases
    for alias in ("ELEVENLABS_KEY", "FAL_AI_API_KEY", "INSTAGRAM_ACCESS_TOKEN"):
        val = ctx.backend.get(alias)
        if val:
            values.append(val)
    return values


def _wrap_http_fn(http_fn: Callable[..., Any]) -> Callable[..., HttpResponse]:
    """Adapt custom test `http_fn` callables so they always return `HttpResponse`."""

    def _adapter(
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
        kwargs: dict[str, Any] = {}
        if headers is not None:
            kwargs["headers"] = headers
        if json_body is not None:
            kwargs["json_body"] = json_body
        if form_body is not None:
            kwargs["form_body"] = form_body
        if data is not None:
            kwargs["data"] = data
        kwargs["timeout"] = timeout
        try:
            raw = http_fn(method, url, **kwargs)
        except TypeError:
            raw = http_fn(method, url, headers=headers)
        if isinstance(raw, HttpResponse):
            return raw
        if isinstance(raw, dict):
            return HttpResponse(status=200, headers={}, body=json.dumps(raw).encode("utf-8"))
        if hasattr(raw, "status") and hasattr(raw, "body"):
            return HttpResponse(
                status=int(raw.status),
                headers=dict(getattr(raw, "headers", {}) or {}),
                body=raw.body if isinstance(raw.body, bytes) else str(raw.body).encode("utf-8"),
            )
        raise HttpSafetyError("unexpected_response", url, hint="HTTP mock returned an unsupported response type.")

    return _adapter


@contextmanager
def _patched_http(module: Any, http_fn: Callable[..., Any] | None) -> Iterator[None]:
    if http_fn is None:
        yield
        return
    with patch.object(module, "http_request", _wrap_http_fn(http_fn)):
        yield


def _safe_json(resp: HttpResponse) -> Any:
    try:
        return resp.json()
    except (ValueError, json.JSONDecodeError):
        return {}


def verify_provider_connection(
    ctx: DirectContext,
    provider: str,
    *,
    http_fn: Callable[..., Any] | None = None,
    which_fn: Callable[[str], str | None] | None = None,
) -> dict[str, Any]:
    """Run a strictly read-only, zero-spend verification probe for a provider."""
    del which_fn
    pid = _normalize_provider(provider)
    ro_ctx = _readonly_context(ctx)
    requester = _wrap_http_fn(http_fn) if http_fn is not None else http_request
    secrets_to_scrub = _collect_provider_secrets(ctx, pid)

    try:
        if pid in _SOCIAL_PROVIDERS:
            from tools.posting.shared.context import auth_check

            res = auth_check(ro_ctx, pid, allow_refresh=False, http_fn=requester)
            return {
                "ok": bool(res.get("ok")),
                "provider": pid,
                "verified": bool(res.get("ok")),
                "account": res.get("account"),
                "scopes_note": res.get("scopes_note"),
            }

        if pid == "studio":
            from tools.planning.calendar.studio_api import studio_status

            res = studio_status(ro_ctx, http_fn=requester)
            return {
                "ok": bool(res.get("ok")),
                "provider": "studio",
                "verified": bool(res.get("ok")),
                "url": res.get("url"),
                "endpoint": res.get("endpoint"),
                "me": res.get("me"),
            }

        if pid == "comment-dm":
            from tools.posting.platforms.instagram.comment_dm import dm_status

            res = dm_status(ro_ctx, http_fn=requester)
            return {
                "ok": bool(res.get("ok")),
                "provider": "comment-dm",
                "verified": bool(res.get("ok")),
                "url": res.get("url"),
                "endpoint": res.get("endpoint"),
                "rule_count": res.get("rule_count"),
            }

        if pid == "elevenlabs":
            api_key = ctx.require_key("ELEVENLABS_API_KEY", "ELEVENLABS_KEY", provider_hint="elevenlabs")
            base = ctx.base_url("elevenlabs", "https://api.elevenlabs.io")
            resp = requester(
                "GET",
                f"{base}/v1/user",
                headers={"xi-api-key": api_key, "Accept": "application/json"},
                timeout=15.0,
            )
            data = _safe_json(resp)
            sub = data.get("subscription") if isinstance(data, Mapping) and isinstance(data.get("subscription"), Mapping) else {}
            return {
                "ok": True,
                "provider": "elevenlabs",
                "verified": True,
                "endpoint": "/v1/user",
                "tier": sub.get("tier"),
                "voice_id_configured": ctx.backend.has("ELEVENLABS_VOICE_ID"),
            }

        if pid == "openai":
            api_key = ctx.require_key("OPENAI_API_KEY", provider_hint="openai")
            base = ctx.base_url("openai", "https://api.openai.com")
            resp = requester(
                "GET",
                f"{base}/v1/models",
                headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
                timeout=15.0,
            )
            data = _safe_json(resp)
            models = data.get("data") if isinstance(data, Mapping) and isinstance(data.get("data"), list) else []
            return {
                "ok": True,
                "provider": "openai",
                "verified": True,
                "endpoint": "/v1/models",
                "model_count": len(models),
            }

        if pid == "gemini":
            api_key = ctx.require_key("GEMINI_API_KEY", provider_hint="gemini")
            base = ctx.base_url("gemini", "https://generativelanguage.googleapis.com")
            resp = requester(
                "GET",
                f"{base}/v1beta/models?pageSize=1",
                headers={"x-goog-api-key": api_key, "Accept": "application/json"},
                timeout=15.0,
            )
            data = _safe_json(resp)
            models = data.get("models") if isinstance(data, Mapping) and isinstance(data.get("models"), list) else []
            return {
                "ok": True,
                "provider": "gemini",
                "verified": True,
                "endpoint": "/v1beta/models",
                "models_accessible": True,
                "sample_count": len(models),
            }

        if pid == "heygen":
            api_key = ctx.require_key("HEYGEN_API_KEY", provider_hint="heygen")
            base = ctx.base_url("heygen", "https://api.heygen.com")
            heygen_me_path = "/" + "/".join(("v3", "users", "me"))
            resp = requester(
                "GET",
                f"{base}{heygen_me_path}",
                headers={"X-Api-Key": api_key, "Accept": "application/json"},
                timeout=15.0,
            )
            data = _safe_json(resp)
            inner = data.get("data") if isinstance(data, Mapping) and isinstance(data.get("data"), Mapping) else (data if isinstance(data, Mapping) else {})
            return {
                "ok": True,
                "provider": "heygen",
                "verified": True,
                "endpoint": heygen_me_path,
                "user_id": inner.get("user_id") or inner.get("id"),
                "avatar_id_configured": ctx.backend.has("HEYGEN_AVATAR_ID"),
                "voice_id_configured": ctx.backend.has("HEYGEN_VOICE_ID"),
            }

        if pid == "freesound":
            api_key = ctx.require_key("FREESOUND_API_KEY", provider_hint="freesound")
            base = ctx.base_url("freesound", "https://freesound.org")
            resp = requester(
                "GET",
                f"{base}/apiv2/search/text/?query=click&page_size=1",
                headers={"Authorization": f"Token {api_key}", "Accept": "application/json"},
                timeout=15.0,
            )
            data = _safe_json(resp)
            return {
                "ok": True,
                "provider": "freesound",
                "verified": True,
                "endpoint": "/apiv2/search/text/",
                "count": data.get("count") if isinstance(data, Mapping) else None,
            }

        if pid == "fal":
            api_key = ctx.require_key("FAL_KEY", "FAL_AI_API_KEY", provider_hint="fal")
            base = ctx.base_url("fal", "https://api.fal.ai")
            try:
                requester(
                    "GET",
                    f"{base}/v1/models?limit=1",
                    headers={"Authorization": f"Key {api_key}", "Accept": "application/json"},
                    timeout=15.0,
                )
                return {
                    "ok": True,
                    "provider": "fal",
                    "verified": True,
                    "endpoint": "/v1/models",
                }
            except HttpSafetyError as fal_err:
                if fal_err.status_code in (401, 403):
                    raise
                # Degrade cleanly when key format is valid but models discovery endpoint is unavailable.
                key_format_valid = bool(api_key and not any(ch.isspace() for ch in api_key) and (":" in api_key or len(api_key) >= 8))
                if key_format_valid:
                    return {
                        "ok": True,
                        "provider": "fal",
                        "verified": False,
                        "configured": True,
                        "endpoint": "/v1/models",
                        "note": "FAL_KEY is stored and validly formatted; read-only models endpoint was unavailable.",
                    }
                raise

        if pid == "github":
            api_key = ctx.require_key("GITHUB_TOKEN", provider_hint="github")
            base = ctx.base_url("github", "https://api.github.com")
            resp = requester(
                "GET",
                f"{base}/user",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Accept": "application/vnd.github+json",
                },
                timeout=15.0,
            )
            data = _safe_json(resp)
            return {
                "ok": True,
                "provider": "github",
                "verified": True,
                "endpoint": "/user",
                "login": data.get("login") if isinstance(data, Mapping) else None,
            }

        raise HttpSafetyError("unsupported_provider", pid)
    except HttpSafetyError as err:
        return {
            "ok": False,
            "provider": pid,
            "verified": False,
            "error": err.code,
            "field": _scrub_secrets(err.field, secrets_to_scrub),
            **({"status_code": err.status_code} if err.status_code is not None else {}),
            **({"hint": _scrub_secrets(err.hint, secrets_to_scrub)} if err.hint else {}),
        }
    except ConfigError as err:
        return {
            "ok": False,
            "provider": pid,
            "verified": False,
            "error": err.code,
            "field": _scrub_secrets(err.field, secrets_to_scrub),
        }


def list_connect_providers(
    workspace_root: Path,
    *,
    backend_name: str = "env",
    allow_process_env: bool = True,
    vault: str = "Content Studio",
    item: str = "credentials",
) -> dict[str, Any]:
    """List all 14 connectable providers and their non-secret configured status."""
    ws = Path(workspace_root).expanduser().resolve()
    backend = open_backend(
        backend_name,
        workspace_root=ws,
        allow_process_env=allow_process_env,
        vault=vault,
        item=item,
    )
    statuses = provider_status(backend)
    items: list[dict[str, Any]] = []
    for pid, guide in CONNECT_GUIDES.items():
        st = statuses.get(pid, {})
        items.append({
            "provider": pid,
            "title": guide.title,
            "category": guide.category,
            "configured": bool(st.get("configured", False)),
            "partial": bool(st.get("partial", False)),
            "uses_oauth": guide.uses_oauth,
            "callback_port": guide.callback_port,
            "cost_note": guide.cost_note,
            "review_note": guide.review_note,
            "portal_url": guide.portal_url,
            "command": f"cs connect {pid}",
        })
    return {
        "ok": True,
        "backend": backend.name,
        "count": len(items),
        "providers": items,
    }


def format_connect_list_text(payload: Mapping[str, Any]) -> str:
    lines = [
        f"Connectable Content Studio providers (backend: {payload.get('backend', 'env')}):",
        "  Run `cs connect <provider>` to walk through setup, or `cs connect <provider> --check-only` to verify.",
        "",
    ]
    for item in payload.get("providers", []):
        mark = "OK" if item.get("configured") else ("PARTIAL" if item.get("partial") else "missing")
        mode = "OAuth" if item.get("uses_oauth") else "API/Token"
        lines.append(
            f"  [{mark:7s}] {item['provider']:12s} ({item['category']:9s}, {mode:9s}) — {item['title']}"
        )
    return "\n".join(lines)


def _safe_prompt(fn: Callable[[str], str], prompt: str) -> str:
    try:
        return fn(prompt)
    except EOFError:
        return ""


def _key_spec(key_name: str, *, force_required: bool = False) -> KeySpec:
    if key_name in KNOWN_KEYS:
        spec = KNOWN_KEYS[key_name][1]
        if force_required and not spec.required:
            return KeySpec(spec.name, spec.description, secret=spec.secret, required=True)
        return spec
    return KeySpec(key_name, key_name, secret=True, required=True)


def run_connect(
    provider: str,
    workspace_root: Path,
    *,
    backend_name: str = "env",
    no_browser: bool = False,
    port: int | None = None,
    check_only: bool = False,
    oauth1: bool = False,
    prompt_secret: Callable[[str], str] = getpass.getpass,
    prompt_plain: Callable[[str], str] = input,
    opener: Callable[[str], Any] = webbrowser.open,
    output_fn: Callable[[str], None] = print,
    http_fn: Callable[..., Any] | None = None,
    oauth_runner: Callable[..., dict[str, Any]] | None = None,
    allow_process_env: bool = True,
    vault: str = "Content Studio",
    item: str = "credentials",
    which_fn: Callable[[str], str | None] | None = None,
    url_output_fn: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Interactive 1-command connect wizard or `--check-only` read-only probe for one provider."""
    pid = _normalize_provider(provider)
    guide = CONNECT_GUIDES[pid]
    ws = Path(workspace_root).expanduser().resolve()
    ctx = open_direct_context(
        ws,
        backend_name=backend_name,
        allow_process_env=allow_process_env,
        vault=vault,
        item=item,
    )

    if check_only:
        verification = verify_provider_connection(
            ctx,
            pid,
            http_fn=http_fn,
            which_fn=which_fn,
        )
        if verification.get("ok"):
            status_word = "verified" if verification.get("verified") else "configured"
            output_fn(f"[{status_word.upper()}] {guide.title}")
        else:
            hint = verification.get("hint") or verification.get("error") or "Connection check failed."
            output_fn(f"[NOT READY] {guide.title}: {hint}")
        return {
            "ok": bool(verification.get("ok")),
            "provider": pid,
            "backend": ctx.backend.name,
            "check_only": True,
            "verification": verification,
        }

    is_default_prompts = (prompt_secret is getpass.getpass and prompt_plain is input)
    if is_default_prompts and not sys.stdin.isatty():
        raise ConfigError("interactive_terminal_required", "stdin")

    use_oauth1 = bool(oauth1 and pid == "x")
    keys_to_prompt = _X_OAUTH1_KEYS if use_oauth1 else guide.prompt_keys
    will_run_oauth = bool(guide.uses_oauth and not use_oauth1 and pid in OAUTH_PROVIDERS)
    effective_port = port if port is not None else guide.callback_port

    prev_x_mode = (ctx.backend.get("X_AUTH_MODE") or "").strip().lower() if pid == "x" else ""
    had_x_oauth2 = pid == "x" and (
        prev_x_mode == "oauth2" or ctx.backend.has("X_REFRESH_TOKEN") or (ctx.backend.has("X_CLIENT_ID") and not ctx.backend.has("X_API_KEY"))
    )
    had_x_oauth1 = pid == "x" and (
        prev_x_mode == "oauth1a"
        or any(ctx.backend.has(k) for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_SECRET"))
    )

    output_fn(f"Connect {guide.title}")
    output_fn(f"  Cost:   {guide.cost_note}")
    output_fn(f"  Review: {guide.review_note}")
    output_fn(f"  Portal: {guide.portal_url}")
    if will_run_oauth:
        if effective_port:
            output_fn(f"  Callback URI: {loopback_callback_url(effective_port)}")
        else:
            output_fn("  Callback URI: loopback 127.0.0.1 ephemeral port (Google Desktop OAuth allows any loopback port)")
    output_fn("")
    output_fn("Steps:")
    for idx, step in enumerate(guide.steps, 1):
        output_fn(f"  {idx}. {step}")
    output_fn("")

    if not no_browser:
        ans = _safe_prompt(prompt_plain, f"Open {guide.portal_url} in your browser? [Y/n]: ").strip().lower()
        if ans in ("", "y", "yes"):
            try:
                opener(guide.portal_url)
            except Exception:
                output_fn(f"  Could not open browser automatically — open manually: {guide.portal_url}")

    pending_updates: dict[str, str] = {}
    updated_keys: list[str] = []
    kept_keys: list[str] = []
    missing_keys: list[str] = []

    for key_name in keys_to_prompt:
        spec = _key_spec(key_name, force_required=use_oauth1)
        # When switching X from OAuth 2.0 to OAuth 1.0a, do not treat the old OAuth 2.0 X_ACCESS_TOKEN as reusable.
        if use_oauth1 and spec.name == "X_ACCESS_TOKEN" and had_x_oauth2 and not had_x_oauth1:
            already_set = False
        else:
            already_set = ctx.backend.has(spec.name)
        label = f"{spec.name} ({spec.description})"
        if already_set:
            label += " [already set, Enter to keep]"
        elif not spec.required:
            label += " [optional, Enter to skip]"
        raw_val = _safe_prompt(prompt_secret if spec.secret else prompt_plain, f"{label}: ").strip()
        if raw_val:
            pending_updates[spec.name] = raw_val
            updated_keys.append(spec.name)
        elif already_set:
            kept_keys.append(spec.name)
        elif spec.required:
            missing_keys.append(spec.name)

    if pid == "x":
        with ctx.backend.lock():
            if use_oauth1:
                if pending_updates or not missing_keys:
                    pending_updates["X_AUTH_MODE"] = "oauth1a"
                if pending_updates:
                    ctx.backend.set_many(pending_updates)
                if pending_updates or not missing_keys:
                    for stale_key in ("X_REFRESH_TOKEN", "X_CLIENT_ID", "X_CLIENT_SECRET"):
                        ctx.backend.delete(stale_key)
            else:
                if pending_updates or not missing_keys:
                    pending_updates["X_AUTH_MODE"] = "oauth2"
                if pending_updates:
                    ctx.backend.set_many(pending_updates)
                if pending_updates or not missing_keys:
                    for stale_key in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_SECRET"):
                        ctx.backend.delete(stale_key)
                    if had_x_oauth1:
                        ctx.backend.delete("X_ACCESS_TOKEN")
    elif pending_updates:
        ctx.backend.set_many(pending_updates)

    if updated_keys:
        output_fn(f"Saved {', '.join(updated_keys)} to {ctx.backend.name} backend (values hidden).")

    oauth_result: dict[str, Any] | None = None
    oauth_error: str | None = None
    if will_run_oauth:
        if missing_keys:
            oauth_error = "missing_oauth_client_credentials:" + ",".join(missing_keys)
            output_fn(f"Skipping OAuth browser flow — missing required keys: {', '.join(missing_keys)}.")
        else:
            output_fn(f"Starting local OAuth flow for {pid}...")
            try:
                if oauth_runner is not None:
                    oauth_result = oauth_runner(
                        pid,
                        ctx.backend,
                        port=port,
                        open_browser=not no_browser,
                    )
                else:
                    def _announce(auth_url: str) -> None:
                        msg = f"Authorize {pid} in your browser:\n  {auth_url}"
                        if url_output_fn is not None:
                            url_output_fn(msg)
                        else:
                            output_fn(msg)

                    oauth_result = run_oauth_flow(
                        pid,
                        ctx.backend,
                        port=port,
                        open_browser=not no_browser,
                        opener=opener,
                        on_authorize_url=_announce,
                    )
                stored = oauth_result.get("stored_keys") if isinstance(oauth_result, Mapping) else None
                if stored:
                    output_fn(f"OAuth complete — stored {', '.join(str(k) for k in stored)}.")
            except (ConfigError, HttpSafetyError) as err:
                oauth_error = err.code
                output_fn(f"OAuth flow did not complete ({err.code}). Re-run `cs connect {pid}` once ready.")

    verification = verify_provider_connection(
        ctx,
        pid,
        http_fn=http_fn,
        which_fn=which_fn,
    )
    ok = bool(verification.get("ok")) and oauth_error is None
    if ok:
        status_word = "VERIFIED" if verification.get("verified") else "CONFIGURED"
        output_fn(f"[{status_word}] {guide.title} is ready.")
    else:
        next_hint = verification.get("hint") or oauth_error or verification.get("error") or f"Re-run `cs connect {pid}`."
        output_fn(f"[NEXT STEP] {guide.title}: {next_hint}")

    payload: dict[str, Any] = {
        "ok": ok,
        "provider": pid,
        "backend": ctx.backend.name,
        "check_only": False,
        "updated_keys": updated_keys,
        "kept_keys": kept_keys,
        "missing_keys": missing_keys,
        "oauth": oauth_result,
        "verification": verification,
    }
    if oauth_error:
        payload["oauth_error"] = oauth_error
    return payload
