"""Atomic JSON writes, UTC time helpers and copy-on-write file copies."""

from __future__ import annotations

import datetime as _dt
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Type


def atomic_write_json(path: Path, payload: Any, *, ensure_ascii: bool = True) -> None:
    """Write `payload` as sorted, indented JSON plus a newline via a temp file + os.replace.

    The path is expanded and resolved; parent directories are created. The temp file is
    removed if anything fails.
    """
    resolved = Path(path).expanduser().resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{resolved.name}.", dir=resolved.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, ensure_ascii=ensure_ascii)
            handle.write("\n")
        os.replace(temporary, resolved)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def iso(value: _dt.datetime) -> str:
    """UTC ISO-8601 with a trailing Z."""
    return value.astimezone(_dt.timezone.utc).isoformat().replace("+00:00", "Z")


def parse_utc(value: str, error: Type[Exception] = ValueError) -> _dt.datetime:
    """Parse a timezone-aware ISO-8601 string (Z allowed) to UTC; raise `error` when invalid or naive."""
    try:
        parsed = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise error(f"invalid ISO-8601 timestamp: {value}") from exc
    if parsed.tzinfo is None:
        raise error(f"timestamp must include timezone: {value}")
    return parsed.astimezone(_dt.timezone.utc)


def now_utc_z() -> str:
    """Current UTC time, whole seconds, e.g. 2026-10-15T17:04:05Z."""
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def now_local_seconds() -> str:
    """Current naive local time, whole seconds, e.g. 2026-10-15T10:04:05 (bank/ledger style)."""
    return _dt.datetime.now().isoformat(timespec="seconds")


def _clonefile():
    import ctypes
    import sys
    if sys.platform != "darwin":
        return None
    try:
        fn = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True).clonefile
    except (OSError, AttributeError):
        return None
    fn.argtypes, fn.restype = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32], ctypes.c_int
    return fn


_CLONE = _clonefile()


def clone_copy(src, dst, *, follow_symlinks: bool = True) -> str:
    """shutil.copy that costs no disk on APFS: the copy shares the source's blocks until either changes (clonefile).

    Falls back to shutil.copy (other file systems, across volumes, Linux cloud runs). Same call shape as
    shutil.copy, so it also serves as `copytree(..., copy_function=clone_copy)`."""
    import shutil
    s, d = Path(src), Path(dst)
    if d.is_dir():
        d = d / s.name
    if _CLONE is not None and s.is_file() and not s.is_symlink():
        try:
            if d.exists() or d.is_symlink():
                d.unlink()
            if _CLONE(os.fsencode(s), os.fsencode(d), 0) == 0:
                return str(d)
        except OSError:
            pass
    return shutil.copy(s, d, follow_symlinks=follow_symlinks)

