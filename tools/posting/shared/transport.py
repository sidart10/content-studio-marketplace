"""Media and transport utilities shared by publishing platforms."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Literal
import urllib.request

from tools.posting.shared.context import posting_state_dir
from tools.shared import treg_client
from tools.shared.paths import split_workspace_root
from tools.shared.workspace_layout import is_split_mode, resolve_layout


CALLER = "publish-video/post_content"
TransportMode = Literal["direct", "treg"]


def _posting_state_dir() -> Path:
    return globals().get("POSTING_STATE") or posting_state_dir()


def __getattr__(name: str):
    if name == "POSTING_STATE":
        return posting_state_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def active_transport(start: Path | None = None) -> TransportMode:
    """Resolve the active posting/analytics transport ('direct' or 'treg').

    Split creator workspaces default to 'direct'; embedded studio checkouts keep
    'treg' unless explicitly overridden via CONTENT_STUDIO_POSTING_TRANSPORT.
    """
    override = (os.environ.get("CONTENT_STUDIO_POSTING_TRANSPORT") or "").strip().lower()
    if override:
        if override in ("direct", "treg"):
            return override  # type: ignore[return-value]
        raise ValueError(f"Unsupported CONTENT_STUDIO_POSTING_TRANSPORT {override!r}; use 'direct' or 'treg'.")

    if is_split_mode(start):
        return "direct"

    return "treg"


def cache_name(path: Path, suffix: str) -> str:
    """A cache file name unique to this source file (keyed on full path, size, and mtime)."""
    st = path.stat()
    key = hashlib.sha256(f"{path.resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:12]
    return f"{path.stem}--{key}{suffix}"


def _duration(p: Path) -> float:
    return float(
        subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    )


def _thumb(p: Path, t: float) -> bytes:
    """One frame at t seconds as a 16x16 grey thumbnail (256 bytes)."""
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(p), "-frames:v", "1",
         "-vf", "scale=16:16,format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout


def check_same_video(copy: Path, master: Path, max_len_diff: float = 0.5, max_pixel_diff: float = 24.0) -> None:
    """Raise unless `copy` is a re-encode of `master`: same length and picture at 20%, 50%, and 80%."""
    a, b = _duration(copy), _duration(master)
    if abs(a - b) > max_len_diff:
        raise RuntimeError(f"{copy.name} is not {master.name}: {a:.1f} s against {b:.1f} s; nothing was posted")
    for frac in (0.2, 0.5, 0.8):
        x, y = _thumb(copy, b * frac), _thumb(master, b * frac)
        if not x or len(x) != len(y):
            raise RuntimeError(f"could not compare {copy.name} with {master.name} at {frac:.0%}; nothing was posted")
        diff = sum(abs(i - j) for i, j in zip(x, y)) / len(x)
        if diff > max_pixel_diff:
            raise RuntimeError(
                f"{copy.name} is not {master.name}: the picture differs at {frac:.0%} "
                f"(mean grey difference {diff:.0f}); nothing was posted"
            )


def tc(endpoint: str, **kw):
    return treg_client.call(endpoint, caller=CALLER, **kw)


def put_bytes(target: str, data: bytes, content_type: str, through_treg: bool, headers: dict | None = None) -> dict:
    """Upload leg. Signed upload URLs take the bytes directly; account-bound ones go through treg."""
    if through_treg:
        r = tc(target, method="PUT", raw_body=data, content_type=content_type, extra_headers=headers or {}, timeout=900)
        return r.headers
    req = urllib.request.Request(target, data=data, method="PUT", headers={"Content-Type": content_type, **(headers or {})})
    with urllib.request.urlopen(req, timeout=900) as resp:
        return {k.lower(): v for k, v in resp.headers.items()}


def host(path: Path) -> str:
    # Upload checks and the later send need the same bytes. Reuse their hosted
    # copy while it has at least 20 minutes left; never key by filename alone.
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    receipt = _posting_state_dir() / "hosted-media" / f"{digest}.json"
    minimum_expiry = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=20)
    try:
        cached = json.loads(receipt.read_text())
        expiry = datetime.datetime.fromisoformat(cached["expires_at"].replace("Z", "+00:00"))
        if cached.get("sha256") == digest and cached.get("url", "").startswith("https://") and expiry > minimum_expiry:
            return cached["url"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    command = ["treg", "host", str(path), "--json"]
    out = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if out.returncode and "TREG_TOKEN was rejected" in (out.stderr + out.stdout):
        # a stale TREG_TOKEN from the secrets overrides `treg login`; the CLI's own login still works
        env = {k: v for k, v in os.environ.items() if k != "TREG_TOKEN"}
        out = subprocess.run(command, capture_output=True, text=True, timeout=600, env=env)
    try:
        result = json.loads(out.stdout)
    except ValueError:
        result = {}
    if not isinstance(result, dict):
        result = {}
    url = result.get("url", "")
    if out.returncode or not isinstance(url, str) or not url.startswith("https://"):
        detail = str(result.get("detail") or result.get("message") or "")[:300]
        raise RuntimeError(f"treg host failed: {detail} {out.stderr.strip()[:200]}".strip())
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(
        json.dumps(
            {
                "sha256": digest,
                "url": url,
                "expires_at": result.get("expires_at"),
                "provider": "treg",
            },
            indent=2,
        )
        + "\n"
    )
    return url


class ShareUnavailable(RuntimeError):
    """Studio's share link can't be made or doesn't answer."""


def share_link(path: Path, minutes: int = 180) -> tuple[str, str, str | None]:
    """(public url, token, derived store key or None) for one full-size master via Studio R2."""
    from tools.workspace import media_store as ms

    path = Path(path).resolve()
    digest = ms.sha256_file(path)
    layout = resolve_layout()
    projects = layout.projects_dir.resolve() if layout.mode == "split" else (ms.root().resolve() / "workspace/1-Projects")
    store = ms.Store(timeout=600)
    try:
        rel = path.relative_to(projects)
        key = f"projects/{rel.as_posix()}" if len(rel.parts) == 4 and rel.parts[1:3] == ("exports", "master") else None
    except ValueError:
        key = None
    derived = None
    mac = ms.where() == "mac"
    try:
        if key:
            head = store.head(key)
            if not head or head.get("sha256") != digest:
                record = ms.git_record(key)
                if not mac or (record and record["sha256"] != digest):
                    key = None
                else:
                    store.upload(key, path, digest, if_match=(head or {}).get("sha256") or "none")
        if not key:
            if not mac:
                raise ShareUnavailable(f"the store has no copy of {path.name} with this sha256, and only the Mac uploads")
            key = derived = f"jobs/share-{digest[:12]}/{path.name}"
            head = store.head(key)
            if not head or head.get("sha256") != digest:
                store.upload(key, path, digest)
        made = store.share(key, minutes)
    except ms.StoreError as e:
        raise ShareUnavailable(str(e)) from None
    url, token = made.get("url", ""), made.get("token", "")
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "content-agent-share-check/1"})
        with urllib.request.urlopen(req, timeout=60) as res:
            length = int(res.headers.get("Content-Length") or -1)
    except Exception as e:  # noqa: BLE001
        end_share(token, derived)
        raise ShareUnavailable(f"share link doesn't answer ({str(e)[:120]}); deploy content-studio-share "
                               "(npm run deploy:share in sidart10/content-studio-cloudflare)") from None
    if length != path.stat().st_size:
        end_share(token, derived)
        raise ShareUnavailable(f"share link serves {length} bytes, the file is {path.stat().st_size}")
    return url, token, derived


def end_share(token: str, trash_key: str | None = None) -> None:
    """End a share link at once (and move a derived copy's store object to trash/). Never raises."""
    if not token:
        return
    from tools.workspace import media_store as ms

    try:
        store = ms.Store()
        store.unshare(token)
        if trash_key:
            store.trash(trash_key)
    except Exception:  # noqa: BLE001
        pass


def jpeg(path: Path) -> Path:
    """Convert an image to JPEG (quality 92) using macOS `sips` when available, else Pillow or FFmpeg."""
    if path.suffix.lower() in (".jpg", ".jpeg"):
        return path
    out = _posting_state_dir() / cache_name(path, ".jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    sips = shutil.which("sips")
    if sips:
        subprocess.run([sips, "-s", "format", "jpeg", "-s", "formatOptions", "92", str(path), "--out", str(out)],
                       check=True, capture_output=True)
        return out
    try:
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError:
        Image = None  # type: ignore[assignment]
    if Image is not None:
        with Image.open(path) as img:
            if img.mode in ("RGBA", "LA", "P"):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                bg.save(out, format="JPEG", quality=92)
            else:
                img.convert("RGB").save(out, format="JPEG", quality=92)
        return out
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(path), "-frames:v", "1", "-q:v", "2", str(out)],
                       check=True, capture_output=True)
        return out
    raise RuntimeError("Cannot convert image to JPEG: neither sips, Pillow, nor ffmpeg is available.")
