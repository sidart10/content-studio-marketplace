"""Read-only capability preflight and tier classification (`cs doctor`).

Never makes network calls, never launches external apps, never mutates files,
and never prints credential values.
"""
from __future__ import annotations

from dataclasses import dataclass
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from typing import Any, Callable, Mapping

from tools.shared.paths import split_workspace_root
from tools.workspace.creator.credentials import EnvBackend, open_backend, provider_status
from tools.editing.shared.media_ops import WHISPER_MODEL_HINT, find_whisper_model
from tools.motion.runtime.gsap_resolver import resolve_gsap_script
from tools.shared.vision import vision_available


@dataclass(frozen=True)
class BinaryCheck:
    name: str
    command: tuple[str, ...]
    purpose: str
    install_hint: dict[str, str]
    min_major: int | None = None


BINARY_CHECKS: tuple[BinaryCheck, ...] = (
    BinaryCheck(
        name="uv",
        command=("uv", "--version"),
        purpose="Isolated Python tool & CLI runner",
        install_hint={
            "darwin": "brew install uv  # or: curl -LsSf https://astral.sh/uv/install.sh | sh",
            "linux": "curl -LsSf https://astral.sh/uv/install.sh | sh",
            "windows": "powershell -ExecutionPolicy ByPass -c \"irm https://astral.sh/uv/install.ps1 | iex\"",
        },
    ),
    BinaryCheck(
        name="ffmpeg",
        command=("ffmpeg", "-version"),
        purpose="Video/audio editing, mixing, and motion render encoding",
        install_hint={
            "darwin": "brew install ffmpeg",
            "linux": "sudo apt install ffmpeg  # or distro package manager",
            "windows": "winget install Gyan.FFmpeg",
        },
    ),
    BinaryCheck(
        name="ffprobe",
        command=("ffprobe", "-version"),
        purpose="Media duration, loudness, and stream inspection",
        install_hint={
            "darwin": "Included with `brew install ffmpeg`",
            "linux": "Included with `ffmpeg`",
            "windows": "Included with `winget install Gyan.FFmpeg`",
        },
    ),
    BinaryCheck(
        name="node",
        command=("node", "--version"),
        purpose="HyperFrames HTML/CSS/Canvas motion rendering (Node 22+)",
        install_hint={
            "darwin": "brew install node@22",
            "linux": "Install Node.js 22+ via nvm or NodeSource",
            "windows": "winget install OpenJS.NodeJS.LTS",
        },
        min_major=22,
    ),
    BinaryCheck(
        name="npx",
        command=("npx", "--version"),
        purpose="On-demand `hyperframes` execution",
        install_hint={
            "darwin": "Included with Node.js 22+",
            "linux": "Included with Node.js 22+",
            "windows": "Included with Node.js 22+",
        },
    ),
    BinaryCheck(
        name="yt-dlp",
        command=("yt-dlp", "--version"),
        purpose="Reference video & official B-roll research downloads (`gather-broll`, `study-reference-video`)",
        install_hint={
            "darwin": "brew install yt-dlp",
            "linux": "uv tool install yt-dlp",
            "windows": "winget install yt-dlp.yt-dlp",
        },
    ),
    BinaryCheck(
        name="whisper-cli",
        command=("whisper-cli", "--help"),
        purpose="Optional free local offline transcription & word captions (`cs media caption`)",
        install_hint={
            "darwin": "brew install whisper-cpp",
            "linux": "Build whisper.cpp or use `cs transcribe` with OPENAI_API_KEY",
            "windows": "Install whisper.cpp or use `cs transcribe` with OPENAI_API_KEY",
        },
    ),
    BinaryCheck(
        name="magick",
        command=("magick", "--version"),
        purpose="Optional image compositing & contact-sheet helpers (`design-video-thumbnail`)",
        install_hint={
            "darwin": "brew install imagemagick",
            "linux": "sudo apt install imagemagick",
            "windows": "winget install ImageMagick.ImageMagick",
        },
    ),
    BinaryCheck(
        name="rg",
        command=("rg", "--version"),
        purpose="Fast workspace search (`cs recall`, `find`)",
        install_hint={
            "darwin": "brew install ripgrep",
            "linux": "sudo apt install ripgrep",
            "windows": "winget install BurntSushi.ripgrep.MSVC",
        },
    ),
    BinaryCheck(
        name="blender",
        command=("blender", "--version"),
        purpose="Optional 3D shot rendering (`make-3d-shots`, GNU GPL external CLI)",
        install_hint={
            "darwin": "brew install --cask blender",
            "linux": "Install Blender from https://www.blender.org/download/",
            "windows": "winget install BlenderFoundation.Blender",
        },
    ),
    BinaryCheck(
        name="manim",
        command=("manim", "--version"),
        purpose="Optional math & mechanism animations (`make-math-animation`)",
        install_hint={
            "darwin": "uv tool install manim",
            "linux": "uv tool install manim",
            "windows": "uv tool install manim",
        },
    ),
    BinaryCheck(
        name="gh",
        command=("gh", "--version"),
        purpose="Optional GitHub CLI for repo research & companion app deploys",
        install_hint={
            "darwin": "brew install gh",
            "linux": "Install GitHub CLI from https://cli.github.com/",
            "windows": "winget install GitHub.cli",
        },
    ),
    BinaryCheck(
        name="op",
        command=("op", "--version"),
        purpose="Optional 1Password CLI secret backend (`--backend 1password`)",
        install_hint={
            "darwin": "brew install --cask 1password-cli",
            "linux": "Install 1Password CLI from https://developer.1password.com/docs/cli/",
            "windows": "winget install AgileBits.1Password.CLI",
        },
    ),
)

CORE_PYTHON_PACKAGES = ("yaml", "jsonschema", "PIL")
OPTIONAL_PYTHON_PACKAGES = ("keyring", "numpy")


def _os_key() -> str:
    sys_name = platform.system().lower()
    if sys_name.startswith("darwin"):
        return "darwin"
    if sys_name.startswith("win"):
        return "windows"
    return "linux"


def _parse_major(version_line: str | None) -> int | None:
    if not version_line:
        return None
    match = re.search(r"v?(\d+)\.\d+", version_line)
    return int(match.group(1)) if match else None


def _default_which(name: str) -> str | None:
    return shutil.which(name)


def _default_version(command: tuple[str, ...]) -> str | None:
    try:
        proc = subprocess.run(command, capture_output=True, text=True, check=False, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    output = (proc.stdout or proc.stderr or "").strip()
    return output.splitlines()[0].strip() if output else None


def _default_has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _inspect_workspace(workspace_dir: Path | None) -> dict[str, Any]:
    if workspace_dir is None:
        return {"detected": False, "mode": "uninitialized", "config_version": None, "config_valid": False}
    cfg = workspace_dir / "creator.json"
    if not cfg.is_file():
        return {"detected": False, "mode": "uninitialized", "config_version": None, "config_valid": False}
    try:
        raw = json.loads(cfg.read_text(encoding="utf-8"))
        version = raw.get("version") if isinstance(raw, dict) else None
    except (OSError, ValueError):
        return {"detected": True, "mode": "split", "config_version": None, "config_valid": False, "error": "config_not_json"}
    valid = False
    error = None
    try:
        if version == 2:
            from tools.workspace.creator.schema import load_v2
            load_v2(cfg)
            valid = True
        elif version == 1:
            from tools.workspace.creator_config import load_config
            load_config(cfg)
            valid = True
        else:
            error = "unsupported_version"
    except Exception as exc:
        error = getattr(exc, "code", None) or str(exc)
    return {
        "detected": True,
        "mode": "split",
        "config_version": version,
        "config_valid": valid,
        **({"error": error} if error else {}),
    }


def run_doctor(
    *,
    workspace_dir: Path | None = None,
    backend_name: str = "env",
    allow_process_env: bool = True,
    env_mapping: Mapping[str, str] | None = None,
    which_fn: Callable[[str], str | None] = _default_which,
    version_fn: Callable[[tuple[str, ...]], str | None] = _default_version,
    has_module_fn: Callable[[str], bool] = _default_has_module,
) -> dict[str, Any]:
    """Inspect local runtime, workspace, binaries, and non-secret credential readiness."""
    resolved_workspace = workspace_dir
    if resolved_workspace is None:
        try:
            resolved_workspace = split_workspace_root()
        except FileNotFoundError:
            resolved_workspace = None

    ws_info = _inspect_workspace(resolved_workspace)
    os_key = _os_key()

    py_core = {mod: has_module_fn(mod) for mod in CORE_PYTHON_PACKAGES}
    py_optional = {mod: has_module_fn(mod) for mod in OPTIONAL_PYTHON_PACKAGES}
    python_ok = sys.version_info >= (3, 11) and all(py_core.values())

    binaries: dict[str, dict[str, Any]] = {}
    for check in BINARY_CHECKS:
        found = which_fn(check.name)
        ver = version_fn(check.command) if found else None
        if check.name == "whisper-cli" and ver and ver.strip().lower().startswith("usage:"):
            ver = "installed (whisper.cpp)"
        major = _parse_major(ver)
        meets_min = True if check.min_major is None else (major is not None and major >= check.min_major)
        available = bool(found and meets_min)
        entry: dict[str, Any] = {
            "available": available,
            "found": bool(found),
            "version": ver,
            "purpose": check.purpose,
            **({"min_major": check.min_major, "meets_min": meets_min} if check.min_major is not None else {}),
            "install_hint": check.install_hint.get(os_key, ""),
        }
        if check.name == "whisper-cli" and found:
            model_path = find_whisper_model(workspace_root=resolved_workspace, env=env_mapping)
            entry["model_found"] = bool(model_path)
            entry["model_path"] = str(model_path) if model_path is not None else None
            if model_path is None:
                entry["model_hint"] = WHISPER_MODEL_HINT
        binaries[check.name] = entry

    # Credentials status (non-secret: configured booleans only, never values)
    cred_workspace = resolved_workspace or Path.cwd()
    backend_error = None
    try:
        if backend_name == "env":
            backend = EnvBackend(cred_workspace, allow_process_env=allow_process_env, env_mapping=env_mapping)
        else:
            backend = open_backend(backend_name, workspace_root=cred_workspace, allow_process_env=allow_process_env, env_mapping=env_mapping)
        providers = provider_status(backend)
        byok_readiness: dict[str, bool] = {
            key: bool(backend.has(key))
            for key in (
                "FAL_KEY",
                "OPENAI_API_KEY",
                "GEMINI_API_KEY",
                "ELEVENLABS_API_KEY",
                "HEYGEN_API_KEY",
                "FREESOUND_API_KEY",
            )
        }
    except Exception as exc:
        backend_error = getattr(exc, "code", str(exc))
        providers = {}
        byok_readiness = {
            key: False
            for key in (
                "FAL_KEY",
                "OPENAI_API_KEY",
                "GEMINI_API_KEY",
                "ELEVENLABS_API_KEY",
                "HEYGEN_API_KEY",
                "FREESOUND_API_KEY",
            )
        }

    # Vision readiness (per-OS via tools.shared.vision)
    vis_ok = bool(vision_available())
    vision_info: dict[str, Any] = {
        "available": vis_ok,
        "platform": sys.platform,
        "status": "ok" if vis_ok else "skipped_platform_unsupported",
        "reason": None if vis_ok else (
            "macOS Apple Vision available when PyObjC Vision/Quartz/Foundation are installed"
            if sys.platform == "darwin"
            else f"macOS Apple Vision required (current platform: {sys.platform}); non-macOS falls back to Pillow/FFmpeg"
        ),
    }

    # Runtime GSAP availability (via tools.motion.runtime.gsap_resolver)
    search_roots = [resolved_workspace] if resolved_workspace is not None else [Path.cwd()]
    try:
        gsap_path, gsap_source = resolve_gsap_script(search_roots, allow_cdn=False)
        gsap_info: dict[str, Any] = {
            "available": gsap_path is not None,
            "source": gsap_source,
            "path": str(gsap_path) if gsap_path is not None else None,
        }
    except RuntimeError as exc:
        gsap_info = {
            "available": False,
            "source": None,
            "path": None,
            "hint": str(exc),
        }

    # Tier classification
    motion_ready = bool(python_ok and binaries["node"]["available"] and binaries["npx"]["available"] and binaries["ffmpeg"]["available"])
    media_ready = bool(python_ok and binaries["ffmpeg"]["available"] and binaries["ffprobe"]["available"])
    connected_ready = any(
        info.get("configured")
        for info in providers.values()
        if info.get("category") in ("oauth", "companion")
    )

    unlocked_tiers: list[str] = []
    if python_ok:
        unlocked_tiers.append("tier-0-core")
    if motion_ready:
        unlocked_tiers.append("tier-1-motion")
    if media_ready:
        unlocked_tiers.append("tier-2-media")
    if connected_ready:
        unlocked_tiers.append("tier-3-connected")

    highest_tier = unlocked_tiers[-1] if unlocked_tiers else "needs-python-core"

    available_items: list[str] = []
    if python_ok:
        available_items.append("Tier 0 Core (planning, scripts, social posts, humanizer, Crate, Review Pages)")
    if motion_ready:
        available_items.append("Tier 1 Motion (HyperFrames HTML/CSS/Canvas graphics & explainers)")
    if media_ready:
        available_items.append("Tier 2 Media (FFmpeg editing, audio mixing, B-roll, thumbnails)")
    for pid, info in sorted(providers.items()):
        if info.get("configured"):
            available_items.append(f"Provider configured: {pid} ({info['category']})")

    quick_unlocks: list[dict[str, str]] = []
    for pid, info in sorted(providers.items()):
        if not info.get("configured"):
            quick_unlocks.append({
                "provider": pid,
                "category": info["category"],
                "action": f"cs connect {pid}",
                "unlocks": info["description"],
            })

    binary_unlocks: list[dict[str, str]] = []
    for check in BINARY_CHECKS:
        if not binaries[check.name]["available"]:
            binary_unlocks.append({
                "binary": check.name,
                "unlocks": check.purpose,
                "install": binaries[check.name]["install_hint"],
            })

    next_steps: list[str] = []
    if not ws_info["detected"]:
        next_steps.append("Run `/setup-content-studio` in your agent or `cs init --name \"Your Name\" --timezone \"America/Los_Angeles\" --brand \"Your Channel\"` in your content folder.")
    if not python_ok:
        missing_pkgs = [m for m, ok in py_core.items() if not ok]
        next_steps.append(f"Install core Python dependencies ({', '.join(missing_pkgs) or 'Python 3.11+'}): install the Content Studio CLI (`uv tool install .` from your clone, or see README.md).")

    return {
        "os": os_key,
        "python": {
            "version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "ok": python_ok,
            "core_packages": py_core,
            "optional_packages": py_optional,
        },
        "workspace": ws_info,
        "credential_backend": {"name": backend_name, **({"error": backend_error} if backend_error else {})},
        "tier": highest_tier,
        "unlocked_tiers": unlocked_tiers,
        "available": available_items,
        "quick_unlocks": quick_unlocks,
        "binary_unlocks": binary_unlocks,
        "binaries": binaries,
        "vision": vision_info,
        "gsap": gsap_info,
        "byok_readiness": byok_readiness,
        "providers": providers,
        "next_steps": next_steps,
    }


def _short_version(ver: str | None) -> str:
    if not ver:
        return "installed"
    cleaned = ver.strip()
    if cleaned.lower().startswith("usage:"):
        return "installed"
    m = re.search(r"v?\d+\.\d+(?:\.\d+)?", cleaned)
    return m.group(0) if m else cleaned[:24]


def format_doctor_text(report: Mapping[str, Any]) -> str:
    lines = [
        f"Content Studio Doctor — tier: {report['tier']} (OS: {report['os']}, Python {report['python']['version']})",
        f"Workspace: {'detected (v' + str(report['workspace']['config_version']) + ', valid=' + str(report['workspace']['config_valid']) + ')' if report['workspace']['detected'] else 'not initialized yet'}",
        "",
        "Available now:",
    ]
    if report["available"]:
        lines.extend(f"  + {item}" for item in report["available"])
    else:
        lines.append("  (none yet — install core Python deps first)")
    installed_bins: list[str] = []
    for name, info in report.get("binaries", {}).items():
        if info.get("available"):
            ver_label = _short_version(info.get("version"))
            if name == "whisper-cli" and info.get("model_found") is False:
                installed_bins.append(f"{name} ({ver_label}, no model)")
            else:
                installed_bins.append(f"{name} ({ver_label})")
    if installed_bins:
        lines.append("")
        lines.append("Installed local tools:")
        lines.append("  + " + ", ".join(installed_bins))
    whisper_info = report.get("binaries", {}).get("whisper-cli") or {}
    if whisper_info.get("available") and whisper_info.get("model_found") is False:
        hint = whisper_info.get("model_hint") or WHISPER_MODEL_HINT
        lines.append(f"  ! whisper-cli installed without a ggml model: {hint}")
    vis_info = report.get("vision") or {}
    if vis_info:
        lines.append("")
        vis_state = "available" if vis_info.get("available") else f"skipped ({vis_info.get('reason') or 'unsupported'})"
        lines.append(f"Vision checks: {vis_state}")
    gsap_info = report.get("gsap") or {}
    if gsap_info:
        gsap_state = f"available ({gsap_info.get('source')})" if gsap_info.get("available") else f"missing ({gsap_info.get('hint') or 'install hyperframes or gsap'})"
        lines.append(f"Runtime GSAP: {gsap_state}")
    byok = report.get("byok_readiness") or {}
    if byok:
        set_keys = [k for k, ok in byok.items() if ok]
        missing_keys = [k for k, ok in byok.items() if not ok]
        lines.append(f"BYOK API keys set: {', '.join(set_keys) if set_keys else 'none'}")
        if missing_keys:
            lines.append(f"BYOK API keys unset: {', '.join(missing_keys)}")
    if report["binary_unlocks"]:
        lines.append("")
        lines.append("Optional local tool unlocks:")
        for item in report["binary_unlocks"]:
            lines.append(f"  - {item['binary']:12s} {item['unlocks']} -> {item['install']}")
    if report["quick_unlocks"]:
        lines.append("")
        lines.append("Optional API / OAuth key unlocks (run in terminal, never paste keys in chat):")
        for item in report["quick_unlocks"][:10]:
            lines.append(f"  - {item['action']:24s} ({item['unlocks']})")
        if len(report["quick_unlocks"]) > 10:
            lines.append(f"  ... +{len(report['quick_unlocks']) - 10} more (run `cs keys list` or read docs/CONNECTORS.md)")
    lines.append("")
    lines.append("Native harness connectors (no CLI install — toggle on in Claude / Cursor / Antigravity settings if desired):")
    lines.append("  Google Drive/Docs, Notion, Figma, Canva, GitHub, Cloudflare, Vercel, Browser automation")
    if report["next_steps"]:
        lines.append("")
        lines.append("Next steps:")
        lines.extend(f"  * {step}" for step in report["next_steps"])
    return "\n".join(lines)
