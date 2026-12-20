#!/usr/bin/env python3
"""Opt-in strictly read-only live smoke runner ($0 spend, zero writes, zero posts).

Requires `--live-readonly` explicitly; refuses cleanly if omitted. Reads only
credentials already configured in the workspace `.env` or environment via
`open_backend("env", ...)`, checks each configured provider with a 100%
read-only identity, quota, or status endpoint, redacts every secret substring
from all outputs and error messages, and skips unconfigured providers cleanly.

Usage:
    python3 evals/live/smoke_readonly.py --live-readonly [--workspace <dir>] [--json] [--out <receipt.json>]
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.util
import inspect
import json
import os
from pathlib import Path
import shutil
import sys
import time
from typing import Any
import urllib.parse


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


def _ensure_tools_importable() -> None:
    if _has_module("tools.workspace.creator.credentials"):
        return
    env_root = os.environ.get("CONTENT_STUDIO_MARKETPLACE_ROOT")
    candidates: list[Path] = []
    if env_root:
        candidates.append(Path(env_root).expanduser().resolve())
    for parent in Path(__file__).resolve().parents:
        candidates.append(parent)
    for cand in candidates:
        if (cand / "tools" / "workspace" / "creator" / "credentials.py").is_file():
            if str(cand) not in sys.path:
                sys.path.insert(0, str(cand))
            return


_ensure_tools_importable()

from tools.workspace.creator.credentials import PROVIDERS, CredentialBackend, open_backend  # noqa: E402
from tools.planning.calendar import studio_api  # noqa: E402
from tools.posting.platforms.instagram import comment_dm  # noqa: E402
from tools.posting.shared import context as posting_ctx  # noqa: E402
from tools.posting.shared.context import DirectContext  # noqa: E402
from tools.shared.http_safety import HttpSafetyError, http_request  # noqa: E402


class _ReadOnlyBackendProxy(CredentialBackend):
    """Wrap a CredentialBackend so --live-readonly can never write or rotate credentials."""

    def __init__(self, inner: CredentialBackend) -> None:
        self._inner = inner
        self.name = getattr(inner, "name", "env")

    def get(self, key: str) -> str | None:
        return self._inner.get(key)

    def has(self, key: str) -> bool:
        return self._inner.has(key)

    def set(self, key: str, value: str) -> None:
        raise HttpSafetyError(
            "readonly_violation",
            key,
            hint="Credential writes are forbidden during --live-readonly smoke checks.",
        )

    def delete(self, key: str) -> bool:
        raise HttpSafetyError(
            "readonly_violation",
            key,
            hint="Credential deletes are forbidden during --live-readonly smoke checks.",
        )


def _call_social_auth_check(ctx: DirectContext, platform: str) -> dict[str, Any]:
    sig = inspect.signature(posting_ctx.auth_check)
    if "allow_refresh" in sig.parameters or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    ):
        return posting_ctx.auth_check(ctx, platform, allow_refresh=False)
    return posting_ctx.auth_check(ctx, platform)

_EXTRA_SECRET_KEY_ALIASES: tuple[str, ...] = (
    "ELEVENLABS_KEY",
    "FAL_AI_API_KEY",
    "GOOGLE_API_KEY",
    "HEYGEN_KEY",
    "GH_TOKEN",
    "INSTAGRAM_ACCESS_TOKEN",
)


def _collect_secret_values(backend) -> list[str]:
    """Gather all configured secret values (never printed) solely for output redaction."""
    key_names: set[str] = set(_EXTRA_SECRET_KEY_ALIASES)
    for provider in PROVIDERS.values():
        for spec in provider.keys:
            if spec.secret:
                key_names.add(spec.name)

    secrets: set[str] = set()
    for name in key_names:
        try:
            val = backend.get(name)
        except Exception:
            continue
        if not val:
            continue
        cleaned = val.strip()
        if len(cleaned) >= 6:
            secrets.add(cleaned)
            encoded = urllib.parse.quote(cleaned, safe="")
            if encoded and len(encoded) >= 6:
                secrets.add(encoded)
    # Longest first so partial overlaps redact cleanly
    return sorted(secrets, key=len, reverse=True)


def _redact_text(text: str, secret_values: list[str]) -> str:
    out = text
    for secret in secret_values:
        if secret and secret in out:
            out = out.replace(secret, "[REDACTED]")
    return out


def _redact_obj(obj: Any, secret_values: list[str]) -> Any:
    if isinstance(obj, str):
        return _redact_text(obj, secret_values)
    if isinstance(obj, dict):
        return {str(k): _redact_obj(v, secret_values) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_obj(item, secret_values) for item in obj]
    if isinstance(obj, tuple):
        return [_redact_obj(item, secret_values) for item in obj]
    return obj


def _format_error(exc: Exception, secret_values: list[str]) -> str:
    if isinstance(exc, HttpSafetyError):
        parts = [exc.code]
        if exc.status_code is not None:
            parts.append(f"HTTP {exc.status_code}")
        if exc.hint:
            parts.append(exc.hint)
        return _redact_text(" — ".join(parts), secret_values)
    return _redact_text(f"{type(exc).__name__}: {exc}", secret_values)


def _social_configured(ctx: DirectContext, platform: str) -> tuple[bool, list[str]]:
    if platform == "youtube":
        keys = ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
        missing = [k for k in keys if not ctx.get_key(k)]
        return (len(missing) == 0, missing)
    if platform == "instagram":
        token = ctx.get_key("IG_ACCESS_TOKEN", "INSTAGRAM_ACCESS_TOKEN")
        if not token:
            return (False, ["IG_ACCESS_TOKEN"])
        if not token.startswith("IG") and not ctx.get_key("IG_USER_ID", "INSTAGRAM_ACCOUNT_ID"):
            return (False, ["IG_USER_ID"])
        return (True, [])
    if platform == "linkedin":
        return (bool(ctx.get_key("LINKEDIN_ACCESS_TOKEN")), [] if ctx.get_key("LINKEDIN_ACCESS_TOKEN") else ["LINKEDIN_ACCESS_TOKEN"])
    if platform == "x":
        return (bool(ctx.get_key("X_ACCESS_TOKEN")), [] if ctx.get_key("X_ACCESS_TOKEN") else ["X_ACCESS_TOKEN"])
    if platform == "tiktok":
        return (bool(ctx.get_key("TIKTOK_ACCESS_TOKEN")), [] if ctx.get_key("TIKTOK_ACCESS_TOKEN") else ["TIKTOK_ACCESS_TOKEN"])
    return (False, [])


def _summarize_social(platform: str, payload: dict[str, Any]) -> str:
    acct = payload.get("account") if isinstance(payload.get("account"), dict) else {}
    if platform == "youtube":
        return f"channel={acct.get('title') or acct.get('channel_id') or 'ok'}"
    if platform == "instagram":
        return f"account={acct.get('username') or acct.get('user_id') or 'ok'}"
    if platform == "linkedin":
        return f"member={acct.get('name') or acct.get('person_urn') or 'ok'}"
    if platform == "x":
        return f"user={acct.get('username') or acct.get('id') or 'ok'} ({acct.get('auth_mode') or 'auth'})"
    if platform == "tiktok":
        return f"user={acct.get('display_name') or acct.get('open_id') or 'ok'}"
    return "ok"


def _check_ai_provider(
    ctx: DirectContext,
    provider: str,
    *,
    timeout: float,
) -> tuple[str, str, dict[str, Any] | None]:
    """Run one strictly read-only $0 metadata/quota GET request when configured."""
    if provider == "elevenlabs":
        key = ctx.get_key("ELEVENLABS_API_KEY", "ELEVENLABS_KEY")
        if not key:
            return ("skipped_unconfigured", "missing ELEVENLABS_API_KEY", None)
        base = ctx.base_url("elevenlabs", "https://api.elevenlabs.io")
        resp = http_request("GET", f"{base}/v1/user", headers={"xi-api-key": key, "Accept": "application/json"}, timeout=timeout)
        data = resp.json() if isinstance(resp.json(), dict) else {}
        sub = data.get("subscription") if isinstance(data.get("subscription"), dict) else {}
        tier = sub.get("tier") or "active"
        used = sub.get("character_count")
        limit = sub.get("character_limit")
        detail = f"HTTP {resp.status}, tier={tier}" + (f", chars={used}/{limit}" if used is not None and limit is not None else "")
        return ("pass", detail, {"status_code": resp.status, "tier": tier, "character_count": used, "character_limit": limit})

    if provider == "openai":
        key = ctx.get_key("OPENAI_API_KEY")
        if not key:
            return ("skipped_unconfigured", "missing OPENAI_API_KEY", None)
        base = ctx.base_url("openai", "https://api.openai.com")
        resp = http_request("GET", f"{base}/v1/models", headers={"Authorization": f"Bearer {key}", "Accept": "application/json"}, timeout=timeout)
        data = resp.json() if isinstance(resp.json(), dict) else {}
        models = data.get("data") if isinstance(data.get("data"), list) else []
        return ("pass", f"HTTP {resp.status}, models={len(models)}", {"status_code": resp.status, "model_count": len(models)})

    if provider == "gemini":
        key = ctx.get_key("GEMINI_API_KEY", "GOOGLE_API_KEY")
        if not key:
            return ("skipped_unconfigured", "missing GEMINI_API_KEY", None)
        base = ctx.base_url("gemini", "https://generativelanguage.googleapis.com")
        resp = http_request(
            "GET",
            f"{base}/v1beta/models?pageSize=1",
            headers={"x-goog-api-key": key, "Accept": "application/json"},
            timeout=timeout,
        )
        data = resp.json() if isinstance(resp.json(), dict) else {}
        models = data.get("models") if isinstance(data.get("models"), list) else []
        return ("pass", f"HTTP {resp.status}, listed={len(models)}", {"status_code": resp.status, "listed": len(models)})

    if provider == "heygen":
        key = ctx.get_key("HEYGEN_API_KEY", "HEYGEN_KEY")
        if not key:
            return ("skipped_unconfigured", "missing HEYGEN_API_KEY", None)
        base = ctx.base_url("heygen", "https://api.heygen.com")
        heygen_me_path = "/" + "/".join(("v3", "users", "me"))
        resp = http_request(
            "GET",
            f"{base}{heygen_me_path}",
            headers={"X-Api-Key": key, "Accept": "application/json"},
            timeout=timeout,
        )
        data = resp.json() if isinstance(resp.json(), dict) else {}
        inner = data.get("data") if isinstance(data.get("data"), dict) else data
        uid = inner.get("user_id") or inner.get("id")
        detail = f"HTTP {resp.status}" + (f", user_id={uid}" if uid else "")
        return ("pass", detail, {"status_code": resp.status, "user_id": uid})

    if provider == "freesound":
        key = ctx.get_key("FREESOUND_API_KEY")
        if not key:
            return ("skipped_unconfigured", "missing FREESOUND_API_KEY", None)
        base = ctx.base_url("freesound", "https://freesound.org")
        resp = http_request(
            "GET",
            f"{base}/apiv2/search/text/?query=click&page_size=1",
            headers={"Authorization": f"Token {key}", "Accept": "application/json"},
            timeout=timeout,
        )
        data = resp.json() if isinstance(resp.json(), dict) else {}
        count = data.get("count")
        return ("pass", f"HTTP {resp.status}, matches={count}", {"status_code": resp.status, "count": count})

    if provider == "fal":
        key = ctx.get_key("FAL_KEY", "FAL_AI_API_KEY")
        if not key:
            return ("skipped_unconfigured", "missing FAL_KEY", None)
        base = ctx.base_url("fal_api", "https://api.fal.ai")
        resp = http_request(
            "GET",
            f"{base}/v1/models?limit=1",
            headers={"Authorization": f"Key {key}", "Accept": "application/json"},
            timeout=timeout,
        )
        data = resp.json() if isinstance(resp.json(), dict) else {}
        models = data.get("models") if isinstance(data.get("models"), list) else []
        return ("pass", f"HTTP {resp.status}, listed={len(models)}", {"status_code": resp.status, "listed": len(models)})

    if provider == "github":
        key = ctx.get_key("GITHUB_TOKEN", "GH_TOKEN")
        if not key:
            return ("skipped_unconfigured", "missing GITHUB_TOKEN", None)
        base = ctx.base_url("github", "https://api.github.com")
        resp = http_request(
            "GET",
            f"{base}/user",
            headers={
                "Authorization": f"Bearer {key}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=timeout,
        )
        data = resp.json() if isinstance(resp.json(), dict) else {}
        login = data.get("login")
        return ("pass", f"HTTP {resp.status}, login={login or 'ok'}", {"status_code": resp.status, "login": login})

    raise ValueError(f"Unknown AI/research provider: {provider}")


def _check_companion(ctx: DirectContext, service: str) -> tuple[str, str, dict[str, Any] | None]:
    if service == "studio":
        missing = [
            k
            for k in ("STUDIO_URL", "STUDIO_ACCESS_CLIENT_ID", "STUDIO_ACCESS_CLIENT_SECRET")
            if not ctx.get_key(k)
        ]
        if missing:
            return ("skipped_unconfigured", f"missing {', '.join(missing)}", None)
        res = studio_api.studio_status(ctx)
        return (
            "pass",
            f"HTTP {res.get('status_code', 200)} (/api/freshness, /api/me, /api/store/status)",
            {"status_code": res.get("status_code"), "url": res.get("url")},
        )

    if service == "comment-dm":
        missing = [k for k in ("IGDM_BASE_URL", "IGDM_AGENT_API_TOKEN") if not ctx.get_key(k)]
        if missing:
            return ("skipped_unconfigured", f"missing {', '.join(missing)}", None)
        res = comment_dm.dm_status(ctx)
        return (
            "pass",
            f"HTTP {res.get('status_code', 200)}, rules={res.get('rule_count', 0)}",
            {"status_code": res.get("status_code"), "rule_count": res.get("rule_count"), "url": res.get("url")},
        )

    raise ValueError(f"Unknown companion service: {service}")


def run_live_readonly_smoke(
    workspace: Path,
    *,
    backend_name: str = "env",
    allow_process_env: bool = True,
    timeout: float = 20.0,
) -> dict[str, Any]:
    """Execute strictly read-only live checks across all configured providers."""
    started = time.monotonic()
    ws = Path(workspace).expanduser().resolve()
    raw_backend = open_backend(backend_name, workspace_root=ws, allow_process_env=allow_process_env)
    backend = _ReadOnlyBackendProxy(raw_backend)
    secret_values = _collect_secret_values(backend)
    ctx = DirectContext(workspace=ws, backend=backend, state_root=ws / ".state")

    checks: list[dict[str, Any]] = []

    # 1. Social platforms (read-only auth_check; allow_refresh=False guarantees zero credential writes)
    for platform in ("youtube", "instagram", "linkedin", "x", "tiktok"):
        t0 = time.monotonic()
        configured, missing = _social_configured(ctx, platform)
        if not configured:
            checks.append(
                {
                    "category": "social",
                    "provider": platform,
                    "status": "skipped_unconfigured",
                    "elapsed_s": round(time.monotonic() - t0, 2),
                    "detail": f"missing {', '.join(missing)}",
                }
            )
            continue
        try:
            res = _call_social_auth_check(ctx, platform)
            checks.append(
                {
                    "category": "social",
                    "provider": platform,
                    "status": "pass",
                    "elapsed_s": round(time.monotonic() - t0, 2),
                    "detail": _summarize_social(platform, res),
                }
            )
        except Exception as exc:
            checks.append(
                {
                    "category": "social",
                    "provider": platform,
                    "status": "fail",
                    "elapsed_s": round(time.monotonic() - t0, 2),
                    "detail": _format_error(exc, secret_values),
                }
            )

    # 2. AI & research providers (read-only $0 GET metadata/quota endpoints)
    for provider in ("elevenlabs", "openai", "gemini", "heygen", "freesound", "fal", "github"):
        t0 = time.monotonic()
        try:
            status, detail, meta = _check_ai_provider(ctx, provider, timeout=timeout)
            entry: dict[str, Any] = {
                "category": "ai-research",
                "provider": provider,
                "status": status,
                "elapsed_s": round(time.monotonic() - t0, 2),
                "detail": detail,
            }
            if meta:
                entry["meta"] = meta
            checks.append(entry)
        except Exception as exc:
            checks.append(
                {
                    "category": "ai-research",
                    "provider": provider,
                    "status": "fail",
                    "elapsed_s": round(time.monotonic() - t0, 2),
                    "detail": _format_error(exc, secret_values),
                }
            )

    # 3. Companion services (read-only status/inbox checks)
    for service in ("studio", "comment-dm"):
        t0 = time.monotonic()
        try:
            status, detail, meta = _check_companion(ctx, service)
            entry = {
                "category": "companion",
                "provider": service,
                "status": status,
                "elapsed_s": round(time.monotonic() - t0, 2),
                "detail": detail,
            }
            if meta:
                entry["meta"] = meta
            checks.append(entry)
        except Exception as exc:
            checks.append(
                {
                    "category": "companion",
                    "provider": service,
                    "status": "fail",
                    "elapsed_s": round(time.monotonic() - t0, 2),
                    "detail": _format_error(exc, secret_values),
                }
            )

    pass_count = sum(1 for c in checks if c["status"] == "pass")
    fail_count = sum(1 for c in checks if c["status"] == "fail")
    skip_count = sum(1 for c in checks if c["status"] == "skipped_unconfigured")

    report = {
        "schema_version": 1,
        "mode": "live-readonly",
        "read_only": True,
        "estimated_spend_usd": 0.0,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "workspace": str(ws),
        "backend": backend.name,
        "passed": fail_count == 0,
        "counts": {
            "pass": pass_count,
            "fail": fail_count,
            "skipped": skip_count,
        },
        "elapsed_s": round(time.monotonic() - started, 2),
        "checks": checks,
    }
    return _redact_obj(report, secret_values)


def _print_table(report: dict[str, Any]) -> None:
    overall = "PASS" if report.get("passed") else "FAIL"
    counts = report.get("counts") or {}
    print(
        f"[{overall}] Live read-only smoke check ($0 spend, zero writes) — "
        f"pass={counts.get('pass', 0)} fail={counts.get('fail', 0)} skipped={counts.get('skipped', 0)} "
        f"({report.get('elapsed_s', 0.0)}s)"
    )
    print(f"  {'CATEGORY':12s} {'PROVIDER':14s} {'STATUS':8s} {'TIME':>6s}  DETAIL")
    print(f"  {'-' * 12} {'-' * 14} {'-' * 8} {'-' * 6}  {'-' * 36}")
    for row in report.get("checks", []):
        raw_st = row.get("status", "unknown")
        label = "SKIPPED" if raw_st == "skipped_unconfigured" else str(raw_st).upper()
        print(
            f"  {row.get('category', ''):12s} {row.get('provider', ''):14s} "
            f"{label:8s} {row.get('elapsed_s', 0.0):5.2f}s  {row.get('detail', '')}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    parser.add_argument(
        "--live-readonly",
        action="store_true",
        help="Required explicit opt-in to query configured live providers (100% read-only, $0 spend)",
    )
    parser.add_argument("--workspace", type=Path, default=None, help="Creator workspace directory (default: cwd)")
    parser.add_argument("--backend", default="env", help="Credential backend (default: env)")
    parser.add_argument("--no-process-env", action="store_true", help="Read workspace .env only (ignore process env)")
    parser.add_argument("--timeout", type=float, default=20.0, help="HTTP timeout per request in seconds (default: 20)")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON report")
    parser.add_argument("--out", type=Path, default=None, help="Write dated JSON receipt to this path")
    args = parser.parse_args(argv)

    if not args.live_readonly:
        refusal = {
            "ok": False,
            "error": "opt_in_required",
            "flag_required": "--live-readonly",
            "message": (
                "Refused: live read-only provider smoke checks are strictly opt-in. "
                "Re-run with --live-readonly to query configured providers (100% read-only, $0 spend, zero writes/posts)."
            ),
        }
        if args.json:
            print(json.dumps(refusal, indent=2))
        else:
            print(refusal["message"], file=sys.stderr)
        return 2

    ws = args.workspace.expanduser().resolve() if args.workspace is not None else Path.cwd().resolve()
    report = run_live_readonly_smoke(
        ws,
        backend_name=args.backend,
        allow_process_env=not args.no_process_env,
        timeout=args.timeout,
    )

    if args.out is not None:
        out_path = args.out.expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_table(report)
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
