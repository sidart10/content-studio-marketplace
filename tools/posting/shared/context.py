"""Publishing refusal, lazy workspace paths, direct credential context, and release ledger."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any, Mapping
import urllib.parse

from tools.shared.http_safety import HttpSafetyError, resolve_trusted_base_url
from tools.shared.paths import repo_root
from tools.shared.workspace_layout import is_split_mode, resolve_layout

PROJECT_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SUPPORTED_PLATFORMS: tuple[str, ...] = ("youtube", "instagram", "linkedin", "x", "tiktok")


class Refused(SystemExit):
    pass


def workspace_root(start: Path | None = None) -> Path:
    return resolve_layout(start).workspace_root


def projects_dir(start: Path | None = None) -> Path:
    return resolve_layout(start).projects_dir


def archive_dir(start: Path | None = None) -> Path:
    return resolve_layout(start).archive_dir


def posting_state_dir(start: Path | None = None) -> Path:
    layout = resolve_layout(start)
    if layout.mode == "split":
        return layout.state_dir / "posting"
    return repo_root(start) / ".state/posting"


def post_queue_path(start: Path | None = None) -> Path:
    return resolve_layout(start).post_queue_path


def releases_path(start: Path | None = None) -> Path:
    return resolve_layout(start).releases_path


def history_path(start: Path | None = None) -> Path:
    return resolve_layout(start).releases_path.parent / "history.jsonl"


def __getattr__(name: str) -> Any:
    if name == "ROOT":
        return workspace_root() if is_split_mode() else repo_root()
    if name == "PROJECTS":
        return projects_dir()
    if name == "POSTING_STATE":
        return posting_state_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_project_dir(
    ws_root: Path,
    project: str,
    *,
    require_existing: bool = False,
) -> Path:
    """Resolve a project slug safely inside `ws_root` without path traversal."""
    if not isinstance(project, str) or not project.strip():
        raise HttpSafetyError(
            "project_outside_workspace",
            "project",
            hint="Project identifier must be a non-empty slug.",
        )
    raw = project.strip()
    if (
        "\x00" in raw
        or raw.startswith(("/", "\\", "~"))
        or "\\" in raw
        or re.match(r"^[A-Za-z]:", raw)
        or ".." in raw.split("/")
    ):
        raise HttpSafetyError(
            "project_outside_workspace",
            "project",
            hint="Project identifier must stay inside the workspace.",
        )

    resolved_root = Path(ws_root).expanduser().resolve()
    if "/" in raw:
        parts = [part for part in raw.split("/") if part]
        if (
            len(parts) != 2
            or parts[0] not in ("projects", "1-Projects")
            or not PROJECT_SLUG_RE.fullmatch(parts[1])
        ):
            raise HttpSafetyError(
                "project_outside_workspace",
                "project",
                hint="Project identifier must be a valid slug or 'projects/<slug>' inside the workspace.",
            )
        candidates = [resolved_root / parts[0] / parts[1]]
    else:
        if not PROJECT_SLUG_RE.fullmatch(raw):
            raise HttpSafetyError(
                "project_outside_workspace",
                "project",
                hint=f"Invalid project slug {raw!r}.",
            )
        candidates = [resolved_root / "projects" / raw, resolved_root / "1-Projects" / raw]

    for cand in candidates:
        resolved = cand.resolve()
        if not resolved.is_relative_to(resolved_root):
            raise HttpSafetyError(
                "project_outside_workspace",
                "project",
                hint="Resolved project path escapes the workspace root.",
            )
        if resolved.is_dir():
            return resolved

    if require_existing:
        raise HttpSafetyError(
            "project_not_found",
            raw,
            hint=f"Project '{raw}' was not found inside the workspace.",
        )

    default_cand = candidates[0].resolve()
    if not default_cand.is_relative_to(resolved_root):
        raise HttpSafetyError(
            "project_outside_workspace",
            "project",
            hint="Resolved project path escapes the workspace root.",
        )
    return default_cand


@dataclass
class DirectContext:
    workspace: Path
    backend: Any
    state_root: Path
    base_urls: dict[str, str] = field(default_factory=dict)
    allow_process_env: bool = True

    def get_key(self, *names: str, default: str | None = None) -> str | None:
        for name in names:
            val = self.backend.get(name)
            if val is not None and val.strip():
                return val.strip()
        return default

    def require_key(self, *names: str, provider_hint: str) -> str:
        val = self.get_key(*names)
        if val is not None:
            return val
        primary = names[0]
        raise HttpSafetyError(
            "missing_credential",
            primary,
            hint=f"Configure {primary} for {provider_hint} in your credential backend or workspace .env.",
        )

    def base_url(self, service: str, default: str) -> str:
        env_allowed = self.allow_process_env and getattr(self.backend, "allow_process_env", True)
        return resolve_trusted_base_url(
            service,
            default,
            base_urls=self.base_urls,
            allow_process_env=env_allowed,
        )

    def project_dir(self, project_id: str | None) -> Path | None:
        if not project_id:
            return None
        cand = resolve_project_dir(self.workspace, project_id, require_existing=False)
        return cand if cand.is_dir() else None


def open_direct_context(
    workspace: Path | None = None,
    *,
    backend_name: str = "env",
    allow_process_env: bool = True,
    vault: str = "Content Studio",
    item: str = "credentials",
    base_urls: Mapping[str, str] | None = None,
) -> DirectContext:
    """Open a credential-backed direct publishing/analytics context for the active workspace."""
    from tools.workspace.creator.credentials import open_backend

    if workspace is not None:
        ws = Path(workspace).expanduser().resolve()
        state_root = resolve_layout(ws).state_dir if is_split_mode(ws) else (ws / ".state")
    else:
        layout = resolve_layout()
        ws = layout.workspace_root
        state_root = layout.state_dir
    backend = open_backend(
        backend_name,
        workspace_root=ws,
        allow_process_env=allow_process_env,
        vault=vault,
        item=item,
    )
    return DirectContext(
        workspace=ws,
        backend=backend,
        state_root=state_root,
        base_urls=dict(base_urls or {}),
        allow_process_env=allow_process_env,
    )


def require_file(path: Path, field_name: str) -> Path:
    resolved = Path(path).expanduser().resolve()
    try:
        size = resolved.stat().st_size if resolved.is_file() else None
    except OSError:
        raise HttpSafetyError("file_unreadable", field_name, hint=f"Cannot read file: {resolved}") from None
    if size is None:
        raise HttpSafetyError("file_not_found", field_name, hint=f"File does not exist: {resolved}")
    if size <= 0:
        raise HttpSafetyError("empty_file", field_name, hint=f"File is empty: {resolved}")
    return resolved


def is_https_url(value: str | None) -> bool:
    if not value or not isinstance(value, str):
        return False
    parsed = urllib.parse.urlsplit(value.strip())
    return parsed.scheme == "https" and bool(parsed.netloc)


def check_publish_guard(
    *,
    confirm_publish: bool,
    dry_run: bool | None = None,
    platform: str,
    payload: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Publishing defaults to dry-run preview unless dry_run=False or confirm_publish=True."""
    should_dry_run = (not confirm_publish) if dry_run is None else bool(dry_run)
    if not should_dry_run and confirm_publish:
        return None
    return {
        "ok": True,
        "dry_run": True,
        "approval_required": True,
        "flag_to_execute": "--confirm-publish",
        "platform": platform,
        "preview": dict(payload),
    }


def check_publish_approval(
    *,
    platform: str,
    payload: Mapping[str, Any],
    approval_id: str | None = None,
    piece: str | None = None,
    project_id: str | None = None,
    require_approval: bool = True,
) -> dict[str, Any] | None:
    """Validate spend_gate publish approval (enforced by default when executing a publish)."""
    if not require_approval:
        return None
    from tools.shared import spend_gate

    spec = {"platform": platform, **dict(payload)}
    return spend_gate.post_cover(piece or project_id, spec, approval_id)


def _releases_yaml_path(ctx: Any) -> Path:
    ws = Path(ctx.workspace).expanduser().resolve()
    if is_split_mode(ws):
        return resolve_layout(ws).releases_path
    embedded = ws / "2-Areas/content-creation/releases.yaml"
    if embedded.exists() or (ws / "2-Areas").is_dir():
        return embedded
    return Path(ctx.state_root).expanduser().resolve() / "releases.yaml"


def _sync_release_to_registry(ctx: Any, entry: Mapping[str, Any]) -> None:
    """Bridge a direct release entry into releases.yaml + history.jsonl."""
    try:
        import yaml
    except ImportError:
        return
    reg_path = _releases_yaml_path(ctx)
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    if reg_path.is_file():
        loaded = yaml.safe_load(reg_path.read_text(encoding="utf-8")) or {}
        rows = list(loaded.get("rows") or []) if isinstance(loaded, dict) else []
    else:
        rows = []

    release_id = str(entry["release_id"])
    platform = str(entry["platform"])
    url = entry.get("url")
    visibility = entry.get("visibility")
    if visibility == "inbox_draft":
        status = "draft"
    elif visibility == "private":
        status = "private"
    else:
        status = "live"

    idx = next(
        (
            i for i, r in enumerate(rows)
            if isinstance(r, dict)
            and (
                r.get("release_id") == release_id
                or (url and r.get("platform") == platform and r.get("url") == url)
            )
        ),
        None,
    )
    existing = dict(rows[idx]) if idx is not None else {}
    row: dict[str, Any] = {
        **existing,
        "release_id": existing.get("release_id") or release_id,
        "vid": entry.get("project_id") or existing.get("vid"),
        "platform": platform,
        "platform_id": str(entry["remote_id"]),
        "url": url if url is not None else existing.get("url"),
        "posted_at": existing.get("posted_at") or entry["timestamp"],
        "status": existing.get("status") if (existing.get("status") == "live" and status == "live") else status,
        "visibility": visibility,
        "title": entry.get("title") or existing.get("title"),
        "metadata": dict(entry.get("metadata") or {}),
    }
    row = {k: v for k, v in row.items() if v is not None}
    change = "updated" if idx is not None else "added"
    if idx is not None:
        rows[idx] = row
    else:
        rows.append(row)

    import os
    import tempfile

    body = yaml.safe_dump({"schema_version": 1, "rows": rows}, sort_keys=False, allow_unicode=True, width=120)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{reg_path.name}.", dir=reg_path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(body)
        os.replace(tmp_name, reg_path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise

    hist_path = reg_path.parent / "history.jsonl"
    hist_event = {
        "at": _utc_now(),
        "event": "record",
        "change": change,
        "release_id": row["release_id"],
        "vid": row.get("vid"),
        "platform": platform,
        "row": row,
    }
    with hist_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(hist_event, ensure_ascii=False, sort_keys=True) + "\n")


def load_releases(ctx: Any) -> list[dict[str, Any]]:
    path = ctx.state_root / "releases.json"
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        items = raw.get("releases") if isinstance(raw, dict) else None
        return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def load_registry_releases(ctx: Any, registry_path: Path | None = None) -> list[dict[str, Any]]:
    """Load unified release rows from releases.yaml (merging .state/releases.json when no explicit registry given)."""
    reg_path = Path(registry_path).expanduser().resolve() if registry_path is not None else _releases_yaml_path(ctx)
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    if reg_path.is_file():
        try:
            import yaml
            raw = yaml.safe_load(reg_path.read_text(encoding="utf-8")) or {}
            rows = raw.get("rows") if isinstance(raw, dict) else None
        except (ImportError, OSError, UnicodeError):
            rows = None
        if isinstance(rows, list):
            for row in rows:
                if not isinstance(row, dict):
                    continue
                plat = str(row.get("platform") or "").lower()
                rid = str(row.get("release_id") or "")
                pid = row.get("platform_id")
                remote_id = str(pid) if pid is not None and str(pid) else (rid.split("-", 1)[1] if "-" in rid else rid)
                if not plat or not remote_id:
                    continue
                seen.add((plat, remote_id))
                merged.append({
                    **row,
                    "release_id": rid or f"{plat}-{remote_id}",
                    "platform": plat,
                    "remote_id": remote_id,
                    "project_id": row.get("vid") or row.get("project_id"),
                })

    if registry_path is None:
        for rel in load_releases(ctx):
            plat = str(rel.get("platform") or "").lower()
            remote_id = str(rel.get("remote_id") or "")
            if not plat or not remote_id or (plat, remote_id) in seen:
                continue
            seen.add((plat, remote_id))
            merged.append({
                **rel,
                "release_id": str(rel.get("release_id") or f"{plat}-{remote_id}"),
                "platform": plat,
                "remote_id": remote_id,
                "vid": rel.get("vid") or rel.get("project_id"),
            })
    return merged


def record_release(
    ctx: Any,
    *,
    platform: str,
    remote_id: str,
    url: str | None = None,
    project_id: str | None = None,
    title: str | None = None,
    visibility: str | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Record a published or draft-uploaded release in `.state/releases.json` and `releases.yaml`."""
    ctx.state_root.mkdir(parents=True, exist_ok=True)
    path = ctx.state_root / "releases.json"
    releases = load_releases(ctx)
    release_id = f"{platform}-{remote_id}"
    entry = {
        "release_id": release_id,
        "timestamp": _utc_now(),
        "platform": platform,
        "remote_id": str(remote_id),
        "url": url,
        "project_id": project_id,
        "title": title,
        "visibility": visibility,
        "metadata": dict(metadata or {}),
    }
    releases = [
        r for r in releases
        if not (r.get("platform") == platform and str(r.get("remote_id")) == str(remote_id))
    ]
    releases.append(entry)
    path.write_text(json.dumps({"version": 1, "releases": releases}, indent=2) + "\n", encoding="utf-8")
    _sync_release_to_registry(ctx, entry)
    return entry


_VIDEO_SUFFIXES = frozenset({".mp4", ".mov", ".m4v", ".mkv", ".webm"})


def _normalize_platform(platform: str) -> str:
    p = (platform or "").strip().lower()
    if p not in SUPPORTED_PLATFORMS:
        raise HttpSafetyError(
            "unsupported_platform",
            "platform",
            hint=f"Unsupported platform {platform!r}; use one of: {', '.join(SUPPORTED_PLATFORMS)}.",
        )
    return p


def _check_credentials_ready(ctx: Any, platform: str) -> dict[str, Any]:
    if platform == "youtube":
        keys = ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
        missing = [k for k in keys if not ctx.backend.has(k)]
        return {"ok": not missing, "missing": missing}
    if platform == "instagram":
        from tools.posting.platforms.instagram import client as ig_client

        token = ctx.get_key("IG_ACCESS_TOKEN", "INSTAGRAM_ACCESS_TOKEN")
        if not token:
            return {"ok": False, "missing": ["IG_ACCESS_TOKEN"]}
        try:
            acct = ig_client.resolve_instagram_account(ctx, token, live=False)
        except HttpSafetyError as err:
            missing = [err.field] if err.code == "missing_credential" else []
            return {"ok": False, "missing": missing, "error": err.code, "detail": err.hint or err.code}
        return {"ok": True, "missing": [], "token_family": acct["token_family"]}
    if platform == "linkedin":
        has_token = ctx.backend.has("LINKEDIN_ACCESS_TOKEN")
        return {"ok": has_token, "missing": [] if has_token else ["LINKEDIN_ACCESS_TOKEN"]}
    if platform == "x":
        from tools.posting.platforms.x import client as x_client

        try:
            mode = x_client._x_auth_mode(ctx)
        except HttpSafetyError as err:
            return {"ok": False, "missing": [], "error": err.code, "detail": err.hint or err.code}
        if mode == "oauth1a":
            keys = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")
            missing = [k for k in keys if not ctx.backend.has(k)]
            return {"ok": not missing, "missing": missing, "auth_mode": "oauth1a"}
        has_token = ctx.backend.has("X_ACCESS_TOKEN")
        return {"ok": has_token, "missing": [] if has_token else ["X_ACCESS_TOKEN"], "auth_mode": "oauth2"}
    has_token = ctx.backend.has("TIKTOK_ACCESS_TOKEN")
    return {"ok": has_token, "missing": [] if has_token else ["TIKTOK_ACCESS_TOKEN"]}


def auth_check(
    ctx: Any,
    platform: str,
    *,
    http_fn: Any = None,
    allow_refresh: bool = False,
) -> dict[str, Any]:
    """Verify credentials against a lightweight read-only endpoint without echoing secrets."""
    from tools.shared.http_safety import http_request

    plat = _normalize_platform(platform)
    req_fn = http_fn or http_request

    if plat == "youtube":
        from tools.posting.platforms.youtube.publish import auth_check_youtube

        res = auth_check_youtube(ctx, http_fn=req_fn)
        return {
            **res,
            "scopes_note": "Requires youtube.readonly, yt-analytics.readonly, youtube.upload, youtube.force-ssl.",
        }

    if plat == "instagram":
        from tools.posting.platforms.instagram import client as ig_client

        token = ctx.require_key("IG_ACCESS_TOKEN", "INSTAGRAM_ACCESS_TOKEN", provider_hint="instagram")
        resolved = ig_client.resolve_instagram_account(ctx, token, http_fn=req_fn, live=True)
        return {
            "ok": True,
            "platform": "instagram",
            "account": {
                "id": resolved["id"],
                "user_id": resolved["user_id"],
                "username": resolved["username"],
                "account_type": resolved["account_type"],
                "token_family": resolved["token_family"],
                "configured_user_id": resolved["configured_user_id"],
            },
            "scopes_note": "Requires Creator/Business Instagram account with instagram_basic, instagram_content_publish, instagram_manage_insights.",
        }

    if plat == "linkedin":
        from tools.posting.platforms.linkedin.publish import DEFAULT_LINKEDIN_API_VERSION

        token = ctx.require_key("LINKEDIN_ACCESS_TOKEN", provider_hint="linkedin")
        li_base = ctx.base_url("linkedin", "https://api.linkedin.com")
        resp = req_fn("GET", f"{li_base}/v2/userinfo", headers={"Authorization": f"Bearer {token}"})
        data = resp.json() if isinstance(resp.json(), dict) else {}
        sub = data.get("sub")
        return {
            "ok": True,
            "platform": "linkedin",
            "account": {
                "sub": sub,
                "name": data.get("name"),
                "person_urn": f"urn:li:person:{sub}" if sub else ctx.get_key("LINKEDIN_PERSON_URN"),
                "api_version": ctx.get_key("LINKEDIN_API_VERSION", default=DEFAULT_LINKEDIN_API_VERSION),
            },
            "scopes_note": "Requires openid, profile, w_member_social (member access tokens expire every 60 days).",
        }

    if plat == "x":
        from tools.posting.platforms.x import client as x_client

        resp = x_client.x_request(ctx, "GET", "/" + "/".join(("2", "users", "me")), allow_refresh=allow_refresh, http_fn=req_fn)
        raw = resp.json() if isinstance(resp.json(), dict) else {}
        user = raw.get("data") if isinstance(raw.get("data"), dict) else raw
        return {
            "ok": True,
            "platform": "x",
            "account": {
                "id": user.get("id"),
                "username": user.get("username"),
                "name": user.get("name"),
                "auth_mode": x_client._x_auth_mode(ctx),
            },
            "scopes_note": "Supports OAuth 2.0 PKCE (tweet.read, tweet.write, users.read, offline.access, media.write) or OAuth 1.0a Read & Write.",
        }

    from tools.posting.platforms.tiktok.publish import tiktok_request

    raw = tiktok_request(
        ctx,
        "GET",
        "/v2/user/info/?fields=open_id,display_name",
        allow_refresh=allow_refresh,
        http_fn=req_fn,
    )
    user = ((raw.get("data") or {}).get("user")) if isinstance(raw.get("data"), dict) else {}
    if not isinstance(user, dict):
        user = {}
    return {
        "ok": True,
        "platform": "tiktok",
        "account": {"open_id": user.get("open_id"), "display_name": user.get("display_name")},
        "scopes_note": "Requires user.info.basic, video.list, video.upload (unaudited apps upload to creator Inbox drafts).",
    }


def publish_check(
    ctx: Any,
    *,
    platform: str,
    caption: str = "",
    media_path: Path | None = None,
    media_url: str | None = None,
) -> dict[str, Any]:
    """Preflight check for caption lint, media readiness, and credential presence."""
    from tools.posting.platforms.instagram.publish import _has_studio_r2
    from tools.writing.posts.social_text import lint_caption

    plat = _normalize_platform(platform)
    caption_lint = lint_caption(caption, plat)
    caption_ok = caption_lint["verdict"] != "FIX"
    cred_check = _check_credentials_ready(ctx, plat)

    media_ok = True
    media_detail = "optional (none supplied)"
    if plat in ("youtube", "tiktok"):
        if media_path is None:
            media_ok = False
            media_detail = f"{plat} requires a local video file via media_path"
        else:
            p = Path(media_path).expanduser().resolve()
            if not p.is_file() or p.stat().st_size <= 0:
                media_ok = False
                media_detail = f"media file missing or empty: {p}"
            else:
                media_ok = True
                media_detail = f"file ready ({p.stat().st_size} bytes)"
    elif plat == "instagram":
        if media_url is not None:
            if is_https_url(media_url):
                media_ok = True
                media_detail = "public HTTPS media_url supplied"
            else:
                media_ok = False
                media_detail = "Instagram media_url must be a valid https:// URL"
        elif media_path is not None:
            p = Path(media_path).expanduser().resolve()
            if not p.is_file() or p.stat().st_size <= 0:
                media_ok = False
                media_detail = f"media file missing or empty: {p}"
            elif _has_studio_r2(ctx):
                media_ok = True
                media_detail = f"file ready for Studio R2 store+share upload ({p.stat().st_size} bytes)"
            elif ctx.backend.has("IG_MEDIA_UPLOAD_URL"):
                media_ok = True
                media_detail = f"file ready for IG_MEDIA_UPLOAD_URL upload ({p.stat().st_size} bytes)"
            elif p.suffix.lower() in _VIDEO_SUFFIXES:
                media_ok = True
                media_detail = f"video ready for Instagram native resumable upload ({p.stat().st_size} bytes)"
            else:
                media_ok = False
                media_detail = (
                    "Instagram images require a public HTTPS media_url, IG_MEDIA_UPLOAD_URL, "
                    "or Studio R2 credentials (STUDIO_URL + STUDIO_ACCESS_CLIENT_ID + STUDIO_ACCESS_CLIENT_SECRET)"
                )
        else:
            media_ok = False
            media_detail = (
                "Instagram requires --media-url (https://...) or --media-path (video resumable upload or Studio R2)"
            )
    elif media_path is not None:
        p = Path(media_path).expanduser().resolve()
        if not p.is_file() or p.stat().st_size <= 0:
            media_ok = False
            media_detail = f"media file missing or empty: {p}"
        else:
            media_ok = True
            media_detail = f"file ready ({p.stat().st_size} bytes)"

    checks = {
        "credentials": cred_check,
        "media": {"ok": media_ok, "detail": media_detail},
        "caption": {"ok": caption_ok, "verdict": caption_lint["verdict"]},
    }
    ready = bool(cred_check["ok"] and media_ok and caption_ok)
    return {
        "ok": ready,
        "ready_to_publish": ready,
        "platform": plat,
        "checks": checks,
        "caption_lint": caption_lint,
    }
