#!/usr/bin/env python3
"""Posting from the cloud (#44): which side sends a queued post, the cloud's own gate, its media and its git claim.

post_queue.py calls this; nothing here sends a post. Three rules keep a cloud run from posting anything Sid didn't
approve, and the Mac and the cloud from posting the same thing twice:

1. One runner per post. Every queued post names its runner, `mac` or `cloud` (posts queued before #44 are `mac`).
   `run-due` sends only the posts whose runner is where it runs: the Mac's hourly task never touches a cloud post and
   the cloud routine never touches a Mac post. `where()` is `cloud` in a Claude Code cloud session
   (CLAUDE_CODE_REMOTE) or with CONTENT_RUN_WHERE=cloud, else `mac`.
2. A recorded send it. In the cloud a post goes out only on an approval ledger entry that covers exactly that post
   (spend_gate.post_cover: Sid's Post now / Schedule tap, his approved week, or his typed "send it" recorded as a
   `sid_typed` entry), never on queue words alone, and never twice on one item approval. Media comes only from the
   project's exports/master/ (masters with their verify.json) or publish/social/, as post_content.py already insists.
3. A git claim. A cloud machine is fresh every run, so the file run lock can't stop two cloud copies. Before each
   send the run commits the queue's `sending` line and pushes it to main; git takes one push per commit, so a copy
   that loses the push re-reads the queue and skips a post the other copy claimed. After the send the `sent` line and
   the Release records are committed and pushed the same way (the Release JSON receipts beside the master are
   force-added, since exports/ is git-ignored; they are small JSON, never media). A post left at `sending` is never
   resent.

Media in the cloud: exports/ is git-ignored, so a fresh clone has no masters. `stage_media` copies each file the post
needs into the project from the media store (#42, tools/workspace/media_store.py: projects/<project>/<path> through
Studio's Worker, sha256 checked against the one queued with the post, the git record winning) or, in tests and as a
fallback, a local mirror folder laid out like workspace/1-Projects (MEDIA_STORE_MIRROR), and checks it against the
sha256 queued with the post and its verify.json. With a file missing, changed or in conflict, the post waits (still
queued, reported "waiting for the media store"); nothing is sent from anywhere else. MEDIA_STORE=off skips the store.

    python3 -m tools.posting.cloud_posting where        # mac | cloud, and why
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

RUNNERS = ("mac", "cloud")
MEDIA_KEYS = ("master", "cover", "images", "document")
GIT_OFF = "off"   # POST_QUEUE_GIT=off: no git at all (the Mac, and tests of the gate alone)


def where() -> str:
    forced = (os.environ.get("CONTENT_RUN_WHERE") or "").strip().lower()
    if forced in RUNNERS:
        return forced
    return "cloud" if (os.environ.get("CLAUDE_CODE_REMOTE") or "").strip().lower() in ("1", "true", "yes") else "mac"


def runner_of(item: dict) -> str:
    return item.get("runner") or "mac"


# ---------- the cloud's gate ----------
def single_use(item: dict, items: dict) -> str | None:
    """An item approval (one Post now / Schedule tap, one typed send it) sends one post, once."""
    from tools.shared import spend_gate
    entry = next((e for e in spend_gate.approvals() if e["id"] == item.get("approval")), None)
    if not entry or entry.get("scope_type") != "item":
        return None
    for other in items.values():
        if other["id"] != item["id"] and other.get("approval") == item["approval"] and other.get("status") in ("sending", "sent"):
            return f"approval {item['approval']} already sent {other['id']}; one tap sends one post"
    return None


def media_files(spec: dict) -> list[str]:
    """Every project-relative file the post uploads, with a master's verify.json."""
    out = []
    for key in MEDIA_KEYS:
        v = spec.get(key)
        for rel in (v if isinstance(v, list) else [v] if v else []):
            out.append(rel)
            if key == "master":
                out.append(str(Path(rel).with_suffix(".verify.json")))
    return out


def cloud_refusal(item: dict, items: dict, cover) -> str | None:
    """None when the cloud may send this post; otherwise the plain reason it never will (logged `refused`)."""
    if not item.get("approval"):
        return ("a cloud post needs a recorded send it (an approval ledger entry for exactly this post); "
                "this one has only words in the queue")
    why = cover(item)
    if why:
        return why
    why = single_use(item, items)
    if why:
        return why
    for rel in media_files(item["spec"]):
        parts = Path(rel).parts
        if Path(rel).is_absolute() or ".." in parts or tuple(parts[:2]) not in (("exports", "master"), ("publish", "social")):
            return f"{rel}: only files from exports/master/ or publish/social/ are posted"
    return None


# ---------- media ----------
def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def master_sha(project_dir: Path, master: str | None) -> str | None:
    """The sha256 a master's verify.json gives (promote_master.py writes it), else of the file itself, when present."""
    if not master:
        return None
    path = project_dir / master
    try:
        verify = json.loads(path.with_suffix(".verify.json").read_text(encoding="utf-8"))
        got = verify.get("sha256") or (verify.get("master") or {}).get("sha256") if isinstance(verify, dict) else None
        if isinstance(got, str) and len(got) == 64:
            return got
    except (OSError, ValueError):
        pass
    return sha256(path) if path.is_file() else None


def media_store_on() -> bool:
    """The media store (#42) is used when this run has Studio's service token, unless MEDIA_STORE=off."""
    return (os.environ.get("MEDIA_STORE") or "").strip().lower() != "off" and bool(os.environ.get("STUDIO_ACCESS_CLIENT_ID"))


def stage_media(item: dict, projects: Path) -> tuple[bool, str]:
    """Make every file the post needs present in the project, from the media store mirror when it isn't.
    (True, note) when all are there and match; (False, why) when the post has to wait."""
    spec = item["spec"]
    proj = projects / spec["project"]
    mirror = os.environ.get("MEDIA_STORE_MIRROR")
    want = (item.get("media_sha256") or {})
    staged = []
    for rel in media_files(spec):
        dest = proj / rel
        if not dest.is_file():
            src = Path(mirror) / spec["project"] / rel if mirror else None
            if src and src.is_file():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
            elif media_store_on():
                from tools.workspace import media_store
                ok, note = media_store.stage_project_file(spec["project"], rel, dest, want.get(rel))
                if not ok:
                    return False, note
            else:
                return False, f"waiting for the media store (#42): {rel} isn't in the cloud yet"
            staged.append(rel)
        if rel in want and sha256(dest) != want[rel]:
            if rel in staged:
                dest.unlink()
            return False, f"{rel} doesn't match the file Sid approved (sha256 differs); not sent"
    master = spec.get("master")
    if master:
        expect = master_sha(proj, master)
        if expect and sha256(proj / master) != expect:
            return False, f"{master} doesn't match its verify.json; not sent"
    return True, f"staged {len(staged)} file(s) from the media store" if staged else "media present"


# ---------- the git claim ----------
def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def git_mode() -> str:
    return (os.environ.get("POST_QUEUE_GIT") or "push").strip().lower()


def branch() -> str:
    return os.environ.get("POST_QUEUE_BRANCH") or "main"


def sync(repo: Path) -> tuple[bool, str]:
    """Fast-forward to the remote's queue before reading it."""
    if git_mode() == GIT_OFF:
        return True, "git off"
    out = _git(repo, "pull", "--ff-only", "--quiet", "origin", branch())
    return out.returncode == 0, (out.stderr or out.stdout).strip()[-300:]


def release_receipts(proj: Path) -> list[Path]:
    """The Release JSONs post_content.py wrote beside the master (exports/master/releases/). exports/ is git-ignored,
    so a cloud machine would lose them when it ends; these small receipts (no media) are force-added instead, and the
    Mac gets them where releases.yaml points on its next pull."""
    folder = proj / "exports/master/releases"
    return sorted(p for p in folder.glob("*.json") if p.stat().st_size < 256_000) if folder.is_dir() else []


def commit_push(repo: Path, paths: list[Path], message: str, force: list[Path] = ()) -> tuple[str, str]:
    """Commit exactly these paths and push. ("pushed" | "nothing" | "lost" | "error", detail).
    "lost": another run pushed first; our commit is taken back off (git reset --keep, which only touches the files in
    it) and we are fast-forwarded to theirs, so the caller re-reads the queue."""
    if git_mode() == GIT_OFF:
        return "pushed", "git off"
    rels = [str(p) for p in paths if p.exists()]
    forced = [str(p) for p in force if p.is_file()]
    if rels:
        _git(repo, "add", "--", *rels)
    if forced:
        _git(repo, "add", "-f", "--", *forced)
    rels += forced
    if not rels:
        return "nothing", ""
    if _git(repo, "diff", "--cached", "--quiet", "--", *rels).returncode == 0:
        return "nothing", ""
    msg = f"{message}\n\nCo-Authored-By: Content Studio Agent"
    out = _git(repo, "commit", "--quiet", "-m", msg, "--", *rels)
    if out.returncode:
        return "error", (out.stderr or out.stdout).strip()[-300:]
    push = _git(repo, "push", "--quiet", "origin", f"HEAD:{branch()}")
    if push.returncode == 0:
        return "pushed", ""
    _git(repo, "reset", "--quiet", "--keep", "HEAD~1")
    ok, why = sync(repo)
    return ("lost" if ok else "error"), (push.stderr.strip()[-200:] + ("" if ok else f"; sync failed: {why}"))


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if args[:1] != ["where"]:
        print(__doc__)
        return 2
    print(json.dumps({"where": where(), "CONTENT_RUN_WHERE": os.environ.get("CONTENT_RUN_WHERE"),
                      "CLAUDE_CODE_REMOTE": os.environ.get("CLAUDE_CODE_REMOTE"),
                      "media_store_mirror": bool(os.environ.get("MEDIA_STORE_MIRROR"))}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
