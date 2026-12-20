"""Initialize a clean split creator workspace (`cs init`) and governed projects (`cs project new`).

Never overwrites existing user files, supports `--dry-run` preview before writes,
validates the generated `creator.json` against the v2 schema, and never embeds
secrets or personal defaults.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
from typing import Any

from tools.shared.creator_context import ConfigError
from tools.shared.paths import engine_root
from tools.workspace.creator.credentials import ensure_gitignore_entries
from tools.workspace.creator.schema import load_v2, validate_v2_data

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")


def _slugify_id(text: str, default: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", text.strip().lower()).strip("-_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"{default}-{cleaned}" if cleaned else default
    cleaned = cleaned[:64]
    return cleaned if _ID_RE.fullmatch(cleaned) else default


def _templates_dir() -> Path:
    return engine_root() / "tools/workspace/public/templates"


def _dotenv_example() -> Path:
    return engine_root() / "tools/workspace/public/.env.example"


def build_starter_config(
    *,
    creator_name: str = "Creator",
    creator_id: str | None = None,
    timezone_name: str = "Etc/UTC",
    brand_name: str = "Main Channel",
    brand_id: str | None = None,
    workspace_id: str | None = None,
) -> dict[str, Any]:
    if not creator_name.strip():
        raise ConfigError("missing:creator.name", "creator.name")
    if not timezone_name.strip():
        raise ConfigError("missing:creator.timezone", "creator.timezone")
    cid = _slugify_id(creator_id or creator_name, "creator")
    bid = _slugify_id(brand_id or brand_name, "brand")
    wid = _slugify_id(workspace_id or f"{cid}-studio", "workspace")
    return {
        "version": 2,
        "creator": {"id": cid, "name": creator_name.strip(), "timezone": timezone_name.strip()},
        "workspace": {"id": wid, "root": ".", "state_root": ".state", "archive_root": None},
        "brands": {
            bid: {
                "name": brand_name.strip() or "Main Channel",
                "taste": {
                    "voice": "brand/VOICE.md",
                    "design": "brand/DESIGN.md",
                    "director": "DIRECTOR.md",
                    "shorts": "brand/shorts-profile.md",
                    "edit": "brand/edit-profile.md",
                },
                "targets": "brand/targets.json",
                "voice": None,
                "avatar": None,
                "read_along": None,
            }
        },
        "channels": {},
        "connections": {},
        "capabilities": ["writing"],
        "storage": {
            "media_roots": [],
            "model_roots": [],
            "review_destinations": {},
        },
        "policy": {"consent": None, "approvals": None, "budget": None},
    }


def init_workspace(
    target_dir: Path,
    *,
    creator_name: str = "Creator",
    timezone_name: str = "Etc/UTC",
    brand_name: str = "Main Channel",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Scaffold a clean, v2-validated creator workspace without overwriting existing files."""
    ws = Path(target_dir).expanduser().resolve()
    cfg_data = build_starter_config(
        creator_name=creator_name,
        timezone_name=timezone_name,
        brand_name=brand_name,
    )
    cfg_path = ws / "creator.json"
    validate_v2_data(cfg_data, cfg_path)
    if cfg_path.exists() or cfg_path.is_symlink():
        # A repeat init preserves the existing config and its ownership.
        cfg_data = load_v2(cfg_path).data

    templates = _templates_dir()
    template_files: list[tuple[Path, Path]] = []
    if templates.is_dir():
        for src in sorted(templates.rglob("*")):
            if src.is_file():
                template_files.append((src, ws / src.relative_to(templates)))
    env_example = _dotenv_example()
    if env_example.is_file():
        template_files.append((env_example, ws / ".env.example"))

    directories = [
        ws / "brand",
        ws / "brand/styles",
        ws / "projects",
        ws / "banks/idea-bank",
        ws / "banks/hook-bank",
        ws / "banks/title-bank",
        ws / "banks/learnings",
        ws / "banks/content-calendar",
        ws / ".state",
    ]

    planned_files: list[str] = []
    skipped_files: list[str] = []

    owner_path = ws / ".creator-owner.json"
    bank_catalogs = [
        ws / "banks/idea-bank/catalog.json",
        ws / "banks/hook-bank/catalog.json",
        ws / "banks/title-bank/catalog.json",
        ws / "banks/content-calendar/catalog.json",
    ]

    all_targets = [cfg_path, owner_path, *(dst for _, dst in template_files), *bank_catalogs]
    for path in all_targets:
        rel = path.relative_to(ws).as_posix()
        if path.exists():
            skipped_files.append(rel)
        else:
            planned_files.append(rel)

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "workspace": str(ws),
            "would_create_dirs": [d.relative_to(ws).as_posix() for d in directories if not d.exists()],
            "would_create_files": planned_files,
            "would_skip_existing": skipped_files,
        }

    ws.mkdir(parents=True, exist_ok=True)
    for d in directories:
        d.mkdir(parents=True, exist_ok=True)

    if not cfg_path.exists():
        cfg_path.write_text(json.dumps(cfg_data, indent=2) + "\n", encoding="utf-8")

    owner_record = {
        "creator_id": cfg_data["creator"]["id"],
        "workspace_id": cfg_data["workspace"]["id"],
    }
    for owner_dir in (ws, ws / ".state"):
        marker = owner_dir / ".creator-owner.json"
        if not marker.exists():
            marker.write_text(json.dumps(owner_record, indent=2) + "\n", encoding="utf-8")

    for src, dst in template_files:
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)

    for cat in bank_catalogs:
        if not cat.exists():
            cat.write_text(json.dumps({"items": [], "generated": None}, indent=2) + "\n", encoding="utf-8")

    ensure_gitignore_entries(ws)

    return {
        "ok": True,
        "dry_run": False,
        "workspace": str(ws),
        "created_files": planned_files,
        "skipped_existing": skipped_files,
        "config_valid": True,
    }


def seed_project(
    workspace_dir: Path,
    slug: str,
    *,
    format_kind: str = "youtube-short",
    title: str | None = None,
    visual_style: str = "editorial",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create a governed project directory inside a creator workspace."""
    ws = Path(workspace_dir).expanduser().resolve()
    clean_slug = slug.strip().lower()
    if not _SLUG_RE.fullmatch(clean_slug):
        raise ConfigError("invalid_project_slug", "slug")
    if format_kind not in ("youtube-short", "youtube-longform", "vlog", "standalone-post"):
        raise ConfigError("invalid_project_format", "format")

    now = datetime.now(timezone.utc)
    prefix = "PROJ" if format_kind == "standalone-post" else "VID"
    project_id = f"{prefix}-{now.strftime('%Y-%m')}-{clean_slug}"
    projects_root = ws / "projects" if (ws / "projects").is_dir() else (ws / "1-Projects" if (ws / "1-Projects").is_dir() else ws / "projects")
    proj_dir = projects_root / project_id
    if proj_dir.exists():
        raise ConfigError("project_already_exists", "project_id")

    working_title = (title or clean_slug.replace("-", " ").title()).strip()
    manifest_lines = [
        f"project_id: {project_id}",
        f"working_title: {json.dumps(working_title)}",
        f"format: {format_kind}",
        f"visual_style: {visual_style}",
        "phase: research",
        f"created_at: {now.strftime('%Y-%m-%dT%H:%M:%SZ')}",
        "approvals:",
        "  topic_and_angle: null",
        "  script: null",
        "  visual_direction: null",
        "  rough_cut: null",
        "  packaging: null",
        "  publish: null",
    ]

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "project_id": project_id,
            "path": str(proj_dir),
            "format": format_kind,
        }

    for sub in ("research", "assets", "edit", "publish/social", "exports/master"):
        (proj_dir / sub).mkdir(parents=True, exist_ok=True)
    (proj_dir / "content-manifest.yaml").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
    (proj_dir / "research/brief.md").write_text(
        f"# Research Brief: {working_title}\n\n## Core Take\n- _(Creator's point of view in their own words)_\n\n## Three-Line Spine\n1. **Subject:**\n2. **Stakes:**\n3. **Turn:**\n\n## Verified Sources\n- \n",
        encoding="utf-8",
    )
    (proj_dir / "script.md").write_text(
        f"---\nstatus: draft\nproject_id: {project_id}\n---\n# {working_title}\n\n## Hook\n\n## Body\n\n## Close\n",
        encoding="utf-8",
    )
    if format_kind == "youtube-short":
        (proj_dir / "short-script.json").write_text(
            json.dumps({
                "project_id": project_id,
                "status": "draft",
                "title": working_title,
                "beats": [],
                "approvals": {},
            }, indent=2) + "\n",
            encoding="utf-8",
        )
    return {
        "ok": True,
        "dry_run": False,
        "project_id": project_id,
        "path": str(proj_dir),
        "format": format_kind,
    }
