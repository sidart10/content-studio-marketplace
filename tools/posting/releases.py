#!/usr/bin/env python3
"""What is live where: record posts in the releases registry, verify them, report, and back up the finals.

  releases.py record <VID> --master exports/master/<scene-id>--publish-master--<aspect>--rNNN.mp4
                     --platform youtube --account @yourhandle --url <live url> --posted-at <ISO time with zone>
                     --posted-by muse|sid|claude [--status live] [--verified-at <ISO>] [--platform-id <id>]
                     [--replaces <release_id>] [--form long|short] [--note "..."]
  releases.py record <VID> --draft publish/social/<file or folder>
                     --kind carousel|text-post|thread|image|reel|story|community-post|article
                     [--asset <slug>--<kind>] --platform ... --account ... --url ... --posted-at ... --posted-by ...
  (every record also takes [--format <content type>] [--pillar <pillar>] [--stage tofu|mofu|bofu])
  releases.py record --unmatched [--vid <VID>] [--form <form>] --platform ... --account ... --url ... --posted-at ...
                     --note "<what the live post shows>"            # live post found that matches no master or draft
  releases.py match --release-id <id> --vid <VID> --asset <piece slug> --evidence "why this post is that piece"
                     [--form short|carousel|...]      # tie an unmatched post to a piece that has no promoted master
                                                      # or draft file (e.g. a Short posted from publish/derivatives/);
                                                      # with a master or draft, use record (same url) instead
  releases.py verify (--release-id <id> | --url <url>) [--status live|broken|deleted] [--verified-at <ISO>] [--note "..."]
  releases.py metrics (--release-id <id> | --url <url>) [--views N] [--likes N] [--comments N] [--shares N]
                     [--extra '{"reach": N, ...}'] --source browser|youtube-feed|vidiq|studio|api|treg [--measured-at <ISO>]
  releases.py followers --platform <p> --account <handle> --count N --source treg|browser [--measured-at <ISO>]
  releases.py metrics-import --snapshot <pull_post_metrics.py output>   # one treg metrics event per post in it
  releases.py report [--vid <VID>] [--platform <p>] [--json]
  releases.py catalog [--out-dir <dir>]            # catalog.md, catalog.json, releases.db beside releases.yaml
  releases.py history-backfill                     # one backfill event per row that has no history yet (idempotent)
  releases.py backfill-records [--release-id <id>] [--dry-run]
                                                   # live rows whose Release JSON is missing (exports/ is git-ignored, so
                                                   # a machine move loses it) or never existed (matched rows): writes
                                                   # <id>--backfill.json from the row's facts only (unknowns null,
                                                   # backfilled: true) and points the row at it; never <id>.json
  releases.py classify [--vid <VID>] [--write]     # compute and store each row's form (long | short)
  releases.py backup (<VID> ... | --all) [--dest "/path/to/Published"] [--rehash]

The published-content bank (2026-10-17, studio-plugin/references/bank-contract.md):
- releases.yaml holds the rows (one per post per platform). history.jsonl beside it is append-only: every record that
  changes a row, every verify, every status change, every metrics pull and every form change is one event
  ({at, event, release_id, ...}). catalog.md, catalog.json and releases.db (SQLite, gitignored) are generated from both
  by `catalog`, grouped by video and platform. thumbnail_guard.py blocks hand edits to history and catalog.
- Forms: long | short (video masters, which also pick the SSD folder) and carousel | text-post | thread | image | reel |
  story | community-post | article (social pieces from publish/social/, which have no master: the row's `draft` points
  at the draft and `sha256` is its hash). asset = the master's scene-id for video, <slug>--<kind> for social pieces.
- Planner labels (optional on record, kept on the row once set): --format is one of tools.planning.calendar.content_types
  TYPES (older spellings are normalized; anything else is refused), --pillar the audience pillar, --stage the funnel
  stage (tofu | mofu | bofu). The weekly review reads them for per-format and per-stage medians.
- Statuses: live | broken | deleted | unmatched. `unmatched` = live on the platform but not yet tied to a master or
  draft; recording it later with --master or --draft (same url) turns it into a normal row, live by default.

One home for finals (WC-18, Sid 2026-10-15):
- Upload files live in <VID>/exports/master/ (promote_master.py writes the master, its verify.json and its
  attachments: captions, description, chapters, thumbnail, covers).
- Every post on every platform is one row in `releases.yaml`, keyed by release_id
  (<platform>-<platform video id>) and by platform + url.
- `record` checks the master's bytes against the sha256 in its verify.json, adds or updates the row, and writes the
  immutable Release JSON beside the master: exports/master/releases/<release_id>.json. A Release file is never
  overwritten: if the facts change, a new <release_id>--rNNN.json is written that links the prior file and its sha256.
  Re-recording the same facts changes nothing.
- `verify` sets verified_at (default now) and status on a row after checking the live post in a browser.
- `backup` copies every master that has a release row, with its attachments, to the SSD archive (layout 2, Sid
  2026-10-16), hash-checked, skipping files already there unchanged and moving conflicting files to .replaced/:
    Published/long-form/<date>--<topic>/<date>--<topic>--<aspect>[--<variant>].mp4   (all full-length masters of a VID)
    Published/short-form/<date>--<topic>[--<short-slug>]/<date>--<topic>[--<short-slug>]--<aspect>.mp4
  plus sidecars <master base>--captions--<lang>.srt, --description.txt, --chapters.txt, --thumbnail.png, --cover[-b].png
  and releases.json (the folder's rows, each Release JSON and the master's verify.json). topic = the VID name without
  VID-YYYY-MM-; date = earliest posted_at (Los Angeles) of the master's rows, the folder takes the earliest of its
  masters. Variants come from the scene-id (longform-native -> native; explainer-music -> music, its plain sibling
  -> clean). form is long for 16x9, > 180 s or a main scene-id (main, longform, explainer, full), else short; a
  row's stored form (record --form, or `classify --write`) wins. Unreleased masters are not copied. When the drive is
  not mounted it says so and exits 0.
Exit codes: 0 ok, 1 refused (hash mismatch, bad input), 2 unexpected error. Output is one JSON line (report prints a
table unless --json).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from tools.shared.paths import plugin_root
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

PLUGIN = plugin_root()
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "scripts"))
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

reexec_in_workspace_venv("yaml")

import yaml  # noqa: E402

from tools.shared.hashing import sha256_file  # noqa: E402
from tools.shared.io import now_utc_z, parse_utc  # noqa: E402
from tools.workspace.sensitive_fields import contains_sensitive_text  # noqa: E402
from tools.planning.calendar import content_types  # noqa: E402
from tools.shared.workspace_layout import resolve_layout  # noqa: E402

REGISTRY_REL = Path("2-Areas/content-creation/releases.yaml")


def _default_workspace() -> Path:
    return resolve_layout().workspace_root


def __getattr__(name: str):
    if name == "DEFAULT_WORKSPACE":
        return _default_workspace()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
def _default_backup_root() -> Path:
    from tools.shared.workspace_layout import creator_profile
    raw = creator_profile().get("backup_root")
    return Path(str(raw)) if raw else (_default_workspace() / "Published")


DEFAULT_BACKUP_ROOT = _default_backup_root()
BACKUP_RECEIPT = ".backup-receipt.json"
RELEASES_SUMMARY = "releases.json"
BACKUP_LAYOUT = 2  # 1 = Published/<VID>/ mirror of exports/master (2026-10-15); 2 = long-form/short-form, dated
LOCAL_TZ = ZoneInfo("America/Los_Angeles")
FORMS = ("long", "short")                                          # video masters (and their SSD folder)
SOCIAL_KINDS = ("carousel", "text-post", "thread", "image", "reel",   # social pieces from publish/social/, no master
                "story", "community-post", "article")              # story: IG/TikTok Story; community-post: YouTube Posts tab
ALL_FORMS = FORMS + SOCIAL_KINDS
SOCIAL_ASSET_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*--(?:" + "|".join(SOCIAL_KINDS) + r")$")
HISTORY_NAME = "history.jsonl"
CATALOG_NAMES = ("catalog.md", "catalog.json", "releases.db")
METRIC_SOURCES = ("browser", "youtube-feed", "vidiq", "studio", "api", "treg", "apify")  # apify: Sid's own Apify credits through treg, public counts
# Numbers beyond the four common counts, kept under `extra` on a metrics event (treg pulls fill most of them):
# reach, saves, interactions, avg_watch_time_ms (Instagram); impressions, quotes, bookmarks (X); watch_time_minutes,
# avd_seconds, avg_view_percentage, subscribers_gained (YouTube Analytics). Anything else a pull adds is kept too.
COUNT_FIELDS = ("views", "likes", "comments", "shares")
FORM_DIRS = {"long": "long-form", "short": "short-form"}
MAIN_SCENES = ("main", "longform", "explainer", "full")  # the project's full-video scene-ids (and their -variants)
GENERIC_SHORT_SCENES = ("short", "main", "master", "reel")  # a Short named like this gets no short-slug
LONG_MIN_SECONDS = 180
ATTACH_RE = re.compile(r"^(?P<scene>[a-z0-9]+(?:-[a-z0-9]+)*)--(?P<kind>captions|description|chapters|thumbnail(?:-[a-z])?"
                       r"|cover(?:-[a-z])?)(?:--(?P<lang>[a-z]{2,3}(?:-[a-z0-9]+)?))?(?:--(?P<aspect>\d+x\d+))?"
                       r"--r(?P<rev>\d{3})\.(?P<ext>[a-z0-9]+)$")
MASTER_RE = re.compile(r"^(?P<scene>[a-z0-9]+(?:-[a-z0-9]+)*)--publish-master--(?P<aspect>[0-9x]+)--r(?P<rev>\d{3})\.mp4$")
POSTED_BY = ("muse", "sid", "claude")
UNMATCHED_POSTED_BY = POSTED_BY + ("unknown",)
STATUSES = ("live", "broken", "deleted", "unmatched", "scheduled")
# scheduled: set up on the platform to go live later (Sid scheduled it there); --scheduled-for holds the go-live time.
# When the daily check finds it live, `verify --url` turns it live (or unmatched when no master or draft is tied).
VERIFY_STATUSES = ("live", "broken", "deleted", "scheduled")
ROW_FIELDS = ("release_id", "vid", "asset", "form", "format", "pillar", "stage", "experiment", "language", "master", "draft",
              "sha256", "platform", "account", "url", "posted_at", "posted_by", "verified_at", "status", "release_record", "note")
PLAN_FIELDS = ("format", "pillar", "stage", "experiment", "language")  # planner labels, experiment arm, language: kept when not passed
EXPERIMENTS = ("loop-shorts",)  # experiments.json beside releases.yaml
# A post's language (2026-11-23): "en", or "hinglish" for a Hinglish language version (Sid: always Hinglish for that audience,
# never pure Hindi). Hinglish masters carry a -hinglish scene-id (short-hinglish, part3-hinglish, elon2008-p1-hinglish).
LANGUAGES = ("en", "hinglish")
HINGLISH_SCENE_RE = re.compile(r"(?:^|-)hinglish(?:-|$)")
AT_HANDLE_PLATFORMS = ("instagram", "tiktok", "x", "youtube", "threads")   # handles written @name; linkedin is in/<name>


def language_for_asset(asset: Optional[str]) -> str:
    """The language a master's scene-id (or a social asset) says: hinglish for a -hinglish scene-id, else en."""
    return "hinglish" if asset and HINGLISH_SCENE_RE.search(asset.split("--")[0]) else "en"


def normalize_account(platform: Optional[str], account: Optional[str]) -> Optional[str]:
    """'@handle' for 'handle' on platforms whose handles start with @."""
    if not account or not isinstance(account, str):
        return account
    account = account.strip()
    if (platform or "").lower() in AT_HANDLE_PLATFORMS and not account.startswith("@") and "/" not in account:
        return "@" + account
    return account
PLATFORM_ALIASES = {"yt": "youtube", "youtube-shorts": "youtube", "ig": "instagram", "twitter": "x", "tt": "tiktok"}

HEADER = """\
# Releases registry: what is live where. One row per post per platform.
# Written by tools.posting.releases (record / verify); read with `releases.py report`.
# Hand edits are allowed for notes, but prefer the script: it checks the master's hash and writes the Release JSON.
#
# Row schema (schema_version 1):
#   release_id:     <platform>-<platform video id>, e.g. youtube-YDau0U_ohtQ (unique key; platform + url is unique too)
#   vid:            project folder name, e.g. VID-2026-07-claude-memory-video
#   asset:          the master's scene-id (e.g. explainer-music); social pieces <slug>--<kind> (e.g. how-ai-memory-works--carousel)
#   form:           long | short (video: which SSD archive folder) or carousel | text-post | thread | image | reel |
#                   story | community-post | article (social)
#   format:         optional planner content type (tools.planning.calendar.content_types TYPES, e.g. short, x-post, ig-story)
#   pillar, stage:  optional audience pillar and funnel stage (tofu | mofu | bofu) from the month plan
#   experiment:     optional experiment arm (experiments.json), e.g. loop-shorts; set from the master's verify.json `loop`
#   master:         path under workspace/, e.g. 1-Projects/<VID>/exports/master/<scene-id>--publish-master--16x9--r001.mp4
#   draft:          social pieces only, instead of master: path under workspace/ of the publish/social/ draft file or folder
#   sha256:         the master's sha256 (matches its .verify.json), or the draft's
#   platform:       youtube | instagram | tiktok | x | linkedin | facebook | threads
#   account:        handle posted from, e.g. @creator (YouTube, Instagram, TikTok, X) or in/creator (LinkedIn)
#   url:            public link to the live post
#   posted_at:      ISO 8601 time with zone
#   posted_by:      muse | sid | claude
#   verified_at:    ISO 8601 time the live post was last checked in a browser, or null
#   status:         live | broken | deleted | unmatched (live but not yet tied to a master or draft)
#   release_record: path under workspace/ of the immutable Release JSON (exports/master/releases/<release_id>.json)
#   note:           free text, or null
# Every change is also an event in history.jsonl beside this file; catalog.md/.json and releases.db are generated.
"""


class Refused(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def emit(payload: Dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def canonical(payload: object) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode()


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


class TimeInvalid(Refused):
    def __init__(self, message: str):
        super().__init__("time_invalid", message)


# ---------- registry ----------

def find_workspace(start: Path) -> Optional[Path]:
    for parent in [start, *start.parents]:
        if (parent / "1-Projects").is_dir() and (parent / "2-Areas").is_dir():
            return parent
        if (parent / "creator.json").is_file():
            return resolve_layout(parent).workspace_root
    return None


def registry_path(args: argparse.Namespace, workspace: Path) -> Path:
    if args.registry:
        return Path(args.registry).expanduser().resolve()
    embedded = workspace / REGISTRY_REL
    if embedded.exists() or (workspace / "2-Areas").is_dir():
        return embedded
    return resolve_layout(workspace).releases_path


def load_registry(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {"schema_version": 1, "rows": []}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise Refused("registry_invalid", f"{path} must be a mapping with schema_version and rows")
    if data.get("schema_version", 1) != 1:
        raise Refused("registry_schema", f"{path}: unsupported schema_version {data.get('schema_version')}")
    rows = data.get("rows") or []
    if not isinstance(rows, list):
        raise Refused("registry_invalid", f"{path}: rows must be a list")
    return {"schema_version": 1, "rows": rows}


def save_registry(path: Path, data: Dict[str, Any]) -> None:
    header = HEADER
    if path.is_file():  # keep whatever comment block the file starts with
        lines = []
        for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
            if line.startswith("#") or not line.strip():
                lines.append(line)
            else:
                break
        if any(line.startswith("#") for line in lines):
            header = "".join(lines).rstrip("\n") + "\n"
    body = yaml.safe_dump({"schema_version": 1, "rows": data["rows"]}, sort_keys=False, allow_unicode=True, width=120)
    write_atomic(path, (header + "\n" + body).encode("utf-8"))


def find_row(rows: List[Dict[str, Any]], release_id: Optional[str] = None, platform: Optional[str] = None,
             url: Optional[str] = None) -> Optional[int]:
    for i, row in enumerate(rows):
        if release_id and row.get("release_id") == release_id:
            return i
        if url and row.get("url") == url and (platform is None or row.get("platform") == platform):
            return i
    return None


# ---------- history (append-only) ----------

def history_path(reg_path: Path) -> Path:
    return reg_path.parent / HISTORY_NAME


def load_history(reg_path: Path) -> List[Dict[str, Any]]:
    path = history_path(reg_path)
    if not path.is_file():
        return []
    events = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise Refused("history_invalid", f"{path}:{number}: {exc}") from None
    return events


def append_history(reg_path: Path, event: str, **fields: Any) -> Dict[str, Any]:
    """Append one event; history.jsonl is never rewritten."""
    payload = {"at": now_utc_z(), "event": event, **{k: v for k, v in fields.items() if v is not None}}
    path = history_path(reg_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
    return payload


# ---------- inputs ----------

def check_time(value: Optional[str], field: str) -> Optional[str]:
    if value is None:
        return None
    try:
        parse_utc(value, error=TimeInvalid)
    except TimeInvalid as exc:
        raise TimeInvalid(f"--{field.replace('_', '-')}: {exc}") from None
    return value


def platform_name(value: str) -> str:
    name = PLATFORM_ALIASES.get(value.strip().lower(), value.strip().lower())
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        raise Refused("platform_invalid", f"platform must be lowercase-kebab: {value!r}")
    return name


def platform_id_from_url(platform: str, url: str) -> Optional[str]:
    """The post's id on the platform, read from its public URL (None when the shape is unknown)."""
    parsed = urlparse(url)
    parts = [part for part in parsed.path.split("/") if part]
    host = parsed.netloc.lower()
    if platform == "youtube":
        if host.endswith("youtu.be") and parts:
            return parts[0]
        if parse_qs(parsed.query).get("v"):
            return parse_qs(parsed.query)["v"][0]
        for marker in ("shorts", "live", "embed"):
            if marker in parts and parts.index(marker) + 1 < len(parts):
                return parts[parts.index(marker) + 1]
    if platform == "youtube" and "post" in parts and parts.index("post") + 1 < len(parts):
        return parts[parts.index("post") + 1]           # a Posts-tab (community) post: youtube.com/post/<id>
    if platform == "instagram" and parts[:1] == ["stories"] and len(parts) >= 3:
        return parts[2]                                  # instagram.com/stories/<user>/<story id>/
    if platform in ("instagram", "threads"):
        for marker in ("reel", "reels", "p", "post"):
            if marker in parts and parts.index(marker) + 1 < len(parts):
                return parts[parts.index(marker) + 1]
    if platform == "tiktok" and "video" in parts and parts.index("video") + 1 < len(parts):
        return parts[parts.index("video") + 1]
    if platform == "x" and "status" in parts and parts.index("status") + 1 < len(parts):
        return parts[parts.index("status") + 1]
    if platform == "linkedin":
        match = re.search(r"(?:activity|ugcPost|share)[:-](\d{10,})", url)
        if match:
            return match.group(1)
    if platform == "facebook":
        match = re.search(r"/(?:videos|reel|posts)/(\w+)", parsed.path)
        if match:
            return match.group(1)
    return None


def slug_id(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-")
    if not cleaned:
        raise Refused("platform_id_invalid", f"cannot make a release id from {value!r}")
    return cleaned


def resolve_project(value: str, workspace: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_dir():
        for bucket in ("1-Projects", "projects", "5-Archive", "archive"):
            cand = workspace / bucket / value
            if cand.is_dir():
                path = cand
                break
    if not path.is_dir():
        raise Refused("project_missing", f"no such project: {value}")
    return path.resolve()


def rel(path: Path, workspace: Path) -> str:
    try:
        return str(path.resolve().relative_to(workspace.resolve()))
    except ValueError:
        return str(path.resolve())


def draft_sha256(path: Path) -> str:
    """A draft file's sha256; for a folder (a carousel), the sha256 of its sorted `<sha256>  <relative path>` lines."""
    if path.is_file():
        return sha256_file(path)
    lines = []
    for item in sorted(p for p in path.rglob("*") if p.is_file() and not p.name.startswith(".")):
        lines.append(f"{sha256_file(item)}  {item.relative_to(path).as_posix()}\n")
    if not lines:
        raise Refused("draft_empty", f"{path} holds no files")
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def social_slug(path: Path) -> str:
    stem = path.name if path.is_dir() else path.stem
    slug = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")
    if not slug:
        raise Refused("asset_invalid", f"cannot make an asset slug from {path.name}")
    return slug


# ---------- release records ----------

RECORD_SEMANTIC_EXCLUDE = {"recorded_at", "replaces_record", "revision"}


def semantic(record: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in record.items() if key not in RECORD_SEMANTIC_EXCLUDE}


def record_chain(folder: Path, release_id: str) -> List[Path]:
    """Existing Release files for this id, oldest first: <id>.json, <id>--r002.json, ..."""
    chain = []
    first = folder / f"{release_id}.json"
    if first.is_file():
        chain.append(first)
    revisions = []
    for path in folder.glob(f"{release_id}--r*.json"):
        match = re.fullmatch(re.escape(release_id) + r"--r(\d{3})\.json", path.name)
        if match:
            revisions.append((int(match.group(1)), path))
    chain.extend(path for _, path in sorted(revisions))
    return chain


def write_release_record(folder: Path, record: Dict[str, Any]) -> Dict[str, Any]:
    """Write the immutable Release JSON; same facts = no-op; changed facts = a new revision linking the prior one."""
    chain = record_chain(folder, record["release_id"])
    if chain:
        latest = chain[-1]
        prior = json.loads(latest.read_text(encoding="utf-8"))
        if semantic(prior) == semantic(record):
            return {"path": latest, "written": False, "replaced": None}
        revision = len(chain) + 1
        path = folder / f"{record['release_id']}--r{revision:03d}.json"
        payload = {**record, "revision": revision,
                   "replaces_record": {"file": latest.name, "sha256": sha256_file(latest)}}
    else:
        path = folder / f"{record['release_id']}.json"
        payload = {**record, "revision": 1, "replaces_record": None}
    if path.exists():  # never overwrite
        raise Refused("release_immutable_conflict", f"{path.name} already exists")
    write_atomic(path, canonical(payload))
    return {"path": path, "written": True, "replaced": chain[-1].name if chain else None}


# ---------- commands ----------

def post_identity(args: argparse.Namespace) -> Dict[str, Any]:
    """platform, url, times and release_id shared by every kind of record."""
    platform = platform_name(args.platform)
    url = args.url.strip()
    if urlparse(url).scheme not in ("http", "https") or not urlparse(url).netloc:
        raise Refused("url_invalid", f"--url must be a public http(s) link: {url}")
    if contains_sensitive_text(url):
        raise Refused("url_sensitive", "the url looks like a credential or signed/private link")
    posted_at = check_time(args.posted_at, "posted_at")
    verified_at = check_time(args.verified_at, "verified_at")
    platform_id = args.platform_id or platform_id_from_url(platform, url)
    if not platform_id:
        raise Refused("platform_id_unknown", f"cannot read the post id from {url}; pass --platform-id")
    return {"platform": platform, "url": url, "posted_at": posted_at, "verified_at": verified_at,
            "platform_id": platform_id, "release_id": f"{platform}-{slug_id(platform_id)}"}


STAGES = ("tofu", "mofu", "bofu")


def plan_fields(args: argparse.Namespace, old: Dict[str, Any], platform: Optional[str] = None) -> Dict[str, Any]:
    """format / pillar / stage for the row: what was passed (format normalized to a content_types name), else the row's."""
    out: Dict[str, Any] = {}
    fmt = getattr(args, "format", None)
    if fmt:
        name = content_types.normalize(fmt, platform)
        if name not in content_types.TYPES:
            raise Refused("format_invalid", f"--format must be one of {', '.join(content_types.TYPES)}: {fmt}")
        out["format"] = name
    pillar = getattr(args, "pillar", None)
    if pillar is not None:
        pillar = re.sub(r"[^a-z0-9]+", "-", pillar.strip().lower()).strip("-")
        if not pillar:
            raise Refused("pillar_invalid", "--pillar is a short name, e.g. builders")
        out["pillar"] = pillar
    stage = getattr(args, "stage", None)
    if stage is not None:
        stage = stage.strip().lower()
        if stage not in STAGES:
            raise Refused("stage_invalid", f"--stage must be one of {', '.join(STAGES)}")
        out["stage"] = stage
    exp = getattr(args, "experiment", None)
    if exp is not None:
        exp = exp.strip().lower()
        if exp not in EXPERIMENTS:
            raise Refused("experiment_invalid", f"--experiment must be one of {', '.join(EXPERIMENTS)} (experiments.json)")
        out["experiment"] = exp
    lang = getattr(args, "language", None)
    if lang is not None:
        lang = lang.strip().lower()
        if lang not in LANGUAGES:
            raise Refused("language_invalid", f"--language must be one of {', '.join(LANGUAGES)}")
        out["language"] = lang
    for key in PLAN_FIELDS:
        if key not in out and old.get(key) is not None:
            out[key] = old[key]
    return out


def locate_row(rows: List[Dict[str, Any]], release_id: str, platform: str, url: str) -> Optional[int]:
    index = find_row(rows, release_id=release_id)
    clash = find_row(rows, platform=platform, url=url)
    if index is not None and clash is not None and clash != index:
        raise Refused("registry_conflict", f"{url} is already recorded as {rows[clash].get('release_id')}")
    index = index if index is not None else clash
    if index is not None and rows[index].get("release_id") != release_id:
        raise Refused("registry_conflict", f"{url} is already recorded as {rows[index].get('release_id')}")
    return index


def ordered_row(fields: Dict[str, Any], old: Dict[str, Any]) -> Dict[str, Any]:
    row = {key: fields[key] for key in ROW_FIELDS if key in fields}
    row.update({key: value for key, value in old.items() if key not in ROW_FIELDS})
    return row


def cmd_record(args: argparse.Namespace) -> int:
    if args.unmatched:
        return record_unmatched(args)
    if not args.project:
        raise Refused("project_missing", "name the VID project (or pass --unmatched for a post that matches nothing yet)")
    if bool(args.master) == bool(args.draft):
        raise Refused("source_invalid", "pass exactly one of --master (a video master) or --draft (a publish/social/ piece)")
    if args.posted_by not in POSTED_BY:
        raise Refused("posted_by_invalid", f"--posted-by must be one of {', '.join(POSTED_BY)}")
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else None
    project = resolve_project(args.project, workspace or _default_workspace())
    workspace = workspace or find_workspace(project) or _default_workspace()
    if args.master:
        if args.kind:
            raise Refused("kind_invalid", "--kind is for social pieces (--draft); a master's form is long or short")
        master = Path(args.master).expanduser()
        master = (master if master.is_absolute() else project / master).resolve()
        match = MASTER_RE.match(master.name)
        if master.parent != project / "exports/master" or not match:
            raise Refused("master_not_promoted",
                          "--master must be <VID>/exports/master/<scene-id>--publish-master--<aspect>--rNNN.mp4 (run promote_master.py)")
        if not master.is_file():
            raise Refused("master_missing", f"no such master: {master}")
        asset = args.asset or match.group("scene")
        if asset != match.group("scene"):
            raise Refused("asset_mismatch", f"--asset {asset} does not match the master's scene-id {match.group('scene')}")
        verify_path = master.with_suffix(".verify.json")
        if not verify_path.is_file():
            raise Refused("verify_missing", f"no {verify_path.name} beside the master (run promote_master.py)")
        verify = json.loads(verify_path.read_text(encoding="utf-8"))
        expected = verify.get("sha256")
        # a master whose verify.json carries a loop block (verify_short_render.py --loop) is in the loop-shorts arm
        auto_experiment = "loop-shorts" if verify.get("loop") else None
        actual = sha256_file(master)
        if actual != expected:
            raise Refused("master_hash_mismatch", f"{master.name} sha256 {actual[:12]} does not match verify.json {str(expected)[:12]}")
        source = master
    else:
        auto_experiment = None
        if args.form:
            raise Refused("form_invalid", "a social piece's form is its --kind; --form is for video masters")
        if not args.kind:
            raise Refused("kind_missing", f"--draft needs --kind ({' | '.join(SOCIAL_KINDS)})")
        draft = Path(args.draft).expanduser()
        draft = (draft if draft.is_absolute() else project / draft).resolve()
        social_root = (project / "publish/social").resolve()
        if social_root not in draft.parents:
            raise Refused("draft_not_social", "--draft must be a file or folder under <VID>/publish/social/ (social-derivatives)")
        if not draft.exists():
            raise Refused("draft_missing", f"no such draft: {draft}")
        asset = args.asset or f"{social_slug(draft)}--{args.kind}"
        if not SOCIAL_ASSET_RE.match(asset) or not asset.endswith(f"--{args.kind}"):
            raise Refused("asset_invalid", f"a social asset is <slug>--<kind> with kind {args.kind}: {asset}")
        actual = draft_sha256(draft)
        source = draft
    status = args.status
    ident = post_identity(args)
    platform, url, release_id = ident["platform"], ident["url"], ident["release_id"]
    args.account = normalize_account(platform, args.account)

    reg_path = registry_path(args, workspace)
    registry = load_registry(reg_path)
    rows = registry["rows"]
    index = locate_row(rows, release_id, platform, url)

    record: Dict[str, Any] = {"schema_version": 1, "release_id": release_id, "project_id": project.name, "asset": asset}
    if args.master:
        record.update({"master_file": source.name, "master_sha256": actual, "platform": platform,
                       "platform_video_id": ident["platform_id"]})
    else:
        record.update({"kind": args.kind, "draft_path": rel(source, project), "draft_sha256": actual, "platform": platform,
                       "platform_post_id": ident["platform_id"]})
    record.update({"account": args.account, "url": url, "posted_at": ident["posted_at"], "posted_by": args.posted_by,
                   "replaces_release_id": args.replaces, "immutable": True, "recorded_at": now_utc_z()})
    written = write_release_record(project / "exports/master/releases", record)

    old = rows[index] if index is not None else {}
    siblings_changed: List[Dict[str, Any]] = []
    source_rel = rel(source, workspace)
    if args.master:
        siblings = [r for i, r in enumerate(rows) if r.get("master") == source_rel and i != index]
        if args.form and args.form not in FORMS:
            raise Refused("form_invalid", f"a master's form is long or short, not {args.form}; a caption posted about the video "
                                          "is recorded with --draft, or --unmatched --vid")
        if args.form:
            form = args.form
            for i, other in enumerate(rows):  # an override applies to the master, so every row for it agrees
                if other.get("master") == source_rel and i != index and other.get("form") != form:
                    rows[i] = with_form(other, form)
                    siblings_changed.append({"release_id": other.get("release_id"), "form": form, "was": other.get("form")})
        else:
            prior = old.get("form") if old.get("form") in FORMS else None
            form = prior or master_form(siblings, source)
    else:
        form = args.kind
    previous_status = old.get("status")
    if not status:  # keep a matched row's status; a new row, or one that was unmatched, is live
        status = previous_status if previous_status in VERIFY_STATUSES else "live"
    fields = {
        "release_id": release_id, "vid": project.name, "asset": asset, "form": form,
        "master": source_rel if args.master else None, "sha256": actual,
        "platform": platform, "account": args.account, "url": url, "posted_at": ident["posted_at"],
        "posted_by": args.posted_by,
        "verified_at": ident["verified_at"] if ident["verified_at"] is not None else old.get("verified_at"),
        "status": status, "release_record": rel(written["path"], workspace),
        "note": args.note if args.note is not None else old.get("note"),
    }
    if args.draft:
        fields["draft"] = source_rel
    fields.update(plan_fields(args, old, platform))
    if auto_experiment and "experiment" not in fields:
        fields["experiment"] = auto_experiment
    if "language" not in fields:
        fields["language"] = language_for_asset(asset)
    if args.master and fields["language"] != language_for_asset(asset):
        raise Refused("language_mismatch", f"--language {fields['language']} but the master's scene-id {asset} says "
                                           f"{language_for_asset(asset)} (Hinglish masters carry a -hinglish scene-id)")
    row = ordered_row(fields, old)
    changed = row != old or bool(siblings_changed)
    if changed:
        if index is None:
            rows.append(row)
        else:
            rows[index] = row
        save_registry(reg_path, registry)
        if row != old:
            append_history(reg_path, "record", release_id=release_id, vid=project.name, platform=platform,
                           change="added" if index is None else ("matched" if previous_status == "unmatched" else "updated"),
                           row=row, release_record_written=written["written"])
            if old and previous_status != status:
                append_history(reg_path, "status", release_id=release_id, vid=project.name, platform=platform,
                               status=status, previous_status=previous_status, note=args.note)
        for sibling in siblings_changed:
            append_history(reg_path, "form", release_id=sibling["release_id"], vid=project.name, form=sibling["form"],
                           previous_form=sibling["was"], because=f"record {release_id} --form {form}")
    emit({"ok": True, "release_id": release_id, "registry": str(reg_path), "form": form, "status": status,
          "row": "added" if index is None else ("updated" if row != old else ("siblings_updated" if changed else "unchanged")),
          "release_record": str(written["path"]), "record_written": written["written"],
          "replaces_record": written["replaced"]})
    return 0


def record_unmatched(args: argparse.Namespace) -> int:
    """A live post found on a platform that no master or draft is tied to yet. Nothing is guessed: no master, no asset."""
    if args.project or args.master or args.draft or args.kind or args.asset:
        raise Refused("unmatched_has_source", "an unmatched post names no project, master, draft, kind or asset; "
                                              "when you know them, record it normally (same url) instead")
    posted_by = args.posted_by or "unknown"
    if posted_by not in UNMATCHED_POSTED_BY:
        raise Refused("posted_by_invalid", f"--posted-by must be one of {', '.join(UNMATCHED_POSTED_BY)}")
    if not args.note:
        raise Refused("note_missing", "--note must say what the live post shows (caption start, length, where it was seen)")
    if args.status not in (None, "unmatched"):
        raise Refused("status_invalid", "an unmatched post's status is unmatched")
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    vid = resolve_project(args.vid, workspace).name if args.vid else None
    ident = post_identity(args)
    args.account = normalize_account(ident["platform"], args.account)
    reg_path = registry_path(args, workspace)
    registry = load_registry(reg_path)
    rows = registry["rows"]
    index = locate_row(rows, ident["release_id"], ident["platform"], ident["url"])
    old = rows[index] if index is not None else {}
    if old and old.get("status") != "unmatched":
        raise Refused("already_recorded", f"{ident['url']} is already recorded as {old.get('release_id')} ({old.get('status')})")
    fields = {
        "release_id": ident["release_id"], "vid": vid or old.get("vid"), "asset": None,
        "form": args.form or old.get("form"), "master": None, "sha256": None, "platform": ident["platform"],
        "account": args.account, "url": ident["url"], "posted_at": ident["posted_at"], "posted_by": posted_by,
        "verified_at": ident["verified_at"] or now_utc_z(), "status": "unmatched", "release_record": None,
        "note": args.note,
    }
    fields.update(plan_fields(args, old, ident["platform"]))
    row = ordered_row(fields, old)
    if row != old:
        if index is None:
            rows.append(row)
        else:
            rows[index] = row
        save_registry(reg_path, registry)
        append_history(reg_path, "record", release_id=row["release_id"], vid=row["vid"], platform=row["platform"],
                       change="unmatched" if index is None else "updated", row=row)
    emit({"ok": True, "release_id": row["release_id"], "registry": str(reg_path), "status": "unmatched",
          "row": "added" if index is None else ("updated" if row != old else "unchanged")})
    return 0


def cmd_match(args: argparse.Namespace) -> int:
    """An unmatched (or scheduled, untied) row gets its video and piece. Used by match_posts.py --apply only when the
    evidence is certain; the evidence is kept on the row and in history. A piece with a promoted master or a draft file
    is recorded with `record` instead, so its hash and Release JSON are written."""
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    registry = load_registry(reg_path)
    index = find_row(registry["rows"], release_id=args.release_id)
    if index is None:
        raise Refused("row_missing", f"no row {args.release_id}")
    row = registry["rows"][index]
    if row.get("master") or row.get("draft") or (row.get("asset") and row.get("status") != "unmatched"):
        raise Refused("already_tied", f"{args.release_id} is already tied to {row.get('master') or row.get('draft') or row.get('asset')}")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*(--[a-z-]+)?", args.asset):
        raise Refused("asset_invalid", f"asset must be a lowercase piece slug: {args.asset}")
    if not args.evidence.strip():
        raise Refused("evidence_missing", "--evidence must say why this post is that piece")
    vid = None if args.vid == "personal" else resolve_project(args.vid, workspace).name   # personal: not channel content
    asset = "personal-post" if args.vid == "personal" else args.asset   # the catalog keys personal posts on this asset
    before = dict(row)
    row["vid"], row["asset"] = vid, asset
    if args.form:
        row["form"] = args.form
    if row.get("status") == "unmatched":
        row["status"] = "live"
    row["note"] = f"{row['note']} | matched {now_utc_z()}: {args.evidence}" if row.get("note") else f"matched: {args.evidence}"
    registry["rows"][index] = ordered_row(row, before)
    save_registry(reg_path, registry)
    append_history(reg_path, "match", release_id=row["release_id"], vid=vid, platform=row["platform"], asset=asset,
                   previous_status=before.get("status"), status=row["status"], evidence=args.evidence)
    emit({"ok": True, "release_id": row["release_id"], "vid": vid, "asset": asset, "status": row["status"]})
    return 0


BACKFILL_SUFFIX = "--backfill"


def backfill_record_for(row: Dict[str, Any], original_recorded_at: Optional[str],
                        previous_record: Optional[str]) -> Dict[str, Any]:
    """A Release record rebuilt only from facts already on the registry row; anything not on the row stays null."""
    platform = row.get("platform")
    platform_id = platform_id_from_url(platform, row.get("url") or "") if platform and row.get("url") else None
    master, draft = row.get("master"), row.get("draft")
    record: Dict[str, Any] = {"schema_version": 1, "release_id": row["release_id"], "project_id": row.get("vid"),
                              "asset": row.get("asset"), "platform": platform}
    if master:
        record.update({"master_file": Path(master).name, "master_sha256": row.get("sha256"), "platform_video_id": platform_id})
    elif draft:
        record.update({"kind": row.get("form"), "draft_path": draft, "draft_sha256": row.get("sha256"),
                       "platform_post_id": platform_id})
    else:  # tied by `match` to a piece that has no promoted master or draft file
        record.update({"master_file": None, "master_sha256": None, "platform_post_id": platform_id})
    record.update({"account": row.get("account"), "url": row.get("url"), "posted_at": row.get("posted_at"),
                   "posted_by": row.get("posted_by"), "replaces_release_id": None, "immutable": True,
                   "recorded_at": now_utc_z(), "backfilled": True})
    unknown = sorted(k for k, v in record.items() if v is None and k != "replaces_release_id")
    record["backfill"] = {"from": "releases.yaml row (the original Release JSON is not on this machine)",
                          "previous_release_record": previous_record, "original_recorded_at": original_recorded_at,
                          "unknown": unknown}
    return record


def cmd_backfill_records(args: argparse.Namespace) -> int:
    """Rebuild a Release record for live rows whose Release JSON is missing (exports/ is git-ignored, so a machine move
    loses them) or that were tied by `match` and never had one. Writes <id>--backfill.json beside where the original
    would be, never <id>.json, so a recovered original (the SSD archive's releases.json) can be restored without
    overwriting anything. Points the row at it and logs one `backfill-record` event. Idempotent."""
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    registry = load_registry(reg_path)
    rows = registry["rows"]
    wanted = set(args.release_id or [])
    first_written: Dict[str, str] = {}
    for event in load_history(reg_path):
        if event.get("event") == "record" and event.get("release_record_written") and event.get("release_id"):
            first_written.setdefault(event["release_id"], event.get("at"))
    try:
        from tools.workspace.moved_paths import current
    except ImportError:  # clean public export without private archive move history
        def current(path: str | Path, root: Path) -> Path:
            p = Path(path)
            return p if p.is_absolute() else root / p
    results, changed = [], False
    for index, row in enumerate(rows):
        rid = row.get("release_id")
        if wanted and rid not in wanted:
            continue
        if row.get("status") != "live":
            continue
        existing = row.get("release_record")
        if existing and current(workspace / existing, workspace.parent).is_file():
            continue
        if not row.get("vid"):
            results.append({"release_id": rid, "result": "skipped", "reason": "row names no project (vid is null)"})
            continue
        if not row.get("posted_at") or not row.get("url"):
            results.append({"release_id": rid, "result": "skipped", "reason": "row has no posted_at or url"})
            continue
        try:
            project = resolve_project(row["vid"], workspace)
        except Refused as exc:
            results.append({"release_id": rid, "result": "skipped", "reason": str(exc)})
            continue
        path = project / "exports/master/releases" / f"{rid}{BACKFILL_SUFFIX}.json"
        written = False
        if not path.exists():
            record = backfill_record_for(row, first_written.get(rid), existing)
            if not args.dry_run:
                write_atomic(path, canonical(record))
            written = True
        new_rel = rel(path, workspace)
        if not args.dry_run and row.get("release_record") != new_rel:
            before = dict(row)
            row["release_record"] = new_rel
            rows[index] = ordered_row(row, before)
            append_history(reg_path, "backfill-record", release_id=rid, vid=row.get("vid"), platform=row.get("platform"),
                           release_record=new_rel, previous_release_record=existing, written=written,
                           note="Release record rebuilt from the registry row; unknown fields are null")
            changed = True
        results.append({"release_id": rid, "result": "would write" if args.dry_run else ("written" if written else "linked"),
                        "release_record": new_rel, "previous_release_record": existing})
    if changed:
        save_registry(reg_path, registry)
    tally: Dict[str, int] = {}
    for item in results:
        tally[item["result"]] = tally.get(item["result"], 0) + 1
    emit({"ok": True, "dry_run": bool(args.dry_run), "counts": tally, "results": results})
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    registry = load_registry(reg_path)
    if not (args.release_id or args.url):
        raise Refused("row_selector_missing", "pass --release-id or --url")
    index = find_row(registry["rows"], release_id=args.release_id, url=args.url)
    if index is None:
        raise Refused("row_missing", f"no row for {args.release_id or args.url}; run record first")
    row = registry["rows"][index]
    previous_status = row.get("status")
    untied = not (row.get("master") or row.get("draft") or row.get("asset"))
    if (previous_status == "unmatched" or (previous_status == "scheduled" and untied)) and args.status in (None, "live"):
        status = "unmatched"  # live, still not tied to a master or draft
    else:
        status = args.status or "live"
    if status not in STATUSES:
        raise Refused("status_invalid", f"--status must be one of {', '.join(VERIFY_STATUSES)}")
    if status in ("broken", "deleted", "scheduled") and not args.note:
        raise Refused("evidence_missing", f"--status {status} needs --note with what the link showed and where")
    if status == "scheduled":
        when = check_time(getattr(args, "scheduled_for", None), "scheduled_for")
        if not when:
            raise Refused("scheduled_for_missing", "--status scheduled needs --scheduled-for <ISO time with zone> from the platform")
        row["scheduled_for"] = when
    elif previous_status == "scheduled":
        row.pop("scheduled_for", None)
    row["verified_at"] = check_time(args.verified_at, "verified_at") or now_utc_z()
    row["status"] = status
    if args.note is not None:  # append: the row's note holds the record's evidence and must survive verification
        row["note"] = f"{row['note']} | verify {row['verified_at']}: {args.note}" if row.get("note") else args.note
    save_registry(reg_path, registry)
    common = {"release_id": row.get("release_id"), "vid": row.get("vid"), "platform": row.get("platform")}
    append_history(reg_path, "verify", **common, status=status, verified_at=row["verified_at"], note=args.note)
    if previous_status != status:
        append_history(reg_path, "status", **common, status=status, previous_status=previous_status, note=args.note)
    emit({"ok": True, "release_id": row.get("release_id"), "status": status, "previous_status": previous_status,
          "verified_at": row["verified_at"]})
    return 0


def cmd_metrics(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    rows = load_registry(reg_path)["rows"]
    if not (args.release_id or args.url):
        raise Refused("row_selector_missing", "pass --release-id or --url")
    index = find_row(rows, release_id=args.release_id, url=args.url)
    if index is None:
        raise Refused("row_missing", f"no row for {args.release_id or args.url}; run record first")
    counts = {name: getattr(args, name) for name in COUNT_FIELDS}
    try:
        extra = json.loads(args.extra) if args.extra else {}
    except ValueError as exc:
        raise Refused("metrics_invalid", f"--extra is not JSON: {exc}")
    event = record_metrics(reg_path, rows[index], counts, extra, args.source, args.measured_at)
    emit({"ok": True, **event})
    return 0


def record_metrics(reg_path: Path, row: Dict[str, Any], counts: Dict[str, Any], extra: Dict[str, Any], source: str,
                   measured_at: Optional[str], provenance: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not isinstance(extra, dict):
        raise Refused("metrics_invalid", "extra must be an object")
    numbers = [v for v in list(counts.values()) + list(extra.values()) if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not numbers:
        raise Refused("metrics_invalid", "pass at least one count (views, likes, comments, shares or --extra)")
    if any(v < 0 for v in numbers):
        raise Refused("metrics_invalid", "counts cannot be negative")
    fields = {k: v for k, v in counts.items() if v is not None}
    if extra:
        fields["extra"] = extra
    if provenance:
        fields["provenance"] = provenance
    return append_history(reg_path, "metrics", release_id=row.get("release_id"), vid=row.get("vid"),
                          platform=row.get("platform"), **fields, source=source,
                          measured_at=check_time(measured_at, "measured_at") or now_utc_z())


def cmd_followers(args: argparse.Namespace) -> int:
    """One account's follower (or subscriber) count on one day, so Studio's Analytics can draw growth. Read from the
    platform (treg, browser profile); never estimated."""
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    if args.count < 0:
        raise Refused("followers_invalid", "--count cannot be negative")
    event = append_history(reg_path, "followers", platform=platform_name(args.platform),
                           account=normalize_account(platform_name(args.platform), args.account), count=args.count,
                           source=args.source, measured_at=check_time(args.measured_at, "measured_at") or now_utc_z())
    emit({"ok": True, **event})
    return 0


def cmd_metrics_import(args: argparse.Namespace) -> int:
    """Record a publish-video pull_post_metrics.py snapshot: one `treg` metrics event per post, with its provenance."""
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    rows = load_registry(reg_path)["rows"]
    snapshot = json.loads(Path(args.snapshot).expanduser().read_text(encoding="utf-8"))
    recorded, missing = [], []
    for item in snapshot.get("results") or []:
        index = find_row(rows, release_id=item.get("release_id"), url=None)
        if index is None:
            missing.append(item.get("release_id"))
            continue
        metrics = dict(item.get("metrics") or {})
        metrics.pop("retention", None)  # curves live in checkpoints, not in the bank's event log
        counts = {k: metrics.pop(k, None) for k in COUNT_FIELDS}
        source = item.get("source") or {}
        provenance = {k: source.get(k) for k in ("endpoint", "call_id", "cost_usd")}
        if item.get("analytics_source"):
            provenance["analytics_endpoint"] = item["analytics_source"].get("endpoint")
        # Direct API providers (youtube-api, instagram-api, etc.) are recorded as "api".
        record_metrics(reg_path, rows[index], counts, metrics, "api" if str(source.get("provider") or "").endswith("-api") else "treg",
                       source.get("retrieved_at") or snapshot.get("retrieved_at"), provenance)
        recorded.append(item.get("release_id"))
    emit({"ok": True, "recorded": recorded, "not_in_registry": missing,
          "skipped_in_pull": [s.get("release_id") for s in snapshot.get("skipped") or []]})
    return 0


def cmd_history_backfill(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    rows = load_registry(reg_path)["rows"]
    seen = {event.get("release_id") for event in load_history(reg_path)}
    added = []
    for row in rows:
        if row.get("release_id") in seen:
            continue
        append_history(reg_path, "backfill", release_id=row.get("release_id"), vid=row.get("vid"),
                       platform=row.get("platform"), row=row, by="agent",
                       note="row existed before history.jsonl (2026-10-17); snapshot of the row as it stood")
        added.append(row.get("release_id"))
    emit({"ok": True, "history": str(history_path(reg_path)), "backfilled": len(added), "release_ids": added})
    return 0


def cmd_normalize_accounts(args: argparse.Namespace) -> int:
    """One-off and idempotent: normalize '@handle' for 'handle' on @-handle platforms."""
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    registry = load_registry(reg_path)
    changes = []
    for i, row in enumerate(registry["rows"]):
        fixed = normalize_account(row.get("platform"), row.get("account"))
        if fixed != row.get("account"):
            changes.append({"release_id": row.get("release_id"), "account": fixed, "was": row.get("account")})
            if not args.dry_run:
                registry["rows"][i] = {**row, "account": fixed}
    if changes and not args.dry_run:
        save_registry(reg_path, registry)
        for c in changes:
            append_history(reg_path, "account", release_id=c["release_id"], account=c["account"], previous_account=c["was"],
                           because="normalize-accounts: @handles")
    emit({"ok": True, "changed": len(changes), "dry_run": bool(args.dry_run), "changes": changes[:5]})
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    rows = load_registry(reg_path)["rows"]
    if args.vid:
        rows = [row for row in rows if row.get("vid") == args.vid]
    if args.platform:
        rows = [row for row in rows if row.get("platform") == platform_name(args.platform)]
    plan = plan_archive(load_registry(reg_path)["rows"], workspace)
    for row in rows:
        entry = plan.get(row.get("master") or "")
        row["form"] = entry["form"] if entry else row.get("form")
        row["archive"] = f"{entry['folder']}/{entry['base']}.mp4" if entry else None
    if args.json:
        emit({"ok": True, "registry": str(reg_path), "count": len(rows), "rows": rows})
        return 0
    columns = ("vid", "asset", "form", "platform", "account", "status", "verified_at", "url", "archive")
    table = [[str(row.get(column) or "-") for column in columns] for row in rows]
    widths = [max([len(column)] + [len(line[i]) for line in table]) for i, column in enumerate(columns)]
    print("  ".join(column.ljust(widths[i]) for i, column in enumerate(columns)))
    for line in table:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)))
    print(f"{len(rows)} release(s) in {reg_path}")
    return 0


# ---------- archive layout (SSD) ----------
# Sid 2026-10-16: Published/long-form/<date>--<topic>/ and Published/short-form/<date>--<topic>[--<short-slug>]/,
# one folder per published item, the date (earliest post, Los Angeles) in every name. Only released masters go.

def volume_root(path: Path) -> Optional[Path]:
    parts = path.parts
    if len(parts) >= 3 and parts[0] == "/" and parts[1] == "Volumes":
        return Path("/Volumes") / parts[2]
    return None


def topic_of(vid: str) -> str:
    return re.sub(r"^VID-\d{4}-\d{2}-", "", vid)


def local_date(posted_at: str) -> str:
    return parse_utc(posted_at, error=TimeInvalid).astimezone(LOCAL_TZ).date().isoformat()


def read_verify(master: Path) -> Dict[str, Any]:
    path = master.with_suffix(".verify.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def compute_form(scene: str, aspect: str, duration: Optional[float]) -> str:
    """long = the full video: 16x9, longer than 180 s, or the project's main scene; everything else is a Short."""
    if aspect == "16x9" or (duration or 0) > LONG_MIN_SECONDS:
        return "long"
    if any(scene == name or scene.startswith(name + "-") for name in MAIN_SCENES):
        return "long"
    return "short"


def master_form(rows: List[Dict[str, Any]], master: Path) -> str:
    """The form stored on the master's rows (an override or a backfill), else computed."""
    # A master file is always a long or a short video; a row whose form says text-post (a caption posted with the
    # video, 2026-10-18) must not decide where the master is archived.
    stored = {row.get("form") for row in rows if row.get("form") in FORM_DIRS}
    if len(stored) > 1:
        raise Refused("form_conflict", f"rows for {master.name} disagree on form: {sorted(stored)}")
    if stored:
        return stored.pop()
    match = MASTER_RE.match(master.name)
    if not match:
        raise Refused("master_not_promoted", f"not a promoted master name: {master.name}")
    duration = (read_verify(master).get("format") or {}).get("duration_s") if master.is_file() else None
    manifest = master.parent.parent.parent / "content-manifest.yaml"   # <VID>/exports/master/<file>
    if match.group("aspect") == "9x16" and (duration or 0) <= LONG_MIN_SECONDS and manifest.is_file() \
            and re.search(r"^format:\s*['\"]?youtube-short", manifest.read_text(encoding="utf-8"), re.MULTILINE) \
            and not any(MASTER_RE.match(p.name) and MASTER_RE.match(p.name).group("aspect") == "16x9" for p in master.parent.glob("*.mp4")):
        return "short"   # a Short project's main scene (explainer) is the Short itself, unless a 16:9 long master sits beside it
    return compute_form(match.group("scene"), match.group("aspect"), duration)


def with_form(row: Dict[str, Any], form: str) -> Dict[str, Any]:
    """The row with `form` placed right after `asset` (ROW_FIELDS order)."""
    out: Dict[str, Any] = {}
    for key, value in row.items():
        if key == "form":
            continue
        out[key] = value
        if key == "asset":
            out["form"] = form
    if "form" not in out:
        out["form"] = form
    return out


def plan_archive(rows: List[Dict[str, Any]], workspace: Path) -> Dict[str, Dict[str, Any]]:
    """Archive placement for every master that has at least one row, keyed by the row's `master` path."""
    by_master: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        if row.get("master"):
            by_master.setdefault(row["master"], []).append(row)
    entries: Dict[str, Dict[str, Any]] = {}
    for key, master_rows in by_master.items():
        master = (workspace / key).resolve()
        match = MASTER_RE.match(master.name)
        if not match:
            raise Refused("master_not_promoted", f"registry row master is not a promoted master: {key}")
        dates = [local_date(row["posted_at"]) for row in master_rows if row.get("posted_at")]
        if not dates:
            raise Refused("posted_at_missing", f"no posted_at on any row for {key}")
        entries[key] = {"key": key, "master": master, "vid": master_rows[0].get("vid") or master.parents[2].name,
                        "scene": match.group("scene"), "aspect": match.group("aspect"), "rev": match.group("rev"),
                        "form": master_form(master_rows, master), "date": min(dates), "rows": master_rows}
    by_vid: Dict[str, List[Dict[str, Any]]] = {}
    for entry in entries.values():
        by_vid.setdefault(entry["vid"], []).append(entry)
    for vid, group in by_vid.items():
        has_long = any(entry["form"] == "long" for entry in group)
        short_scenes = {entry["scene"] for entry in group if entry["form"] == "short"}
        folders: Dict[str, List[Dict[str, Any]]] = {}
        for entry in group:
            slug = None
            if entry["form"] == "short":
                standalone = not has_long and len(short_scenes) == 1
                slug = None if entry["scene"] in GENERIC_SHORT_SCENES or standalone else entry["scene"]
            entry["slug"] = slug
            folders.setdefault(f"{entry['form']}|{slug or ''}", []).append(entry)
        for members in folders.values():
            scenes = sorted({entry["scene"] for entry in members}, key=len)
            stem = scenes[0] if all(s == scenes[0] or s.startswith(scenes[0] + "-") for s in scenes) else None
            for entry in members:
                if stem:
                    entry["variant"] = entry["scene"][len(stem) + 1:] or None
                else:
                    entry["variant"] = entry["scene"] if len(scenes) > 1 else None
            if any(entry["variant"] == "music" for entry in members):
                for entry in members:
                    entry["variant"] = entry["variant"] or "clean"
            seen: Dict[tuple, int] = {}
            for entry in members:
                seen[(entry["aspect"], entry["variant"])] = seen.get((entry["aspect"], entry["variant"]), 0) + 1
            for entry in members:  # two released revisions of one scene + aspect: tell them apart by revision
                if seen[(entry["aspect"], entry["variant"])] > 1:
                    entry["variant"] = f"{entry['variant']}-r{entry['rev']}" if entry["variant"] else f"r{entry['rev']}"
            folder_date = min(entry["date"] for entry in members)
            topic = topic_of(vid)
            for entry in members:
                slug = f"--{entry['slug']}" if entry["slug"] else ""
                variant = f"--{entry['variant']}" if entry["variant"] else ""
                entry["folder"] = f"{FORM_DIRS[entry['form']]}/{folder_date}--{topic}{slug}"
                entry["base"] = f"{entry['date']}--{topic}{slug}--{entry['aspect']}{variant}"
    return entries


def master_files(entry: Dict[str, Any]) -> List[tuple]:
    """(source, archive name) for the master and its attachments (same scene-id and revision, same or no aspect)."""
    master: Path = entry["master"]
    files = [(master, f"{entry['base']}.mp4")]
    for path in sorted(master.parent.iterdir()):
        match = ATTACH_RE.match(path.name)
        if not match or not path.is_file():
            continue
        if match.group("scene") != entry["scene"] or match.group("rev") != entry["rev"]:
            continue
        if match.group("aspect") not in (None, entry["aspect"]):
            continue
        lang = f"--{match.group('lang')}" if match.group("lang") else ""
        files.append((path, f"{entry['base']}--{match.group('kind')}{lang}.{match.group('ext')}"))
    return files


def folder_releases(folder: str, members: List[Dict[str, Any]], workspace: Path,
                    names: Dict[str, List[tuple]]) -> bytes:
    masters = []
    for entry in members:
        releases = []
        for row in entry["rows"]:
            records = []
            for path in record_chain(entry["master"].parent / "releases", row.get("release_id") or ""):
                records.append({"path": rel(path, workspace), "sha256": sha256_file(path),
                                "content": json.loads(path.read_text(encoding="utf-8"))})
            releases.append({"row": row, "release_records": records})
        masters.append({"file": f"{entry['base']}.mp4", "source": entry["key"], "sha256": entry["rows"][0].get("sha256"),
                        "form": entry["form"], "date": entry["date"], "scene_id": entry["scene"],
                        "aspect": entry["aspect"], "revision": f"r{entry['rev']}",
                        "attachments": [{"file": name, "source": rel(src, workspace)}
                                        for src, name in names[entry["key"]][1:]],
                        "verify": read_verify(entry["master"]), "releases": releases})
    return canonical({"schema_version": 1, "layout": BACKUP_LAYOUT, "folder": folder, "vid": members[0]["vid"],
                      "masters": masters})


def drop_appledouble(path: Path) -> None:
    """exFAT keeps macOS extended attributes in ._<name> files; remove the ones our writes create."""
    side = path.parent / f"._{path.name}"
    if side.is_file():
        side.unlink()


def copy_verified(src: Path, dst: Path, sha: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.partial")
    shutil.copyfile(src, tmp)
    try:
        shutil.copystat(src, tmp)
    except OSError:
        pass  # exFAT and similar may refuse some metadata; the bytes are what matter
    if sha256_file(tmp) != sha:
        tmp.unlink()
        drop_appledouble(tmp)
        raise Refused("backup_hash_mismatch", f"copy of {src.name} did not match its sha256")
    os.replace(tmp, dst)
    drop_appledouble(tmp)
    drop_appledouble(dst)


def backup_folder(folder: str, members: List[Dict[str, Any]], dest_root: Path, workspace: Path,
                  rehash: bool) -> Dict[str, Any]:
    target = dest_root / folder
    receipt_path = target / BACKUP_RECEIPT
    receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.is_file() else {}
    known = receipt.get("files") or {}
    names = {entry["key"]: master_files(entry) for entry in members}
    files: Dict[str, Dict[str, Any]] = {}
    copied, unchanged, replaced = [], [], []
    stamp = now_utc_z().replace(":", "")
    for entry in members:
        for src, name in names[entry["key"]]:
            if not src.is_file():
                raise Refused("master_missing", f"no such file: {src}")
            dst = target / name
            source = rel(src, workspace)
            stat = src.stat()
            old = known.get(name) or {}
            fast_same = (not rehash and dst.is_file() and old.get("source") == source and old.get("size") == stat.st_size
                         and old.get("mtime") == int(stat.st_mtime) and dst.stat().st_size == stat.st_size)
            if fast_same:
                files[name] = old
                unchanged.append(name)
                continue
            sha = sha256_file(src)
            if src == entry["master"] and entry["rows"][0].get("sha256") not in (None, sha):
                raise Refused("master_hash_mismatch", f"{src.name} no longer matches the sha256 in releases.yaml")
            if dst.is_file() and dst.stat().st_size == stat.st_size and sha256_file(dst) == sha:
                unchanged.append(name)
            else:
                if dst.is_file():  # different bytes on the drive: keep them aside, never silently lose a copy
                    aside = target / ".replaced" / stamp / name
                    aside.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(dst, aside)
                    drop_appledouble(aside)
                    replaced.append(name)
                copy_verified(src, dst, sha)
                copied.append(name)
            files[name] = {"source": source, "sha256": sha, "size": stat.st_size, "mtime": int(stat.st_mtime)}
    summary = folder_releases(folder, members, workspace, names)
    summary_path = target / RELEASES_SUMMARY
    summary_written = not (summary_path.is_file() and summary_path.read_bytes() == summary)
    if summary_written:  # generated from releases.yaml and the Release JSONs; rewritten when they change
        write_atomic(summary_path, summary)
        drop_appledouble(summary_path)
    if files != known or receipt.get("layout") != BACKUP_LAYOUT:
        write_atomic(receipt_path, canonical({"schema_version": 1, "layout": BACKUP_LAYOUT, "folder": folder,
                                              "vid": members[0]["vid"], "updated_at": now_utc_z(), "files": files}))
        drop_appledouble(receipt_path)
    for path in (target, target.parent, dest_root, target / ".replaced", target / ".replaced" / stamp):
        drop_appledouble(path)
    planned = set(files) | {RELEASES_SUMMARY, BACKUP_RECEIPT}
    extra = sorted(p.name for p in target.iterdir() if p.is_file() and p.name not in planned
                   and not p.name.startswith("._"))
    return {"folder": folder, "dest": str(target), "copied": copied, "unchanged": len(unchanged),
            "replaced_aside": replaced, "releases_json_written": summary_written, "untracked_files": extra}


def cmd_backup(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    dest_root = Path(args.dest).expanduser() if args.dest else DEFAULT_BACKUP_ROOT
    volume = volume_root(dest_root)
    if volume is not None and not volume.is_dir():
        emit({"ok": True, "skipped": True, "reason": "volume_not_mounted", "volume": str(volume),
              "message": f"{volume} is not mounted; plug in the SSD and run backup again. Nothing was copied."})
        return 0
    plan = plan_archive(load_registry(registry_path(args, workspace))["rows"], workspace)
    released_vids = sorted({entry["vid"] for entry in plan.values()})
    if args.all:
        vids = released_vids
    else:
        if not args.projects:
            raise Refused("project_missing", "name one or more projects, or pass --all")
        vids = [resolve_project(value, workspace).name for value in args.projects]
    projects = []
    copied = 0
    for vid in vids:
        members = [entry for entry in plan.values() if entry["vid"] == vid]
        if not members:
            projects.append({"vid": vid, "skipped": True, "reason": "no releases in releases.yaml; nothing to archive"})
            continue
        folders: Dict[str, List[Dict[str, Any]]] = {}
        for entry in sorted(members, key=lambda e: (e["folder"], e["base"])):
            folders.setdefault(entry["folder"], []).append(entry)
        results = [backup_folder(folder, group, dest_root, workspace, args.rehash) for folder, group in folders.items()]
        copied += sum(len(r["copied"]) for r in results)
        master_dir = resolve_project(vid, workspace) / "exports/master"
        released = {entry["master"].name for entry in members}
        unreleased = sorted(p.name for p in master_dir.glob("*--publish-master--*.mp4")
                            if MASTER_RE.match(p.name) and p.name not in released) if master_dir.is_dir() else []
        projects.append({"vid": vid, "folders": results, "unreleased_skipped": unreleased})
    emit({"ok": True, "dest": str(dest_root), "layout": BACKUP_LAYOUT, "projects": projects, "copied": copied})
    return 0


def cmd_classify(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    registry = load_registry(reg_path)
    plan = plan_archive(registry["rows"], workspace)
    changed = []
    for i, row in enumerate(registry["rows"]):
        if args.vid and row.get("vid") != args.vid:
            continue
        if not row.get("master"):  # social pieces and unmatched posts have no master; their form is their kind
            continue
        form = plan[row["master"]]["form"]
        if row.get("form") != form:
            registry["rows"][i] = with_form(row, form)
            changed.append({"release_id": row.get("release_id"), "form": form, "was": row.get("form")})
    if changed and args.write:
        save_registry(reg_path, registry)
        for item in changed:
            append_history(reg_path, "form", release_id=item["release_id"], form=item["form"],
                           previous_form=item["was"], because="classify --write")
    emit({"ok": True, "registry": str(reg_path), "written": bool(changed and args.write), "changed": changed,
          "archive": sorted({f"{e['folder']}/{e['base']}.mp4" for e in plan.values()
                             if not args.vid or e["vid"] == args.vid})})
    return 0


# ---------- catalog (generated views) ----------

def latest_metrics(events: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    latest: Dict[str, Dict[str, Any]] = {}
    for event in events:
        if event.get("event") != "metrics":
            continue
        key = event.get("release_id")
        when = event.get("measured_at") or event.get("at") or ""
        if key and (key not in latest or when >= (latest[key].get("measured_at") or latest[key].get("at") or "")):
            latest[key] = event
    return latest


def fmt_count(value: Optional[int]) -> str:
    if value is None:
        return "-"
    return f"{value / 1000:.1f}k".replace(".0k", "k") if value >= 10000 else f"{value:,}"


def catalog_payload(rows: List[Dict[str, Any]], events: List[Dict[str, Any]], workspace: Path,
                    reg_path: Path) -> Dict[str, Any]:
    metrics = latest_metrics(events)
    counts_by_id: Dict[str, int] = {}
    for event in events:
        counts_by_id[event.get("release_id")] = counts_by_id.get(event.get("release_id"), 0) + 1

    def entry(row: Dict[str, Any]) -> Dict[str, Any]:
        m = metrics.get(row.get("release_id"))
        posted = row.get("posted_at")
        return {**row, "language": row.get("language") or language_for_asset(row.get("asset")),
                "posted_date": local_date(posted) if posted else None,
                "metrics": {**{k: m.get(k) for k in ("views", "likes", "comments", "shares", "source", "measured_at")},
                            **(m.get("extra") or {})} if m else None,
                "events": counts_by_id.get(row.get("release_id"), 0)}

    def tally(field: str) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for row in rows:
            out[str(row.get(field))] = out.get(str(row.get(field)), 0) + 1
        return dict(sorted(out.items()))

    videos: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    unmatched = []
    for row in rows:
        if not row.get("vid") and row.get("asset") != "personal-post":
            unmatched.append(entry(row))
            continue
        videos.setdefault(row.get("vid") or "personal", {}).setdefault(row.get("platform") or "-", []).append(entry(row))
    ordered = []
    for vid in sorted(videos):
        platforms = {p: sorted(items, key=lambda r: r.get("posted_at") or "") for p, items in sorted(videos[vid].items())}
        first = min((r["posted_date"] for items in platforms.values() for r in items if r["posted_date"]), default=None)
        ordered.append({"vid": vid, "first_posted": first, "posts": sum(len(v) for v in platforms.values()),
                        "platforms": platforms})
    ordered.sort(key=lambda video: video["first_posted"] or "", reverse=True)  # newest video first
    return {
        "schema_version": 1,
        "registry": rel(reg_path, workspace),
        "history": rel(history_path(reg_path), workspace),
        "as_of": max((event.get("at") or "" for event in events), default=None),
        "history_events": len(events),
        "counts": {"posts": len(rows), "videos": len([v for v in videos if v != "personal"]), "personal_posts": sum(len(x) for x in videos.get("personal", {}).values()), "by_status": tally("status"),
                   "by_platform": tally("platform"), "by_form": tally("form"),
                   "by_format": tally("format"), "by_stage": tally("stage"), "by_pillar": tally("pillar"),
                   "by_language": dict(sorted(_lang_tally(rows).items())), "by_account": tally("account")},
        "videos": ordered,
        "unmatched": sorted(unmatched, key=lambda r: r.get("posted_at") or ""),
    }


def _lang_tally(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for row in rows:
        lang = row.get("language") or language_for_asset(row.get("asset"))
        out[lang] = out.get(lang, 0) + 1
    return out


def catalog_markdown(payload: Dict[str, Any]) -> str:
    counts = payload["counts"]
    lines = ["# Published content", "",
             f"Generated by `releases.py catalog` from `{payload['registry']}` and `{payload['history']}` "
             f"({payload['history_events']} events, last {payload['as_of'] or '-'}). Do not edit by hand.", "",
             f"**{counts['posts']} posts** across {counts['videos']} videos. "
             + "Status: " + ", ".join(f"{k} {v}" for k, v in counts["by_status"].items()) + ". "
             + "Platforms: " + ", ".join(f"{k} {v}" for k, v in counts["by_platform"].items()) + ".", ""]
    header = ["| Platform | Form | Format | Stage | Asset | Language | Account | Status | Posted | Verified | Views | Link |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]

    def line(row: Dict[str, Any]) -> str:
        m = row.get("metrics")
        views = f"{fmt_count(m.get('views'))} ({str(m.get('measured_at') or '')[:10]}, {m.get('source')})" if m else "-"
        verified = str(row.get("verified_at") or "-")[:10]
        cells = [row.get("platform"), row.get("form"), row.get("format"), row.get("stage"), row.get("asset"), row.get("language"),
                 row.get("account"), row.get("status"),
                 row.get("posted_date"), verified, views, f"[{row.get('release_id')}]({row.get('url')})"]
        return "| " + " | ".join(str(c if c is not None else "-").replace("|", "\\|") for c in cells) + " |"

    for video in payload["videos"]:
        lines += [f"## {video['vid']}", "", f"First posted {video['first_posted'] or '-'}; {video['posts']} posts.", ""]
        lines += header
        for items in video["platforms"].values():
            lines += [line(row) for row in items]
        lines.append("")
    if payload["unmatched"]:
        lines += ["## Unmatched posts", "", "Live on a platform but not yet tied to a master or draft.", ""] + header
        lines += [line(row) for row in payload["unmatched"]]
        lines.append("")
    return "\n".join(lines)


def write_db(path: Path, rows: List[Dict[str, Any]], events: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    try:
        cols = ", ".join(f'"{name}" TEXT' for name in ROW_FIELDS)
        con.execute(f"CREATE TABLE releases ({cols}, extra TEXT)")
        con.execute("CREATE TABLE events (seq INTEGER PRIMARY KEY, at TEXT, event TEXT, release_id TEXT, vid TEXT, "
                    "platform TEXT, payload TEXT)")
        con.execute("CREATE TABLE metrics (release_id TEXT, measured_at TEXT, views INTEGER, likes INTEGER, "
                    "comments INTEGER, shares INTEGER, source TEXT)")
        for row in rows:
            extra = {k: v for k, v in row.items() if k not in ROW_FIELDS}
            row = {**row, "language": row.get("language") or language_for_asset(row.get("asset"))}
            con.execute(f"INSERT INTO releases VALUES ({', '.join('?' for _ in ROW_FIELDS)}, ?)",
                        [None if row.get(k) is None else str(row.get(k)) for k in ROW_FIELDS]
                        + [json.dumps(extra, ensure_ascii=False) if extra else None])
        for seq, event in enumerate(events, 1):
            con.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (seq, event.get("at"), event.get("event"), event.get("release_id"), event.get("vid"),
                         event.get("platform"), json.dumps(event, ensure_ascii=False, sort_keys=True)))
            if event.get("event") == "metrics":
                con.execute("INSERT INTO metrics VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (event.get("release_id"), event.get("measured_at") or event.get("at"), event.get("views"),
                             event.get("likes"), event.get("comments"), event.get("shares"), event.get("source")))
        con.execute("CREATE VIEW latest_metrics AS SELECT m.* FROM metrics m WHERE m.measured_at = "
                    "(SELECT MAX(measured_at) FROM metrics x WHERE x.release_id = m.release_id)")
        con.execute("CREATE VIEW catalog AS SELECT r.vid, r.platform, r.form, r.format, r.pillar, r.stage, r.asset, r.language, r.account, r.status, r.posted_at, "
                    "r.verified_at, r.url, r.release_id, l.views, l.likes, l.comments, l.measured_at AS views_at "
                    "FROM releases r LEFT JOIN latest_metrics l ON l.release_id = r.release_id "
                    "ORDER BY r.vid, r.platform, r.posted_at")
        con.commit()
    finally:
        con.close()
    os.replace(tmp, path)


def cmd_catalog(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else _default_workspace()
    reg_path = registry_path(args, workspace)
    rows = load_registry(reg_path)["rows"]
    events = load_history(reg_path)
    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else reg_path.parent
    payload = catalog_payload(rows, events, workspace, reg_path)
    written = []
    for name, data in (("catalog.json", canonical(payload)), ("catalog.md", catalog_markdown(payload).encode("utf-8"))):
        path = out_dir / name
        if not (path.is_file() and path.read_bytes() == data):
            write_atomic(path, data)
            written.append(name)
    write_db(out_dir / "releases.db", rows, events)
    emit({"ok": True, "out_dir": str(out_dir), "posts": len(rows), "videos": payload["counts"]["videos"],
          "unmatched": len(payload["unmatched"]), "by_status": payload["counts"]["by_status"],
          "written": written + ["releases.db"], "history_events": len(events)})
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    root.add_argument("--workspace", help="workspace folder (default: the one beside studio-plugin)")
    root.add_argument("--registry", help="releases.yaml path (default: <workspace>/2-Areas/content-creation/releases.yaml)")
    sub = root.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record", help="add or update a row and write the immutable Release JSON")
    rec.add_argument("project", nargs="?", help="VID folder name or path (omit with --unmatched)")
    source = rec.add_mutually_exclusive_group()
    source.add_argument("--master", help="promoted master, relative to the project or absolute")
    source.add_argument("--draft", help="social piece: a file or folder under <VID>/publish/social/")
    source.add_argument("--unmatched", action="store_true", help="a live post that matches no master or draft yet")
    rec.add_argument("--kind", choices=SOCIAL_KINDS, help="with --draft: what the social piece is")
    rec.add_argument("--asset", help="scene-id (default: read from the master's name), or <slug>--<kind> for a draft")
    rec.add_argument("--vid", help="with --unmatched: the video it is clearly about, when the post says so")
    rec.add_argument("--platform", required=True)
    rec.add_argument("--account", required=True)
    rec.add_argument("--url", required=True)
    rec.add_argument("--posted-at", required=True, help="ISO 8601 with zone, e.g. 2026-10-12T17:30:00-07:00")
    rec.add_argument("--posted-by", choices=UNMATCHED_POSTED_BY, help="muse | sid | claude (unknown only with --unmatched)")
    rec.add_argument("--status", choices=STATUSES, help="default live (kept as is when updating a matched row)")
    rec.add_argument("--verified-at")
    rec.add_argument("--platform-id", help="post id when it can't be read from the url")
    rec.add_argument("--replaces", help="release_id of the post this one replaces (a re-upload)")
    rec.add_argument("--form", choices=ALL_FORMS,
                     help="master: override long or short (stored on every row of this master); --unmatched: what it looks like")
    rec.add_argument("--format", help="planner content type (lib/content_types.py TYPES, e.g. short, x-post, ig-story)")
    rec.add_argument("--pillar", help="audience pillar from the month plan")
    rec.add_argument("--stage", help="funnel stage: tofu | mofu | bofu")
    rec.add_argument("--experiment", help="experiment arm (experiments.json), e.g. loop-shorts; a master whose "
                                          "verify.json has a loop block is tagged loop-shorts on its own")
    rec.add_argument("--language", choices=LANGUAGES, help="en (default) or hinglish; a master's is read from its scene-id "
                                                          "(-hinglish) and must agree")
    rec.add_argument("--note")
    mat = sub.add_parser("match", help="tie an unmatched post to its video and piece (no master or draft file)")
    mat.add_argument("--release-id", required=True)
    mat.add_argument("--vid", required=True, help="the video, or 'personal' for a personal post that belongs to no video")
    mat.add_argument("--asset", required=True)
    mat.add_argument("--form", choices=ALL_FORMS)
    mat.add_argument("--evidence", required=True)
    ver = sub.add_parser("verify", help="set verified_at and status after checking the live post")
    ver.add_argument("--release-id")
    ver.add_argument("--url")
    ver.add_argument("--status", choices=VERIFY_STATUSES, help="broken, deleted and scheduled need --note with the evidence")
    ver.add_argument("--scheduled-for", help="with --status scheduled: the go-live time the platform shows, ISO with zone")
    ver.add_argument("--verified-at")
    ver.add_argument("--note")
    met = sub.add_parser("metrics", help="append public counts for one post to history.jsonl")
    met.add_argument("--release-id")
    met.add_argument("--url")
    met.add_argument("--views", type=int)
    met.add_argument("--likes", type=int)
    met.add_argument("--comments", type=int)
    met.add_argument("--shares", type=int)
    met.add_argument("--extra", help="JSON object of further numbers, e.g. '{\"reach\": 733, \"saves\": 3}'")
    met.add_argument("--source", required=True, choices=METRIC_SOURCES)
    met.add_argument("--measured-at")
    fol = sub.add_parser("followers", help="record one account's follower or subscriber count (for growth charts)")
    fol.add_argument("--platform", required=True)
    fol.add_argument("--account", required=True)
    fol.add_argument("--count", type=int, required=True)
    fol.add_argument("--source", required=True, choices=["treg", "browser", "api", "studio"])
    fol.add_argument("--measured-at")
    imp = sub.add_parser("metrics-import", help="record a pull_post_metrics.py snapshot (source treg)")
    imp.add_argument("--snapshot", required=True)
    rep = sub.add_parser("report", help="table of what is live where")
    rep.add_argument("--vid")
    rep.add_argument("--platform")
    rep.add_argument("--json", action="store_true")
    cat = sub.add_parser("catalog", help="write catalog.md, catalog.json and releases.db (by video and platform)")
    cat.add_argument("--out-dir", help="default: beside releases.yaml")
    sub.add_parser("history-backfill", help="one backfill event per row that has no history yet")
    nac = sub.add_parser("normalize-accounts", help="write @handles where a row's account lacks the @ (logged to history)")
    nac.add_argument("--dry-run", action="store_true")
    brec = sub.add_parser("backfill-records", help="rebuild missing Release records of live rows from the row (<id>--backfill.json)")
    brec.add_argument("--release-id", action="append", help="only this row (repeatable; default every live row missing one)")
    brec.add_argument("--dry-run", action="store_true")
    cls = sub.add_parser("classify", help="compute each row's form (long | short) and archive path; --write stores form")
    cls.add_argument("--vid")
    cls.add_argument("--write", action="store_true")
    bak = sub.add_parser("backup", help="copy released masters to the SSD archive (long-form/short-form, dated)")
    bak.add_argument("projects", nargs="*")
    bak.add_argument("--all", action="store_true", help="every VID project with a row in releases.yaml")
    bak.add_argument("--dest", help=f"backup root (default: {DEFAULT_BACKUP_ROOT})")
    bak.add_argument("--rehash", action="store_true", help="hash every file instead of trusting size + mtime")
    return root


def main() -> int:
    args = parser().parse_args()
    handlers = {"record": cmd_record, "match": cmd_match, "verify": cmd_verify, "metrics": cmd_metrics, "metrics-import": cmd_metrics_import, "followers": cmd_followers, "report": cmd_report,
                "catalog": cmd_catalog, "history-backfill": cmd_history_backfill, "backfill-records": cmd_backfill_records, "backup": cmd_backup,
                "classify": cmd_classify, "normalize-accounts": cmd_normalize_accounts}
    try:
        return handlers[args.command](args)
    except Refused as exc:
        emit({"ok": False, "code": exc.code, "message": str(exc)})
        return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError, yaml.YAMLError) as exc:
        emit({"ok": False, "code": "releases_error", "message": str(exc)})
        raise SystemExit(2)
