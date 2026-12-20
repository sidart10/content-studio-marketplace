#!/usr/bin/env python3
"""Send Studio's data to the self-hosted Studio app on Cloudflare (content-studio-cloudflare) through its API.

The Mac's sync builds the same documents as before (studio_data.build: pieces, projects, meta/studio, meta/analytics,
meta/health) and sends them as one versioned batch: a newer batch replaces the older one, so pieces and projects that
no longer exist disappear without a delete list, and a late retry of an older batch is refused. Covers and thumbnails
go to Studio's private media store first, named by their hash, and each document points at /media/<hash>.jpg.

The API sits behind Cloudflare Access. This writer signs in with a service token, which can write data but cannot open
the app. Keys come from the 1Password Environment through the Keychain, so run it through with-secrets:

  W=tools/workspace/with-secrets.sh
  $W python3 -m tools.planning.calendar.studio_api sync                 # build, upload new media, send the batch
  $W python3 -m tools.planning.calendar.studio_api sync --dry-run       # build and show what would be sent
  $W python3 -m tools.planning.calendar.studio_api push-batch FILE... --writer ideas-run --replace-written
                                         # the ideas run's ArtifactData batch files as one versioned batch
  $W python3 -m tools.planning.calendar.studio_api read decisions       # read one of Sid's collections (JSON)
  $W python3 -m tools.planning.calendar.studio_api freshness

Sid's taps in the app (idea picks, lanes, posted marks, Post now / Schedule, Refresh ideas) are read and cleared here.
Each clear is pinned to the version read, so a tap Sid changes in the meantime stays for the next run:

  $W python3 -m tools.planning.calendar.studio_api apply-picks          # decisions + lanes -> idea bank, then cleared
  $W python3 -m tools.planning.calendar.studio_api apply-postqueue      # Post now / Schedule -> post_queue add, then cleared
  $W python3 -m tools.planning.calendar.studio_api ack posted <id> --version V --delete   # a posted mark once recorded
  $W python3 -m tools.planning.calendar.studio_api refresh-claim [--artifact requested]   # the ideas-refresh routine's gate:
                                         # a waiting Refresh ideas request + the ideas-run lock -> run, wait, already-ran or none
  $W python3 -m tools.planning.calendar.studio_api take-request ideas-run    # "requested" -> "started"; prints start true/false
  $W python3 -m tools.planning.calendar.studio_api finish-request ideas-run [--failed "reason"]

Approvals (#40). Every Post now / Schedule / "Approve this week's posts" / still-OK tap in the app is one row in the
app's approval ledger, which only Sid's sign-in can write. They are copied into the git ledger
(ledgers/approvals.jsonl, read by tools/shared/spend_gate.py) before anything uses them:

  $W python3 -m tools.planning.calendar.studio_api pull-approvals      # the app's ledger rows -> the git ledger, each once
  $W python3 -m tools.planning.calendar.studio_api apply-slate         # approved weeks: queue each post due within the
                                         # hour whose piece still matches what Sid approved; a changed one is reported
  $W python3 -m tools.planning.calendar.studio_api needs-confirm <postqueue id> --reason "..."
                                         # a tap a cloud run won't accept as send it -> the app asks for a one-word
                                         # confirm in a Claude session
  python3 -m tools.planning.calendar.studio_api confirm-post <postqueue id> --words "<Sid's reply>"
                                         # in that session, on Sid's typed yes: a sid_typed approval for exactly that
                                         # post, queued, and the app's card cleared

Series stop (#73): Studio's stop button on a held series post (collection `seriesstops`, body {series, video, why})
becomes a stop row in the series autonomy record, which post_queue run-due honours (the post is logged cancelled and
the series drops back to Sid's approval). Run it before run-due in the hourly post-queue task:

  $W python3 -m tools.planning.calendar.studio_api apply-stops

Heartbeat (posting-reliability plan, phase 4): the hourly post-queue task checks in right after it starts, as its own
writer, with an empty batch (no documents, nothing replaced). Studio's 5-minute watchdog pings Sid's phone when
`post-queue` has been silent over 2 hours between 09:10 and 23:30 Pacific (content-studio src/watchdog.ts, its own
threshold). --max-silence-min only sets when the app's freshness banner goes red; the default 540 (9 h) keeps it calm
through the 23:30-07:00 nights the task doesn't run:

  $W python3 -m tools.planning.calendar.studio_api heartbeat --writer post-queue [--max-silence-min 540] [--dry-run]

Environment: STUDIO_URL (default below), STUDIO_ACCESS_CLIENT_ID and STUDIO_ACCESS_CLIENT_SECRET (the Access service
token, kept in the 1Password Environment "AI Agents"; never printed).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import creator_profile, resolve_layout


def _root_dir() -> Path:
    override = globals().get("ROOT")
    if override is not None:
        return Path(override)
    layout = resolve_layout()
    return layout.workspace_root if layout.mode == "split" else engine_root()


def _projects_dir() -> Path:
    override = globals().get("PROJECTS_DIR")
    if override is not None:
        return Path(override)
    return resolve_layout().projects_dir


def _default_url() -> str:
    return str(creator_profile().get("studio_url") or "")


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "PROJECTS_DIR":
        return _projects_dir()
    if name == "DEFAULT_URL":
        return _default_url()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


MEDIA_MAP_NAME = "cf-media.json"   # .state/studio/cf-media.json: {"<checkout-relative media path>": "/media/<sha256>.jpg"}
WRITER = "mac-sync"
# The 9:00 daily check and the hourly post-queue runs both sync; a day and a bit without one means the Mac stopped.
MAX_SILENCE_S = 26 * 3600
PART_WRITES = 150
PART_BYTES = 3_000_000
USER_AGENT = "content-agent-studio-sync/1"


class StudioError(RuntimeError):
    pass


class Client:
    def __init__(self, url: str | None = None, client_id: str | None = None, secret: str | None = None, timeout: float = 60):
        self.url = (url or os.environ.get("STUDIO_URL") or _default_url()).rstrip("/")
        self.client_id = client_id if client_id is not None else os.environ.get("STUDIO_ACCESS_CLIENT_ID", "")
        self.secret = secret if secret is not None else os.environ.get("STUDIO_ACCESS_CLIENT_SECRET", "")
        self.timeout = timeout

    def _req(self, method: str, path: str, body: bytes | None = None, ctype: str | None = None):
        if not self.client_id or not self.secret:
            raise StudioError("STUDIO_ACCESS_CLIENT_ID / STUDIO_ACCESS_CLIENT_SECRET missing: configure them with "
                              "`cs keys set studio` or in your workspace `.env` / environment")
        headers = {"CF-Access-Client-Id": self.client_id, "CF-Access-Client-Secret": self.secret,
                   "User-Agent": USER_AGENT, "Accept": "application/json"}
        if ctype:
            headers["Content-Type"] = ctype
        req = urllib.request.Request(self.url + path, data=body, method=method, headers=headers)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as res:
                    raw = res.read()
                    return res.status, (json.loads(raw) if raw and "json" in res.headers.get("Content-Type", "") else None)
            except urllib.error.HTTPError as e:
                raw = e.read()
                try:
                    payload = json.loads(raw)
                except ValueError:
                    payload = {"error": f"HTTP {e.code}", "message": raw[:200].decode("utf-8", "replace")}
                if e.code in (429, 502, 503, 504) and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                return e.code, payload
            except urllib.error.URLError as e:
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise StudioError(f"can't reach Studio at {self.url}: {e.reason}") from e
        raise StudioError("unreachable")

    def call(self, method: str, path: str, payload=None, ok=(200,)):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        status, data = self._req(method, path, body, "application/json" if body is not None else None)
        if status not in ok:
            raise StudioError(f"{method} {path}: {status} {json.dumps(data)[:300]}")
        return data

    def has_media(self, name: str) -> bool:
        status, _ = self._req("HEAD", f"/api/media/{name}")
        if status not in (200, 404):
            raise StudioError(f"HEAD /api/media/{name}: {status}")
        return status == 200

    def put_media(self, name: str, data: bytes, ctype: str) -> str:
        status, res = self._req("PUT", f"/api/media/{name}", data, ctype)
        if status != 200:
            raise StudioError(f"PUT /api/media/{name}: {status} {res}")
        return res["url"]

    def send_batch(self, writer: str, version: int, writes: list[dict], replace: list[str] | None = None,
                   max_silence_s: int = MAX_SILENCE_S) -> list[dict]:
        parts = split(writes)
        out = []
        for n, part in enumerate(parts, 1):
            out.append(self.call("POST", "/api/batches", {
                "writer": writer, "version": version, "part": n, "parts": len(parts),
                "max_silence_s": max_silence_s, "replace": replace or [], "writes": part}))
        return out


def split(writes: list[dict]) -> list[list[dict]]:
    """Parts of at most PART_WRITES writes and about PART_BYTES each; always at least one (an empty batch still
    tells Studio the writer is alive)."""
    parts, cur, size = [], [], 0
    for w in writes:
        n = len(json.dumps(w, ensure_ascii=False).encode("utf-8"))
        if cur and (len(cur) >= PART_WRITES or size + n > PART_BYTES):
            parts.append(cur)
            cur, size = [], 0
        cur.append(w)
        size += n
    parts.append(cur)
    return parts


CTYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def upload_media(client: Client | None, files: list[str], known: dict, dry_run: bool = False, root: Path | None = None) -> tuple[dict, int]:
    root = _root_dir() if root is None else root
    """Upload every media file Studio doesn't have yet; returns the updated path -> url map and the upload count."""
    sent = 0
    for rel_path in files:
        p = root / rel_path
        if not p.is_file() or p.suffix.lower() not in CTYPES:
            continue
        data = p.read_bytes()
        name = hashlib.sha256(data).hexdigest() + (".jpg" if p.suffix.lower() == ".jpeg" else p.suffix.lower())
        url = f"/media/{name}"
        if known.get(rel_path) == url:
            continue
        if not dry_run and client is not None and not client.has_media(name):
            client.put_media(name, data, CTYPES[p.suffix.lower()])
            sent += 1
        known[rel_path] = url
    return known, sent


def point_media(node, known: dict):
    """Swap each media dict's url (the old artifact blob url) for the Studio media url, by its file path."""
    if isinstance(node, dict):
        if isinstance(node.get("file"), str) and "url" in node:
            node["url"] = known.get(node["file"])
        for v in node.values():
            point_media(v, known)
    elif isinstance(node, list):
        for v in node:
            point_media(v, known)
    return node


def safe_id(doc_id: str) -> str:
    import re
    return re.sub(r"[^A-Za-z0-9_\-.~:@+]", "-", doc_id)[:200]


def approvals_doc(folder=None, now=None) -> dict:
    """meta/approvals: what the app shows about the ledger (this week's slate, the monthly still-OK card). Sid's words
    and scopes only; never a budget figure he didn't set, never anything from spend rows."""
    from tools.shared import spend_gate
    out = []
    for e in spend_gate.approvals(folder):
        ended = spend_gate.expired(e, now)
        if ended and e.get("scope_type") != "decision_type":
            continue
        out.append({k: e.get(k) for k in ("id", "who", "words", "button", "scope_type", "scope_id", "created", "expires",
                                          "expires_when", "last_confirmed")}
                   | {"ended": ended, "items_count": len(e.get("items") or []) if e.get("scope_type") == "slate" else None})
    return {"as_of": now_iso(), "entries": out}


def perf_writes(root: Path) -> list[dict]:
    """The Performance post pages (#45, youtube_performance page --write) as `perf` documents, keyed like the app
    reads them (perf/youtube-<video id>): the retention curve with beats, the biggest drop, holds, reach."""
    ws = Path(root) / "workspace"
    files = sorted(ws.glob("1-Projects/*/publish/performance/*.page.json")) + sorted(ws.glob("5-Archive/*/publish/performance/*.page.json"))
    files += sorted((ws / "2-Areas/content-creation/performance").glob("*.page.json"))
    out = []
    for f in files:
        try:
            body = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(body, dict):
            continue
        project = f.parents[2]
        if project.parent.name in ("1-Projects", "5-Archive"):
            body.setdefault("project", project.name)
        out.append({"op": "set", "collection": "perf", "doc_id": safe_id(f.name[: -len(".page.json")]), "body": body})
    return out


def sync_writes(d: dict, known: dict) -> list[dict]:
    point_media(d, known)
    profile = d.get("profile") or {}
    writes = [{"op": "set", "collection": "pieces", "doc_id": safe_id(p["id"]), "body": p} for p in d["pieces"]]
    writes += [{"op": "set", "collection": "projects", "doc_id": safe_id(p["id"]), "body": p} for p in d["projects"]]
    try:   # routines health (#53): a routine missing after a machine move shows as a problem
        from tools.workspace.routines import health
    except (ImportError, ModuleNotFoundError) as exc:
        routines = {"passed": False, "error": str(exc)}
    else:
        try:
            routines = health()
        except Exception as exc:  # noqa: BLE001
            routines = {"passed": False, "error": str(exc)}
    try:
        writes.append({"op": "set", "collection": "meta", "doc_id": "approvals", "body": approvals_doc()})
    except Exception as exc:  # noqa: BLE001
        writes.append({"op": "set", "collection": "meta", "doc_id": "approvals", "body": {"as_of": now_iso(), "entries": [], "error": str(exc)[:300]}})
    # meta/studio last: its as_of is the app's "updated" time, so it lands with the final part.
    writes.append({"op": "set", "collection": "meta", "doc_id": "analytics", "body": {"as_of": d["as_of"], **d["analytics"]}})
    writes.append({"op": "set", "collection": "meta", "doc_id": "health", "body": {"as_of": d["as_of"], "routines": routines}})
    writes.append({"op": "set", "collection": "meta", "doc_id": "studio",
                   "body": {"as_of": d["as_of"], "profile": profile.get("url") if isinstance(profile, dict) else None,
                            "columns": d["columns"]}})
    return writes


def c_sync(a) -> int:
    from tools.planning.calendar import studio_data
    with newest_releases_bank(_root_dir()) as rel_bank:
        d = studio_data.build(releases_dir=rel_bank)
    media_map = studio_data.STATE / MEDIA_MAP_NAME
    known = json.loads(media_map.read_text(encoding="utf-8")) if media_map.exists() else {}
    client = None if a.dry_run else Client(a.url)
    known, sent = upload_media(client, d.get("media_files") or [], known, dry_run=a.dry_run, root=studio_data.ROOT)
    if not a.dry_run:
        studio_data.STATE.mkdir(parents=True, exist_ok=True)
        media_map.write_text(json.dumps(known, indent=1, sort_keys=True), encoding="utf-8")
    writes = perf_writes(studio_data.ROOT) + sync_writes(d, known)   # meta/studio stays last
    replace = ["pieces", "projects", "perf"]
    try:   # the Make tab (#43): projects in production, cut reviews as beat cards, cut-ready pings
        from tools.planning.calendar import studio_make
        make_writes, make_summary = studio_make.sync_writes(client, a.dry_run, known, root=studio_data.ROOT)
        writes = make_writes + writes   # meta/studio stays last
        replace += studio_make.COLLECTIONS
    except Exception as exc:  # noqa: BLE001 - the rest of Studio still syncs; Make keeps its last documents
        make_summary = {"error": f"{type(exc).__name__}: {exc}"}
    try:   # the Inbox feed and the Agent view (#46, #48, #51, #56): machine cards, levels, what videos cost, tests.
        # No replace list: a card leaves when its record says it is done, never because this run lacks a source.
        from tools.planning.calendar import studio_feed
        feed_writes, feed_summary = studio_feed.sync_writes(client, d.get("pieces"), a.dry_run)
        writes = feed_writes + writes   # meta/studio stays last
    except Exception as exc:  # noqa: BLE001 - the rest of Studio still syncs; the feed keeps its last documents
        feed_summary = {"error": f"{type(exc).__name__}: {exc}"}
    try:   # the Graph view (#137 step 4): the content graph, rebuilt from the files, in the `graph` collection
        from tools.workspace import graph
        graph_writes = graph.studio_writes(graph.load(fresh=True))
        writes = graph_writes + writes   # meta/studio stays last
        replace.append(graph.STUDIO_COLLECTION)
        graph_summary = {"docs": len(graph_writes)}
    except Exception as exc:  # noqa: BLE001 - the rest of Studio still syncs; the Graph view keeps its last documents
        graph_summary = {"error": f"{type(exc).__name__}: {exc}"}
    if not a.dry_run:
        media_map.write_text(json.dumps(known, indent=1, sort_keys=True), encoding="utf-8")
    version = int(time.time() * 1000)
    if a.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "writes": len(writes), "parts": len(split(writes)),
                          "media": len(d.get("media_files") or []), "make": make_summary, "feed": feed_summary, "graph": graph_summary}))
        return 0
    res = client.send_batch(WRITER, version, writes, replace=replace)
    print(json.dumps({"ok": True, "url": client.url, "version": version, "writes": len(writes), "parts": len(res), "make": make_summary,
                      "feed": feed_summary, "graph": graph_summary,
                      "media_uploaded": sent, "missing_media_urls": sum(1 for w in writes if ((w.get("body") or {}).get("media") or {}).get("file") and not w["body"]["media"].get("url"))}))
    return 0


def c_push_batch(a) -> int:
    """Send ArtifactData batch files (lists of {op, collection, doc_id, file_path | data}) as one versioned batch.
    --replace-written replaces every collection the batch writes (meta excepted): the writer's older documents there
    that this batch doesn't carry are deleted, as the ideas run's own delete list does on the artifact."""
    raw = []
    for f in a.files:
        raw += json.loads(Path(f).read_text(encoding="utf-8"))
    writes = []
    for w in raw:
        if w.get("op") == "delete":
            writes.append({"op": "delete", "collection": w["collection"], "doc_id": w["doc_id"]})
            continue
        body = w.get("data")
        if body is None and w.get("file_path"):
            fp = Path(w["file_path"])
            body = json.loads((fp if fp.is_absolute() else _root_dir() / fp).read_text(encoding="utf-8"))
        writes.append({"op": "set", "collection": w["collection"], "doc_id": w["doc_id"], "body": body})
    replace = list(a.replace or [])
    if a.replace_written:
        replace += sorted({w["collection"] for w in writes if w["op"] == "set" and w["collection"] != "meta"} - set(replace))
    client = Client(a.url)
    res = client.send_batch(a.writer, int(time.time() * 1000), writes, replace=replace, max_silence_s=a.max_silence_h * 3600)
    print(json.dumps({"ok": True, "writer": a.writer, "writes": len(writes), "parts": len(res), "replaced": replace}))
    return 0


IDEAS_WRITER, IDEAS_SILENCE_S = "ideas-run", 100 * 3600


@contextlib.contextmanager
def newest_bank():
    """A temporary idea-bank folder holding this checkout's events plus any GitHub's main has that it lacks (the
    cloud's runs commit there and the Mac's checkout can lag behind), in time order. Events are append-only, so the
    union is the newest state. Only a temporary copy is written; the checkout's bank is never touched. Without git or
    the network it is this checkout's bank alone."""
    root = _root_dir()
    rel = "banks/idea-bank/" + EVENTS if resolve_layout().mode == "split" else "workspace/4-Resources/idea-bank/" + EVENTS
    local = (root / rel).read_text(encoding="utf-8").splitlines() if (root / rel).is_file() else []
    remote = []
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=root, capture_output=True, timeout=60)
        out = subprocess.run(["git", "show", f"origin/main:{rel}"], cwd=root, capture_output=True, text=True, timeout=60)
        remote = out.stdout.splitlines() if out.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        pass
    seen = set(local)
    lines = [l for l in local if l.strip()] + [l for l in remote if l.strip() and l not in seen]
    lines.sort(key=lambda l: json.loads(l).get("at") or "")   # stable sort: same-time events keep their order
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / EVENTS).write_text("\n".join(lines) + "\n", encoding="utf-8")
        yield tmp


EVENTS = "history" + ".jsonl"
def _embedded_releases_dir() -> str:
    from tools.shared.workspace_layout import resolve_layout
    layout = resolve_layout()
    if layout.mode == "embedded":
        return layout.releases_path.parent.relative_to(layout.workspace_root.parent).as_posix()
    return ""


RELEASES_DIR = _embedded_releases_dir()
RELEASES_REG = "releases.yaml"


def _load_yaml_rows(text: str | None) -> list[dict] | None:
    """Parse `rows` from a releases.yaml document, or None when absent or unreadable."""
    if text is None:
        return None
    import yaml
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError:
        return None
    rows = data.get("rows") if isinstance(data, dict) else None
    return rows if isinstance(rows, list) else None


def merge_releases_rows(base_rows: list[dict], local_rows: list[dict], remote_rows: list[dict]) -> list[dict]:
    """Reconcile local and origin/main releases.yaml rows against their merge-base.
    - Rows local left unchanged since base take origin/main's update (e.g. scheduled -> live, matched, deleted).
    - New rows added on origin/main (absent from base, no release_id or (platform, url) clash with local) are appended.
    - Rows edited on both sides are merged field by field: a field local left as it was in base takes origin/main's
      value (so origin's scheduled -> live, live -> deleted or a match still shows while local only re-verified the
      row); a field both sides changed keeps local's. Metrics always come from the merged history log."""
    base_by_id = {r["release_id"]: r for r in base_rows if isinstance(r, dict) and r.get("release_id")}
    remote_by_id = {r["release_id"]: r for r in remote_rows if isinstance(r, dict) and r.get("release_id")}
    out: list[dict] = []
    seen_ids: set[str] = set()
    seen_urls: set[tuple[str, str]] = set()
    for row in local_rows:
        if not isinstance(row, dict):
            continue
        rid = row.get("release_id")
        if rid and rid in remote_by_id:
            base_row = base_by_id.get(rid)
            rem_row = remote_by_id[rid]
            if base_row is None or rem_row == base_row or row == rem_row:
                chosen = row
            elif row == base_row:
                chosen = rem_row
            else:   # both changed it: per field, origin's change wins only where local made none
                chosen = dict(row)
                for key in set(base_row) | set(rem_row):
                    if row.get(key) == base_row.get(key) and rem_row.get(key) != base_row.get(key):
                        if key in rem_row:
                            chosen[key] = rem_row[key]
                        else:
                            chosen.pop(key, None)
        elif rid and rid in base_by_id and rid not in remote_by_id:
            chosen = row if row != base_by_id[rid] else None
        else:
            chosen = row
        if chosen is None:
            continue
        out.append(chosen)
        if chosen.get("release_id"):
            seen_ids.add(chosen["release_id"])
        if chosen.get("platform") and chosen.get("url"):
            seen_urls.add((chosen["platform"], chosen["url"]))
    for row in remote_rows:
        if not isinstance(row, dict):
            continue
        rid = row.get("release_id")
        if not rid or rid in seen_ids or rid in base_by_id:
            continue
        url_key = (row.get("platform"), row.get("url"))
        if url_key[0] and url_key[1] and url_key in seen_urls:
            continue
        out.append(row)
        seen_ids.add(rid)
        if url_key[0] and url_key[1]:
            seen_urls.add(url_key)
    return out


def _parse_history_events(text: str) -> list[dict]:
    return [json.loads(line) for line in text.split("\n") if line.strip()]


@contextlib.contextmanager
def newest_releases_bank(root: Path | None = None):
    """A temporary releases-bank folder holding this checkout's history log combined with origin/main's (via
    tools.workspace.merge_records), reconciled releases.yaml rows, and a freshly built catalog.json. Only a temporary
    copy is written; the checkout's files are never touched. Without git or the network, falls back to this checkout
    alone. If the combined copy cannot be built at all, it yields None and says why on stderr, so the sync still
    runs from the checkout's own files: a sync with yesterday's numbers beats no sync."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            _write_newest_releases_bank(Path(root) if root is not None else _root_dir(), Path(tmp))
        except Exception as exc:  # noqa: BLE001 - never let the combined view stop the hourly sync
            print(json.dumps({"warning": "newest_releases_bank_failed", "error": f"{type(exc).__name__}: {exc}"[:300]}),
                  file=sys.stderr)
            yield None
            return
        yield Path(tmp)


def _write_newest_releases_bank(repo: Path, tmp_dir: Path) -> None:
    from tools.posting import releases as rel_mod
    from tools.workspace import merge_records as mr

    layout = resolve_layout()
    if layout.mode == "split" and repo.resolve() == layout.workspace_root.resolve():
        local_reg_path = layout.releases_path
        local_dir = local_reg_path.parent
        local_hist_path = local_dir / EVENTS
        local_hist = local_hist_path.read_bytes().decode("utf-8", "surrogateescape") if local_hist_path.is_file() else ""
        local_reg_text = local_reg_path.read_text(encoding="utf-8") if local_reg_path.is_file() else None
        events = _parse_history_events(local_hist) if local_hist else []
        rows = _load_yaml_rows(local_reg_text)
        if local_hist:
            (tmp_dir / EVENTS).write_bytes(local_hist.encode("utf-8", "surrogateescape"))
        if rows is not None:
            payload = rel_mod.catalog_payload(rows, events, layout.workspace_root, tmp_dir / RELEASES_REG)
            (tmp_dir / "catalog.json").write_bytes(rel_mod.canonical(payload))
        elif (local_dir / "catalog.json").is_file():
            (tmp_dir / "catalog.json").write_bytes((local_dir / "catalog.json").read_bytes())
        return

    local_dir = repo / RELEASES_DIR
    rel_hist = f"{RELEASES_DIR}/{EVENTS}"
    rel_reg = f"{RELEASES_DIR}/{RELEASES_REG}"

    local_hist_path = local_dir / EVENTS
    local_reg_path = local_dir / RELEASES_REG
    local_hist = local_hist_path.read_bytes().decode("utf-8", "surrogateescape") if local_hist_path.is_file() else ""
    local_reg_text = local_reg_path.read_text(encoding="utf-8") if local_reg_path.is_file() else None

    base_hist = ""
    remote_hist: str | None = None
    base_reg_text: str | None = None
    remote_reg_text: str | None = None
    why_alone = None   # set when origin/main cannot be used; printed, so a silent return of the old bug shows
    try:   # a fetch that fails or stalls still leaves the origin/main this checkout last saw, which is used below
        fetched = subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=repo, capture_output=True, timeout=60)
        fetch_note = None if fetched.returncode == 0 else "git fetch failed"
    except (OSError, subprocess.SubprocessError) as exc:
        fetch_note = f"git fetch: {type(exc).__name__}"
    try:
        mb = mr.git("merge-base", "HEAD", "origin/main", root=repo)
        if mb.returncode != 0 or not mb.stdout.strip():
            why_alone = "no origin/main, or no commit in common with it"
        else:
            base_sha = mb.stdout.strip()
            base_hist_blob = mr._at(base_sha, rel_hist, repo)
            remote_hist_blob = mr._at("origin/main", rel_hist, repo)
            base_reg_blob = mr._at(base_sha, rel_reg, repo)
            remote_reg_blob = mr._at("origin/main", rel_reg, repo)
            base_hist = base_hist_blob[1] if base_hist_blob is not None else ""
            remote_hist = remote_hist_blob[1] if remote_hist_blob is not None else None
            base_reg_text = base_reg_blob[1] if base_reg_blob is not None else None
            remote_reg_text = remote_reg_blob[1] if remote_reg_blob is not None else None
            if remote_hist is None:
                why_alone = "origin/main has no releases history"
    except (OSError, subprocess.SubprocessError, mr.GitError) as exc:
        why_alone = f"git: {type(exc).__name__}"
    if why_alone or fetch_note:
        print(json.dumps({"warning": "releases_bank_checkout_alone" if why_alone else "releases_bank_origin_not_refreshed",
                          "why": why_alone or fetch_note}), file=sys.stderr)

    use_remote = remote_hist is not None
    if use_remote and remote_hist != local_hist:
        here, there = mr.machine_zones()
        try:
            combined_hist = mr.merge_text(base_hist, local_hist, remote_hist, ours_zone=here, theirs_zone=there)
        except mr.NotAppendOnly as exc:
            print(json.dumps({"warning": "releases_history_not_append_only", "error": str(exc)}), file=sys.stderr)
            combined_hist = local_hist
            use_remote = False
    else:
        combined_hist = local_hist

    events: list[dict] = []
    if combined_hist:
        try:
            events = _parse_history_events(combined_hist)
        except ValueError as exc:
            print(json.dumps({"warning": "releases_history_invalid", "error": str(exc)}), file=sys.stderr)
            combined_hist = local_hist
            use_remote = False
            events = _parse_history_events(local_hist) if local_hist else []

    rows: list[dict] | None = None
    if use_remote and remote_reg_text is not None:
        if local_reg_text == remote_reg_text or remote_reg_text == base_reg_text:
            rows = _load_yaml_rows(local_reg_text)
        elif local_reg_text == base_reg_text:
            rows = _load_yaml_rows(remote_reg_text)
            if rows is None:
                rows = _load_yaml_rows(local_reg_text)
        else:
            local_rows = _load_yaml_rows(local_reg_text)
            remote_rows = _load_yaml_rows(remote_reg_text)
            base_rows = _load_yaml_rows(base_reg_text) or []
            if local_rows is not None and remote_rows is not None:
                rows = merge_releases_rows(base_rows, local_rows, remote_rows)
            else:
                rows = local_rows if local_rows is not None else remote_rows
    else:
        rows = _load_yaml_rows(local_reg_text)

    if combined_hist:
        (tmp_dir / EVENTS).write_bytes(combined_hist.encode("utf-8", "surrogateescape"))
    if rows is not None:
        payload = rel_mod.catalog_payload(rows, events, repo / "workspace", tmp_dir / RELEASES_REG)
        (tmp_dir / "catalog.json").write_bytes(rel_mod.canonical(payload))
    elif (local_dir / "catalog.json").is_file():
        (tmp_dir / "catalog.json").write_bytes((local_dir / "catalog.json").read_bytes())


def push_ideas(client: Client) -> dict:
    """Send the whole Ideas page from the idea bank (ideas, slate, topics when present, meta/run) as the ideas run's
    batch. It replaces the ideas run's older ideas and slate in the app, so a pick Sid made shows as made, and Up next
    lists what he picked. Topics are replaced only when this checkout has a run's topic cards. The bank read is the
    newest one (newest_bank), so a lagging checkout never takes ideas away from the app."""
    from tools.research.ideas import ideas_run as ir
    with newest_bank() as bank:
        os.environ["IDEA_BANK_DIR"] = bank
        try:
            writes = ir.app_writes()
        finally:
            os.environ.pop("IDEA_BANK_DIR", None)
    replace = ["ideas", "slate"] + (["topics"] if any(w["collection"] == "topics" for w in writes) else [])
    client.send_batch(IDEAS_WRITER, int(time.time() * 1000), writes, replace=replace, max_silence_s=IDEAS_SILENCE_S)
    count = lambda c: sum(1 for w in writes if w["collection"] == c)
    return {"ideas": count("ideas"), "slate": count("slate"), "topics": count("topics"), "replaced": replace}


def c_push_ideas(a) -> int:
    print(json.dumps({"ok": True, **push_ideas(Client(a.url))}))
    return 0


# Sid's taps -------------------------------------------------------------------------------------------------------

def taps(client: Client, collection: str) -> list[dict]:
    return client.call("GET", f"/api/docs/{collection}")["docs"]


def ack(client: Client, collection: str, doc_id: str, version: int, **fields) -> dict:
    """Clear (delete=True) or advance (status=...) one of Sid's taps, pinned to the version read. A tap he changed
    since is left for the next run (returns {"ok": False, "error": "version_changed"})."""
    status, data = client._req("POST", f"/api/docs/{collection}/{doc_id}/ack",
                               json.dumps({"version": version, **fields}).encode("utf-8"), "application/json")
    if status == 409:
        return {"ok": False, "error": "version_changed", "doc": f"{collection}/{doc_id}"}
    if status != 200:
        raise StudioError(f"ack {collection}/{doc_id}: {status} {data}")
    return data


def pick_rows(decisions: list[dict], lanes: list[dict]) -> list[dict]:
    """The app's decisions and lanes as ideas_run apply-decisions rows (the same bodies the artifact page wrote)."""
    rows = []
    for d in decisions:
        rows.append({"idea": d["body"].get("idea") or d["id"], **{k: v for k, v in d["body"].items() if k != "idea"}})
    for d in lanes:
        rows.append({"idea": d["body"].get("idea") or d["id"], "lane": d["body"].get("lane"), "decided_at": d["body"].get("decided_at"), "note": d["body"].get("note")})
    return rows


def pick_key(row: dict, verdicts: dict, lanes: dict) -> str | None:
    """ideas_run's applied-decisions key for a row (None when the row can't be applied)."""
    if row.get("lane"):
        lane = row["lane"] if row["lane"] in lanes else None
        return f"{row.get('idea')}|lane:{lane}|{row.get('decided_at')}" if lane else None
    verdict = verdicts.get(str(row.get("verdict", "")).lower())
    return f"{row.get('idea')}|{verdict}|{row.get('decided_at')}" if verdict else None


def c_apply_picks(a) -> int:
    """Idea picks and lanes Sid set in the app -> the idea bank (ideas_run apply-decisions), then cleared in the app.
    A pick is cleared once its key is in ideas_run's applied log (now or on an earlier run)."""
    import subprocess
    from tools.research.ideas import ideas_run as ir
    client = Client(a.url)
    decisions, lanes = taps(client, "decisions"), taps(client, "lanes")
    docs = [("decisions", d) for d in decisions] + [("lanes", d) for d in lanes]
    if not docs:
        print(json.dumps({"ok": True, "picks": 0}))
        return 0
    rows = pick_rows(decisions, lanes)
    ir.RUNS.mkdir(parents=True, exist_ok=True)
    day = time.strftime("%Y-%m-%d")
    path = ir.RUNS / f"{day}-studio-app-decisions.json"
    path.write_text(json.dumps({"decisions": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    done = subprocess.run([sys.executable, "-m", "tools.research.ideas.ideas_run", "apply-decisions", "--decisions", str(path)],
                          capture_output=True, text=True, cwd=ir.WORKSPACE)
    if done.returncode != 0:
        raise StudioError(f"ideas_run apply-decisions failed: {done.stderr.strip()[-300:]}")
    # The app's idea rows and slate change with the picks: send them before clearing the taps, so an idea Sid picked
    # never shows as new again in between.
    pushed = push_ideas(client)
    applied_keys = set()
    if ir.APPLIED.exists():
        applied_keys = {json.loads(line)["key"] for line in ir.APPLIED.read_text(encoding="utf-8").splitlines() if line.strip()}
    cleared, kept = [], []
    for (collection, doc), row in zip(docs, rows):
        key = pick_key(row, ir.VERDICTS, ir.LANE_ORDER)
        if key and key in applied_keys:
            res = ack(client, collection, doc["id"], doc["version"], delete=True)
            (cleared if res.get("ok") else kept).append(f"{collection}/{doc['id']}")
        else:
            kept.append(f"{collection}/{doc['id']}")
    print(json.dumps({"ok": True, "picks": len(docs), "apply": json.loads(done.stdout or "{}"), "pushed": pushed, "cleared": cleared, "kept": kept}, ensure_ascii=False))
    return 0


def queue_post(args: list[str]) -> tuple[int, str]:
    """Run `post_queue <args>` in this checkout; (exit code, last output). The fixtures replace this."""
    import subprocess
    done = subprocess.run([sys.executable, "-m", "tools.posting.post_queue", *args], capture_output=True, text=True, cwd=engine_root())
    return done.returncode, ((done.stdout or "") + (done.stderr or "")).strip()[-400:]


def pull_approvals(client: Client, folder=None) -> dict:
    """The app's ledger rows -> the git ledger (spend_gate.import_studio_rows), each once. Only rows the Studio API
    serves come in; the app takes them from Sid's Access sign-in alone."""
    from tools.shared import spend_gate
    rows, since = [], 0
    for _ in range(100):
        page = client.call("GET", f"/api/approvals?since={since}&limit=1000")
        rows += page["rows"]
        since = page["seq"]
        if not page.get("more"):
            break
    return {"rows": len(rows), **spend_gate.import_studio_rows(rows, folder)}


def c_pull_approvals(a) -> int:
    print(json.dumps({"ok": True, **pull_approvals(Client(a.url))}))
    return 0


def confirm_text(b: dict, doc_id: str) -> str:
    spec = b.get("spec") or {}
    return f"yes, post {b.get('piece') or doc_id} on {spec.get('platform')} (Studio postqueue/{doc_id})"


def mark_needs_confirm(client: Client, doc: dict, reason: str) -> dict:
    """A tap the run couldn't accept as Sid's send it: the app shows it with a one-word confirm for a Claude session."""
    return ack(client, "postqueue", doc["id"], doc["version"], status="needs_confirm", error=reason[:300],
               confirm=confirm_text(doc["body"], doc["id"]))


def c_apply_postqueue(a) -> int:
    """Post now / Schedule pressed in the app -> post_queue add --source studio --approval <its entry>, then cleared.
    The approval comes from the app's ledger (pulled first). A post with no live approval that covers exactly it is
    marked needs_confirm (the app offers the one-word confirm in Claude); a plan-check refusal stays with its reason."""
    client = Client(a.url)
    pulled = None if a.dry_run else pull_approvals(client)
    added, refused, confirm = [], [], []
    for doc in taps(client, "postqueue"):
        b = doc["body"]
        if b.get("status") == "needs_confirm":
            confirm.append({"doc": doc["id"], "waiting": True})
            continue
        args = ["add", "--spec", json.dumps(b.get("spec"), ensure_ascii=False),
                "--sid-said", b.get("sid_said") or "[Studio] Post now pressed by Sid", "--piece", b.get("piece") or doc["id"], "--source", "studio"]
        if b.get("at"):
            args += ["--at", b["at"]]
        if b.get("approval"):
            args += ["--approval", b["approval"]]
        if a.dry_run:
            added.append({"doc": doc["id"], "would_run": args})
            continue
        code, out = queue_post(args) if b.get("approval") else (3, "no approval came with this tap")
        if code == 3:
            reason = out.splitlines()[-1].removeprefix("not queued: ") if out else "no approval covers it"
            mark_needs_confirm(client, doc, f"The cloud run couldn't take this tap as your send it ({reason}).")
            confirm.append({"doc": doc["id"], "reason": reason})
            continue
        if code != 0:
            refused.append({"doc": doc["id"], "reason": out[-300:]})
            continue
        ack(client, "postqueue", doc["id"], doc["version"], delete=True)
        added.append({"doc": doc["id"], "piece": b.get("piece"), "approval": b.get("approval")})
    print(json.dumps({"ok": True, "approvals": pulled, "added": added, "refused": refused, "needs_confirm": confirm}, ensure_ascii=False))
    return 0


PT = "America/Los_Angeles"
SLATE_AHEAD_S = 70 * 60       # queue a slate post in the hourly run before its time
SLATE_LATE_S = 6 * 3600       # a slate post whose time passed while the Mac slept still goes, up to 6 hours late


def stale_spec(spec: dict) -> str | None:
    """Why a slate post's spec is out of date against the project's masters, or None. 2026-12-01: Studio's piece still
    named r001 (454 MB, no cover) after r002 and its cover were promoted, and three copies went out coverless."""
    import re
    master = spec.get("master")
    if not master or not spec.get("project"):
        return None
    folder = _projects_dir() / spec["project"] / Path(master).parent
    m = re.match(r"^(.*)--r(\d+)(\.[a-z0-9]+)$", Path(master).name)
    if m:
        newer = [p.name for p in folder.glob(f"{m.group(1)}--r*{m.group(3)}")
                 if (r := re.match(r".*--r(\d+)\.", p.name)) and int(r.group(1)) > int(m.group(2))]
        if newer:
            return f"names {Path(master).name} but {sorted(newer)[-1]} is newer; needs a new tap"
    if spec.get("platform") == "instagram" and not spec.get("cover") and any(folder.glob("*--cover--*.png")):
        return "an Instagram reel with no cover while the project has one; needs a new tap"
    return None


def apply_slate(client: Client, now=None, folder=None) -> dict:
    """Each live slate approval (Approve this week's posts): queue each post due within the next hour whose piece is
    still what Sid approved (same hash of spec, date, time). A post changed or moved since needs a new tap and is
    reported; one queued already is left alone. Posts are queued close to their time, so a change made after the
    tap is caught."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from tools.posting import post_queue
    from tools.shared import spend_gate
    now = now or datetime.now(ZoneInfo(PT))
    # One post per slot, whatever holds it (2026-12-01): keyed by (approval, piece), three taps on one week queued
    # the noon slot three times on top of Sid's chat-queued post, and it went out 4x on Instagram and LinkedIn.
    queued_already = {i.get("piece") for i in post_queue.state().values()
                      if i.get("piece") and i.get("status") in post_queue.HOLDS_SLOT}
    out = {"queued": [], "changed": [], "waiting": 0, "refused": [], "slot_taken": 0}
    for e in spend_gate.approvals(folder):
        if e.get("scope_type") != "slate" or spend_gate.expired(e, now):
            continue
        for item in e.get("items") or []:
            if item["piece"] in queued_already:
                out["slot_taken"] += 1
                continue
            at = datetime.fromisoformat(f"{item['date']}T{item['time']}").replace(tzinfo=ZoneInfo(PT))
            lead = (at - now).total_seconds()
            if lead > SLATE_AHEAD_S:
                out["waiting"] += 1
                continue
            if lead < -SLATE_LATE_S:
                out["refused"].append({"piece": item["piece"], "reason": "its time passed more than 6 hours ago"})
                continue
            try:
                piece = client.call("GET", f"/api/docs/pieces/{safe_id(item['piece'])}")["body"]
            except StudioError:
                out["changed"].append({"piece": item["piece"], "reason": "no longer in Studio"})
                continue
            spec = piece.get("post_spec")
            if not spec or spend_gate.spec_hash({"spec": spec, "date": piece.get("date"), "time": piece.get("time")}) != item["spec_hash"]:
                out["changed"].append({"piece": item["piece"], "reason": "changed after Sid approved the week; needs a new tap"})
                continue
            stale = stale_spec(spec)
            if stale:
                out["changed"].append({"piece": item["piece"], "reason": stale})
                continue
            args = ["add", "--spec", json.dumps(spec, ensure_ascii=False), "--at", at.isoformat(timespec="seconds"),
                    "--sid-said", f"[Studio] {e.get('button') or 'Approve the week'} pressed by Sid on {e.get('created')} ({e.get('words')})",
                    "--piece", item["piece"], "--source", "studio-slate", "--approval", e["id"],
                    "--slate-date", item["date"], "--slate-time", item["time"]]
            code, msg = queue_post(args)
            if code == 0:
                queued_already.add(item["piece"])
            (out["queued"] if code == 0 else out["refused"]).append({"piece": item["piece"], "approval": e["id"], **({} if code == 0 else {"reason": msg[-300:]})})
    return out


def c_apply_slate(a) -> int:
    client = Client(a.url)
    pulled = pull_approvals(client)
    print(json.dumps({"ok": True, "approvals": pulled, **apply_slate(client)}, ensure_ascii=False))
    return 0


def apply_stops(client: Client, folder=None) -> dict:
    """Sid's stop taps on held series posts -> series_autonomy stop rows, then cleared. A stop only takes autonomy
    away, so a fired run may copy it in."""
    from tools.workspace.decisions import series_autonomy
    done, skipped = [], []
    for doc in taps(client, "seriesstops"):
        b = doc.get("body") or {}
        series, video = b.get("series") or series_autonomy.DEFAULT_SERIES, b.get("video")
        if not video:
            skipped.append(doc["id"])
            continue
        series_autonomy.stop(series, video, why=b.get("why") or "[Studio] Stop pressed by Sid", who="sid_tapped",
                             queue_id=b.get("queue_id"), folder=folder)
        ack(client, "seriesstops", doc["id"], doc["version"], delete=True)
        done.append({"series": series, "video": video})
    return {"stopped": done, "skipped": skipped}


def c_apply_stops(a) -> int:
    print(json.dumps({"ok": True, **apply_stops(Client(a.url))}, ensure_ascii=False))
    return 0


def c_needs_confirm(a) -> int:
    client = Client(a.url)
    doc = client.call("GET", f"/api/docs/postqueue/{a.doc_id}")
    print(json.dumps(mark_needs_confirm(client, doc, a.reason)))
    return 0


def c_confirm_post(a) -> int:
    """Sid typed his yes in a Claude session for a post the app marked needs_confirm: record it as a sid_typed approval
    for exactly that post (refused inside a fired run), queue it, clear the card."""
    from tools.shared import spend_gate
    client = Client(a.url)
    doc = client.call("GET", f"/api/docs/postqueue/{a.doc_id}")
    b = doc["body"]
    entry = spend_gate.add_approval(who="sid_typed", words=a.words, scope_type="item", scope_id=b.get("piece") or doc["id"],
                                    budget={}, decision_types=["publish"], expires_when="item_done",
                                    source=f"Claude session confirm for Studio postqueue/{doc['id']}",
                                    spec_hash_=spend_gate.spec_hash(b.get("spec")))
    args = ["add", "--spec", json.dumps(b.get("spec"), ensure_ascii=False), "--sid-said", a.words,
            "--piece", b.get("piece") or doc["id"], "--source", "chat", "--approval", entry["id"]]
    from datetime import datetime, timezone
    if b.get("at") and datetime.fromisoformat(b["at"].replace("Z", "+00:00")) > datetime.now(timezone.utc):
        args += ["--at", b["at"]]   # a Schedule tap keeps its time; a Post now goes at the next run
    code, out = queue_post(args)
    if code != 0:
        print(json.dumps({"ok": False, "approval": entry["id"], "error": out[-300:]}))
        return 1
    ack(client, "postqueue", doc["id"], doc["version"], delete=True)
    print(json.dumps({"ok": True, "approval": entry["id"], "queued": out.splitlines()[-1] if out else None}))
    return 0


def c_ack(a) -> int:
    fields = {"delete": True} if a.delete else {"status": a.status, **({"error": a.error} if a.error else {})}
    print(json.dumps(ack(Client(a.url), a.collection, a.doc_id, a.version, **fields)))
    return 0


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def c_take_request(a) -> int:
    """Claim a Refresh request saved in the app: status requested -> started. Prints {"start": true} only when this
    run claimed it; anything else (none, already started, failed) prints start false with the reason."""
    client = Client(a.url)
    try:
        doc = client.call("GET", f"/api/docs/requests/{a.request}")
    except StudioError as e:
        if " 404 " in str(e):
            print(json.dumps({"start": False, "reason": "no request"}))
            return 0
        raise
    status = doc["body"].get("status")
    if status != "requested":
        print(json.dumps({"start": False, "reason": f"status {status}"}))
        return 0
    res = ack(client, "requests", a.request, doc["version"], status="started", started_at=now_iso())
    print(json.dumps({"start": bool(res.get("ok")), "requested_at": doc["body"].get("requested_at"),
                      **({} if res.get("ok") else {"reason": "changed while claiming"})}))
    return 0


def refresh_claim(client: Client, artifact_status: str | None = None, at=None, repo=None, state=None) -> dict:
    """Decide what the hourly ideas-refresh routine does with a Refresh ideas request (app or artifact).

    none         nothing requested: stop.
    wait         the ideas run is going right now (scheduled or another refresh): leave the request for the next hour.
    already-ran  the ideas run finished today already (its lock is one run a day, shared with Monday's and Thursday's
                 scheduled run): the app's request is marked failed with that reason so the button comes back; the
                 routine does the same to the artifact's.
    run          this routine now holds today's ideas-run lock and has claimed the app's request (started): do the
                 ideas run in this session, then `routines done ideas-run`.
    The lock is taken before the request is claimed, so a claimed request always has a run behind it."""
    from datetime import datetime
    try:
        from tools.workspace import routines
    except (ImportError, ModuleNotFoundError):
        return {"action": "unavailable", "reason": "routines module is not installed in this export",
                "app": None, "artifact": artifact_status}
    try:
        doc = client.call("GET", "/api/docs/requests/ideas-run")
    except StudioError as e:
        if " 404 " not in str(e):
            raise
        doc = None
    app_status = (doc or {}).get("body", {}).get("status")
    if app_status != "requested" and artifact_status != "requested":
        return {"action": "none", "app": app_status, "artifact": artifact_status}
    at = at or datetime.now().astimezone()
    ran = last_run_date(client)
    if ran == at.strftime("%Y-%m-%d"):
        # The run lock lives on one machine (.state/routines); a cloud run and the Mac don't share it. Studio's
        # meta/run, written by the run itself (ideas_run sync-batch), is the shared record that today's run happened.
        reason = f"ideas already ran today ({ran}, per Studio's last run); the next run is the scheduled one"
        if app_status == "requested":
            ack(client, "requests", "ideas-run", doc["version"], status="failed", error=reason[:300])
        return {"action": "already-ran", "lock": "studio meta/run", "reason": reason, "app": app_status,
                "artifact": artifact_status}
    kw = {k: v for k, v in (("repo", repo), ("state", state)) if v is not None}
    code, line = routines.start("ideas-run", at, **kw)
    if code != 0 and line.startswith("ALREADY RUNNING"):
        return {"action": "wait", "lock": line, "app": app_status, "artifact": artifact_status}
    if code != 0:
        reason = f"ideas already ran today ({line.split('(finished ')[-1].rstrip(')')}); the next run is the scheduled one"
        if app_status == "requested":
            ack(client, "requests", "ideas-run", doc["version"], status="failed", error=reason[:300])
        return {"action": "already-ran", "lock": line, "reason": reason, "app": app_status, "artifact": artifact_status}
    claimed = False
    if app_status == "requested":
        claimed = bool(ack(client, "requests", "ideas-run", doc["version"], status="started", started_at=now_iso()).get("ok"))
    return {"action": "run", "lock": line, "app_claimed": claimed, "artifact": artifact_status}


def last_run_date(client: Client) -> str | None:
    """The date of the last ideas run Studio received (meta/run, written by the ideas-run batch), or None."""
    try:
        doc = client.call("GET", "/api/docs/meta/run")
    except StudioError as e:
        if " 404 " in str(e):
            return None
        raise
    return ((doc or {}).get("body") or {}).get("date")


def c_refresh_claim(a) -> int:
    print(json.dumps(refresh_claim(Client(a.url), a.artifact)))
    return 0


def c_finish_request(a) -> int:
    """The run a request started has finished: delete it (the app's Refresh button comes back), or mark it failed."""
    client = Client(a.url)
    try:
        doc = client.call("GET", f"/api/docs/requests/{a.request}")
    except StudioError as e:
        if " 404 " in str(e):
            print(json.dumps({"ok": True, "reason": "no request"}))
            return 0
        raise
    fields = {"status": "failed", "error": a.failed[:300]} if a.failed else {"delete": True}
    print(json.dumps(ack(client, "requests", a.request, doc["version"], **fields)))
    return 0


# Writers whose batches carry data: an empty check-in in their name would hide a real silence.
DATA_WRITERS = {WRITER, "ideas-run"}
HEARTBEAT_SILENCE_MIN = 9 * 60


def heartbeat_batch(writer: str, max_silence_min: int, version: int) -> dict:
    """The smallest batch Studio accepts: it only moves the writer's last_seen (and sets its max silence)."""
    if writer in DATA_WRITERS:
        raise StudioError(f"{writer} sends data; a heartbeat in its name would hide a real silence")
    if max_silence_min < 1:
        raise StudioError("--max-silence-min must be at least 1")
    return {"writer": writer, "version": version, "part": 1, "parts": 1, "max_silence_s": max_silence_min * 60,
            "replace": [], "writes": []}


def c_heartbeat(a) -> int:
    batch = heartbeat_batch(a.writer, a.max_silence_min, int(time.time() * 1000))
    if a.dry_run:
        print(json.dumps({"dry_run": True, "would_send": {"POST": "/api/batches", "body": batch}}))
        return 0
    Client(a.url).call("POST", "/api/batches", batch)
    print(json.dumps({"ok": True, "writer": a.writer, "max_silence_s": batch["max_silence_s"]}))
    return 0


def c_read(a) -> int:
    print(json.dumps(Client(a.url).call("GET", f"/api/docs/{a.collection}"), ensure_ascii=False, indent=1))
    return 0


def c_freshness(a) -> int:
    print(json.dumps(Client(a.url).call("GET", "/api/freshness"), indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help="Studio's address (default $STUDIO_URL or configured creator studio_url)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("sync"); s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("push-batch"); s.add_argument("files", nargs="+"); s.add_argument("--writer", required=True)
    s.add_argument("--replace-written", action="store_true", help="replace every collection this batch writes (meta excepted)")
    s.add_argument("--replace", nargs="*", help="collections this batch replaces (this writer's older docs there are deleted)")
    s.add_argument("--max-silence-h", type=int, default=100, help="hours this writer may stay quiet before Studio shows a red banner")
    s = sp.add_parser("heartbeat", help="check in as a writer with no data (the hourly post queue)")
    s.add_argument("--writer", required=True); s.add_argument("--dry-run", action="store_true")
    s.add_argument("--max-silence-min", type=int, default=HEARTBEAT_SILENCE_MIN,
                   help="minutes before the app's freshness banner shows this writer red (the phone watchdog has its own 2 h)")
    s = sp.add_parser("read"); s.add_argument("collection")
    sp.add_parser("freshness")
    sp.add_parser("apply-picks")
    sp.add_parser("push-ideas")
    s = sp.add_parser("apply-postqueue"); s.add_argument("--dry-run", action="store_true")
    sp.add_parser("pull-approvals")
    sp.add_parser("apply-slate")
    sp.add_parser("apply-stops")
    s = sp.add_parser("needs-confirm"); s.add_argument("doc_id"); s.add_argument("--reason", required=True)
    s = sp.add_parser("confirm-post"); s.add_argument("doc_id"); s.add_argument("--words", required=True, help="Sid's own reply, as he typed it")
    s = sp.add_parser("ack"); s.add_argument("collection"); s.add_argument("doc_id"); s.add_argument("--version", type=int, required=True)
    g = s.add_mutually_exclusive_group(required=True); g.add_argument("--delete", action="store_true"); g.add_argument("--status", choices=["started", "failed", "done"])
    s.add_argument("--error")
    s = sp.add_parser("refresh-claim"); s.add_argument("--artifact", metavar="STATUS", help="the artifact's requests/ideas-run status, if any (from ArtifactData get)")
    s = sp.add_parser("take-request"); s.add_argument("request", nargs="?", default="ideas-run")
    s = sp.add_parser("finish-request"); s.add_argument("request", nargs="?", default="ideas-run"); s.add_argument("--failed", metavar="REASON")
    a = ap.parse_args()
    try:
        return {"sync": c_sync, "push-batch": c_push_batch, "heartbeat": c_heartbeat, "read": c_read, "freshness": c_freshness,
                "apply-picks": c_apply_picks, "push-ideas": c_push_ideas, "apply-postqueue": c_apply_postqueue, "ack": c_ack,
                "pull-approvals": c_pull_approvals, "apply-slate": c_apply_slate, "needs-confirm": c_needs_confirm,
                "confirm-post": c_confirm_post, "apply-stops": c_apply_stops,
                "take-request": c_take_request, "refresh-claim": c_refresh_claim, "finish-request": c_finish_request}[a.cmd](a)
    except StudioError as e:
        print(json.dumps({"ok": False, "error": str(e)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())


# ---------------------------------------------------------------------------
# Portable Studio sync wrappers (used by `cs studio status|push|pull`)
# ---------------------------------------------------------------------------

STUDIO_DEFAULT_PULL_COLLECTIONS: tuple[str, ...] = ("requests", "decisions", "cutnotes", "lanes")
STUDIO_MAX_WRITES_PER_BATCH = 200
STUDIO_DEFAULT_MAX_SILENCE_S = 86_400
_STUDIO_WRITER_RE = __import__("re").compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_STUDIO_NAME_RE = __import__("re").compile(r"^[A-Za-z0-9_\-.~:@+]{1,200}$")
_STUDIO_COLUMNS: list[list[str]] = [
    ["research", "Research"],
    ["script", "Script"],
    ["visuals", "Visuals"],
    ["edit", "Edit"],
    ["packaging", "Package"],
    ["publish", "Ready to post"],
]
_PHASE_TO_STUDIO_COLUMN: dict[str, str] = {
    "research": "research", "idea": "research", "discovery": "research", "intake": "research",
    "angle_approved": "script", "script": "script", "scripting": "script", "script_draft": "script", "script_locked": "script",
    "visuals": "visuals", "visual_direction": "visuals", "production": "visuals", "assets": "visuals",
    "make": "visuals", "motion": "visuals", "filming": "visuals",
    "edit": "edit", "editing": "edit", "rough_cut": "edit", "review": "edit", "post_production": "edit",
    "packaging": "packaging", "package": "packaging", "thumbnail": "packaging",
    "publish": "publish", "ready": "publish", "scheduled": "publish", "approved_to_publish": "publish",
    "published": "live", "live": "live", "released": "live",
}


def _studio_utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _optional_studio_url(ctx) -> str | None:
    override = getattr(ctx, "base_urls", {}).get("studio")
    if override and override.strip():
        return override.strip().rstrip("/")
    val = ctx.get_key("STUDIO_URL")
    return val.rstrip("/") if val else None


def _studio_writer_id(workspace_name: str, explicit_writer: str | None = None) -> str:
    import re

    from tools.shared.http_safety import HttpSafetyError

    if explicit_writer is not None:
        clean = explicit_writer.strip()
        if not _STUDIO_WRITER_RE.fullmatch(clean):
            raise HttpSafetyError(
                "invalid_argument",
                "writer",
                hint="Studio writer must match ^[a-z0-9][a-z0-9-]{0,62}$ (lowercase letters, digits, hyphens).",
            )
        return clean
    slug = re.sub(r"[^a-z0-9-]+", "-", (workspace_name or "").lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    candidate = f"cs-{slug}" if slug else "cs-workspace"
    return candidate[:63].rstrip("-") or "cs-workspace"


def _studio_connection(ctx) -> tuple[str, dict[str, str]]:
    from tools.shared.http_safety import HttpSafetyError, validate_companion_https_url

    raw_url = _optional_studio_url(ctx)
    if not raw_url:
        raise HttpSafetyError(
            "missing_studio_credentials",
            "STUDIO_URL",
            hint="Set STUDIO_URL, STUDIO_ACCESS_CLIENT_ID, and STUDIO_ACCESS_CLIENT_SECRET via `cs keys set studio` or workspace .env.",
        )
    base_url = validate_companion_https_url(raw_url, "STUDIO_URL")
    cf_id = ctx.get_key("STUDIO_ACCESS_CLIENT_ID")
    cf_secret = ctx.get_key("STUDIO_ACCESS_CLIENT_SECRET")
    if not cf_id or not cf_secret:
        missing = "STUDIO_ACCESS_CLIENT_ID" if not cf_id else "STUDIO_ACCESS_CLIENT_SECRET"
        raise HttpSafetyError(
            "missing_studio_credentials",
            missing,
            hint=(
                "Studio authenticates with Cloudflare Access service token headers "
                "(STUDIO_ACCESS_CLIENT_ID and STUDIO_ACCESS_CLIENT_SECRET). "
                "Run `cs keys set studio` or add them to your workspace .env."
            ),
        )
    headers = {
        "Accept": "application/json",
        "CF-Access-Client-Id": cf_id,
        "CF-Access-Client-Secret": cf_secret,
    }
    return base_url, headers


def _split_studio_writes(
    writes: list[dict],
    *,
    max_writes: int = STUDIO_MAX_WRITES_PER_BATCH,
    max_bytes: int = PART_BYTES,
) -> list[list[dict]]:
    if not writes:
        return [[]]
    parts: list[list[dict]] = []
    current: list[dict] = []
    size = 0
    for item in writes:
        item_bytes = len(json.dumps(item, ensure_ascii=False).encode("utf-8"))
        if current and (len(current) >= max_writes or size + item_bytes > max_bytes):
            parts.append(current)
            current = []
            size = 0
        current.append(item)
        size += item_bytes
    if current:
        parts.append(current)
    return parts


def studio_status(ctx, *, http_fn=None) -> dict:
    """Check freshness, identity, and media store status on the self-hosted Studio Worker."""
    from tools.shared.http_safety import HttpSafetyError, http_request

    req_fn = http_fn or http_request
    base_url, headers = _studio_connection(ctx)
    fresh_resp = req_fn("GET", f"{base_url}/api/freshness", headers=headers)
    freshness_data = fresh_resp.json()

    me_data = None
    try:
        me_data = req_fn("GET", f"{base_url}/api/me", headers=headers).json()
    except HttpSafetyError as err:
        if err.status_code != 404:
            raise

    store_data = None
    try:
        store_data = req_fn("GET", f"{base_url}/api/store/status", headers=headers).json()
    except HttpSafetyError as err:
        if err.status_code != 404:
            raise

    return {
        "ok": True,
        "service": "studio",
        "url": base_url,
        "endpoint": "/api/freshness",
        "status_code": fresh_resp.status,
        "freshness": freshness_data,
        "me": me_data,
        "store": store_data,
        "data": freshness_data,
    }


def studio_push(
    ctx,
    *,
    project_id: str | None = None,
    dry_run: bool = False,
    writer: str | None = None,
    version: int | None = None,
    max_silence_s: int = STUDIO_DEFAULT_MAX_SILENCE_S,
    http_fn=None,
) -> dict:
    """Collect local workspace project status and push versioned batches to `POST /api/batches`."""
    from tools.shared.http_safety import HttpSafetyError, http_request
    from tools.workspace.workspace_status import workspace_summary

    if not isinstance(max_silence_s, int) or max_silence_s < 60:
        raise HttpSafetyError("invalid_argument", "max_silence_s", hint="max_silence_s must be an integer >= 60.")

    ws_report = workspace_summary(ctx.workspace)
    projects = list(ws_report.get("projects", []))
    waiting = list(ws_report.get("waiting_on_creator", []))

    clean_filter: str | None = None
    if project_id is not None:
        clean_filter = project_id.strip()
        projects = [p for p in projects if p.get("project_id") == clean_filter]
        waiting = [w for w in waiting if w.get("project_id") == clean_filter]
        if not projects:
            raise HttpSafetyError(
                "project_not_found",
                clean_filter,
                hint=f"No project with id '{clean_filter}' was found in {ctx.workspace.name}.",
            )

    by_phase: dict[str, list[str]] = {}
    writes: list[dict] = []
    for proj in projects:
        pid = str(proj.get("project_id") or "unknown")
        phase = str(proj.get("phase") or "unknown")
        fmt_raw = str(proj.get("format") or "unknown")
        column = _PHASE_TO_STUDIO_COLUMN.get(phase.lower(), "research")
        kind = "short" if "short" in fmt_raw.lower() else ("video" if "long" in fmt_raw.lower() or "video" in fmt_raw.lower() else "post")
        by_phase.setdefault(phase, []).append(pid)
        writes.append({
            "op": "set",
            "collection": "projects",
            "doc_id": safe_id(pid) or "doc",
            "body": {
                "id": pid,
                "project_id": pid,
                "title": str(proj.get("title") or pid),
                "format": fmt_raw,
                "kind": kind,
                "phase": phase,
                "column": column,
                "path": str(proj.get("path") or ""),
                "pending_approvals": list(proj.get("pending_approvals") or []),
            },
        })

    writes.append({
        "op": "set",
        "collection": "meta",
        "doc_id": "studio",
        "body": {
            "as_of": _studio_utc_now(),
            "workspace": ctx.workspace.name,
            "project_filter": clean_filter,
            "project_count": len(projects),
            "by_phase": by_phase,
            "waiting_on_creator": waiting,
            "banks": ws_report.get("banks", {}),
            "release_count": ws_report.get("release_count", 0),
            "columns": _STUDIO_COLUMNS,
        },
    })

    writer_id = _studio_writer_id(ctx.workspace.name, explicit_writer=writer)
    batch_version = int(version) if version is not None else int(time.time() * 1000)
    if batch_version <= 0:
        raise HttpSafetyError("invalid_argument", "version", hint="Batch version must be a positive integer.")

    replace = ["projects"] if clean_filter is None else []
    chunks = _split_studio_writes(writes)
    total_parts = len(chunks)
    batches = [
        {
            "writer": writer_id,
            "version": batch_version,
            "part": part_num,
            "parts": total_parts,
            "max_silence_s": max_silence_s,
            "replace": replace,
            "writes": chunk,
        }
        for part_num, chunk in enumerate(chunks, 1)
    ]

    if dry_run:
        return {
            "ok": True,
            "service": "studio",
            "dry_run": True,
            "url": _optional_studio_url(ctx),
            "endpoint": "/api/batches",
            "writer": writer_id,
            "version": batch_version,
            "parts": total_parts,
            "write_count": len(writes),
            "project_count": len(projects),
            "replace": replace,
            "batches": batches,
            "payload": batches[0],
        }

    req_fn = http_fn or http_request
    base_url, headers = _studio_connection(ctx)
    responses = []
    last_status = 200
    for batch in batches:
        resp = req_fn("POST", f"{base_url}/api/batches", headers=headers, json_body=batch)
        last_status = resp.status
        responses.append(resp.json())

    return {
        "ok": True,
        "service": "studio",
        "dry_run": False,
        "url": base_url,
        "endpoint": "/api/batches",
        "status_code": last_status,
        "writer": writer_id,
        "version": batch_version,
        "parts": total_parts,
        "write_count": len(writes),
        "project_count": len(projects),
        "replace": replace,
        "batches": batches,
        "responses": responses,
        "response": responses[-1] if responses else {},
    }


def studio_pull(
    ctx,
    *,
    collection: str | None = None,
    collections: tuple[str, ...] | list[str] | None = None,
    since: int = 0,
    include_approvals: bool = True,
    ack_ids: list[str] | tuple[str, ...] | None = None,
    ack_delete: bool = True,
    ack_status: str | None = None,
    http_fn=None,
) -> dict:
    """Fetch owner collections (`GET /api/docs/<collection>`) and approval ledger (`GET /api/approvals`)."""
    import urllib.parse

    from tools.shared.http_safety import HttpSafetyError, http_request

    if collection is not None:
        clean_col = collection.strip()
        if not clean_col or not _STUDIO_NAME_RE.fullmatch(clean_col):
            raise HttpSafetyError("invalid_argument", "collection", hint="Invalid Studio collection name.")
        target_collections: tuple[str, ...] = (clean_col,)
    elif collections is not None:
        cleaned = tuple(str(c).strip() for c in collections if str(c).strip())
        if not cleaned or not all(_STUDIO_NAME_RE.fullmatch(c) for c in cleaned):
            raise HttpSafetyError("invalid_argument", "collections", hint="Invalid Studio collection list.")
        target_collections = cleaned
    else:
        target_collections = STUDIO_DEFAULT_PULL_COLLECTIONS

    if since < 0:
        raise HttpSafetyError("invalid_argument", "since", hint="since must be >= 0.")

    req_fn = http_fn or http_request
    base_url, headers = _studio_connection(ctx)
    by_collection: dict[str, list[dict]] = {}
    items: list[dict] = []
    last_status = 200

    for col in target_collections:
        quoted_col = urllib.parse.quote(col, safe="")
        resp = req_fn("GET", f"{base_url}/api/docs/{quoted_col}", headers=headers)
        last_status = resp.status
        data = resp.json()
        raw_docs = data.get("docs") if isinstance(data, dict) else None
        docs = [d for d in raw_docs if isinstance(d, dict)] if isinstance(raw_docs, list) else []
        col_entries = [{"collection": col, **doc} for doc in docs]
        by_collection[col] = col_entries
        items.extend(col_entries)

    approvals: list[dict] = []
    approvals_seq = since
    if include_approvals:
        cursor = since
        for _ in range(100):
            query = urllib.parse.urlencode({"since": cursor, "limit": 1000})
            app_resp = req_fn("GET", f"{base_url}/api/approvals?{query}", headers=headers)
            page = app_resp.json()
            if not isinstance(page, dict):
                break
            rows = page.get("rows")
            if isinstance(rows, list):
                approvals.extend(r for r in rows if isinstance(r, dict))
            next_seq = page.get("seq")
            if isinstance(next_seq, int):
                approvals_seq = next_seq
                cursor = next_seq
            if not page.get("more"):
                break

    acked: list[dict] = []
    if ack_ids:
        wanted = {str(x).strip() for x in ack_ids if str(x).strip()}
        for item in items:
            col = str(item.get("collection") or "")
            doc_id = str(item.get("id") or "")
            if not col or not doc_id or (doc_id not in wanted and f"{col}/{doc_id}" not in wanted):
                continue
            version_val = item.get("version")
            if not isinstance(version_val, int):
                continue
            ack_body: dict = {"version": version_val}
            if ack_delete or not ack_status:
                ack_body["delete"] = True
            else:
                ack_body["status"] = ack_status
            ack_path = (
                f"/api/docs/{urllib.parse.quote(col, safe='')}"
                f"/{urllib.parse.quote(doc_id, safe='')}/ack"
            )
            ack_resp = req_fn("POST", f"{base_url}{ack_path}", headers=headers, json_body=ack_body)
            acked.append({
                "collection": col,
                "id": doc_id,
                "version": version_val,
                "status_code": ack_resp.status,
                "response": ack_resp.json(),
            })

    snapshot = {
        "fetched_at": _studio_utc_now(),
        "url": base_url,
        "collections": list(target_collections),
        "count": len(items),
        "items": items,
        "by_collection": by_collection,
        "approvals_seq": approvals_seq,
        "approvals_count": len(approvals),
        "approvals": approvals,
        "acked": acked,
    }
    ctx.state_root.mkdir(parents=True, exist_ok=True)
    snapshot_path = ctx.state_root / "studio-inbox.json"
    snapshot_path.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "service": "studio",
        "url": base_url,
        "endpoint": "/api/docs",
        "status_code": last_status,
        "collections": list(target_collections),
        "count": len(items),
        "items": items,
        "by_collection": by_collection,
        "approvals_seq": approvals_seq,
        "approvals_count": len(approvals),
        "approvals": approvals,
        "acked": acked,
        "snapshot_path": str(snapshot_path),
    }
