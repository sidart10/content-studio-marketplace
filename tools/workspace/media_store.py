#!/usr/bin/env python3
"""The media store (#42): masters, project media, libraries and Mac job results in Studio's private R2 bucket.

Nobody here holds Cloudflare credentials. Local and cloud runs reach the bucket only through Studio's Worker
(sidart10/content-studio-cloudflare, src/mediastore.ts) with the Access service token every Studio writer uses
(STUDIO_ACCESS_CLIENT_ID / _SECRET), and every byte streams through the Worker. The bucket has no public access,
no r2.dev URL and no custom domain; media of Sid and his family may live there (AGENTS.md) but never in plain git.

    W=tools/workspace/with-secrets.sh; M="python3 -m tools.workspace.media_store"
    $W $M status [--local]                          # what the store holds per area (and what a push would send)
    $W $M push libraries [NAME...] [--dry-run [--local-only]]
                                                    # Mac: one-way push of the libraries, deletion cap, size cap
    $W $M push projects P... [--full] [--dry-run]   # Mac: key media (masters, covers, manifest-named), or --full
    $W $M pull <key-or-prefix>... [--replace]       # anyone: download, check sha256, place it in the checkout
    $W $M inbox put FILE --target KEY [--run R]     # cloud: what a run made goes to inbox/<run>/<target key>
    $W $M inbox list                                # what waits to be filed
    $W $M inbox file [--dry-run]                    # Mac: file each inbox item into its place, then push it
    $W $M list <prefix>                             # raw listing

Layout (keys): `projects/<project>/<path>` mirrors workspace/1-Projects, `libraries/<library>/<path>` mirrors
workspace/4-Resources, `jobs/<job_id>/<name>` holds Mac job results (#51), `inbox/<run>/<target key>` holds cloud-made
files until the Mac files them, `quarantine/<key>` and `trash/<date>/<key>` hold what was moved aside. Nothing is ever
hard-deleted by this tool; Sid empties trash/ and quarantine/ himself.

Rules this tool keeps:
- One way. Only the Mac pushes projects/ and libraries/ (and job results); a cloud run writes inbox/ only. The cloud
  and the Mac share one service token until Sid issues the Mac its own (then the Worker enforces it through
  MEDIA_MAC_CLIENT_IDS); until then this tool refuses Mac commands in the cloud (`cloud_posting.where()`).
- Checksums. Every upload carries its sha256 and R2 refuses bytes that differ (multipart uploads record the claimed
  hash); every download is re-hashed. An object whose bytes don't match its own sha256 is quarantined, on the Worker
  and as a local copy in .state/media-store/quarantine/, and is never placed.
- Git records win. A project file's record is its sha256 in the manifest (via the project's `.progress.json`
  `manifest_sha256`), then the `.progress.json` `sha256` the Mac last hashed. A push never sends a local file that
  differs from its manifest record; a pull never places a stored file that differs from the record; an inbox item
  that would replace a recorded or existing file with different bytes stays in the inbox as a conflict.
- Deletion cap. A push moves stored files that are gone locally to trash/, at most --max-deletes (default 10) per
  push; over the cap it moves none and says so (uploads still go). Key-media project pushes never delete.
- Size cap. A push that would take the store past --max-store-gb (default 10, R2's free storage; MEDIA_STORE_MAX_GB)
  is refused before it uploads anything: more storage is a billing choice for Sid.
- Only git-ignored media are pushed for libraries and --full projects; tracked files (LFS images) already reach the
  cloud through git.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

AREAS = ("projects", "libraries", "jobs", "inbox", "quarantine", "trash")
# The libraries the Mac pushes (folders in workspace/4-Resources holding git-ignored media).
LIBRARIES = ("sound-library", "sound-bank", "presenter", "thumbnail-studio", "graphics-bank", "broll-bank",
             "media-library", "footage-bank", "geo")
MEDIA_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".mxf", ".wav", ".mp3", ".m4a", ".aac", ".flac", ".aif",
                  ".aiff", ".ogg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic", ".tif", ".tiff", ".srt", ".vtt"}
KEY_FOLDERS = ("exports/master", "publish/cover", "publish/social")
SKIP_PARTS = {"node_modules", ".git", "__pycache__", ".venv", "_frames", "proxies", ".cache"}
DEFAULT_URL = ""
USER_AGENT = "content-studio-media-store/1"
MAX_DELETES = 10
MAX_STORE_GB = 10.0
PUT_MAX = int(os.environ.get("MEDIA_STORE_PUT_MAX") or 95 * 1024 * 1024)
PART_BYTES = int(os.environ.get("MEDIA_STORE_PART_BYTES") or 50 * 1024 * 1024)
CHUNK = 1 << 20


class StoreError(RuntimeError):
    pass


def root() -> Path:
    env = os.environ.get("MEDIA_STORE_ROOT")
    if env:
        return Path(env).resolve()
    from tools.shared.workspace_layout import resolve_layout

    layout = resolve_layout()
    return layout.workspace_root if layout.mode == "split" else layout.workspace_root.parent


def _default_studio_url() -> str:
    from tools.shared.workspace_layout import creator_profile

    url = creator_profile().get("studio_url")
    return str(url).strip() if isinstance(url, str) and url.strip() else ""


def state_dir() -> Path:
    env = os.environ.get("MEDIA_STORE_STATE")
    if env:
        return Path(env)
    env_root = os.environ.get("MEDIA_STORE_ROOT")
    if env_root:
        return Path(env_root).resolve() / ".state/media-store"
    from tools.shared.workspace_layout import resolve_layout

    return resolve_layout().state_dir / "media-store"


def where() -> str:
    from tools.posting.cloud_posting import where as w
    return w()


def require_mac(what: str) -> None:
    if where() != "mac":
        raise StoreError(f"{what} runs only on the Mac (the master copy); a cloud run writes inbox/ "
                         "(media_store inbox put)")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


class HashCache:
    """sha256 by (path, size, mtime_ns), so a push of 3,000 unchanged files doesn't re-read gigabytes."""

    def __init__(self, path: Path):
        self.path = path
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}
        self.dirty = False

    def get(self, file: Path) -> str:
        st = file.stat()
        key = str(file.resolve())
        row = self.data.get(key)
        if row and row["size"] == st.st_size and row["mtime_ns"] == st.st_mtime_ns:
            return row["sha256"]
        digest = sha256_file(file)
        self.data[key] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": digest}
        self.dirty = True
        return digest

    def save(self) -> None:
        if self.dirty:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, sort_keys=True), encoding="utf-8")
            tmp.replace(self.path)


# ---------- keys and local paths ----------
def check_key(key: str) -> str:
    parts = key.split("/")
    if parts[0] not in AREAS or len(parts) < 3 or any(p in ("", ".", "..") for p in parts) or "\\" in key:
        raise StoreError(f"bad key {key!r}: <area>/<name>/<path>, area one of {', '.join(AREAS)}")
    return key


def _resolve_explicit_layout(target: Path):
    from tools.shared.workspace_layout import resolve_layout

    saved = os.environ.pop("CONTENT_STUDIO_WORKSPACE", None)
    try:
        return resolve_layout(target)
    finally:
        if saved is not None:
            os.environ["CONTENT_STUDIO_WORKSPACE"] = saved


def _layout_for_base(base: Path | None = None):
    from tools.shared.workspace_layout import resolve_layout

    if base is not None:
        target = base.resolve()
        if (target / "creator.json").is_file() or (target / "AGENTS.md").is_file():
            return _resolve_explicit_layout(target)
        return None
    env_root = os.environ.get("MEDIA_STORE_ROOT")
    if env_root:
        target = Path(env_root).resolve()
        if (target / "creator.json").is_file() or (target / "AGENTS.md").is_file():
            return _resolve_explicit_layout(target)
        return None
    return resolve_layout()


def local_path(key: str, base: Path | None = None) -> Path:
    """Where a projects/ or libraries/ key lives in the active workspace layout."""
    parts = check_key(key).split("/")
    layout = _layout_for_base(base)
    if parts[0] == "projects":
        if layout is not None:
            return layout.projects_dir / Path(*parts[1:])
        return (base or root()) / "workspace/1-Projects" / Path(*parts[1:])
    if parts[0] == "libraries":
        if layout is not None:
            return layout.banks_dir / Path(*parts[1:])
        return (base or root()) / "workspace/4-Resources" / Path(*parts[1:])
    if parts[0] == "jobs":
        return state_dir() / "jobs" / Path(*parts[1:])
    raise StoreError(f"{key} has no place in the checkout")


def inbox_target(key: str) -> str:
    parts = key.split("/")
    if parts[0] != "inbox" or len(parts) < 5:
        raise StoreError(f"{key} isn't inbox/<run>/<target key>")
    return check_key("/".join(parts[2:]))


def url_key(key: str) -> str:
    return "/".join(urllib.parse.quote(p, safe="") for p in key.split("/"))


# ---------- git records ----------
def git_record(key: str, base: Path | None = None) -> dict | None:
    """What git says a project file should be: {sha256, source} from the project's .progress.json, or None."""
    parts = key.split("/")
    if parts[0] != "projects" or len(parts) < 3:
        return None
    layout = _layout_for_base(base)
    if layout is not None:
        rec_path = layout.projects_dir / parts[1] / ".progress.json"
    else:
        rec_path = (base or root()) / "workspace/1-Projects" / parts[1] / ".progress.json"
    try:
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    rel = "/".join(parts[2:])
    for row in rec.get("key_media") or []:
        if row.get("path") == rel:
            if row.get("manifest_sha256"):
                return {"sha256": row["manifest_sha256"], "source": "manifest"}
            if row.get("sha256"):
                return {"sha256": row["sha256"], "source": ".progress.json"}
    return None


# ---------- the Worker ----------
class Store:
    def __init__(self, url: str | None = None, client_id: str | None = None, secret: str | None = None,
                 timeout: float = 120):
        self.url = (url or os.environ.get("STUDIO_URL") or _default_studio_url() or DEFAULT_URL).rstrip("/")
        self.client_id = client_id if client_id is not None else os.environ.get("STUDIO_ACCESS_CLIENT_ID", "")
        self.secret = secret if secret is not None else os.environ.get("STUDIO_ACCESS_CLIENT_SECRET", "")
        self.timeout = timeout
        self.writer = f"{where()}:{socket.gethostname().split('.')[0]}"

    def _open(self, method: str, path: str, body=None, headers: dict | None = None):
        if not self.client_id or not self.secret:
            raise StoreError("STUDIO_ACCESS_CLIENT_ID / STUDIO_ACCESS_CLIENT_SECRET missing: run through "
                             "tools/workspace/with-secrets.sh (or ask Sid to add the Studio service token to the "
                             "1Password Environment 'AI Agents')")
        h = {"CF-Access-Client-Id": self.client_id, "CF-Access-Client-Secret": self.secret, "User-Agent": USER_AGENT,
             "X-Store-Writer": self.writer, **(headers or {})}
        req = urllib.request.Request(self.url + path, data=body, method=method, headers=h)
        return urllib.request.urlopen(req, timeout=self.timeout)

    def _call(self, method: str, path: str, body=None, headers: dict | None = None, ok=(200,), retry: bool = True):
        for attempt in range(3):
            try:
                if hasattr(body, "seek"):
                    body.seek(0)
                with self._open(method, path, body, headers) as res:
                    raw = res.read()
                    return res.status, (json.loads(raw) if raw else None), dict(res.headers)
            except urllib.error.HTTPError as e:
                raw = e.read()
                try:
                    data = json.loads(raw) if raw else {}
                except ValueError:
                    data = {"error": f"HTTP {e.code}", "message": raw[:200].decode("utf-8", "replace")}
                if e.code in (429, 502, 503, 504) and retry and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                if e.code in ok:
                    return e.code, data, dict(e.headers)
                if e.code == 404 and (data or {}).get("error") == "no_route":
                    raise StoreError(f"Studio at {self.url} has no route for {method} {path.split('?')[0]} yet: "
                                     "deploy content-studio (npm run deploy)") from None
                raise StoreError(f"{method} {path}: {e.code} {json.dumps(data)[:300]}") from None
            except urllib.error.URLError as e:
                if retry and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise StoreError(f"can't reach Studio at {self.url}: {e.reason}") from e
        raise StoreError("unreachable")

    def list(self, prefix: str):
        cursor = None
        while True:
            q = {"prefix": prefix, **({"cursor": cursor} if cursor else {})}
            _, data, _ = self._call("GET", "/api/store/list?" + urllib.parse.urlencode(q))
            yield from data["objects"]
            cursor = data.get("cursor")
            if not data.get("truncated") or not cursor:
                return

    def status(self) -> dict:
        return self._call("GET", "/api/store/status")[1]["areas"]

    def head(self, key: str) -> dict | None:
        status, _, h = self._call("HEAD", f"/api/store/object/{url_key(key)}", ok=(200, 404))
        if status == 404:
            return None
        lower = {k.lower(): v for k, v in h.items()}
        return {"key": key, "size": int(lower.get("content-length") or 0), "sha256": lower.get("x-content-sha256") or None,
                "verified": lower.get("x-store-verified") or None}

    def download(self, key: str, dest: Path) -> str:
        """Stream an object to dest (via a temp file beside it); returns the sha256 of what arrived."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256()
        fd, tmp = tempfile.mkstemp(prefix=".media-store-", dir=dest.parent)
        try:
            with os.fdopen(fd, "wb") as out:
                try:
                    res = self._open("GET", f"/api/store/object/{url_key(key)}")
                except urllib.error.HTTPError as e:
                    raise StoreError(f"GET {key}: {e.code}") from None
                with res:
                    for block in iter(lambda: res.read(CHUNK), b""):
                        h.update(block)
                        out.write(block)
            os.replace(tmp, dest)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return h.hexdigest()

    def upload(self, key: str, path: Path, sha: str, if_match: str | None = None) -> dict:
        size = path.stat().st_size
        if size <= PUT_MAX:
            headers = {"X-Content-SHA256": sha, "Content-Length": str(size), "Content-Type": "application/octet-stream"}
            if if_match:
                headers["X-If-Match-SHA256"] = if_match
            with open(path, "rb") as f:
                return self._call("PUT", f"/api/store/object/{url_key(key)}", f, headers)[1]
        _, start, _ = self._call("POST", "/api/store/uploads", json.dumps({"key": key, "sha256": sha, "size": size}).encode(),
                                 {"Content-Type": "application/json"})
        if start.get("unchanged"):
            return start
        upload_id = urllib.parse.quote(start["uploadId"], safe="")
        q = "?key=" + urllib.parse.quote(key, safe="")
        parts = []
        try:
            with open(path, "rb") as f:
                n = 0
                while True:
                    block = f.read(PART_BYTES)
                    if not block:
                        break
                    n += 1
                    _, part, _ = self._call("PUT", f"/api/store/uploads/{upload_id}/{n}{q}", block,
                                            {"Content-Length": str(len(block)), "Content-Type": "application/octet-stream"})
                    parts.append({"partNumber": part["partNumber"], "etag": part["etag"]})
            return self._call("POST", f"/api/store/uploads/{upload_id}/complete",
                              json.dumps({"key": key, "parts": parts}).encode(), {"Content-Type": "application/json"})[1]
        except BaseException:
            try:
                self._call("DELETE", f"/api/store/uploads/{upload_id}{q}", retry=False)
            except StoreError:
                pass
            raise

    def share(self, key: str, minutes: int = 180) -> dict:
        """A short-lived public link to one stored master (content-studio src/share.ts): {token, url, expires_at}.
        Instagram fetches Reels by URL; this is that URL. End it with unshare() once the platform has the file."""
        body = json.dumps({"key": check_key(key), "minutes": int(minutes)}).encode()
        return self._call("POST", "/api/store/shares", body, {"Content-Type": "application/json"})[1]

    def unshare(self, token: str) -> dict:
        return self._call("DELETE", f"/api/store/shares/{urllib.parse.quote(token, safe='')}", retry=False)[1]

    def trash(self, key: str) -> dict:
        return self._call("DELETE", f"/api/store/object/{url_key(key)}")[1]

    def quarantine(self, key: str, reason: str, found: str | None = None) -> dict:
        body = json.dumps({"key": key, "reason": reason, **({"found_sha256": found} if found else {})}).encode()
        return self._call("POST", "/api/store/quarantine", body, {"Content-Type": "application/json"})[1]


# ---------- what the Mac has ----------
def ignored_files(base: Path, folder: Path) -> list[Path]:
    """Git-ignored files under folder (what git doesn't carry to the cloud)."""
    if not folder.is_dir():
        return []
    res = subprocess.run(["git", "-C", str(base), "ls-files", "-o", "-i", "--exclude-standard", "-z", "--",
                          str(folder.relative_to(base))], capture_output=True)
    if res.returncode != 0:
        raise StoreError(f"git ls-files failed in {base}: {res.stderr.decode()[:200]}")
    return [base / p.decode() for p in res.stdout.split(b"\0") if p]


def is_media(path: Path) -> bool:
    return (path.suffix.lower() in MEDIA_SUFFIXES and not path.name.startswith(("._", ".media-store-"))
            and not (set(path.parts) & SKIP_PARTS))


def library_files(base: Path, name: str) -> dict[str, Path]:
    layout = _layout_for_base(base)
    folder = (layout.banks_dir if layout is not None else base / "workspace/4-Resources") / name
    return {f"libraries/{name}/{p.relative_to(folder).as_posix()}": p
            for p in ignored_files(base, folder) if is_media(p) and p.is_file()}


def project_files(base: Path, project: str, full: bool) -> dict[str, Path]:
    layout = _layout_for_base(base)
    projects_dir = layout.projects_dir if layout is not None else base / "workspace/1-Projects"
    folder = projects_dir / project
    if not folder.is_dir():
        raise StoreError(f"no project {project} in {projects_dir}")
    out: dict[str, Path] = {}
    if full:
        for p in ignored_files(base, folder):
            if is_media(p) and p.is_file():
                out[f"projects/{project}/{p.relative_to(folder).as_posix()}"] = p
        return out
    try:
        rows = json.loads((folder / ".progress.json").read_text(encoding="utf-8")).get("key_media") or []
    except (OSError, ValueError):
        rows = []
    rels = {r["path"] for r in rows if r.get("path")}
    for kf in KEY_FOLDERS:
        d = folder / kf
        if d.is_dir():
            rels |= {p.relative_to(folder).as_posix() for p in d.rglob("*") if p.is_file() and is_media(p)}
    master = folder / "exports/master"
    if master.is_dir():   # each master's verify.json travels with it (posting checks the master against it)
        rels |= {p.relative_to(folder).as_posix() for p in master.glob("*.verify.json") if p.is_file()}
    for rel in sorted(rels):
        p = folder / rel
        if p.is_file() and (is_media(p) or p.name.endswith(".verify.json")):
            out[f"projects/{project}/{rel}"] = p
    return out


# ---------- push ----------
def push(store: Store | None, scope: str, names: list[str], full: bool = False, dry_run: bool = False,
         max_deletes: int = MAX_DELETES, max_store_gb: float | None = None, base: Path | None = None) -> dict:
    require_mac("push")
    base = base or root()
    cache = HashCache(state_dir() / "hash-cache.json")
    max_store_gb = float(os.environ.get("MEDIA_STORE_MAX_GB") or MAX_STORE_GB) if max_store_gb is None else max_store_gb
    if scope == "libraries":
        names = names or list(LIBRARIES)
        groups = {n: (f"libraries/{n}/", library_files(base, n), True) for n in names}
    elif scope == "projects":
        if not names:
            raise StoreError("name the projects to push (push projects VID-... [--full])")
        groups = {n: (f"projects/{n}/", project_files(base, n, full), full) for n in names}
    else:
        raise StoreError("push libraries|projects")

    plan = {"upload": [], "same": [], "conflict": [], "delete": [], "deletes_held": False}
    for name, (prefix, local, deletes) in groups.items():
        remote = {o["key"]: o for o in store.list(prefix)} if store else {}
        for key, path in sorted(local.items()):
            sha = cache.get(path)
            rec = git_record(key, base)
            if rec and rec["source"] == "manifest" and rec["sha256"] != sha:
                plan["conflict"].append({"key": key, "why": "the local file differs from the sha256 its manifest "
                                         "records; git records win, so it isn't pushed", "local": sha,
                                         "record": rec["sha256"]})
                continue
            have = remote.get(key)
            if have and have.get("sha256") == sha:
                plan["same"].append(key)
                continue
            plan["upload"].append({"key": key, "path": str(path), "bytes": path.stat().st_size, "sha256": sha,
                                   "replaces": (have or {}).get("sha256"), "replaces_bytes": (have or {}).get("size", 0)})
        if deletes:
            plan["delete"] += [{"key": k, "bytes": o.get("size", 0)} for k, o in sorted(remote.items()) if k not in local]
    cache.save()

    if len(plan["delete"]) > max_deletes:
        plan["deletes_held"] = True
    add = sum(u["bytes"] - (u["replaces_bytes"] or 0) for u in plan["upload"])
    plan["upload_bytes"] = sum(u["bytes"] for u in plan["upload"])
    summary = {"scope": scope, "names": list(groups), "full": full, "dry_run": dry_run,
               "upload": len(plan["upload"]), "upload_bytes": plan["upload_bytes"], "same": len(plan["same"]),
               "conflict": plan["conflict"], "delete": len(plan["delete"]), "deletes_held": plan["deletes_held"],
               "max_deletes": max_deletes}
    if store:
        stored = sum(a["bytes"] for a in store.status().values())
        after = stored + add
        summary.update(store_bytes=stored, store_bytes_after=after, max_store_gb=max_store_gb)
        if after > max_store_gb * 1e9:
            summary.update(ok=False, refused=f"this push would take the store to {after / 1e9:.2f} GB, past the "
                           f"{max_store_gb:g} GB cap (R2's free storage); more is a billing choice for Sid "
                           "(--max-store-gb or MEDIA_STORE_MAX_GB once he says)")
            return summary
    if plan["deletes_held"]:
        summary["deletes_note"] = (f"{len(plan['delete'])} stored files are gone locally, over the cap of "
                                   f"{max_deletes}; none moved to trash. Check them, then rerun with --max-deletes N")
        summary["delete_sample"] = [d["key"] for d in plan["delete"][:10]]
    if dry_run or not store:
        summary["ok"] = True
        summary["upload_sample"] = [u["key"] for u in plan["upload"][:10]]
        return summary
    done, failed = [], []
    for u in plan["upload"]:
        try:
            store.upload(u["key"], Path(u["path"]), u["sha256"])
            done.append(u["key"])
        except StoreError as e:
            failed.append({"key": u["key"], "error": str(e)[:300]})
    trashed = []
    if not plan["deletes_held"]:
        for d in plan["delete"]:
            trashed.append(store.trash(d["key"])["to"])
    log({"at": now_iso(), "cmd": "push", **{k: v for k, v in summary.items() if k != "conflict"},
         "uploaded": len(done), "failed": len(failed), "trashed": len(trashed)})
    summary.update(ok=not failed, uploaded=len(done), failed=failed, trashed=trashed)
    return summary


def log(row: dict) -> None:
    p = state_dir() / "log.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ---------- pull ----------
def keep_quarantined(tmp: Path, key: str) -> Path:
    q = state_dir() / "quarantine" / key
    q.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(tmp), q)
    return q


def fetch(store: Store, key: str, dest: Path, expect: str | None = None, replace: bool = False,
          base: Path | None = None) -> dict:
    """Download one object to dest. Checks its own sha256 (mismatch: quarantined) and the git record (conflict: the
    record wins, the file isn't placed). Returns {key, status, ...}; status placed|present|conflict|quarantined|missing."""
    head = store.head(key)
    if not head:
        return {"key": key, "status": "missing"}
    rec = git_record(key, base) if key.startswith("projects/") else None
    want = expect or (rec or {}).get("sha256")
    if want and head.get("sha256") and head["sha256"] != want:
        return {"key": key, "status": "conflict", "stored": head["sha256"], "record": want,
                "why": f"the stored file isn't the one {'the post queued' if expect else (rec or {}).get('source')} "
                       "records; git records win, so it isn't placed"}
    if dest.is_file():
        local = sha256_file(dest)
        if local == head.get("sha256"):
            return {"key": key, "status": "present", "sha256": local}
        if not replace and (not want or local == want):
            return {"key": key, "status": "conflict", "local": local, "stored": head.get("sha256"),
                    "why": "a different local file is already there (and matches its record or has none); "
                           "rerun with --replace to take the stored one"}
    tmp = dest.with_name(f".media-store-{os.getpid()}-{dest.name}")
    got = store.download(key, tmp)
    if not head.get("sha256") or got != head["sha256"]:
        q = keep_quarantined(tmp, key)
        try:
            store.quarantine(key, "pull: the bytes don't match the stored sha256", got)
        except StoreError as e:
            return {"key": key, "status": "quarantined", "local_copy": str(q), "error": str(e)[:200]}
        return {"key": key, "status": "quarantined", "found": got, "stored": head.get("sha256"), "local_copy": str(q)}
    os.replace(tmp, dest)
    return {"key": key, "status": "placed", "sha256": got, "bytes": dest.stat().st_size, "path": str(dest)}


def pull(store: Store, targets: list[str], replace: bool = False, base: Path | None = None) -> dict:
    rows = []
    for t in targets:
        if t.endswith("/") or t.count("/") < 2:
            keys = [o["key"] for o in store.list(t if t.endswith("/") else t + "/")]
        else:
            keys = [check_key(t)]
        for key in keys:
            rows.append(fetch(store, key, local_path(key, base), replace=replace, base=base))
    bad = [r for r in rows if r["status"] in ("conflict", "quarantined", "missing")]
    return {"ok": not bad, "pulled": sum(r["status"] == "placed" for r in rows),
            "present": sum(r["status"] == "present" for r in rows), "problems": bad}


# ---------- inbox ----------
def run_id() -> str:
    rid = os.environ.get("CONTENT_RUN_ID") or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if rid:
        return "".join(c if c.isalnum() or c in "-_." else "-" for c in rid)[:80]
    return f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{where()}"


def inbox_put(store: Store, file: Path, target: str, run: str | None = None) -> dict:
    target = check_key(target)
    if target.split("/")[0] not in ("projects", "libraries"):
        raise StoreError("an inbox target is a projects/ or libraries/ key")
    key = f"inbox/{run or run_id()}/{target}"
    sha = sha256_file(file)
    res = store.upload(key, file, sha)
    return {"ok": True, "key": key, "sha256": sha, "bytes": file.stat().st_size, "unchanged": bool(res.get("unchanged"))}


def inbox_file(store: Store, dry_run: bool = False, base: Path | None = None) -> dict:
    require_mac("inbox file")
    base = base or root()
    rows = []
    for o in store.list("inbox/"):
        key = o["key"]
        try:
            target = inbox_target(key)
        except StoreError as e:
            rows.append({"key": key, "status": "bad_key", "why": str(e)})
            continue
        dest = local_path(target, base)
        rec = git_record(target, base)
        row = {"key": key, "target": target, "sha256": o.get("sha256")}
        if rec and rec["sha256"] != o.get("sha256"):
            rows.append({**row, "status": "conflict", "why": f"{rec['source']} records another file for {target}; "
                         "git records win, so it stays in the inbox"})
            continue
        if dest.is_file() and sha256_file(dest) != o.get("sha256"):
            rows.append({**row, "status": "conflict", "why": f"{dest} already holds different bytes; it stays in "
                         "the inbox for a person to decide"})
            continue
        if dry_run:
            rows.append({**row, "status": "would_file", "path": str(dest)})
            continue
        if not dest.is_file():
            got = fetch(store, key, dest, expect=o.get("sha256"), base=base)
            if got["status"] != "placed":
                rows.append({**row, **got})
                continue
        store.upload(target, dest, sha256_file(dest))
        store.trash(key)
        rows.append({**row, "status": "filed", "path": str(dest)})
    if not dry_run and rows:
        log({"at": now_iso(), "cmd": "inbox file", "filed": sum(r["status"] == "filed" for r in rows),
             "held": sum(r["status"] != "filed" for r in rows)})
    return {"ok": True, "dry_run": dry_run, "filed": sum(r["status"] == "filed" for r in rows), "items": rows}


# ---------- status ----------
def status(store: Store, local: bool = False, base: Path | None = None) -> dict:
    areas = store.status()
    out = {"ok": True, "url": store.url, "where": where(), "areas": areas,
           "total_gb": round(sum(a["bytes"] for a in areas.values()) / 1e9, 3),
           "inbox_waiting": areas.get("inbox", {}).get("objects", 0),
           "quarantined": areas.get("quarantine", {}).get("objects", 0)}
    if local:
        base = base or root()
        libs = {n: library_files(base, n) for n in LIBRARIES}
        out["local_libraries"] = {n: {"files": len(f), "bytes": sum(p.stat().st_size for p in f.values())}
                                  for n, f in libs.items() if f}
    return out


# ---------- for other tools ----------
def stage_project_file(project: str, rel: str, dest: Path, expect: str | None = None) -> tuple[bool, str]:
    """Used by cloud posting (#44): fetch projects/<project>/<rel> to dest, checked against expect (the sha256 queued
    with the post) or the git record. (True, note) when placed or already there; (False, why) otherwise."""
    try:
        r = fetch(Store(), f"projects/{project}/{rel}", dest, expect=expect)
    except StoreError as e:
        return False, f"waiting for the media store: {e}"
    if r["status"] in ("placed", "present"):
        return True, r["status"]
    if r["status"] == "missing":
        return False, f"waiting for the media store (#42): {rel} isn't in the store yet"
    return False, f"{rel}: {r['status']} ({r.get('why') or r.get('stored')})"


def upload_job_result(job_id: str, file: Path, project: str | None = None, rel: str | None = None) -> dict:
    """Used by mac_jobs complete (#51): a Mac job's media result goes to projects/<project>/<rel> when it belongs in
    a project, else jobs/<job_id>/<name>. Returns the output row the job records."""
    require_mac("a job result upload")
    key = check_key(f"projects/{project}/{rel}" if project and rel else f"jobs/{job_id}/{file.name}")
    sha = sha256_file(file)
    Store().upload(key, file, sha)
    return {"key": key, "sha256": sha, "bytes": file.stat().st_size, "store": "media"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("status"); s.add_argument("--local", action="store_true")
    s = sp.add_parser("push"); s.add_argument("scope", choices=["libraries", "projects"]); s.add_argument("names", nargs="*")
    s.add_argument("--full", action="store_true", help="projects: every git-ignored media file, not just key media")
    s.add_argument("--dry-run", action="store_true"); s.add_argument("--max-deletes", type=int, default=MAX_DELETES)
    s.add_argument("--max-store-gb", type=float)
    s.add_argument("--local-only", action="store_true", help="with --dry-run: plan from the Mac's files alone, without "
                   "reading the store (everything counts as new)")
    s = sp.add_parser("pull"); s.add_argument("targets", nargs="+"); s.add_argument("--replace", action="store_true")
    s = sp.add_parser("list"); s.add_argument("prefix")
    s = sp.add_parser("inbox"); isp = s.add_subparsers(dest="icmd", required=True)
    i = isp.add_parser("put"); i.add_argument("file", type=Path); i.add_argument("--target", required=True); i.add_argument("--run")
    isp.add_parser("list")
    i = isp.add_parser("file"); i.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        store = Store()
        if a.cmd == "status":
            out = status(store, a.local)
        elif a.cmd == "push":
            if a.local_only and not a.dry_run:
                raise StoreError("--local-only plans only: add --dry-run")
            out = push(None if a.local_only else store, a.scope, a.names, a.full, a.dry_run, a.max_deletes, a.max_store_gb)
        elif a.cmd == "pull":
            out = pull(store, a.targets, a.replace)
        elif a.cmd == "list":
            out = {"ok": True, "objects": list(store.list(a.prefix))}
        elif a.icmd == "put":
            out = inbox_put(store, a.file, a.target, a.run)
        elif a.icmd == "list":
            out = {"ok": True, "items": [{**o, "target": "/".join(o["key"].split("/")[2:])} for o in store.list("inbox/")]}
        else:
            out = inbox_file(store, a.dry_run)
    except StoreError as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if out.get("ok", True) else 2


if __name__ == "__main__":
    sys.exit(main())
