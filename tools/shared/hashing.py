"""File hashing."""

from __future__ import annotations

import hashlib
import os
from typing import Union

PathLike = Union[str, "os.PathLike[str]"]


def sha256_file(path: PathLike) -> str:
    """Hex SHA-256 of a file's bytes, read in 1 MiB chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


QUICK_CHUNK = 4 * 1024 * 1024


def quick_fingerprint(path: PathLike, chunk: int = QUICK_CHUNK) -> str:
    """Fast identity for large media: hex SHA-256 of the size plus the first, middle and last `chunk` bytes.

    Used to spot moved or renamed files on a rescan without reading whole files; the full
    `sha256_file` stays the canonical key. Files of 3 chunks or less are hashed whole.
    """
    size = os.path.getsize(path)
    digest = hashlib.sha256(str(size).encode())
    with open(path, "rb") as handle:
        if size <= 3 * chunk:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        else:
            for offset in (0, size // 2 - chunk // 2, size - chunk):
                handle.seek(offset)
                digest.update(handle.read(chunk))
    return digest.hexdigest()
