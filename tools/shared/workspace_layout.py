"""Unified split/embedded workspace layout and neutral creator profile access."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from tools.shared.creator_context import ConfigError
from tools.shared.paths import repo_root, split_workspace_root

WorkspaceMode = Literal["split", "embedded"]


@dataclass(frozen=True)
class WorkspaceLayout:
    mode: WorkspaceMode
    workspace_root: Path
    projects_dir: Path
    archive_dir: Path
    brand_dir: Path
    banks_dir: Path
    ledgers_dir: Path
    calendar_dir: Path
    inbox_dir: Path
    state_dir: Path
    generation_overrides_path: Path
    post_queue_path: Path
    releases_path: Path
    presenter_profile_path: Path
    voice_presets_path: Path


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _resolve_slot(base: Path, raw: str) -> Path:
    candidate = Path(raw)
    return (candidate if candidate.is_absolute() else base / candidate).resolve()


def _load_split_config(split_root: Path) -> Mapping[str, Any]:
    # Lazy import keeps plain system Python callers (for example embedded spend_gate)
    # working without requiring jsonschema unless split mode is actually active.
    from tools.workspace.creator.schema import load_v2

    return load_v2(split_root / "creator.json").data


def _embedded_brand_dir(ws_root: Path) -> Path:
    design_systems = ws_root / "4-Resources/design-systems"
    if design_systems.is_dir():
        candidates = sorted(
            entry for entry in design_systems.iterdir()
            if entry.is_dir() and not entry.is_symlink() and not entry.name.startswith(".")
        )
        for entry in candidates:
            if (entry / "DESIGN.md").is_file():
                return entry
        if candidates:
            return candidates[0]
    return design_systems / "default"


def is_split_mode(start: Path | None = None) -> bool:
    """Return True when a split creator.json workspace is active."""
    return split_workspace_root(start) is not None


def resolve_layout(start: Path | None = None) -> WorkspaceLayout:
    """Resolve canonical workspace paths for split creator mode or embedded checkout mode."""
    split = split_workspace_root(start)
    if split is not None:
        data = _load_split_config(split)
        ws_cfg = data.get("workspace") or {}
        raw_root = ws_cfg.get("root")
        raw_state = ws_cfg.get("state_root")
        if not isinstance(raw_root, str) or not raw_root.strip():
            raise ConfigError("missing_creator_field", "workspace.root")
        if not isinstance(raw_state, str) or not raw_state.strip():
            raise ConfigError("missing_creator_field", "workspace.state_root")
        ws_root = _resolve_slot(split, raw_root)
        state_dir = _resolve_slot(split, raw_state)
        raw_archive = ws_cfg.get("archive_root")
        archive_dir = (
            _resolve_slot(split, raw_archive)
            if isinstance(raw_archive, str) and raw_archive.strip()
            else ws_root / "archive"
        )
        brand_dir = ws_root / "brand"
        calendar_dir = ws_root / "calendar"
        return WorkspaceLayout(
            mode="split",
            workspace_root=ws_root,
            projects_dir=ws_root / "projects",
            archive_dir=archive_dir,
            brand_dir=brand_dir,
            banks_dir=ws_root / "banks",
            ledgers_dir=ws_root / "ledgers",
            calendar_dir=calendar_dir,
            inbox_dir=ws_root / "inbox",
            state_dir=state_dir,
            generation_overrides_path=ws_root / "generation-overrides.json",
            post_queue_path=calendar_dir / "post-queue.jsonl",
            releases_path=ws_root / "releases.yaml",
            presenter_profile_path=brand_dir / "presenter-profile.yaml",
            voice_presets_path=brand_dir / "voice-presets.yaml",
        )

    ws_root = repo_root(start) / "workspace"
    brand_dir = _embedded_brand_dir(ws_root)
    calendar_dir = ws_root / "4-Resources/content-calendar"
    presenter_dir = ws_root / "4-Resources/presenter"
    return WorkspaceLayout(
        mode="embedded",
        workspace_root=ws_root,
        projects_dir=ws_root / "1-Projects",
        archive_dir=ws_root / "5-Archive",
        brand_dir=brand_dir,
        banks_dir=ws_root / "4-Resources",
        ledgers_dir=ws_root / "2-Areas/content-creation/ledgers",
        calendar_dir=calendar_dir,
        inbox_dir=ws_root / "0-Inbox",
        state_dir=ws_root / ".state",
        generation_overrides_path=ws_root / "generation-overrides.json",
        post_queue_path=calendar_dir / "post-queue.jsonl",
        releases_path=ws_root / "2-Areas/content-creation/releases.yaml",
        presenter_profile_path=presenter_dir / "presenter-profile.yaml",
        voice_presets_path=presenter_dir / "voice-presets.yaml",
    )


def require_profile_field(profile: Mapping[str, Any], field: str) -> Any:
    """Return a non-empty field from creator_profile() or raise ConfigError."""
    current: Any = profile
    for part in field.split("."):
        if not isinstance(current, Mapping) or part not in current:
            raise ConfigError("missing_creator_field", field)
        current = current[part]
    if (
        current is None
        or (isinstance(current, str) and not current.strip())
        or (isinstance(current, (dict, list, tuple)) and not current)
    ):
        raise ConfigError("missing_creator_field", field)
    return current


def creator_profile(
    start: Path | None = None,
    *,
    required: Iterable[str] = (),
) -> dict[str, Any]:
    """Return the active creator profile; split mode never falls back to personal defaults."""
    split = split_workspace_root(start)
    if split is not None:
        data = _load_split_config(split)
        creator = _plain(data.get("creator") or {})
        brands = _plain(data.get("brands") or {})
        channels = _plain(data.get("channels") or {})
        storage = _plain(data.get("storage") or {})
        review_destinations = _plain(storage.get("review_destinations") or {})

        creator_id = creator.get("id")
        name = creator.get("name")
        timezone_name = creator.get("timezone")
        brand_id = next(iter(brands), None)
        brand = brands.get(brand_id) if brand_id is not None else None
        brand_name = brand.get("name") if isinstance(brand, Mapping) else None

        handles: dict[str, str] = {}
        for channel in channels.values():
            if not isinstance(channel, Mapping):
                continue
            platform = channel.get("platform")
            handle = channel.get("handle")
            if isinstance(platform, str) and isinstance(handle, str) and handle.strip():
                handles.setdefault(platform, handle.strip())

        profile: dict[str, Any] = {
            "mode": "split",
            "creator_id": creator_id,
            "name": name,
            "timezone": timezone_name,
            "brand_id": brand_id,
            "brand_name": brand_name,
            "brand": brand,
            "brands": brands,
            "channels": channels,
            "handles": handles,
            "handle": next(iter(handles.values()), None),
            "review_destinations": review_destinations,
            "studio_url": review_destinations.get("studio"),
        }
        for core_field in ("creator_id", "name", "timezone", "brand_id", "brand_name"):
            require_profile_field(profile, core_field)
        for field in required:
            require_profile_field(profile, field)
        return profile

    layout = resolve_layout(start)
    emb_path = layout.brand_dir / "creator-embedded.json"
    emb: dict[str, Any] = {}
    if emb_path.is_file():
        import json

        loaded = json.loads(emb_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            emb = loaded
    handles = dict(emb.get("handles") or {}) if isinstance(emb.get("handles"), Mapping) else {}
    handle_labels = dict(emb.get("handle_labels") or {}) if isinstance(emb.get("handle_labels"), Mapping) else {}
    default_accounts = (
        dict(emb.get("default_accounts") or {})
        if isinstance(emb.get("default_accounts"), Mapping)
        else {k: handles[k] for k in ("x", "linkedin", "instagram") if k in handles}
    )
    raw_aliases = emb.get("account_aliases") if isinstance(emb.get("account_aliases"), Mapping) else {}
    account_aliases = {
        k: tuple(str(x) for x in v)
        for k, v in raw_aliases.items()
        if isinstance(k, str) and isinstance(v, list)
    }
    profile = {
        "mode": "embedded",
        "creator_id": emb.get("creator_id"),
        "name": emb.get("name"),
        "timezone": emb.get("timezone") or "America/Los_Angeles",
        "brand_id": layout.brand_dir.name,
        "brand_name": emb.get("brand_name") or layout.brand_dir.name,
        "byline": emb.get("byline") or emb.get("brand_name") or emb.get("name") or layout.brand_dir.name,
        "byline_short": emb.get("byline_short") or str(emb.get("byline") or emb.get("name") or layout.brand_dir.name).lower(),
        "brand": None,
        "brands": {},
        "channels": {},
        "handles": handles,
        "handle_labels": handle_labels,
        "default_accounts": default_accounts,
        "account_aliases": account_aliases,
        "handle": emb.get("handle") or next(iter(handles.values()), None),
        "youtube_channel_id": emb.get("youtube_channel_id"),
        "youtube_vlogs_handle": emb.get("youtube_vlogs_handle"),
        "instagram_user_id": emb.get("instagram_user_id"),
        "linkedin_client_id": emb.get("linkedin_client_id"),
        "linkedin_profile_slug": emb.get("linkedin_profile_slug"),
        "comment_dm_base_url": emb.get("comment_dm_base_url"),
        "backup_root": emb.get("backup_root"),
        "review_destinations": {},
        "studio_url": emb.get("studio_url"),
    }
    for field in required:
        require_profile_field(profile, field)
    return profile
