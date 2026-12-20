#!/usr/bin/env python3
"""Report presenter-pipeline readiness (HeyGen CLI, wallet wrapper, Keychain entries, voice tooling).

Offline by default: checks only that tools, files, and Keychain entries exist. Secret values are
never read or printed. --probe adds one read-only `heygen user me get` call to confirm the OAuth
login; it makes no paid request.
"""

from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.generation.adapters._http import http_request, validate_base_url
from tools.shared.workspace_layout import resolve_layout


import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

BIN = Path.home() / ".local/bin"
HEYGEN_DEFAULT_BASE = "https://api.heygen.com"


def keychain_entry_exists(service: str) -> bool:
    if sys.platform != "darwin" or not shutil.which("security"):
        return False
    # Without -w, `security` returns item attributes only; output is discarded either way.
    result = subprocess.run(
        ["security", "find-generic-password", "-s", service, "-a", getpass.getuser()],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def rest_preflight(
    api_key: str,
    *,
    base_url: str | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Verify HEYGEN_API_KEY and read account/credit status via GET /v3/users/me."""
    cleaned_key = (api_key or "").strip()
    if not cleaned_key:
        raise ValueError("HEYGEN_API_KEY must be non-empty for REST preflight.")
    base = validate_base_url(base_url, default=HEYGEN_DEFAULT_BASE, field="heygen_base_url")
    endpoint = "/v3/users/me"
    resp = http_request(
        "GET",
        f"{base}{endpoint}",
        headers={"X-Api-Key": cleaned_key, "Accept": "application/json"},
        timeout=timeout,
    )
    raw = resp.json()
    inner = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else (raw if isinstance(raw, dict) else {})
    credits = inner.get("credits")
    if credits is None:
        credits = inner.get("remaining_credits")
    if credits is None and isinstance(inner.get("wallet"), dict):
        credits = inner["wallet"].get("remaining_balance")
    return {
        "ok": True,
        "provider": "heygen",
        "mode": "rest",
        "endpoint": endpoint,
        "user_id": inner.get("user_id") or inner.get("id"),
        "credits": credits,
    }


def cli_version(cli: str | None) -> str | None:
    if not cli:
        return None
    result = subprocess.run([cli, "--version"], capture_output=True, text=True)
    return result.stdout.strip().split()[-1] if result.returncode == 0 and result.stdout.strip() else None


def _load_profile_optional(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        import yaml
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001 - preflight reports missing/invalid prerequisites without crashing
        return None


def main() -> int:
    from tools.presenter.avatar.render_avatar_lines import heygen_mode

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--probe", action="store_true", help="Make one read-only account call to confirm auth (REST /v3/users/me or CLI OAuth).")
    args = parser.parse_args()

    layout = resolve_layout()
    profile = _load_profile_optional(layout.presenter_profile_path)
    mode = heygen_mode(profile)
    heygen = shutil.which("heygen") or (str(BIN / "heygen") if (BIN / "heygen").is_file() else None)
    wallet_wrapper = BIN / "heygen-api"
    heygen_key_env = bool(os.environ.get("HEYGEN_API_KEY", "").strip())
    eleven_key_env = bool(os.environ.get("ELEVENLABS_API_KEY", "").strip())
    keychain_eleven = keychain_entry_exists("elevenlabs-api-key")
    checks = {
        "heygen_cli": heygen is not None,
        "heygen_api_key_env": heygen_key_env,
        "heygen_api_wrapper": wallet_wrapper.is_file(),
        "keychain_heygen_api_key": keychain_entry_exists("heygen-api-key"),
        "keychain_elevenlabs_api_key": keychain_eleven,
        "elevenlabs_api_key_env": eleven_key_env,
        "presenter_voice_script": (Path(__file__).parent.parent / "voice/presenter_voice.py").is_file(),
        "voice_presets": layout.voice_presets_path.is_file(),
        "presenter_profile": layout.presenter_profile_path.is_file(),
        "ffmpeg": shutil.which("ffmpeg") is not None,
    }
    if mode == "rest":
        required = ["heygen_api_key_env", "presenter_voice_script", "voice_presets", "presenter_profile", "ffmpeg"]
    else:
        required = ["heygen_cli", "presenter_voice_script", "voice_presets", "presenter_profile", "ffmpeg"]
        if layout.mode == "embedded" and not eleven_key_env:
            required.append("keychain_elevenlabs_api_key" if sys.platform == "darwin" else "elevenlabs_api_key_env")

    payload: dict[str, Any] = {
        "mode": mode,
        "checks": checks,
        "heygen_cli_version": cli_version(heygen),
        "network_called": False,
        "paid_call_made": False,
        "secret_values_read": False,
    }
    if args.probe:
        if mode == "rest":
            payload["network_called"] = True
            try:
                probe_info = rest_preflight(os.environ.get("HEYGEN_API_KEY", ""))
                checks["heygen_rest_auth"] = bool(probe_info.get("ok"))
                payload["rest_account"] = {
                    "endpoint": probe_info["endpoint"],
                    "user_id": probe_info.get("user_id"),
                    "credits": probe_info.get("credits"),
                }
            except Exception as exc:  # noqa: BLE001 - preflight reports failures cleanly
                checks["heygen_rest_auth"] = False
                payload["probe_error"] = str(exc)
            required.append("heygen_rest_auth")
        elif heygen:
            result = subprocess.run([heygen, "user", "me", "get"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            checks["heygen_oauth_login"] = result.returncode == 0
            required.append("heygen_oauth_login")
            payload["network_called"] = True

    ready = all(checks[name] for name in required)
    payload["passed"] = ready
    payload["status"] = "ready" if ready else "missing_prerequisites"
    payload["missing"] = [name for name in required if not checks[name]]
    payload["note"] = (
        "Readiness is not approval. Every render still needs disclosed cost, creator budget approval, "
        "consent, and exact approved script copy. heygen-api (wallet route) is optional."
    )
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
