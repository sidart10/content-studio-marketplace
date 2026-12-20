"""Runtime GSAP script resolution without bundling GSAP in public exports.

Resolution order:
1. ``CONTENT_STUDIO_GSAP_JS`` environment variable (explicit file path)
2. Local ``node_modules/gsap/dist/gsap.min.js`` under candidate search roots
3. Local ``hyperframes`` installation bundling ``gsap.min.js``
4. Legacy private ``vendor/`` GSAP (only in embedded private mode)
5. Optional CDN opt-in (``allow_cdn=True``) returning ``(None, cdn_url)``
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil

from tools.shared.paths import split_workspace_root
from tools.shared.workspace_layout import is_split_mode

DEFAULT_GSAP_CDN_URL = "https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"
_LEGACY_GSAP_NAME = "-".join(("gsap", "3.14.2.min.js"))
LEGACY_VENDOR_GSAP = Path(__file__).resolve().parent / "vendor" / _LEGACY_GSAP_NAME
INSTALL_ERROR_MESSAGE = "GSAP not found. Install hyperframes or run: npm install gsap"

_NODE_GSAP_REL = Path("node_modules/gsap/dist/gsap.min.js")
_HYPERFRAMES_GSAP_RELS = (
    Path("node_modules/hyperframes/node_modules/gsap/dist/gsap.min.js"),
    Path("node_modules/hyperframes/dist/vendor/gsap.min.js"),
    Path("node_modules/hyperframes/assets/gsap.min.js"),
    Path("node_modules/hyperframes/vendor/gsap.min.js"),
)


def _candidate_roots(search_roots: list[Path] | None) -> list[Path]:
    raw_roots: list[Path] = []
    if search_roots is not None:
        raw_roots.extend(Path(root) for root in search_roots)
    else:
        raw_roots.append(Path.cwd())
    try:
        split = split_workspace_root()
    except FileNotFoundError:
        split = None
    if split is not None:
        raw_roots.append(split)

    seen: set[Path] = set()
    roots: list[Path] = []
    for root in raw_roots:
        resolved = root.expanduser().resolve()
        if resolved not in seen:
            seen.add(resolved)
            roots.append(resolved)
    return roots


def _hyperframes_cli_gsap() -> Path | None:
    exe = shutil.which("hyperframes")
    if not exe:
        return None
    resolved = Path(exe).resolve()
    for parent in resolved.parents:
        for rel in (_NODE_GSAP_REL, *_HYPERFRAMES_GSAP_RELS):
            candidate = parent / rel
            if candidate.is_file():
                return candidate.resolve()
        if parent.name == "node_modules":
            direct = parent / "gsap" / "dist" / "gsap.min.js"
            if direct.is_file():
                return direct.resolve()
            nested = parent / "hyperframes" / "node_modules" / "gsap" / "dist" / "gsap.min.js"
            if nested.is_file():
                return nested.resolve()
    return None


def resolve_gsap_script(
    search_roots: list[Path] | None = None,
    *,
    allow_cdn: bool = False,
    allow_legacy_vendor: bool | None = None,
    cdn_url: str = DEFAULT_GSAP_CDN_URL,
) -> tuple[Path | None, str]:
    """Resolve a GSAP script path and source label, or opt into a CDN URL.

    Returns ``(path, source)`` where ``source`` is one of ``"env"``,
    ``"node_modules"``, ``"hyperframes"``, ``"legacy_vendor"``, or the CDN URL
    (when ``path`` is ``None`` and ``allow_cdn=True``).

    Raises ``RuntimeError`` with actionable install instructions if absent.
    """
    env_raw = os.environ.get("CONTENT_STUDIO_GSAP_JS", "").strip()
    if env_raw:
        env_path = Path(env_raw).expanduser().resolve()
        if not env_path.is_file():
            raise RuntimeError(
                f"CONTENT_STUDIO_GSAP_JS does not exist: {env_path}. {INSTALL_ERROR_MESSAGE}"
            )
        return env_path, "env"

    roots = _candidate_roots(search_roots)

    for root in roots:
        candidate = root / _NODE_GSAP_REL
        if candidate.is_file():
            return candidate.resolve(), "node_modules"

    for root in roots:
        for rel in _HYPERFRAMES_GSAP_RELS:
            candidate = root / rel
            if candidate.is_file():
                return candidate.resolve(), "hyperframes"

    cli_gsap = _hyperframes_cli_gsap()
    if cli_gsap is not None:
        return cli_gsap, "hyperframes"

    if allow_legacy_vendor is None:
        try:
            allow_legacy_vendor = not is_split_mode()
        except FileNotFoundError:
            allow_legacy_vendor = False

    if allow_legacy_vendor and LEGACY_VENDOR_GSAP.is_file():
        return LEGACY_VENDOR_GSAP.resolve(), "legacy_vendor"

    if allow_cdn:
        return None, cdn_url

    raise RuntimeError(INSTALL_ERROR_MESSAGE)
