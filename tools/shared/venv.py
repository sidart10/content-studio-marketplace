"""Restart command entry points under the environment that owns their dependency."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import sys

from tools.shared.paths import checkout_python_env, repo_root


ANALYSIS_VENV = Path.home() / ".cache/content-agent/venv-analysis"


def _reexec(dependency: str, venv: Path, entry: dict) -> None:
    if entry.get("__name__") != "__main__" or importlib.util.find_spec(dependency):
        return
    python = venv / "bin/python"
    if not python.is_file() or Path(sys.prefix).resolve() == venv.resolve():
        return

    spec = entry.get("__spec__")
    if spec is not None:
        command = ["-m", spec.name]
    elif entry.get("__file__"):
        command = [str(Path(entry["__file__"]).resolve())]
    else:
        return

    environment = checkout_python_env() if spec is not None else os.environ.copy()
    os.execve(python, [str(python), *command, *sys.argv[1:]], environment)


def reexec_in_workspace_venv(module: str, *, entry: dict | None = None) -> None:
    """Restart a CLI with the workspace venv when a dependency is missing.

    Pass `entry=globals()` when a helper invokes this on behalf of the CLI.
    Older entry points can call directly. Calls from imported libraries or
    standalone exported/wheel installs (no embedded checkout) are a no-op.
    """
    try:
        root = repo_root()
    except FileNotFoundError:
        return
    _reexec(module, root / ".venv", sys._getframe(1).f_globals if entry is None else entry)


def reexec_in_analysis_venv(module: str, *, entry: dict | None = None) -> None:
    """Restart a CLI with the separately installed footage analysis environment."""
    _reexec(module, ANALYSIS_VENV, sys._getframe(1).f_globals if entry is None else entry)
