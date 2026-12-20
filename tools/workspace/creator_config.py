"""Validate an explicitly selected creator configuration without reading credentials.

This portable interface does not change defaults of private studio production tools.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import stat
from urllib.parse import urlparse


class ConfigError(ValueError):
    """A configuration field is invalid; errors never include field values."""


def _object(value, allowed, name):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ConfigError(f"invalid_fields:{name}")
    return value


def _optional(value, name):
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise ConfigError(f"invalid_value:{name}")


def _account(value, name):
    """One handle (a string), or several named pages on one platform, e.g. {"main": "@x", "hinglish": "@y"}
    (2026-11-23: a separate Hinglish Instagram page). A page not created yet may be null."""
    if isinstance(value, dict):
        if not value:
            raise ConfigError(f"invalid_value:{name}")
        for page, handle in value.items():
            if not isinstance(page, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", page):
                raise ConfigError(f"invalid_account_name:{name}")
            _optional(handle, f"{name}.{page}")
        return
    _optional(value, name)


def account_handles(value) -> dict:
    """{page: handle} for one platform's accounts value (a single string is page "main")."""
    if isinstance(value, dict):
        return dict(value)
    return {"main": value} if value else {}


def load_config(path: Path) -> dict:
    """Read this file only. No HOME, environment, Keychain or workspace fallback."""
    path = Path(path)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ConfigError("config_not_regular")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise ConfigError("config_not_json") from None
    return validate_config(data)


def validate_config(data: object) -> dict:
    """Validate a decoded v1 snapshot without opening a second source."""
    if re.search(r"sk-(?:proj-)?[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}|xox[baprs]-[A-Za-z0-9-]+|-----BEGIN [A-Z ]*PRIVATE KEY-----", json.dumps(data)):
        raise ConfigError("credential_value_in_config")
    _object(data, {"version", "creator", "paths", "accounts", "presenter", "models", "providers"}, "root")
    if type(data.get("version")) is not int or data["version"] != 1:
        raise ConfigError("unsupported_version")
    creator = _object(data.get("creator"), {"name", "timezone"}, "creator")
    for key in ("name", "timezone"):
        if not isinstance(creator.get(key), str) or not creator[key].strip():
            raise ConfigError(f"missing:creator.{key}")
    paths = _object(data.get("paths"), {"workspace", "brand", "archive"}, "paths")
    for key in ("workspace", "brand", "archive"):
        value = paths.get(key)
        if not isinstance(value, str) or not value or value.startswith("~") or "$" in value or "\x00" in value:
            raise ConfigError(f"invalid_path:paths.{key}")
    accounts = _object(data.get("accounts"), {"youtube", "instagram", "tiktok", "linkedin", "x"}, "accounts")
    for key, value in accounts.items():
        _account(value, f"accounts.{key}")
    presenter = _object(data.get("presenter"), {"provider", "voice_id", "avatar_id"}, "presenter")
    for key, value in presenter.items():
        _optional(value, f"presenter.{key}")
    models = _object(data.get("models"), {"speech", "vision"}, "models")
    for name, model in models.items():
        _object(model, {"provider", "model", "path"}, f"models.{name}")
        for key, value in model.items():
            _optional(value, f"models.{name}.{key}")
            if key == "path" and value and (value.startswith("~") or "$" in value):
                raise ConfigError(f"invalid_path:models.{name}.path")
    providers = data.get("providers")
    if not isinstance(providers, dict):
        raise ConfigError("invalid_fields:providers")
    for name, provider in providers.items():
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", name):
            raise ConfigError("invalid_provider_name")
        _object(provider, {"credential_env", "base_url"}, "provider")
        env = provider.get("credential_env")
        if env is not None and (not isinstance(env, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]*", env)):
            raise ConfigError("invalid_value:provider.credential_env")
        url = provider.get("base_url")
        if url is not None:
            if not isinstance(url, str):
                raise ConfigError("invalid_value:provider.base_url")
            try:
                parsed = urlparse(url)
                hostname = parsed.hostname
            except ValueError:
                raise ConfigError("invalid_value:provider.base_url") from None
            if parsed.scheme != "https" or not hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
                raise ConfigError("invalid_value:provider.base_url")
    return data


def configured_paths(data: dict, config_path: Path) -> dict[str, Path]:
    """Resolve explicit path settings against the config's directory, never cwd/HOME."""
    base = Path(config_path).absolute().parent
    return {key: (base / value).resolve() for key, value in data["paths"].items()}


def check_config(path: Path, required: tuple[str, ...] = ()) -> dict:
    data = load_config(path)
    paths = configured_paths(data, path)
    missing = []
    if "paths" in required:
        missing += [f"paths.{key}" for key, value in paths.items() if not value.is_dir()]
    if "posting" in required and not any(any(account_handles(v).values()) for v in data["accounts"].values()):
        missing.append("accounts")
    if "presenter" in required:
        missing += [f"presenter.{key}" for key in ("provider", "voice_id", "avatar_id") if not data["presenter"].get(key)]
        name = data["presenter"].get("provider")
        if name and name not in data["providers"]:
            missing.append("providers.presenter")
    for name in ("speech", "vision"):
        if name in required:
            model = data["models"].get(name, {})
            if not model.get("model") and not model.get("path"):
                missing.append(f"models.{name}")
            if not model.get("provider"):
                missing.append(f"models.{name}.provider")
    return {"valid": not missing, "missing": missing,
            "credential_values_read": False, "providers_contacted": False,
            "production_routes_configured": False,
            "optional_dependencies": {"media_measurements": ["ffmpeg", "ffprobe"],
                                      "provider_execution": "not included", "model_execution": "not included"}}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "invalid arguments; use --help\n")


def main() -> int:
    parser = _Parser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--require", action="append", default=[], choices=["paths", "posting", "presenter", "speech", "vision"])
    args = parser.parse_args()
    try:
        result = check_config(args.config, tuple(args.require))
    except (OSError, ConfigError) as error:
        code = str(error) if isinstance(error, ConfigError) else "config_unreadable"
        print(json.dumps({"valid": False, "error": code}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
