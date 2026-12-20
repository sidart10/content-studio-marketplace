"""Local file transactions for explicit configuration staging and launcher changes."""
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import secrets
import stat

from tools.shared.creator_context import ConfigError
from tools.workspace.creator.topology import probe


def digest(data):
    return sha256(data).hexdigest()


def identity(path):
    if not isinstance(path, Path) or not path.is_absolute() or ".." in path.parts:
        raise ConfigError("unsafe_path", "transaction")
    try:
        chain = []
        for part in (*reversed(path.parents), path):
            entry = part.lstat()
            if stat.S_ISLNK(entry.st_mode):
                raise ConfigError("unsafe_path", "transaction")
            chain.append((entry.st_dev, entry.st_ino))
        volume = probe(path)
        return tuple(chain), (volume.device.hex(), str(volume.mount), str(volume.address), volume.fsid)
    except OSError:
        raise ConfigError("path_unavailable", "transaction") from None


def read(path):
    before = identity(path)
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or before[0][-1] != (info.st_dev, info.st_ino):
                raise ConfigError("unsafe_file", "transaction")
            data = stream.read()
    except OSError:
        raise ConfigError("unreadable", "transaction") from None
    if identity(path) != before:
        raise ConfigError("path_changed", "transaction")
    return data, before


@contextmanager
def directory_lock(path):
    expected = identity(path)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        info = os.fstat(fd)
        if expected != identity(path) or expected[0][-1] != (info.st_dev, info.st_ino):
            raise ConfigError("path_changed", "transaction")
        yield fd, expected
    finally:
        os.close(fd)


def install(destination, payload, validate, *, replace, boundary=lambda phase: None):
    """Stage beside the target. The directory descriptor pins the commit destination."""
    parent = destination.parent
    with directory_lock(parent) as (directory, expected):
        validate()
        name = ".creator-stage-" + secrets.token_hex(16)
        fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=directory)
        staged_id = os.fstat(fd)
        try:
            with os.fdopen(fd, "wb") as stream:
                boundary("stage_created")
                stream.write(payload)
                stream.flush()
                boundary("stage_written")
                os.fsync(stream.fileno())
                boundary("stage_synced")
            boundary("before_replace")
            entry = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if (identity(parent) != expected or not os.path.samestat(entry, staged_id)
                    or read(parent / name)[0] != payload):
                raise ConfigError("path_changed", "transaction")
            validate()
            if replace:
                os.replace(name, destination.name, src_dir_fd=directory, dst_dir_fd=directory)
            else:
                try:
                    os.link(name, destination.name, src_dir_fd=directory, dst_dir_fd=directory,
                            follow_symlinks=False)
                except FileExistsError:
                    raise ConfigError("destination_exists", "destination") from None
            boundary("after_replace")
            os.fsync(directory)
            boundary("directory_synced")
        finally:
            try:
                if os.path.samestat(staged_id, os.stat(name, dir_fd=directory, follow_symlinks=False)):
                    os.unlink(name, dir_fd=directory)
            except FileNotFoundError:
                pass
