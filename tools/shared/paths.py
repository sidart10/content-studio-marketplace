"""Locate the content workspace and plugin within an existing checkout."""

from __future__ import annotations

import os
from pathlib import Path


_ROOT_MARKERS = ("AGENTS.md", "tools/shared/paths.py")


def _resolve(path: Path) -> Path:
    try:
        return path.expanduser().resolve(strict=True)
    except RuntimeError as error:
        # Python versions before 3.13 report symlink loops as RuntimeError.
        raise OSError(f"Cannot resolve {path}: {error}") from error


def _require(root: Path, relative: str, *, directory: bool = False) -> None:
    path = root / relative
    resolved = _resolve(path)
    if not resolved.is_relative_to(root) or resolved == root:
        raise OSError(f"{path} resolves outside its expected location in {root}: {resolved}")
    if directory and not resolved.is_dir():
        raise NotADirectoryError(f"Expected a directory at {path}")
    if not directory and not resolved.is_file():
        raise FileNotFoundError(f"Expected a file at {path}")


def _validate_checkout(root: Path) -> Path:
    if not root.is_dir():
        raise NotADirectoryError(f"Expected a checkout directory at {root}")
    for marker in _ROOT_MARKERS:
        _require(root, marker)
    _require(root, "workspace/4-Resources", directory=True)
    _require(root, "studio-plugin/README.md")
    return root


def repo_root(start: Path | None = None) -> Path:
    """Find the checkout containing an existing path, or this module by default."""
    origin = _resolve(Path(__file__) if start is None else start)
    directory = origin if origin.is_dir() else origin.parent
    for candidate in (directory, *directory.parents):
        if all((candidate / marker).is_file() for marker in _ROOT_MARKERS):
            return _validate_checkout(candidate)
    markers = " and ".join(_ROOT_MARKERS)
    raise FileNotFoundError(
        f"No content workspace checkout found from {origin}. "
        f"Expected {markers} in an ancestor."
    )


def workspace_root(repo: Path | None = None) -> Path:
    """Return the workspace directory of a validated checkout."""
    root = repo_root() if repo is None else _validate_checkout(_resolve(repo))
    return root / "workspace"


PROJECT_BUCKETS = ("1-Projects", "5-Archive")


def project_dir(name: str, repo: Path | None = None) -> Path:
    """A project's folder by name: in active projects (1-Projects or split projects/), or in archive once archived.
    A posted video stays live after its project is archived, so anything that reads a video's records by name
    looks here. A name found in neither returns the active projects path, so the caller's own missing-folder check fires."""
    if repo is None and split_workspace_root() is not None:
        from tools.shared.workspace_layout import resolve_layout

        layout = resolve_layout()
        buckets = (layout.projects_dir, layout.archive_dir)
    else:
        workspace = (repo_root() if repo is None else Path(repo)) / "workspace"
        buckets = tuple(workspace / bucket for bucket in PROJECT_BUCKETS)
    for bucket_dir in buckets:
        if (bucket_dir / name).is_dir():
            return bucket_dir / name
    return buckets[0] / name


def project_dirs(pattern: str = "*", repo: Path | None = None) -> list[Path]:
    """Every project folder matching `pattern`, active ones first, then archived ones."""
    if repo is None and split_workspace_root() is not None:
        from tools.shared.workspace_layout import resolve_layout

        layout = resolve_layout()
        buckets = (layout.projects_dir, layout.archive_dir)
    else:
        workspace = (repo_root() if repo is None else Path(repo)) / "workspace"
        buckets = tuple(workspace / bucket for bucket in PROJECT_BUCKETS)
    return [p for bucket_dir in buckets for p in sorted(bucket_dir.glob(pattern)) if p.is_dir()]


def plugin_root(repo: Path | None = None) -> Path:
    """Return the studio plugin directory of a validated checkout."""
    root = repo_root() if repo is None else _validate_checkout(_resolve(repo))
    return root / "studio-plugin"


def checkout_python_env() -> dict[str, str]:
    """Make the checkout importable by child Python while keeping its working directory."""
    environment = os.environ.copy()
    original = environment.get("PYTHONPATH")
    checkout = str(repo_root())
    environment["PYTHONPATH"] = os.pathsep.join((checkout, original)) if original else checkout
    environment["PYTHONSAFEPATH"] = "1"
    return environment


def engine_root(start: Path | None = None) -> Path:
    """Find installed code and plugin resources without requiring private data."""
    origin = _resolve(Path(__file__) if start is None else start)
    directory = origin if origin.is_dir() else origin.parent
    for candidate in (directory, *directory.parents):
        if all((candidate / marker).is_file() for marker in _ROOT_MARKERS):
            for marker in _ROOT_MARKERS:
                _require(candidate, marker)
            if (candidate / "studio-plugin/README.md").is_file():
                _require(candidate, "studio-plugin/README.md")
                return candidate
            if (candidate / "pyproject.toml").is_file():
                _require(candidate, "pyproject.toml")
                return candidate
        if (
            (candidate / "tools/shared/paths.py").is_file()
            and (candidate / "tools/workspace/cs_cli.py").is_file()
            and (candidate / "tools/workspace/public/creator.v2.schema.json").is_file()
        ):
            _require(candidate, "tools/shared/paths.py")
            _require(candidate, "tools/workspace/cs_cli.py")
            _require(candidate, "tools/workspace/public/creator.v2.schema.json")
            return candidate
    raise FileNotFoundError("No content engine found")


def split_workspace_root(start: Path | None = None) -> Path | None:
    """Locate an explicit split creator workspace via CONTENT_STUDIO_WORKSPACE or an ancestor creator.json.

    Returns None when no split workspace is active (preserving legacy embedded checkout behavior).
    """
    env_root = os.environ.get("CONTENT_STUDIO_WORKSPACE")
    if env_root:
        candidate = _resolve(Path(env_root))
        if not candidate.is_dir() or not (candidate / "creator.json").is_file():
            raise FileNotFoundError(f"CONTENT_STUDIO_WORKSPACE must contain creator.json: {candidate}")
        return candidate
    origin = _resolve(Path.cwd() if start is None else start)
    directory = origin if origin.is_dir() else origin.parent
    for candidate in (directory, *directory.parents):
        if (candidate / "creator.json").is_file():
            return candidate
    return None


def active_workspace_root(start: Path | None = None) -> Path:
    """Resolve the active workspace: split creator.json workspace when selected, else legacy embedded checkout."""
    split = split_workspace_root(start)
    if split is not None:
        return split
    return workspace_root()
