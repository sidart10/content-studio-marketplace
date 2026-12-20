"""Shared paths and records for the thumbnail studio.

Imported by make_thumbnail.py, thumbnail_studio.py and the review-video-thumbnails
scripts. Nothing here calls a paid provider. All workspace paths resolve lazily via
tools.shared.workspace_layout.resolve_layout() so split creator workspaces never touch
an embedded checkout.
"""
from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import json
import os
import re as _re

from tools.shared.hashing import sha256_file as sha  # noqa: E402
from tools.shared.io import now_local_seconds as now  # noqa: E402
from tools.shared.workspace_layout import resolve_layout  # noqa: E402

UPLOAD_DIR = "upload"
CHROME = os.environ.get("CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
W, H = 1280, 720


def root_dir() -> str:
    if "ROOT" in globals():
        return str(globals()["ROOT"])
    layout = resolve_layout()
    return str(layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root)


def studio_dir() -> str:
    if "STUDIO" in globals():
        return os.path.realpath(str(globals()["STUDIO"]))
    env = os.environ.get("THUMB_STUDIO")
    if env:
        return os.path.realpath(env)
    return os.path.realpath(str(resolve_layout().banks_dir / "thumbnail-studio"))


def ledger_path() -> str:
    if "LEDGER" in globals():
        return str(globals()["LEDGER"])
    return os.path.join(studio_dir(), "likeness/ledger.json")


def compositing_dir() -> str:
    if "COMPOSITING" in globals():
        return str(globals()["COMPOSITING"])
    return os.path.join(studio_dir(), "likeness/compositing")


def comp_sources_path() -> str:
    if "COMP_SOURCES" in globals():
        return str(globals()["COMP_SOURCES"])
    return os.path.join(compositing_dir(), "sources.json")


def history_path() -> str:
    if "HISTORY" in globals():
        return str(globals()["HISTORY"])
    return os.path.join(studio_dir(), "history.jsonl")


def logos_dir() -> str:
    if "LOGOS" in globals():
        return str(globals()["LOGOS"])
    return str(resolve_layout().banks_dir / "third-party-logos")


def videos_dir() -> str:
    if "VIDEOS" in globals():
        return str(globals()["VIDEOS"])
    return os.path.join(studio_dir(), "videos")


def __getattr__(name: str):
    loaders = {
        "ROOT": root_dir,
        "STUDIO": studio_dir,
        "LEDGER": ledger_path,
        "COMPOSITING": compositing_dir,
        "COMP_SOURCES": comp_sources_path,
        "HISTORY": history_path,
        "LOGOS": logos_dir,
        "VIDEOS": videos_dir,
    }
    if name in loaders:
        return loaders[name]()
    raise AttributeError(name)


def chrome_screenshot(args, out, retries=1):
    """Headless Chrome screenshot that judges success by the file, not the exit code."""
    import shutil
    import subprocess
    import tempfile

    for attempt in range(retries + 1):
        if os.path.exists(out):
            os.remove(out)
        profile = tempfile.mkdtemp(prefix="thumb-chrome-")
        try:
            r = subprocess.run(
                [CHROME, "--headless", "--disable-gpu", f"--user-data-dir={profile}", "--no-first-run",
                 "--no-default-browser-check", f"--screenshot={out}", *args],
                capture_output=True,
            )
        finally:
            shutil.rmtree(profile, ignore_errors=True)
        if os.path.exists(out) and os.path.getsize(out) > 0:
            return out
    raise RuntimeError(f"Chrome wrote no screenshot (exit {r.returncode}): {r.stderr.decode(errors='replace')[-400:]}")


KEBAB = _re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
VIDEO_ID = _re.compile(r"^VID-\d{4}-\d{2}-[a-z0-9]+(-[a-z0-9]+)*$")
SLOTS = ("a", "b", "c")


def check_name(name, kind="file"):
    """Return None if `name` follows the studio naming convention, else the reason."""
    if kind == "video":
        return None if VIDEO_ID.match(name) else "video folders are VID-YYYY-MM-<kebab> (C9)"
    if kind == "concept":
        return None if KEBAB.match(name) else "concept ids are lowercase-kebab"
    stem = name.split(".", 1)[0]
    if name in ("README.md", "index.md") or name.startswith((".", "_")):
        return None
    return None if _re.match(r"^[a-z0-9]+(-{1,2}[a-z0-9]+)*$", stem) and name == name.lower() else "use lowercase-kebab"


def studio_path(p):
    """Resolve a spec path: absolute, or relative to the studio root."""
    p = os.path.expanduser(p)
    return p if os.path.isabs(p) else os.path.join(studio_dir(), p)


def rel(p):
    p = os.path.abspath(p)
    studio = studio_dir()
    return os.path.relpath(p, studio) if p.startswith(studio + os.sep) else p


def video_dir(video):
    return os.path.join(videos_dir(), video)


def ledger():
    lp = ledger_path()
    return json.load(open(lp)) if os.path.exists(lp) else {"items": {}}


def comp_sources():
    cp = comp_sources_path()
    return json.load(open(cp)) if os.path.exists(cp) else {}


def likeness_verdict(path):
    """Return (label, ledger_key, how) for an image of the presenter used in a thumbnail."""
    path = os.path.abspath(studio_path(path))
    if not os.path.exists(path):
        return None, None, "file does not exist"
    digest = sha(path)
    items = ledger()["items"]
    src = comp_sources().get(os.path.basename(path))
    if src and os.path.dirname(path) == compositing_dir():
        if src.get("sha256") != digest:
            return None, src["ledger_key"], "compositing file changed since it was registered"
        item = items.get(src["ledger_key"], {})
        return item.get("label"), src["ledger_key"], "compositing source of ledger item"
    key = digest[:16]
    if key in items:
        return items[key].get("label"), key, "ledger item"
    for k, item in items.items():
        if os.path.abspath(item.get("library_path") or "-") == path:
            ok = os.path.exists(item["path"]) and sha(item["path"]) == digest or k == key
            return (item.get("label"), k, "approved-library copy") if ok else (None, k, "library copy differs from the rated image")
    return None, None, "not in the likeness ledger"


def logo_manifest():
    path = os.path.join(logos_dir(), "manifest.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def logo_file(slug, variant="color"):
    m = logo_manifest()
    if slug not in m:
        raise KeyError(f"logo '{slug}' is not in the logo kit; add it with build_logo_kit.py")
    real = m[slug].get("alias_of", slug)
    path = os.path.join(logos_dir(), real, f"{real}-{variant}.png")
    if not os.path.exists(path):
        raise FileNotFoundError(f"logo kit has no {variant} variant for '{real}' ({path})")
    return path


def log_event(kind, **fields):
    ev = {"at": now(), "event": kind, **fields}
    hp = history_path()
    os.makedirs(os.path.dirname(hp), exist_ok=True)
    with open(hp, "a") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def events(video=None, kind=None):
    hp = history_path()
    if not os.path.exists(hp):
        return []
    out = []
    for line in open(hp):
        if not line.strip():
            continue
        ev = json.loads(line)
        if video and ev.get("video") != video:
            continue
        if kind and ev.get("event") != kind:
            continue
        out.append(ev)
    return out


def render_events(video):
    return events(video, "render")


def latest_renders(video):
    last = {}
    for ev in render_events(video):
        last[ev["concept"]] = ev
    return last


def render_event(video, render):
    evs = [e for e in render_events(video) if e["render"] == render]
    return evs[-1] if evs else None


def next_version(video, concept, rdir):
    import glob

    hist = [e.get("version", 0) for e in render_events(video) if e["concept"] == concept]
    disk = [int(m.group(1)) for f in glob.glob(os.path.join(rdir, f"{concept}-v*.png"))
            if (m := _re.search(rf"{_re.escape(concept)}-v(\d+)\.png$", f))]
    return max(hist + disk, default=0) + 1


def decisions(video):
    from tools.shared.workspace_layout import creator_profile

    profile = creator_profile()
    name = str(profile.get("name") or "").strip()
    prefixes = [p for p in (f'{name}: "', f'{name.split()[0]}: "' if name else "") if p]
    if profile.get("mode") == "split":
        prefixes.append('creator: "')
    else:
        prefixes.append('Sid: "')
    prefixes_t = tuple(dict.fromkeys(prefixes))
    last = {}
    for ev in events(video):
        if ev.get("event") == "decision":
            last[ev["render"]] = ev
        elif ev.get("event") == "final":
            approval = str(ev.get("approval", ""))
            if any(approval.startswith(p) for p in prefixes_t):
                last[ev["render"]] = {"at": ev["at"], "video": video, "render": ev["render"], "sha256": ev["sha256"],
                                      "decision": "pick", "note": approval, "source": "chat"}
    return last
