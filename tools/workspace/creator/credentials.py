"""Credential references and pluggable secret backends (env, keychain, 1Password).

Inspecting a credential reference never opens a backend or reads secret values.
Explicit backend reads/writes never print secret values in diagnostics or errors.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import threading
from typing import Iterator, Mapping

from tools.shared.creator_context import ConfigError, ConnectionBinding

SUPPORTED_BACKENDS = ("fixture", "env", "keychain", "onepassword")
_BACKEND_ALIASES = {"1password": "onepassword", "op": "onepassword"}
_KEY_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,127}$")
_ENTRY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


@dataclass(frozen=True)
class KeySpec:
    name: str
    description: str
    secret: bool = True
    required: bool = True


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    category: str
    description: str
    keys: tuple[KeySpec, ...]


PROVIDERS: dict[str, ProviderSpec] = {
    "openai": ProviderSpec(
        id="openai",
        category="ai-media",
        description="OpenAI API (images, TTS fallback, optional drafting/analysis)",
        keys=(KeySpec("OPENAI_API_KEY", "OpenAI API key"),),
    ),
    "anthropic": ProviderSpec(
        id="anthropic",
        category="ai-media",
        description="Anthropic API (optional headless drafting/review tools)",
        keys=(KeySpec("ANTHROPIC_API_KEY", "Anthropic API key"),),
    ),
    "gemini": ProviderSpec(
        id="gemini",
        category="ai-media",
        description="Google Gemini API (video study, multimodal analysis, image/video gen)",
        keys=(KeySpec("GEMINI_API_KEY", "Google AI Studio API key"),),
    ),
    "fal": ProviderSpec(
        id="fal",
        category="ai-media",
        description="fal.ai API (image generation, edits, upscaling, music)",
        keys=(KeySpec("FAL_KEY", "fal.ai API key"),),
    ),
    "elevenlabs": ProviderSpec(
        id="elevenlabs",
        category="ai-media",
        description="ElevenLabs API (narration, voice synthesis, music)",
        keys=(
            KeySpec("ELEVENLABS_API_KEY", "ElevenLabs API key"),
            KeySpec("ELEVENLABS_VOICE_ID", "Default ElevenLabs voice ID", secret=False, required=False),
        ),
    ),
    "freesound": ProviderSpec(
        id="freesound",
        category="ai-media",
        description="Freesound API (licensed SFX search and download)",
        keys=(KeySpec("FREESOUND_API_KEY", "Freesound API key"),),
    ),
    "heygen": ProviderSpec(
        id="heygen",
        category="ai-media",
        description="HeyGen API (optional avatar presenter generation)",
        keys=(
            KeySpec("HEYGEN_API_KEY", "HeyGen API key"),
            KeySpec("HEYGEN_AVATAR_ID", "Default HeyGen avatar ID", secret=False, required=False),
            KeySpec("HEYGEN_VOICE_ID", "Default HeyGen voice ID", secret=False, required=False),
        ),
    ),
    "github": ProviderSpec(
        id="github",
        category="research",
        description="GitHub API (higher rate limits for repo research)",
        keys=(KeySpec("GITHUB_TOKEN", "GitHub personal access token"),),
    ),
    "youtube": ProviderSpec(
        id="youtube",
        category="oauth",
        description="YouTube Data & Analytics API (BYO Google OAuth client)",
        keys=(
            KeySpec("YOUTUBE_CLIENT_ID", "Google OAuth client ID", secret=False),
            KeySpec("YOUTUBE_CLIENT_SECRET", "Google OAuth client secret"),
            KeySpec("YOUTUBE_REFRESH_TOKEN", "Google OAuth refresh token", required=False),
        ),
    ),
    "linkedin": ProviderSpec(
        id="linkedin",
        category="oauth",
        description="LinkedIn API (BYO LinkedIn developer app)",
        keys=(
            KeySpec("LINKEDIN_CLIENT_ID", "LinkedIn OAuth client ID", secret=False),
            KeySpec("LINKEDIN_CLIENT_SECRET", "LinkedIn OAuth client secret"),
            KeySpec("LINKEDIN_ACCESS_TOKEN", "LinkedIn OAuth access token", required=False),
            KeySpec("LINKEDIN_PERSON_URN", "LinkedIn member URN (urn:li:person:...; auto-resolved if omitted)", secret=False, required=False),
            KeySpec("LINKEDIN_API_VERSION", "LinkedIn REST API version YYYYMM (default 202601)", secret=False, required=False),
        ),
    ),
    "tiktok": ProviderSpec(
        id="tiktok",
        category="oauth",
        description="TikTok API (BYO TikTok developer app; public posting requires API audit)",
        keys=(
            KeySpec("TIKTOK_CLIENT_KEY", "TikTok OAuth client key", secret=False),
            KeySpec("TIKTOK_CLIENT_SECRET", "TikTok OAuth client secret"),
            KeySpec("TIKTOK_ACCESS_TOKEN", "TikTok OAuth access token", required=False),
            KeySpec("TIKTOK_REFRESH_TOKEN", "TikTok OAuth refresh token", required=False),
        ),
    ),
    "instagram": ProviderSpec(
        id="instagram",
        category="oauth",
        description="Instagram Graph API (Creator/Business account + free Meta Dev App in Development mode)",
        keys=(
            KeySpec("IG_ACCESS_TOKEN", "Long-lived Instagram User or System User access token"),
            KeySpec("IG_USER_ID", "Numeric Instagram professional account ID", secret=False, required=False),
            KeySpec("IG_MEDIA_UPLOAD_URL", "Optional public HTTPS media upload endpoint for local files", secret=False, required=False),
            KeySpec("S3_PUBLIC_BASE_URL", "Optional public HTTPS base URL for self-hosted S3/R2 media", secret=False, required=False),
        ),
    ),
    "x": ProviderSpec(
        id="x",
        category="oauth",
        description="X API v2 (BYO X Developer App, OAuth 2.0 PKCE or OAuth 1.0a Read & Write, pay-per-use)",
        keys=(
            KeySpec("X_CLIENT_ID", "X OAuth 2.0 PKCE client ID", secret=False, required=True),
            KeySpec("X_CLIENT_SECRET", "X OAuth 2.0 PKCE client secret", required=False),
            KeySpec("X_ACCESS_TOKEN", "X account access token (OAuth 2.0 Bearer or OAuth 1.0a)", required=False),
            KeySpec("X_REFRESH_TOKEN", "X OAuth 2.0 refresh token", required=False),
            KeySpec("X_AUTH_MODE", "Explicit X auth mode (oauth2 or oauth1a)", secret=False, required=False),
            KeySpec("X_API_KEY", "Legacy X OAuth 1.0a consumer API key", secret=False, required=False),
            KeySpec("X_API_SECRET", "Legacy X OAuth 1.0a consumer API secret", required=False),
            KeySpec("X_ACCESS_SECRET", "Legacy X OAuth 1.0a access token secret", required=False),
        ),
    ),
    "studio": ProviderSpec(
        id="studio",
        category="companion",
        description="Self-hosted Content Studio app on Cloudflare Workers",
        keys=(
            KeySpec("STUDIO_URL", "Base URL of your deployed Studio Worker", secret=False),
            KeySpec("STUDIO_ACCESS_CLIENT_ID", "Cloudflare Access service token client ID", secret=False),
            KeySpec("STUDIO_ACCESS_CLIENT_SECRET", "Cloudflare Access service token client secret"),
        ),
    ),
    "comment-dm": ProviderSpec(
        id="comment-dm",
        category="companion",
        description="Self-hosted Comment-to-DM Cloudflare Worker",
        keys=(
            KeySpec("IGDM_BASE_URL", "Base URL of your deployed Comment-to-DM Worker", secret=False),
            KeySpec("IGDM_AGENT_API_TOKEN", "Agent API token for your Comment-to-DM Worker"),
        ),
    ),
}

KNOWN_KEYS: dict[str, tuple[str, KeySpec]] = {
    spec.name: (provider_id, spec)
    for provider_id, provider in PROVIDERS.items()
    for spec in provider.keys
}


def normalize_backend(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ConfigError("backend_unavailable", "credential_ref")
    canonical = _BACKEND_ALIASES.get(name.strip().lower(), name.strip().lower())
    if canonical not in SUPPORTED_BACKENDS:
        raise ConfigError("backend_unavailable", "credential_ref")
    return canonical


def validate_key_name(key: str) -> str:
    if not isinstance(key, str) or not _KEY_NAME_RE.fullmatch(key):
        raise ConfigError("invalid_key_name", "credential_key")
    return key


def credential_reference(binding: ConnectionBinding) -> dict:
    """Describe the selected credential without opening any backend."""
    reference = binding.credential_ref
    if not isinstance(reference, Mapping) or set(reference) != {"backend", "entry"}:
        raise ConfigError("backend_unavailable", "credential_ref")
    backend = reference.get("backend")
    entry = reference.get("entry")
    if backend not in SUPPORTED_BACKENDS:
        raise ConfigError("backend_unavailable", "credential_ref")
    if not isinstance(entry, str) or not _ENTRY_RE.fullmatch(entry):
        raise ConfigError("invalid_credential_entry", "credential_ref")
    return {"backend": backend, "entry": entry}


def _parse_dotenv(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        if not _KEY_NAME_RE.fullmatch(key):
            continue
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


def _format_dotenv_value(value: str) -> str:
    if "\n" in value or "\r" in value or "\x00" in value:
        raise ConfigError("invalid_secret_value", "credential_value")
    if value == "" or any(ch in value for ch in (" ", "\t", "#", '"', "'", "$")):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def ensure_gitignore_entries(workspace_root: Path, entries: tuple[str, ...] = (".env", ".state/")) -> bool:
    """Ensure secret/state files are listed in the workspace .gitignore. Returns True if modified."""
    gitignore = workspace_root / ".gitignore"
    existing_lines: list[str] = []
    if gitignore.is_file():
        existing_lines = gitignore.read_text(encoding="utf-8").splitlines()
    existing = {line.strip() for line in existing_lines if line.strip() and not line.lstrip().startswith("#")}
    missing = [entry for entry in entries if entry not in existing]
    if not missing:
        return False
    out = list(existing_lines)
    if out and out[-1].strip():
        out.append("")
    out.append("# Content Studio secrets and local state (managed by cs)")
    out.extend(missing)
    gitignore.write_text("\n".join(out) + "\n", encoding="utf-8")
    return True


def _validate_secret_value(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError("empty_secret_value", "credential_value")
    cleaned = value.strip()
    if "\n" in cleaned or "\r" in cleaned or "\x00" in cleaned:
        raise ConfigError("invalid_secret_value", "credential_value")
    return cleaned


def _security_quote(token: str) -> str:
    if "\n" in token or "\r" in token or "\x00" in token:
        raise ConfigError("invalid_secret_value", "keychain")
    escaped = token.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


class CredentialBackend:
    name: str = "base"

    @contextmanager
    def lock(self) -> Iterator[None]:
        """Serialize read-modify-write credential operations where supported."""
        yield

    def get(self, key: str) -> str | None:
        raise NotImplementedError

    def set(self, key: str, value: str) -> None:
        raise NotImplementedError

    def set_many(self, pairs: Mapping[str, str]) -> None:
        """Persist multiple key/value pairs; subclasses override for atomic writes."""
        if not pairs:
            return
        with self.lock():
            for key, value in pairs.items():
                self.set(key, value)

    def delete(self, key: str) -> bool:
        raise NotImplementedError

    def has(self, key: str) -> bool:
        value = self.get(key)
        return bool(value and value.strip())

    def configured_keys(self, keys: tuple[str, ...]) -> dict[str, bool]:
        return {key: self.has(key) for key in keys}


class EnvBackend(CredentialBackend):
    """Workspace-scoped git-ignored .env file (0600 on POSIX) with optional process-env read fallback."""

    name = "env"

    def __init__(self, workspace_root: Path, *, allow_process_env: bool = True, env_mapping: Mapping[str, str] | None = None):
        self.workspace_root = Path(workspace_root).resolve()
        self.env_path = self.workspace_root / ".env"
        self.allow_process_env = allow_process_env
        self._env_mapping = env_mapping
        self._thread_lock = threading.RLock()
        self._lock_depth = 0

    @contextmanager
    def lock(self) -> Iterator[None]:
        """Acquire a reentrant, exclusive workspace lockfile `.state/.env.lock` (0600)."""
        with self._thread_lock:
            if self._lock_depth > 0:
                self._lock_depth += 1
                try:
                    yield
                finally:
                    self._lock_depth -= 1
                return
            state_dir = self.workspace_root / ".state"
            state_dir.mkdir(parents=True, exist_ok=True)
            lock_path = state_dir / ".env.lock"
            fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                if os.name == "posix":
                    os.chmod(lock_path, 0o600)
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX)
                else:
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                self._lock_depth = 1
                try:
                    yield
                finally:
                    self._lock_depth = 0
                    if os.name == "posix":
                        import fcntl
                        fcntl.flock(fd, fcntl.LOCK_UN)
                    else:
                        import msvcrt
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            finally:
                os.close(fd)

    def _read_file(self) -> dict[str, str]:
        if not self.env_path.is_file():
            return {}
        return _parse_dotenv(self.env_path.read_text(encoding="utf-8"))

    def _write_file(self, text: str) -> None:
        tmp_path = self.workspace_root / f".env.{secrets.token_hex(12)}.tmp"
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_EXCL
        fd = os.open(tmp_path, flags, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                os.chmod(tmp_path, 0o600)
                stream.write(text)
            os.replace(tmp_path, self.env_path)
        finally:
            tmp_path.unlink(missing_ok=True)

    def get(self, key: str) -> str | None:
        validate_key_name(key)
        if self.allow_process_env:
            source = os.environ if self._env_mapping is None else self._env_mapping
            val = source.get(key)
            if val is not None and val.strip():
                return val
        val = self._read_file().get(key)
        return val if val and val.strip() else None

    def source_of(self, key: str) -> str | None:
        validate_key_name(key)
        if self.allow_process_env:
            source = os.environ if self._env_mapping is None else self._env_mapping
            if source.get(key, "").strip():
                return "process-env"
        if self._read_file().get(key, "").strip():
            return "dotenv"
        return None

    def set_many(self, pairs: Mapping[str, str]) -> None:
        if not pairs:
            return
        cleaned_pairs: dict[str, str] = {}
        formatted_pairs: dict[str, str] = {}
        for key, value in pairs.items():
            validate_key_name(key)
            cleaned = _validate_secret_value(value)
            cleaned_pairs[key] = cleaned
            formatted_pairs[key] = _format_dotenv_value(cleaned)

        self.workspace_root.mkdir(parents=True, exist_ok=True)
        with self.lock():
            ensure_gitignore_entries(self.workspace_root)
            lines: list[str] = []
            if self.env_path.is_file():
                lines = self.env_path.read_text(encoding="utf-8").splitlines()
            seen: set[str] = set()
            new_lines: list[str] = []
            for raw in lines:
                stripped = raw.strip()
                candidate = stripped[7:].strip() if stripped.startswith("export ") else stripped
                if "=" in candidate:
                    existing_key = candidate.split("=", 1)[0].strip()
                    if existing_key in formatted_pairs:
                        if existing_key not in seen:
                            new_lines.append(f"{existing_key}={formatted_pairs[existing_key]}")
                            seen.add(existing_key)
                        continue
                new_lines.append(raw)
            for key, formatted in formatted_pairs.items():
                if key not in seen:
                    new_lines.append(f"{key}={formatted}")
            self._write_file("\n".join(new_lines) + "\n")
            # Keep in-process os.environ in sync when a rotated key is already exported there.
            if self.allow_process_env and self._env_mapping is None:
                for key, cleaned in cleaned_pairs.items():
                    if key in os.environ:
                        os.environ[key] = cleaned

    def set(self, key: str, value: str) -> None:
        self.set_many({key: value})

    def delete(self, key: str) -> bool:
        validate_key_name(key)
        if not self.env_path.is_file():
            return False
        with self.lock():
            if not self.env_path.is_file():
                return False
            lines = self.env_path.read_text(encoding="utf-8").splitlines()
            kept: list[str] = []
            removed = False
            for raw in lines:
                stripped = raw.strip()
                candidate = stripped[7:].strip() if stripped.startswith("export ") else stripped
                if "=" in candidate and candidate.split("=", 1)[0].strip() == key:
                    removed = True
                else:
                    kept.append(raw)
            if removed:
                self._write_file(("\n".join(kept) + "\n") if kept else "")
            return removed


class KeychainBackend(CredentialBackend):
    """OS credential store via `keyring` (optional extra) or macOS `security` CLI fallback."""

    name = "keychain"

    def __init__(self, service: str | None = None, *, workspace_root: Path | None = None, keyring_module=None, runner=None):
        if service is None:
            if workspace_root is None:
                raise ConfigError("workspace_required", "workspace_root")
            service = f"content-studio:{hashlib.sha256(str(workspace_root.resolve()).encode()).hexdigest()[:12]}"
        self.service = service
        self._keyring = keyring_module
        self._runner = runner or subprocess.run

    def _load_keyring(self):
        if self._keyring is not None:
            return self._keyring
        try:
            import keyring  # type: ignore[import-not-found]
            return keyring
        except ImportError:
            return None

    def _use_macos_security(self) -> bool:
        return sys.platform == "darwin" and shutil.which("security") is not None

    def get(self, key: str) -> str | None:
        validate_key_name(key)
        kr = self._load_keyring()
        if kr is not None:
            val = kr.get_password(self.service, key)
            return val if val and val.strip() else None
        if self._use_macos_security():
            proc = self._runner(
                ["security", "find-generic-password", "-s", f"{self.service}:{key}", "-w"],
                capture_output=True, text=True, check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
            return None
        raise ConfigError("backend_unavailable", "keychain")

    def set_many(self, pairs: Mapping[str, str]) -> None:
        if not pairs:
            return
        cleaned_pairs: dict[str, str] = {}
        for key, value in pairs.items():
            validate_key_name(key)
            cleaned_pairs[key] = _validate_secret_value(value)

        kr = self._load_keyring()
        if kr is not None:
            for key, cleaned in cleaned_pairs.items():
                kr.set_password(self.service, key, cleaned)
            return
        if self._use_macos_security():
            # Pass add-generic-password over stdin to `security -i` using hex `-X`
            # so secret values NEVER appear in subprocess argv or process listings.
            commands = [
                f"add-generic-password -U -s {_security_quote(f'{self.service}:{key}')} "
                f"-a {_security_quote(self.service)} -X {cleaned.encode('utf-8').hex()}"
                for key, cleaned in cleaned_pairs.items()
            ]
            proc = self._runner(
                ["security", "-i"],
                input="\n".join(commands) + "\n",
                capture_output=True, text=True, check=False,
            )
            if proc.returncode != 0:
                raise ConfigError("keychain_write_failed", "keychain")
            return
        raise ConfigError("backend_unavailable", "keychain")

    def set(self, key: str, value: str) -> None:
        self.set_many({key: value})

    def delete(self, key: str) -> bool:
        validate_key_name(key)
        kr = self._load_keyring()
        if kr is not None:
            try:
                kr.delete_password(self.service, key)
                return True
            except Exception:
                return False
        if self._use_macos_security():
            proc = self._runner(
                ["security", "delete-generic-password", "-s", f"{self.service}:{key}"],
                capture_output=True, text=True, check=False,
            )
            return proc.returncode == 0
        raise ConfigError("backend_unavailable", "keychain")


class OnePasswordBackend(CredentialBackend):
    """Optional 1Password CLI (`op`) backend reading/writing items in a user-chosen vault/item."""

    name = "onepassword"

    def __init__(self, vault: str = "Content Studio", item: str = "credentials", *, op_bin: str | None = None, runner=None):
        self.vault = vault
        self.item = item
        self._op_bin = op_bin
        self._runner = runner or subprocess.run

    def _op(self) -> str:
        resolved = self._op_bin or shutil.which("op")
        if not resolved:
            raise ConfigError("backend_unavailable", "onepassword")
        return resolved

    def _ref(self, key: str) -> str:
        return f"op://{self.vault}/{self.item}/{key}"

    def get(self, key: str) -> str | None:
        validate_key_name(key)
        op = self._op()
        proc = self._runner([op, "read", self._ref(key)], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
        return None

    def set_many(self, pairs: Mapping[str, str]) -> None:
        if not pairs:
            return
        cleaned_pairs: dict[str, str] = {}
        for key, value in pairs.items():
            validate_key_name(key)
            cleaned_pairs[key] = _validate_secret_value(value)

        op = self._op()
        get_proc = self._runner(
            [op, "item", "get", self.item, "--vault", self.vault, "--format", "json"],
            capture_output=True, text=True, check=False,
        )
        if get_proc.returncode != 0:
            raise ConfigError("onepassword_write_failed", "onepassword")
        try:
            item_doc = json.loads(get_proc.stdout or "{}")
        except ValueError:
            raise ConfigError("onepassword_write_failed", "onepassword") from None
        if not isinstance(item_doc, dict):
            raise ConfigError("onepassword_write_failed", "onepassword")

        fields = item_doc.get("fields")
        if not isinstance(fields, list):
            fields = []
            item_doc["fields"] = fields

        for key, cleaned in cleaned_pairs.items():
            updated = False
            for field_obj in fields:
                if isinstance(field_obj, dict) and (field_obj.get("label") == key or field_obj.get("id") == key):
                    field_obj["value"] = cleaned
                    updated = True
                    break
            if not updated:
                fields.append({"id": key, "label": key, "type": "CONCEALED", "value": cleaned})

        # Pipe updated JSON template via stdin so plaintext secrets NEVER appear in subprocess argv.
        edit_proc = self._runner(
            [op, "item", "edit", self.item, "--vault", self.vault],
            input=json.dumps(item_doc),
            capture_output=True, text=True, check=False,
        )
        if edit_proc.returncode != 0:
            raise ConfigError("onepassword_write_failed", "onepassword")

    def set(self, key: str, value: str) -> None:
        self.set_many({key: value})

    def delete(self, key: str) -> bool:
        validate_key_name(key)
        op = self._op()
        proc = self._runner(
            [op, "item", "edit", self.item, "--vault", self.vault, f"{key}[delete]"],
            capture_output=True, text=True, check=False,
        )
        return proc.returncode == 0


def open_backend(
    backend: str = "env",
    *,
    workspace_root: Path | None = None,
    allow_process_env: bool = True,
    env_mapping: Mapping[str, str] | None = None,
    service: str | None = None,
    vault: str = "Content Studio",
    item: str = "credentials",
) -> CredentialBackend:
    canonical = normalize_backend(backend)
    if canonical == "env":
        if workspace_root is None:
            raise ConfigError("workspace_required", "workspace_root")
        return EnvBackend(workspace_root, allow_process_env=allow_process_env, env_mapping=env_mapping)
    if canonical == "keychain":
        return KeychainBackend(service=service, workspace_root=workspace_root)
    if canonical == "onepassword":
        return OnePasswordBackend(vault=vault, item=item)
    raise ConfigError("backend_unavailable", "credential_ref")


def provider_status(backend: CredentialBackend) -> dict[str, dict]:
    """Return non-secret status for every known provider. Never includes secret values."""
    report: dict[str, dict] = {}
    for pid, spec in PROVIDERS.items():
        keys_status: dict[str, dict] = {}
        required_present = True
        any_present = False
        for ks in spec.keys:
            present = backend.has(ks.name)
            source = backend.source_of(ks.name) if isinstance(backend, EnvBackend) else (backend.name if present else None)
            keys_status[ks.name] = {
                "configured": present,
                "required": ks.required,
                "source": source,
            }
            if present:
                any_present = True
            elif ks.required:
                required_present = False

        client_configured: bool | None = None
        authenticated = required_present

        if pid == "youtube":
            client_configured = (
                keys_status["YOUTUBE_CLIENT_ID"]["configured"]
                and keys_status["YOUTUBE_CLIENT_SECRET"]["configured"]
            )
            authenticated = client_configured and keys_status["YOUTUBE_REFRESH_TOKEN"]["configured"]
            required_present = authenticated
        elif pid == "linkedin":
            client_configured = (
                keys_status["LINKEDIN_CLIENT_ID"]["configured"]
                and keys_status["LINKEDIN_CLIENT_SECRET"]["configured"]
            )
            authenticated = keys_status["LINKEDIN_ACCESS_TOKEN"]["configured"]
            required_present = authenticated
        elif pid == "tiktok":
            client_configured = (
                keys_status["TIKTOK_CLIENT_KEY"]["configured"]
                and keys_status["TIKTOK_CLIENT_SECRET"]["configured"]
            )
            authenticated = keys_status["TIKTOK_ACCESS_TOKEN"]["configured"]
            required_present = authenticated
        elif pid == "instagram":
            authenticated = keys_status["IG_ACCESS_TOKEN"]["configured"]
            client_configured = authenticated
            required_present = authenticated
        elif pid == "x":
            mode = (backend.get("X_AUTH_MODE") or "").strip().lower()
            oauth1_extra = any(
                keys_status[k]["configured"]
                for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_SECRET")
            )
            oauth1_complete = all(
                keys_status[k]["configured"]
                for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")
            )
            oauth2_ready = keys_status["X_ACCESS_TOKEN"]["configured"] and (
                keys_status["X_CLIENT_ID"]["configured"] or not oauth1_extra
            )
            if mode == "oauth1a":
                client_configured = (
                    keys_status["X_API_KEY"]["configured"]
                    and keys_status["X_API_SECRET"]["configured"]
                )
                authenticated = oauth1_complete
            elif mode == "oauth2":
                client_configured = keys_status["X_CLIENT_ID"]["configured"]
                authenticated = keys_status["X_ACCESS_TOKEN"]["configured"]
            else:
                client_configured = keys_status["X_CLIENT_ID"]["configured"] or (
                    keys_status["X_API_KEY"]["configured"]
                    and keys_status["X_API_SECRET"]["configured"]
                )
                authenticated = oauth2_ready or oauth1_complete
            required_present = authenticated

        entry: dict = {
            "category": spec.category,
            "description": spec.description,
            "configured": required_present,
            "authenticated": authenticated,
            "partial": any_present and not required_present,
            "keys": keys_status,
        }
        if client_configured is not None:
            entry["client_configured"] = client_configured
        report[pid] = entry
    return report
