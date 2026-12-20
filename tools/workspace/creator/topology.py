"""Observe a single path on qualified native macOS volumes, without scanning mounts."""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path
from typing import NamedTuple

from tools.shared.creator_context import ConfigError

_MAXPATHLEN = 1024  # Darwin sys/param.h
_F_GETPATH_NOFIRMLINK = 102  # Darwin sys/fcntl.h


class VolumePath(NamedTuple):
    device: bytes
    mount: Path
    address: Path
    fsid: tuple[int, int] | None = None


# Darwin's 64-bit struct statfs from <sys/mount.h>. Reading one descriptor
# avoids enumerating unrelated volumes and binds both observations to one vnode.
class _StatFS(ctypes.Structure):
    _fields_ = [
        ("bsize", ctypes.c_uint32), ("iosize", ctypes.c_int32),
        ("counts", ctypes.c_uint64 * 5), ("fsid", ctypes.c_int32 * 2),
        ("owner_type_flags_subtype", ctypes.c_uint32 * 4),
        ("fstype", ctypes.c_char * 16), ("mounted_on", ctypes.c_char * _MAXPATHLEN),
        ("mounted_from", ctypes.c_char * _MAXPATHLEN), ("extensions", ctypes.c_uint32 * 8),
    ]


def probe(path: Path) -> VolumePath:
    """Locate a prospective path using its nearest existing ancestor."""
    if sys.platform != "darwin":
        raise ConfigError("unsupported_topology", "path")
    import fcntl

    existing = path
    try:
        while True:
            try:
                fd = os.open(existing, os.O_EVTONLY | os.O_NOFOLLOW)
                break
            except FileNotFoundError:
                if existing.parent == existing:
                    raise
                existing = existing.parent
        try:
            record = _StatFS()
            if ctypes.CDLL(None).fstatfs64(fd, ctypes.byref(record)) != 0:
                raise ConfigError("unsupported_topology", "path")
            if (record.fstype != b"apfs"
                    or not record.mounted_from.startswith(b"/dev/")):
                raise ConfigError("unsupported_topology", "path")
            # F_GETPATH_NOFIRMLINK from <sys/fcntl.h> exposes the Data-volume
            # path even for the ordinary macOS firmlink spelling.
            raw = fcntl.fcntl(fd, _F_GETPATH_NOFIRMLINK, bytes(_MAXPATHLEN)).split(b"\0", 1)[0]
        finally:
            os.close(fd)
        mount = Path(os.fsdecode(record.mounted_on))
        physical = Path(os.fsdecode(raw))
        if not mount.is_absolute() or not physical.is_relative_to(mount):
            raise ConfigError("unsupported_topology", "path")
        address = Path("/") / physical.relative_to(mount) / path.relative_to(existing)
        return VolumePath(record.mounted_from, mount, address, tuple(record.fsid))
    except (AttributeError, OSError):
        raise ConfigError("unsupported_topology", "path") from None
