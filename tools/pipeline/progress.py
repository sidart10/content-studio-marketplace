#!/usr/bin/env python3
"""Tool-written progress file per project, so any session (Mac or cloud) resumes without guesswork (#51).

    python3 -m tools.pipeline.progress write <project>... | --all   [--media-root <checkout>] [--session <id>]
    python3 -m tools.pipeline.progress show <project>               # print progress.md, say if it is stale
    python3 -m tools.pipeline.progress status                       # fresh / stale / missing, as JSON

Each project in workspace/1-Projects gets two tool-written files:

- `progress.md`: read first to resume. Phase, next items, in-flight jobs, waiting on Sid, key media, last session.
- `.progress.json`: the same record for tools (the Mac job queue and the media store read it), with every key
  media file's hash.

Sources, all read-only: the project's `content-manifest.yaml` (the manifest owns state; this never changes it),
`memory.md`, `tools.pipeline.validate_episode --stage auto`, `waiting-on-sid.md`, graphics-bank pitches, Mac job
records in `.state/mac-jobs/` (the queue's local side, see #51) and git. Media files are only opened to hash them,
read-only; hashes are cached by (path, size, mtime) in `.state/progress/hash-cache.json`.

Key media are the files a resume needs by identity: every media path the manifest names, plus `exports/master/*`
and `publish/cover/*`. Each gets a key `<project>/<path>` (its future media-store key), bytes and sha256, and a
check against the sha256 the manifest recorded. Everything else (frames, chunks, scratch) is counted per folder.

Media are git-ignored, so a cloud session or a worktree has none. A key file missing here but hashed in the
previous record is carried forward as `here: false` with where it was last seen, unless this machine holds the
project's media (then missing means it was removed). `--media-root` hashes media from another checkout of the same
repo (a worktree reading the main checkout's media).

Files are rewritten only when something besides the timestamp changed, so commits don't churn.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout
from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")

import yaml  # noqa: E402


def _root() -> Path:
    env = os.environ.get("PROGRESS_ROOT")
    if env:
        return Path(env)
    layout = resolve_layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    raise AttributeError(name)
SCHEMA = 1
PROGRESS_MD = "progress.md"
PROGRESS_JSON = ".progress.json"
MARKER = "<!-- TOOL-WRITTEN by tools.pipeline.progress: never edit by hand; the manifest owns state. -->"
MEDIA_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".mxf", ".braw", ".wav", ".mp3", ".m4a", ".aac", ".flac",
                  ".aif", ".aiff", ".ogg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic", ".tif", ".tiff"}
KEY_FOLDERS = ("exports/master", "publish/cover")
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv"}
MEDIA_REF = re.compile(r"[A-Za-z0-9_@+./-]+\.(?:" + "|".join(s[1:] for s in sorted(MEDIA_SUFFIXES)) + r")\b", re.I)
IN_FLIGHT = {"in_progress", "running", "rendering", "queued", "claimed", "drafting", "generating", "uploading"}
JOB_OPEN = {"queued", "claimed", "running", "retrying", "waiting_for_mac"}
LIST_CAP = 8

# What normally comes next from each phase (run-content-pipeline's stage routing, condensed). Shorts first.
NEXT_SHORT = {
    "idea": "Pick a topic card (research-short-topics), then new-video-project",
    "research": "Get Sid's angle (a card or his brief); research-video-angle only if he asks",
    "angle_approved": "Write the script: write-short-script",
    "script_drafting": "Finish the script with Sid and lock it: write-short-script",
    "script_locked": "Plan the visuals: plan-short-visuals",
    "visual_planning": "Get Sid's OK on the visual plan: plan-short-visuals",
    "asset_production": "Build the cut for the manifest's visual_style (compose-editorial-short, compose-archive-story, "
                        "or design-explainer-motion + edit-vertical-short)",
    "editing": "Finish the cut and its QA, then put it in front of Sid (video-editor)",
    "rough_cut_review": "Sid reviews the cut (video-editor / review-video-cut); record approvals.rough_cut in his words",
    "rough_cut_approved": "Package it: package-video + make_short_covers",
    "packaging": "Finish and get the package approved (package-video), then publish-video on Sid's send it",
    "publish_ready": "publish-video: promote masters, Muse prompt, post only on Sid's send it",
    "published": "Record checkpoints when due: measure-video-performance",
    "measurement": "Due checkpoints only: measure-video-performance",
}
NEXT_LONG = dict(NEXT_SHORT, **{
    "research": "Research the angle: research-video-angle",
    "angle_approved": "Write the script: write-video-script",
    "script_drafting": "Finish and lock the script: write-video-script",
    "script_locked": "Scratch read and timing: narrate-and-integrate Part A",
    "timing_ready": "Visual direction: plan-video-visuals (+ early design-video-thumbnail)",
    "visual_planning": "Get Sid's OK on visual direction: plan-video-visuals",
    "asset_production": "Produce planned assets (produce-video-assets, make-motion-graphics), then the integration pass",
    "integration_review": "Sid reviews the representative render: narrate-and-integrate Part B",
    "integration_approved": "Edit the rough cut: edit-youtube-video",
    "editing": "Finish the rough cut and its cut review: edit-youtube-video",
    "rough_cut_review": "Sid reviews the cut: review-video-cut",
    "rough_cut_approved": "Package it: package-video + design-video-thumbnail",
})
# The approval a phase waits on (manifest approvals.<key>), with what Sid is asked for.
GATE = {
    "research": ("topic_and_angle", "pick or approve the angle"),
    "angle_approved": ("script", "approve and lock the script"),
    "script_drafting": ("script", "approve and lock the script"),
    "script_locked": ("visual_direction", "approve the visual plan"),
    "visual_planning": ("visual_direction", "approve the visual plan"),
    "integration_review": ("integration_pass", "approve the integration render"),
    "rough_cut_review": ("rough_cut", "watch and approve the cut"),
    "rough_cut_approved": ("packaging", "approve the package (title, cover, captions)"),
    "packaging": ("packaging", "approve the package (title, cover, captions)"),
    "publish_ready": ("publish", "say send it"),
}


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def host() -> str:
    return "cloud" if platform.system() == "Linux" else "mac"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class HashCache:
    """sha256 by (real path, size, mtime_ns); media are never written, only read."""

    def __init__(self, path: Path):
        self.path, self.dirty = path, False
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, file: Path) -> str:
        st = file.stat()
        key = str(file.resolve())
        row = self.data.get(key)
        if row and row["size"] == st.st_size and row["mtime_ns"] == st.st_mtime_ns:
            return row["sha256"]
        digest = sha256(file)
        self.data[key] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": digest}
        self.dirty = True
        return digest

    def save(self) -> None:
        if not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, sort_keys=True), encoding="utf-8")
        tmp.replace(self.path)


def frontmatter(text: str) -> dict:
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not match:
        return {}
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


# ---------- media ----------

def manifest_media_refs(node, out: dict, recorded_sha=None) -> dict:
    """Every media path a manifest names -> the sha256 recorded beside it (None when none)."""
    if isinstance(node, dict):
        sha = node.get("sha256") if isinstance(node.get("sha256"), str) else None
        for key, value in node.items():
            if key == "path" and isinstance(value, str) and sha:
                out[value.strip()] = sha
            else:
                manifest_media_refs(value, out)
    elif isinstance(node, list):
        for item in node:
            manifest_media_refs(item, out)
    elif isinstance(node, str):
        for ref in MEDIA_REF.findall(node):
            out.setdefault(ref, None)
    return out


def relative_ref(ref: str, project: str) -> str | None:
    """A manifest path as a path inside the project, or None when it points outside it."""
    ref = ref.removeprefix("./")
    for prefix in (f"workspace/1-Projects/{project}/", f"1-Projects/{project}/", f"{project}/"):
        if ref.startswith(prefix):
            return ref[len(prefix):]
    if ref.startswith(("/", "workspace/", "1-Projects/", "../", "~", "http")) or "/" not in ref:
        return None  # outside the project, or a bare file name in prose (no folder to find it in)
    return ref


def media_files(folder: Path):
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if Path(name).suffix.lower() in MEDIA_SUFFIXES and not name.startswith("._"):
                yield Path(dirpath) / name


def media_summary(media_dir: Path) -> dict:
    summary: dict[str, dict] = {}
    if not media_dir.is_dir():
        return summary
    for path in media_files(media_dir):
        rel = path.relative_to(media_dir)
        top = rel.parts[0] if len(rel.parts) > 1 else "."
        row = summary.setdefault(top, {"files": 0, "bytes": 0})
        row["files"] += 1
        try:
            row["bytes"] += path.stat().st_size
        except OSError:
            pass
    return dict(sorted(summary.items()))


def key_media(name: str, manifest: dict, media_dir: Path, cache: HashCache, previous: list, has_media: bool,
              stamp: str) -> list[dict]:
    recorded = {}
    for ref, sha in manifest_media_refs(manifest, {}).items():
        rel = relative_ref(ref, name)
        if rel and Path(rel).suffix.lower() in MEDIA_SUFFIXES:
            recorded[rel] = recorded.get(rel) or sha
    wanted = dict(recorded)
    for folder in KEY_FOLDERS:
        base = media_dir / folder
        if base.is_dir():
            for path in sorted(base.iterdir()):
                if path.is_file() and path.suffix.lower() in MEDIA_SUFFIXES:
                    wanted.setdefault(f"{folder}/{path.name}", None)
    before = {row["path"]: row for row in previous}
    rows = []
    for rel in sorted(set(wanted) | set(before)):
        path = media_dir / rel
        manifest_sha = wanted.get(rel)
        if path.is_file():
            digest = cache.get(path)
            row = {"key": f"{name}/{rel}", "path": rel, "bytes": path.stat().st_size, "sha256": digest,
                   "here": True, "last_seen": {"host": host(), "at": stamp}}
        elif rel in before and before[rel].get("sha256") and not has_media:
            row = dict(before[rel], here=False)
        elif rel in wanted:
            row = {"key": f"{name}/{rel}", "path": rel, "bytes": None, "sha256": None, "here": False,
                   "last_seen": None}
        else:
            continue  # was hashed before, this machine holds the media, and it is gone: removed
        if rel in wanted:
            row["manifest_sha256"] = manifest_sha
            row["matches_manifest"] = None if not (manifest_sha and row.get("sha256")) else row["sha256"] == manifest_sha
            row["named_in_manifest"] = rel in recorded
        rows.append(row)
    return rows


# ---------- state ----------

def validator(project_dir: Path) -> dict:
    try:
        done = subprocess.run([sys.executable, "-m", "tools.pipeline.validate_episode", str(project_dir),
                               "--stage", "auto"], cwd=engine_root(), capture_output=True, text=True, timeout=90)
        return json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def memory_next(memory: str) -> tuple[str | None, list[str]]:
    """The last memory.md entry heading, and that entry's 'Next:' lines (an older entry's next is likely done)."""
    entries = re.split(r"(?m)^## ", memory)[1:]
    if not entries:
        return None, []
    heading = entries[-1].splitlines()[0].strip()
    nexts = [m.strip() for m in re.findall(r"(?mi)^(?:[-*] )?\**next\**:\**\s*(.+)$", entries[-1])]
    return heading, [f"memory.md {heading}: {n}" for n in nexts]


def waiting_list(name: str, manifest: dict) -> list[str]:
    if os.environ.get("PROGRESS_ROOT"):
        base = _root()
        embedded_wait = base / "workspace" / "2-Areas/content-creation/waiting-on-sid.md"
        path = embedded_wait if embedded_wait.is_file() else (base / "waiting.md")
    else:
        layout = resolve_layout()
        path = (layout.workspace_root / "2-Areas/content-creation/waiting-on-sid.md") if layout.mode == "embedded" else (layout.workspace_root / "waiting.md")
    text = read(path)
    slug = name.split("-", 3)[-1] if name.count("-") >= 3 else name
    title = str(manifest.get("working_title") or "").strip().lower()
    hits = []
    for line in text.splitlines():
        item = line.strip()
        if not item.startswith(("- ", "* ")):
            continue
        low = item.lower()
        if name.lower() in low or slug.lower() in low or (len(title) > 12 and title in low):
            hits.append(item[2:].strip())
    return hits


def pitches(name: str) -> list[str]:
    if os.environ.get("PROGRESS_ROOT"):
        base = _root()
        hist = base / "workspace/4-Resources/graphics-bank/history.jsonl"
        if not hist.is_file() and (base / "banks/graphics-bank/history.jsonl").is_file():
            hist = base / "banks/graphics-bank/history.jsonl"
    else:
        hist = resolve_layout().banks_dir / "graphics-bank/history.jsonl"
    open_, decided = {}, set()
    for line in read(hist).splitlines():
        try:
            ev = json.loads(line) if line.strip() else {}
        except ValueError:
            continue
        if ev.get("event") == "pitch" and ev.get("video") == name:
            open_[ev.get("pitch")] = ev
        elif ev.get("event") == "pitch-decision" and ev.get("verdict") in ("approve", "pass"):
            decided.add(ev.get("pitch"))
    return [f"graphics pitch {k} ({v.get('name') or 'unnamed'}, since {str(v.get('at', ''))[:10]}): Approve or Pass"
            for k, v in open_.items() if k not in decided]


def mac_jobs(name: str) -> list[dict]:
    """Open Mac job records for this project (the queue's local side; the shape is in the #51 queue design)."""
    if os.environ.get("PROGRESS_ROOT"):
        folder = _root() / ".state/mac-jobs"
    else:
        folder = resolve_layout().state_dir / "mac-jobs"
    rows = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if job.get("project") == name and job.get("status") in JOB_OPEN:
            rows.append({k: job.get(k) for k in ("job_id", "kind", "status", "attempt", "max_attempts",
                                                 "lease_expires_at", "created_at")})
    return rows


def manifest_in_flight(node, trail="") -> list[str]:
    found = []
    if isinstance(node, dict):
        status = node.get("status")
        if isinstance(status, str) and status.split()[0].strip("'\"").lower() in IN_FLIGHT:
            label = node.get("id") or node.get("path") or trail
            found.append(f"{trail or 'manifest'}: {status}" + (f" ({label})" if label != trail else ""))
        for key, value in node.items():
            found += manifest_in_flight(value, f"{trail}.{key}" if trail else str(key))
    elif isinstance(node, list):
        for i, item in enumerate(node):
            found += manifest_in_flight(item, f"{trail}[{i}]")
    return found


def git_last(project_dir: Path) -> dict | None:
    try:
        # The tool's own files and generated indexes don't count, or each commit of them would rewrite the file
        done = subprocess.run(["git", "log", "-1", "--format=%h%x09%cI%x09%s", "--", ".",
                               f":(exclude){PROGRESS_MD}", f":(exclude){PROGRESS_JSON}", ":(exclude)**/index.md",
                               ":(exclude)index.md"],
                              cwd=project_dir, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    parts = done.stdout.strip().split("\t")
    return {"commit": parts[0], "at": parts[1], "subject": parts[2]} if len(parts) == 3 else None


def pending(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower().startswith(("pending", "not_started")))


def build(project_dir: Path, media_dir: Path, cache: HashCache, session: dict | None = None) -> dict:
    name = project_dir.name
    previous = load_record(project_dir)
    manifest_path = project_dir / "content-manifest.yaml"
    manifest_text = read(manifest_path)
    try:
        manifest = yaml.safe_load(manifest_text) if manifest_text else {}
    except yaml.YAMLError:
        manifest = {}
    manifest = manifest if isinstance(manifest, dict) else {}
    agents = frontmatter(read(project_dir / "AGENTS.md"))
    phase = manifest.get("phase") or None
    fmt = manifest.get("format")
    short = fmt == "youtube-short"
    stamp = now()
    summary = media_summary(media_dir)
    has_media = any(row["files"] for row in summary.values())

    nexts, waiting, notes = [], [], []
    if phase:
        route = (NEXT_SHORT if short else NEXT_LONG).get(phase)
        if route:
            nexts.append(f"{phase}: {route}")
    elif agents.get("status"):
        nexts.append(f"status {agents['status']} ({agents.get('project-type', 'project')}); no manifest, read AGENTS.md "
                     "and memory.md")
    last_memory, memory_nexts = memory_next(read(project_dir / "memory.md"))
    nexts += memory_nexts[-3:]
    for part in manifest.get("parts") or []:
        if isinstance(part, dict) and part.get("status") not in ("locked", "published", "done"):
            nexts.append(f"part {part.get('number')}: {part.get('status') or 'no status'} ({part.get('script')})")
    report = validator(project_dir) if manifest and name.startswith("VID-") else {}
    if media_dir != project_dir and manifest and name.startswith("VID-"):
        # Validate where the media are, when that copy's manifest is the same one
        twin = media_dir / "content-manifest.yaml"
        if twin.is_file() and twin.read_bytes() == manifest_path.read_bytes():
            report = validator(media_dir) or report
    for err in (report.get("errors") or [])[:LIST_CAP]:
        nexts.append(f"fix gate error {err.get('code')} at {err.get('location')}: {err.get('message')}")
    for warn in report.get("warnings") or []:
        if warn.get("code") == "phase_behind_evidence":
            nexts.append(f"phase looks behind: {warn.get('message')} (tools.pipeline.phase reconcile; no approval "
                         "is invented)")

    approvals = manifest.get("approvals") if isinstance(manifest.get("approvals"), dict) else {}
    gate = GATE.get(phase or "")
    if gate and pending(approvals.get(gate[0])):
        waiting.append(f"approvals.{gate[0]} is pending: Sid to {gate[1]}")
    publish = manifest.get("publish") if isinstance(manifest.get("publish"), dict) else {}
    if phase in ("packaging", "publish_ready") and publish.get("requires_explicit_send_it") and not publish.get("url"):
        waiting.append("posting needs Sid's explicit send it (publish-video)")
    waiting += waiting_list(name, manifest) + pitches(name)

    media = key_media(name, manifest, media_dir, cache, (previous or {}).get("key_media", []), has_media, stamp)
    missing = [m for m in media if not m["here"]]
    if missing and not has_media:
        notes.append(f"{len(missing)} key media file(s) are not on this machine ({host()}); gate errors about missing "
                     "renders may only mean that. Media live on the Mac until the media store (#42) holds them.")
    mismatched = [m["path"] for m in media if m.get("matches_manifest") is False]
    if mismatched:
        notes.append("sha256 differs from the manifest for: " + ", ".join(mismatched[:LIST_CAP]))

    history = manifest.get("phase_history") or []
    last_phase = history[-1] if history and isinstance(history[-1], dict) else None
    last = {
        "session": session or (previous or {}).get("last_session", {}).get("session"),
        "memory_entry": last_memory,
        "phase_change": None if not last_phase else {k: last_phase.get(k) for k in ("from", "to", "at", "by")},
        "commit": git_last(project_dir),
    }
    return {
        "schema": SCHEMA, "project": name, "generated_at": stamp, "host": host(),
        "generated_by": "tools.pipeline.progress",
        "manifest_sha256": hashlib.sha256(manifest_text.encode()).hexdigest() if manifest_text else None,
        "phase": phase, "format": fmt, "visual_style": manifest.get("visual_style"),
        "working_title": manifest.get("working_title") or agents.get("description"),
        "next": nexts, "in_flight": {"mac_jobs": mac_jobs(name), "manifest": manifest_in_flight(manifest)[:LIST_CAP]},
        "waiting_on_sid": waiting, "notes": notes, "key_media": media, "other_media": summary,
        "last_session": last,
    }


# ---------- files ----------

def load_record(project_dir: Path) -> dict | None:
    try:
        return json.loads((project_dir / PROGRESS_JSON).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def human_bytes(n) -> str:
    if n is None:
        return "-"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def render(rec: dict) -> str:
    name = rec["project"]
    lines = ["---", "type: progress",
             f"description: Tool-written resume file for {name}; read it first, then the manifest. Never hand-edit.",
             "tags: [progress, resume, generated]", "generated_by: tools.pipeline.progress", "---", MARKER, "",
             f"# Progress: {name}", ""]
    bits = [f"phase `{rec['phase']}`" if rec["phase"] else "no manifest"]
    if rec.get("format"):
        bits.append(f"format `{rec['format']}`")
    if rec.get("visual_style"):
        bits.append(f"style `{rec['visual_style']}`")
    lines.append(f"Generated {rec['generated_at']} on {rec['host']}; " + ", ".join(bits) + ". "
                 f"Refresh: `python3 -m tools.pipeline.progress write {name}`. "
                 + ("The manifest owns state; if this file disagrees with it, the manifest wins." if rec["phase"] else
                    "AGENTS.md and memory.md own state; if this file disagrees with them, they win."))
    if rec.get("working_title"):
        lines += ["", f"Working title: {rec['working_title']}"]

    def section(title, items, empty):
        lines.extend(["", f"## {title}", ""])
        lines.extend([f"- {item}" for item in items] if items else [f"- {empty}"])

    section("Next", rec["next"], "nothing recorded; read the manifest and memory.md")
    jobs = [f"Mac job {j['job_id']} ({j['kind']}): {j['status']}, attempt {j.get('attempt')}/{j.get('max_attempts')}"
            + (f", lease until {j['lease_expires_at']}" if j.get("lease_expires_at") else "")
            for j in rec["in_flight"]["mac_jobs"]]
    section("In flight", jobs + rec["in_flight"]["manifest"], "none recorded")
    section("Waiting on Sid", rec["waiting_on_sid"], "nothing recorded for this project")
    if rec["notes"]:
        section("Notes", rec["notes"], "")
    media = rec["key_media"]
    here = sum(1 for m in media if m["here"])
    lines += ["", f"## Key media ({len(media)}: {here} here, {len(media) - here} not on this machine)", ""]
    if media:
        lines += ["| key | size | sha256 | here | manifest |", "|---|---|---|---|---|"]
        for m in media:
            check = {True: "matches", False: "DIFFERS", None: "named" if m.get("named_in_manifest") else "-"}[
                m.get("matches_manifest")]
            seen = "yes" if m["here"] else (f"no (last seen {m['last_seen']['host']} {m['last_seen']['at'][:10]})"
                                            if m.get("last_seen") else "no")
            lines.append(f"| `{m['key']}` | {human_bytes(m['bytes'])} | "
                         f"{(m['sha256'] or '-')[:16]} | {seen} | {check} |")
        lines.append("")
        lines.append(f"Full hashes in `{PROGRESS_JSON}`.")
    else:
        lines.append("- none named in the manifest, exports/master or publish/cover")
    other = rec["other_media"]
    lines += ["", "## Other media on this machine (counted, not hashed)", ""]
    lines += [f"- `{folder}/`: {row['files']} files, {human_bytes(row['bytes'])}" for folder, row in other.items()] \
        or ["- none here"]
    last = rec["last_session"]
    items = []
    if last.get("session"):
        s = last["session"]
        items.append(f"session {s.get('id') or '?'} on {s.get('host')} at {s.get('at')}"
                     + (f", changed {s.get('changed')} file(s)" if s.get("changed") is not None else ""))
    if last.get("memory_entry"):
        items.append(f"memory.md: {last['memory_entry']}")
    if last.get("phase_change"):
        p = last["phase_change"]
        items.append(f"phase {p['from']} -> {p['to']} at {p['at']} by {p['by']}")
    if last.get("commit"):
        c = last["commit"]
        items.append(f"commit {c['commit']} {c['at']}: {c['subject']}")
    section("Last session", items, "nothing recorded")
    return "\n".join(lines) + "\n"


def comparable(rec: dict) -> dict:
    """The record without its timestamps, to decide whether a rewrite is worth a diff."""
    clean = json.loads(json.dumps(rec))
    clean.pop("generated_at", None)
    clean.pop("host", None)
    for m in clean.get("key_media", []):
        if m.get("here"):
            m.pop("last_seen", None)
    return clean


def write(project_dir: Path, media_dir: Path, cache: HashCache, session: dict | None = None) -> str:
    rec = build(project_dir, media_dir, cache, session)
    before = load_record(project_dir)
    if before and comparable(before) == comparable(rec) and (project_dir / PROGRESS_MD).is_file():
        return "unchanged"
    for target, body in ((project_dir / PROGRESS_JSON, json.dumps(rec, indent=1, ensure_ascii=False) + "\n"),
                         (project_dir / PROGRESS_MD, render(rec))):
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(target)
    return "written"


def _projects_dir() -> Path:
    if os.environ.get("PROGRESS_ROOT"):
        base = _root()
        embedded_proj = base / "workspace/1-Projects"
        return embedded_proj if embedded_proj.is_dir() else (base / "projects")
    return resolve_layout().projects_dir


def projects() -> list[Path]:
    base = _projects_dir()
    return sorted(p for p in base.iterdir() if p.is_dir() and (p / "AGENTS.md").is_file()) if base.is_dir() else []


def find(name: str) -> Path:
    path = Path(name)
    if path.is_dir():
        return path.resolve()
    projects_dir = _projects_dir()
    path = projects_dir / name
    if not path.is_dir():
        raise SystemExit(f"no project {name} in {projects_dir}")
    return path


def staleness(project_dir: Path) -> str:
    rec = load_record(project_dir)
    if not rec or not (project_dir / PROGRESS_MD).is_file():
        return "missing"
    manifest = project_dir / "content-manifest.yaml"
    sha = hashlib.sha256(manifest.read_bytes()).hexdigest() if manifest.is_file() else None
    return "fresh" if sha == rec.get("manifest_sha256") else "stale"


def status() -> dict:
    out = {"fresh": [], "stale": [], "missing": []}
    for project in projects():
        out[staleness(project)].append(project.name)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    w = sub.add_parser("write")
    w.add_argument("projects", nargs="*")
    w.add_argument("--all", action="store_true")
    w.add_argument("--media-root", type=Path, help="another checkout of this repo whose projects hold the media")
    w.add_argument("--session", help="session id to record as the last session")
    w.add_argument("--changed", action="append", default=[], metavar="PROJECT=N",
                   help="files the session changed in that project (repeatable; the Stop hook passes these)")
    s = sub.add_parser("show")
    s.add_argument("project")
    sub.add_parser("status")
    args = parser.parse_args(argv)
    if args.command == "status":
        print(json.dumps(status(), indent=1))
        return 0
    if args.command == "show":
        project = find(args.project)
        state = staleness(project)
        if state == "missing":
            print(f"No progress file yet; run python3 -m tools.pipeline.progress write {project.name}")
            return 1
        print(read(project / PROGRESS_MD), end="")
        if state == "stale":
            print(f"\n(stale: the manifest changed since this was written; run python3 -m tools.pipeline.progress "
                  f"write {project.name})")
        return 0
    targets = projects() if args.all else [find(p) for p in args.projects]
    if not targets:
        parser.error("name projects or pass --all")
    cache = HashCache(resolve_layout().state_dir / "progress/hash-cache.json")
    changed = {k: int(v) for k, _, v in (item.partition("=") for item in args.changed) if v.isdigit()}
    stamp = now()
    results = {}
    try:
        for project in targets:
            media_dir = (args.media_root.resolve() / "workspace/1-Projects" / project.name) if args.media_root \
                else project
            session = None if not args.session else {"id": args.session, "host": host(), "at": stamp,
                                                      "changed": changed.get(project.name)}
            results[project.name] = write(project, media_dir, cache, session)
    finally:
        cache.save()
    print(json.dumps({"results": results, "written": sum(v == "written" for v in results.values())}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
