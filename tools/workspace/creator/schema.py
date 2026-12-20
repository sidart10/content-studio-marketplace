"""Validate a version 2 config and record its canonical digest."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator, FormatChecker

from tools.shared.creator_context import ConfigError, CreatorConfig


_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "public" / "creator.v2.schema.json"
_ZONEINFO_ROOTS = (Path("/usr/share/zoneinfo"), Path("/var/db/timezone/zoneinfo"))
_TOKEN_SIGNATURE = re.compile(
    r"sk-(?:proj-)?[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}"
    r"|xox[baprs]-[A-Za-z0-9-]+|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
)
_BEARER_HEADER = re.compile(r"bearer [a-z0-9._~+/-]+=*", re.IGNORECASE)
_FORMATS = FormatChecker()


@_FORMATS.checks("strict-integer")
def _strict_integer(value):
    return type(value) is int


@_FORMATS.checks("creator-path")
def valid_path(value):
    return (isinstance(value, str) and bool(value.strip()) and not value.startswith("~")
            and "$" not in value and all(ord(char) >= 32 and char != "\x7f" for char in value))


@_FORMATS.checks("iana-timezone")
def _iana_timezone(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_+-]+(?:/[a-zA-Z0-9_+-]+)*", value):
        return False
    if value in {"localtime", "posixrules"} or value.split("/")[0] in {"posix", "right"}:
        return False
    # Read installed data directly. Importing a tzdata module by name would
    # also search the launcher's cwd and PYTHONPATH.
    site = (Path("Lib") if sys.platform == "win32" else
            Path("lib") / f"python{sys.version_info.major}.{sys.version_info.minor}")
    packaged = Path(sys.prefix) / site / "site-packages/tzdata/zoneinfo"
    system_roots = () if sys.platform == "win32" else _ZONEINFO_ROOTS
    for root in (*system_roots, packaged):
        try:
            with (root / value).open("rb") as zone_file:
                ZoneInfo.from_file(zone_file, key=value)
            return True
        except (OSError, ValueError, EOFError, struct.error):
            continue
    return False


@_FORMATS.checks("credential-free-https")
def _credential_free_https(value):
    if (not isinstance(value, str) or any(char.isspace() or ord(char) < 32 for char in value)
            or set(value) & {"?", "#", "\\", "\x7f"}):
        return False
    try:
        url = urlsplit(value)
        return (url.scheme == "https" and bool(url.hostname) and "@" not in url.netloc
                and "%" not in url.netloc and (url.port is None or 0 < url.port <= 65535))
    except ValueError:
        return False


def _unique_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ConfigError("duplicate_key", "root")
        data[key] = value
    return data


def _reject_constant(_value):
    raise ValueError("invalid JSON constant")


def decode_json(data: bytes, *, field: str) -> object:
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except ConfigError:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise ConfigError("config_not_json", field) from None


def _regular_identity(info, field):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_ino
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ConfigError("config_not_regular", field)
    return info.st_dev, info.st_ino


def read_regular_json(path: Path, *, field: str) -> object:
    """Read one explicit file without following a final symlink or blocking on a FIFO."""
    try:
        before = path.lstat()
        if os.name == "nt":
            # Windows lstat identifies junctions as well as ordinary symlinks.
            for component in (before, *(p.lstat() for p in path.parents)):
                if component.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise ConfigError("config_not_regular", field)
        elif not getattr(os, "O_NONBLOCK", 0):
            raise ConfigError("config_unreadable", field)
        identity = _regular_identity(before, field)
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
        descriptor = os.open(path, flags | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
            if (_regular_identity(os.fstat(handle.fileno()), field) != identity
                    or _regular_identity(path.lstat(), field) != identity):
                raise ConfigError("config_not_regular", field)
            return json.load(handle, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except ConfigError:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise ConfigError("config_not_json", field) from None
    except (OSError, AttributeError, NotImplementedError):
        raise ConfigError("config_unreadable", field) from None


def canonical_digest(value) -> str:
    """Hash canonical JSON metadata. Call only with validated non-secret values."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def load_v2(path: Path) -> CreatorConfig:
    """Validate exactly one config without changing it or consulting private state."""
    origin = Path(path).absolute()
    data = read_regular_json(origin, field="root")
    return validate_v2_data(data, origin)


def validate_v2_data(data: object, origin: Path) -> CreatorConfig:
    """Validate decoded configuration without writing a temporary file."""
    version = data.get("version") if isinstance(data, dict) else None
    if type(version) is int and version == 1:
        raise ConfigError("migration_required", "version")
    if type(version) is not int or version != 2:
        raise ConfigError("unsupported_version", "version")
    if _TOKEN_SIGNATURE.search(json.dumps(data)):
        raise ConfigError("credential_value_in_config", "root")
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=_FORMATS)
    error = next(validator.iter_errors(data), None)
    if error is not None:
        location = tuple(error.absolute_path)
        outer = location[0] if location else "root"
        if (outer == "connections" and location[2:] == ("credential_ref", "entry")
                and isinstance(error.instance, str) and _BEARER_HEADER.fullmatch(error.instance)):
            raise ConfigError("credential_value_in_config", "connections.credential_ref.entry")
        field = outer if outer in schema["properties"] else "root"
        raise ConfigError("invalid_format" if error.validator == "format" else "invalid_fields", field)
    for channel in data["channels"].values():
        if channel["brand_id"] not in data["brands"]:
            raise ConfigError("dangling_reference", "channels.brand_id")
        if set(channel["operations"].values()) - data["connections"].keys():
            raise ConfigError("dangling_reference", "channels.operations")
    return CreatorConfig(data=data, origin=origin, digest=canonical_digest(data))
