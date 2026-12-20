"""First-time-user 60-second onboarding wizard (`cs setup`).

Scaffolds a split creator workspace using local editorial tooling (with optional
BYOK API keys and OAuth accounts added later), checks local Tier 0-3 readiness
via `cs doctor`, prints one copy-pasteable OS install command for any missing
local binaries, optionally jumps straight into `cs connect <provider>`, and
suggests three immediate next commands.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Any, Callable, Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tools.workspace.creator.connect import CONNECT_GUIDES, run_connect
from tools.workspace.creator.doctor import run_doctor
from tools.workspace.creator.scaffold import init_workspace
from tools.shared.http_safety import HttpSafetyError

_CORE_LOCAL_BINARIES: tuple[str, ...] = ("ffmpeg", "node", "whisper-cli", "yt-dlp")

_DARWIN_BREW_FORMULAS: dict[str, str] = {
    "ffmpeg": "ffmpeg",
    "node": "node@22",
    "whisper-cli": "whisper-cpp",
    "yt-dlp": "yt-dlp",
}

_WINDOWS_WINGET_IDS: dict[str, str] = {
    "ffmpeg": "Gyan.FFmpeg",
    "node": "OpenJS.NodeJS.LTS",
    "yt-dlp": "yt-dlp.yt-dlp",
}


def _valid_iana_tz(candidate: str | None) -> str | None:
    if not candidate or not isinstance(candidate, str):
        return None
    cleaned = candidate.strip().lstrip(":")
    if not cleaned:
        return None
    for prefix in ("posix/", "right/"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
    if cleaned in ("localtime", "posixrules") or cleaned.split("/")[0] in ("posix", "right"):
        return None
    try:
        ZoneInfo(cleaned)
        return cleaned
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        return None


def detect_local_timezone(
    *,
    env: Mapping[str, str] | None = None,
    localtime_path: str | Path = "/etc/localtime",
) -> str:
    """Detect a valid IANA timezone from TZ env or /etc/localtime, defaulting to Etc/UTC."""
    source_env = os.environ if env is None else env
    tz_env = _valid_iana_tz(source_env.get("TZ"))
    if tz_env:
        return tz_env

    try:
        resolved = os.path.realpath(str(localtime_path))
    except OSError:
        resolved = ""
    marker = "zoneinfo/"
    if marker in resolved:
        suffix = resolved.split(marker, 1)[1].strip("/")
        tz_link = _valid_iana_tz(suffix)
        if tz_link:
            return tz_link

    return "Etc/UTC"


def _build_local_install_command(os_key: str, missing_binaries: list[str]) -> str | None:
    """Return a valid, copy-pasteable shell command (never mixing comments with `&&` or `;`)."""
    if not missing_binaries:
        return None

    if os_key == "darwin":
        formulas = [_DARWIN_BREW_FORMULAS[b] for b in missing_binaries if b in _DARWIN_BREW_FORMULAS]
        return f"brew install {' '.join(formulas)}" if formulas else None

    if os_key == "windows":
        parts = [f"winget install {_WINDOWS_WINGET_IDS[b]}" for b in missing_binaries if b in _WINDOWS_WINGET_IDS]
        return " ; ".join(parts) if parts else None

    # linux / other POSIX
    cmds: list[str] = []
    if "ffmpeg" in missing_binaries:
        cmds.append("sudo apt install -y ffmpeg")
    if "node" in missing_binaries:
        cmds.append("nvm install 22")
    if "yt-dlp" in missing_binaries:
        cmds.append("uv tool install yt-dlp")
    return " && ".join(cmds) if cmds else None


def _build_local_install_notes(os_key: str, missing_binaries: list[str]) -> list[str]:
    """Return optional human-readable notes that are not part of the executable shell command."""
    notes: list[str] = []
    if os_key != "darwin" and "whisper-cli" in missing_binaries:
        notes.append(
            "Optional offline transcription (whisper-cli): build whisper.cpp "
            "(https://github.com/ggml-org/whisper.cpp) or use `cs transcribe` with OPENAI_API_KEY."
        )
    return notes


def _summarize_tiers(doctor_report: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    unlocked = set(doctor_report.get("unlocked_tiers") or [])
    binaries = doctor_report.get("binaries") or {}
    providers = doctor_report.get("providers") or {}

    configured_providers = sorted(
        pid for pid, info in providers.items() if isinstance(info, Mapping) and info.get("configured")
    )

    missing_t1 = [name for name in ("node", "npx", "ffmpeg") if not (binaries.get(name) or {}).get("available")]
    missing_t2 = [name for name in ("ffmpeg", "ffprobe") if not (binaries.get(name) or {}).get("available")]
    optional_t2_missing = [name for name in ("whisper-cli", "yt-dlp") if not (binaries.get(name) or {}).get("available")]

    t1_detail = "HyperFrames HTML/CSS/Canvas motion graphics ready" if "tier-1-motion" in unlocked else (
        f"Install {', '.join(missing_t1)} to unlock HyperFrames motion graphics"
    )
    if "tier-2-media" in unlocked:
        t2_detail = "FFmpeg/FFprobe editing & mixing ready"
        if optional_t2_missing:
            t2_detail += f" (optional: {', '.join(optional_t2_missing)})"
    else:
        t2_detail = f"Install {', '.join(missing_t2)} to unlock local editing & mixing"

    t3_detail = (
        f"{len(configured_providers)} provider(s) configured ({', '.join(configured_providers)})"
        if configured_providers
        else "Optional — run `cs connect <provider>` whenever you want direct API or publishing support"
    )

    return {
        "tier-0-core": {
            "label": "Tier 0 — Core Editorial (Local)",
            "ready": "tier-0-core" in unlocked,
            "detail": (
                "Planning, scripts, social posts, humanizer, Crate, Review Pages"
                if "tier-0-core" in unlocked
                else "Install Python 3.11+ with core dependencies (`uv tool install .`)"
            ),
        },
        "tier-1-motion": {
            "label": "Tier 1 — Motion Graphics",
            "ready": "tier-1-motion" in unlocked,
            "detail": t1_detail,
        },
        "tier-2-media": {
            "label": "Tier 2 — Local Media & Editing",
            "ready": "tier-2-media" in unlocked,
            "detail": t2_detail,
        },
        "tier-3-connected": {
            "label": "Tier 3 — Connected Accounts & Apps",
            "ready": "tier-3-connected" in unlocked,
            "detail": t3_detail,
        },
    }


def _safe_prompt(prompt_fn: Callable[[str], str], message: str) -> str:
    try:
        return prompt_fn(message)
    except EOFError:
        return ""


def _invoke_connect(
    provider: str,
    ws: Path,
    *,
    backend: str,
    connect_fn: Callable[..., Any] | None,
    prompt_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> dict[str, Any]:
    if connect_fn is not None:
        try:
            res = connect_fn(provider, ws, backend_name=backend)
        except TypeError:
            try:
                res = connect_fn(provider, ws)
            except TypeError:
                res = connect_fn(provider)
        return res if isinstance(res, dict) else {"ok": bool(res), "provider": provider}

    try:
        return run_connect(
            provider,
            ws,
            backend_name=backend,
            prompt_plain=prompt_fn,
            output_fn=output_fn,
        )
    except HttpSafetyError as err:
        output_fn(f"Could not connect '{provider}': {err.hint or err.code}")
        return {"ok": False, "provider": provider, "error": err.code, "hint": err.hint}


def run_setup_wizard(
    *,
    target_dir: str | Path | None = None,
    creator_name: str | None = None,
    brand_name: str | None = None,
    timezone_name: str | None = None,
    non_interactive: bool = False,
    backend: str = "env",
    prompt_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
    connect_fn: Callable[..., Any] | None = None,
    allow_process_env: bool = True,
    which_fn: Callable[[str], str | None] | None = None,
    version_fn: Callable[[tuple[str, ...]], str | None] | None = None,
    has_module_fn: Callable[[str], bool] | None = None,
) -> dict[str, Any]:
    """Run the 60-second Content Studio workspace setup wizard."""
    is_interactive = (not non_interactive) and (prompt_fn is not input or sys.stdin.isatty())

    default_ws = Path(target_dir).expanduser().resolve() if target_dir is not None else Path.cwd().resolve()
    default_creator = (creator_name or "Creator").strip() or "Creator"
    default_brand = (brand_name or "Main Channel").strip() or "Main Channel"
    default_tz = (timezone_name or detect_local_timezone()).strip() or "Etc/UTC"

    if is_interactive:
        output_fn("Content Studio — 60-Second Workspace Setup (Local editorial tools; BYOK keys optional)")
        output_fn("Press Enter to accept any default. Existing files are never overwritten.")
        output_fn("")

        ws_raw = _safe_prompt(prompt_fn, f"Workspace folder [{default_ws}]: ").strip()
        ws = Path(ws_raw).expanduser().resolve() if ws_raw else default_ws

        name_raw = _safe_prompt(prompt_fn, f"Creator name [{default_creator}]: ").strip()
        resolved_creator = name_raw or default_creator

        brand_raw = _safe_prompt(prompt_fn, f"Channel / Brand name [{default_brand}]: ").strip()
        resolved_brand = brand_raw or default_brand

        tz_raw = _safe_prompt(prompt_fn, f"Timezone [{default_tz}]: ").strip()
        resolved_tz = tz_raw or default_tz
        output_fn("")
    else:
        ws = default_ws
        resolved_creator = default_creator
        resolved_brand = default_brand
        resolved_tz = default_tz

    init_res = init_workspace(
        ws,
        creator_name=resolved_creator,
        timezone_name=resolved_tz,
        brand_name=resolved_brand,
    )

    doctor_kwargs: dict[str, Any] = {
        "workspace_dir": ws,
        "backend_name": backend,
        "allow_process_env": allow_process_env,
    }
    if which_fn is not None:
        doctor_kwargs["which_fn"] = which_fn
    if version_fn is not None:
        doctor_kwargs["version_fn"] = version_fn
    if has_module_fn is not None:
        doctor_kwargs["has_module_fn"] = has_module_fn

    doc = run_doctor(**doctor_kwargs)
    tiers = _summarize_tiers(doc)

    bins = doc.get("binaries") or {}
    os_key = str(doc.get("os") or "linux")
    missing_local = [b for b in _CORE_LOCAL_BINARIES if not (bins.get(b) or {}).get("available")]
    install_cmd = _build_local_install_command(os_key, missing_local)
    install_notes = _build_local_install_notes(os_key, missing_local)

    output_fn(f"Workspace ready: {ws}")
    output_fn("")
    output_fn("Readiness summary:")
    for key in ("tier-0-core", "tier-1-motion", "tier-2-media", "tier-3-connected"):
        info = tiers[key]
        badge = "READY" if info["ready"] else ("OPTIONAL" if key == "tier-3-connected" else "MISSING")
        output_fn(f"  [{badge:8s}] {info['label']} — {info['detail']}")

    if install_cmd or install_notes:
        output_fn("")
        output_fn(f"Install missing free local tools ({', '.join(missing_local)}):")
        if install_cmd:
            output_fn(f"  {install_cmd}")
        for note in install_notes:
            output_fn(f"  Note: {note}")

    connected: list[dict[str, Any]] = []
    if is_interactive:
        output_fn("")
        choice = _safe_prompt(
            prompt_fn,
            "Connect a platform or AI provider now? "
            "(Enter to skip, or type e.g. youtube, instagram, linkedin, x, tiktok, elevenlabs, fal, studio, comment-dm): ",
        ).strip()
        if choice:
            requested = [tok.strip().lower() for tok in choice.replace(",", " ").split() if tok.strip()]
            for prov in requested:
                if prov not in CONNECT_GUIDES and connect_fn is None:
                    output_fn(
                        f"Unknown provider '{prov}'. Run `cs connect --list` to see all {len(CONNECT_GUIDES)} providers."
                    )
                    connected.append({"ok": False, "provider": prov, "error": "unsupported_provider"})
                    continue
                res = _invoke_connect(
                    prov,
                    ws,
                    backend=backend,
                    connect_fn=connect_fn,
                    prompt_fn=prompt_fn,
                    output_fn=output_fn,
                )
                connected.append(res)
            if any(item.get("ok") for item in connected):
                doc = run_doctor(**doctor_kwargs)
                tiers = _summarize_tiers(doc)

    next_steps = [
        "cs project new my-first-short",
        "cs doctor",
        "cs connect youtube",
    ]
    output_fn("")
    output_fn("Try this next:")
    for cmd in next_steps:
        output_fn(f"  {cmd}")

    return {
        "ok": True,
        "workspace": str(ws),
        "creator": {
            "name": resolved_creator,
            "brand": resolved_brand,
            "timezone": resolved_tz,
        },
        "init": init_res,
        "tiers": tiers,
        "missing_local_binaries": missing_local,
        "install_command": install_cmd,
        "install_notes": install_notes,
        "doctor": doc,
        "connected": connected,
        "next_steps": next_steps,
    }
