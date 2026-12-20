#!/usr/bin/env python3
"""Studio's Make tab (#43): what is being made, its cut reviews as beat cards, and Sid's beat notes coming back.

The local studio builds three collections for the Studio app (content-studio-cloudflare) and sends them with the rest of the
sync (`studio_api sync`), or alone:

  make/<project>   one per project in production (and each published one that has cut reviews, stage "live", so
                   the Video Editor's older cuts stay reachable): stage and phase read from its manifest every time (never from a
                   cached file), what it waits on (the progress tool's own rules: pending approval gate, send it,
                   waiting-on-sid.md lines, open graphics pitches), the next step, the script with its read-along
                   (scratch/read-along/read-along-*.mp3 and its timed .md), covers, captions and platforms.
  cuts/<cut>       one per cut version: the Video Editor document (.state/beat-review/<cut>/doc.json, from
                   `beat_review artifact-build`) with the notes ledger's notes laid over it, and its small copy
                   in Studio's private media store. This is also how the deleted Video Editor's cuts move to Studio.
  pings/<id>       a cut put up after Sid's notes (kind cut_ready): the Worker hands each new one to the push hook (#50).

Sid's notes come back in `cutnotes` (his collection in the app): one document per Send, with a list of beat notes
(spoken or typed) and thumbs-ups. `pull-notes` files them in the project's notes ledger (edit/notes-ledger.json) on
the beat they are about, fetches and transcribes held voice notes, records which beats are to be re-rendered and
clears the documents. Only noted beats are re-rendered (`rerender-plan`), the same way the Video Editor worked: a fix
is proposed to Sid first, nothing paid is re-rendered without his OK, and script wording stays his.

  W=tools/workspace/with-secrets.sh; M=tools.planning.calendar.studio_make
  python3 -m $M build                       # what would be sent (no network): make, cuts, pings, media to upload
  $W python3 -m $M sync [--dry-run]         # upload new cut copies / read-alongs / cue sounds, send make+cuts+pings
  $W python3 -m $M pull-notes [--dry-run]   # Sid's sent notes -> notes ledgers; prints the re-render plan per cut
  python3 -m $M rerender-plan PROJECT vNN   # the beats with open notes on that cut, and how each is re-rendered
  $W python3 -m $M cut-ready PROJECT vNN    # after the re-render: send the new cut (artifact-build first) and ping

Media never go public: R2 has no public URL, the Worker plays them only to Sid's Access sign-in, and names are
content hashes. Voice notes are kept under .state/studio/voice-notes/ (git-ignored), never committed.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.shared.paths import repo_root
from tools.shared.workspace_layout import resolve_layout


def _root_dir() -> Path:
    layout = resolve_layout()
    return layout.workspace_root if layout.mode == "split" else repo_root()


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
WRITER = "mac-sync"
COLLECTIONS = ["make", "cuts", "pings", "stages"]
LIVE = ("published", "measurement", "archived")
AV_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg"}
COVER_TYPES = (".png", ".jpg", ".jpeg", ".webp")
MAX_COVERS = 8
CAPTION_PLATFORMS = {"instagram": "instagram", "tiktok": "tiktok", "x": "x", "linkedin": "linkedin", "youtube": "youtube",
                     "threads": "threads", "shorts": "youtube-shorts"}
SKETCH_STYLES = ("sketchnote", "documentary")


def paths(root: Path | None = None) -> dict:
    if root is None:
        layout = resolve_layout()
        if layout.mode == "split":
            state = layout.state_dir
            return {
                "root": layout.workspace_root,
                "projects": layout.projects_dir,
                "cuts": state / "beat-review",
                "state": state / "studio",
                "media_map": state / "studio/cf-make-media.json",
                "voice": state / "studio/voice-notes",
                "waiting": layout.workspace_root / "waiting-on-creator.md",
            }
        root = repo_root()
    root = Path(root)
    state = root / ".state"
    return {"root": root, "projects": root / "workspace/1-Projects", "cuts": state / "beat-review",
            "state": state / "studio", "media_map": state / "studio/cf-make-media.json",
            "voice": state / "studio/voice-notes",
            "waiting": root / "workspace" / "2-Areas/content-creation/waiting-on-sid.md"}


def now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def safe_id(doc_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-.~:@+]", "-", doc_id)[:200]


def vnum(v: str) -> int:
    m = re.search(r"(\d+)", str(v))
    return int(m.group(1)) if m else 0


def load_yaml(path: Path) -> dict:
    import yaml
    try:
        d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return d if isinstance(d, dict) else {}


# ---------- stage and what it waits on ------------------------------------------------------------------------------

def stage_of(phase: str) -> str:
    from tools.pipeline.project_view import stage   # the one read every view shares (Studio, Make, the board)
    return stage(phase)


def cut_approved(approvals, version: str) -> bool:
    """True when the manifest records Sid's approval of this cut version (rough v05, rough-v9 and v05 all match v05).
    A newer cut than the one he approved is not approved."""
    said = (approvals or {}).get("rough_cut") if isinstance(approvals, dict) else None
    if not isinstance(said, str) or not said.strip().lower().startswith("approved"):
        return False
    want = re.search(r"(\d+)", str(version or ""))
    return bool(want) and int(want.group(1)) in {int(n) for n in re.findall(r"(?<![a-z0-9])v0*(\d+)(?!\d)", said.lower())}


def queued_projects() -> dict[str, str]:
    """Projects with a post still in the send queue, and when the first one goes: Sid already said send it, so
    nothing asks him again."""
    out: dict[str, str] = {}
    try:
        from tools.posting import post_queue as Q
        for i in Q.state().values():
            name = str((i.get("spec") or {}).get("project") or "")
            if i.get("status") == "queued" and name and str(i.get("at") or "") > Q.now().isoformat()[:10]:
                out[name] = min(out.get(name) or str(i["at"]), str(i["at"]))
    except Exception:
        pass
    return out


# What Sid looks at for each gate. A gate whose thing isn't written yet is the agent's move, not his (Sid, 2026-12-20:
# "there are several pages where it's like waiting on you? what should i be doing here").
GATE_FILES = {
    "topic_and_angle": ("angle-brief.md",),
    "script": ("short-script.json", "script.md", "script-working-draft.md"),
    "visual_direction": ("short-visual-plan.json", "visual-plan.md", "visual-plan-draft.md"),
}


def gate_ready(key: str, project: Path) -> bool:
    files = GATE_FILES.get(key)
    return files is None or any((project / f).is_file() for f in files)


# The gates Sid can settle from Studio's video page: Approve, or Ask for changes (make_requests applies the tap).
STUDIO_GATES = {"topic_and_angle": "the angle", "script": "the script", "visual_direction": "the visual plan"}
GATE_STAGE = {"topic_and_angle": "research", "script": "script", "visual_direction": "visuals"}
AGENT_WRITE_NEXT = {
    "topic_and_angle": "Write the angle brief",
    "script": "Draft the script",
    "visual_direction": "Plan the visuals",
}


def gate_of(phase: str, manifest: dict, project: Path) -> dict | None:
    """The gate this video waits on from Sid, when Studio can take his answer: key, what it is and the file it reads."""
    from tools.pipeline import progress as P
    gate = P.GATE.get(phase)
    approvals = manifest.get("approvals") if isinstance(manifest.get("approvals"), dict) else {}
    if not gate or gate[0] not in STUDIO_GATES or not P.pending(approvals.get(gate[0])) or not gate_ready(gate[0], project):
        return None
    return {"key": gate[0], "what": STUDIO_GATES[gate[0]], "stage": GATE_STAGE[gate[0]]}


def waits_and_next(name: str, manifest: dict, project: Path, waiting_text: str) -> tuple[list[str], str | None]:
    """What the project waits on from Sid and its next step, by the progress tool's own rules but computed now from
    the manifest (a progress file can be older than the manifest). The progress file's richer next line is used only
    when it was written from this exact manifest."""
    from tools.pipeline import progress as P
    phase = str(manifest.get("phase") or "")
    waits = []
    approvals = manifest.get("approvals") if isinstance(manifest.get("approvals"), dict) else {}
    gate = P.GATE.get(phase)
    if gate and P.pending(approvals.get(gate[0])) and gate_ready(gate[0], project):
        waits.append(f"{gate[1][0].upper()}{gate[1][1:]}")
    publish = manifest.get("publish") if isinstance(manifest.get("publish"), dict) else {}
    if phase in ("packaging", "publish_ready") and publish.get("requires_explicit_send_it") and not publish.get("url") and name not in queued_projects():
        waits.append("Say send it to post")
    slug = name.split("-", 3)[-1] if name.count("-") >= 3 else name
    title = str(manifest.get("working_title") or "").strip().lower()
    for line in waiting_text.splitlines():
        item = line.strip()
        if item.startswith(("- ", "* ")):
            low = item.lower()
            if name.lower() in low or slug.lower() in low or (len(title) > 12 and title in low):
                if gate and gate[0] == "topic_and_angle" and "angle" in low and waits[:1] == [f"{gate[1][0].upper()}{gate[1][1:]}"]:
                    continue   # the same ask as the angle gate, which Studio now answers on the page
                waits.append(item[2:].strip())
    try:
        waits += P.pitches(name)
    except Exception:  # noqa: BLE001 - the graphics bank is optional here
        pass
    short = manifest.get("format") == "youtube-short"
    route = (P.NEXT_SHORT if short else P.NEXT_LONG).get(phase)
    nxt = route
    rec = project / ".progress.json"
    if rec.is_file():
        try:
            r = json.loads(rec.read_text(encoding="utf-8"))
            text = (project / "content-manifest.yaml").read_text(encoding="utf-8")
            if r.get("manifest_sha256") == hashlib.sha256(text.encode()).hexdigest() and r.get("next"):
                first = str(r["next"][0])
                nxt = first.split(": ", 1)[1] if first.startswith(f"{phase}: ") else first
        except (OSError, ValueError):
            pass
    if gate and P.pending(approvals.get(gate[0])) and not gate_ready(gate[0], project) and gate[0] in AGENT_WRITE_NEXT:
        nxt = AGENT_WRITE_NEXT[gate[0]]
    return waits, plain(nxt)


def plain(step: str | None) -> str | None:
    """A next step in words for Sid: the skill and tool names after the colon or semicolon are for the agent."""
    if not step:
        return None
    s = re.split(r";\s", step, maxsplit=1)[0]
    s = re.sub(r"\s*\([^)]*(?:-video|-short|\.py|tools\.)[^)]*\)", "", s)
    head, sep, tail = s.partition(": ")
    if sep and re.fullmatch(r"[a-z0-9_-]+(?:[ ,+]+[a-z0-9_-]+)*(?: [A-Za-z ]+)?", tail.strip()) and re.search(r"[-_]", tail):
        s = head
    return s.strip() or None


# ---------- script, read-along, covers, captions --------------------------------------------------------------------

def read_along(project: Path) -> tuple[Path | None, list[dict]]:
    folder = project / "scratch/read-along"
    mp3s = sorted(folder.glob("read-along-*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True) if folder.is_dir() else []
    if not mp3s:
        return None, []
    md = mp3s[0].with_suffix(".md")
    paras = []
    if md.is_file():
        for line in md.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\*\*\[(\d+):(\d{2}(?:\.\d+)?)\]\*\*\s*(.+)$", line.strip())
            if m:
                paras.append({"t": int(m.group(1)) * 60 + float(m.group(2)), "text": m.group(3).strip()})
    return mp3s[0], paras


def script_text(project: Path) -> tuple[str | None, str | None]:
    for name in ("script.md", "script/script.md", "script-preview.md"):   # a preview is the draft before script.md
        p = project / name
        if p.is_file():
            text = p.read_text(encoding="utf-8")
            text = re.sub(r"(?s)^---\n.*?\n---\n", "", text)
            text = re.sub(r"(?s)<!--.*?-->", "", text).strip()
            return text[:60000], name
    return None, None


def covers(project: Path) -> list[Path]:
    found = []
    folder = project / "publish/cover"
    if folder.is_dir():
        found += [p for p in folder.iterdir() if p.suffix.lower() in COVER_TYPES and p.is_file()]
    master = project / "exports/master"
    if master.is_dir():
        found += [p for p in master.iterdir() if "cover" in p.name and p.suffix.lower() in COVER_TYPES]
    found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return found[:MAX_COVERS]


def captions(project: Path) -> list[dict]:
    folder = project / "publish/captions"
    out = []
    for p in sorted(folder.glob("*.txt")) if folder.is_dir() else []:
        head, _, rest = p.stem.partition("-")
        plat = CAPTION_PLATFORMS.get(head)
        if not plat:
            continue
        text = p.read_text(encoding="utf-8").strip()
        if text:
            out.append({"platform": plat, "label": rest.replace("-", " ") or None, "text": text[:8000]})
    return out


def platforms_of(manifest: dict, caps: list[dict]) -> list[str]:
    plats = []
    publish = manifest.get("publish") if isinstance(manifest.get("publish"), dict) else {}
    for v in (manifest.get("platforms"), manifest.get("target_platforms"), publish.get("platforms")):
        if isinstance(v, list):
            plats += [str(x) for x in v]
        elif isinstance(v, dict):
            plats += [str(x) for x in v]
    plats += [c["platform"] for c in caps]
    return list(dict.fromkeys(plats))


# ---------- media: images through studio_api's media store, video and audio through /api/make/media --------------

class Media:
    """Uploads (or, dry, only names) files for Studio. Images use the existing image store (/media/<sha>.jpg, small
    copies); video and audio use the Make store (/make-media/<sha>.<ext>). A path -> url cache keyed by size and
    mtime keeps the daily sync from re-reading hundreds of MB of cut copies."""

    def __init__(self, client=None, dry_run: bool = True, root: Path | None = None):
        self.client, self.dry_run, self.p = client, dry_run, paths(root)
        mp = self.p["media_map"]
        self.cache = json.loads(mp.read_text(encoding="utf-8")) if mp.is_file() else {}
        self.uploads: list[str] = []   # files sent (or, dry, that would be sent)
        self.image_files: dict[str, str] = {}

    def av(self, path: Path | None) -> str | None:
        if not path or not path.is_file() or path.suffix.lower() not in AV_TYPES:
            return None
        key = str(path.resolve())
        st = path.stat()
        hit = self.cache.get(key)
        if hit and hit.get("size") == st.st_size and hit.get("mtime_ns") == st.st_mtime_ns and (not self.dry_run or hit.get("sent")):
            return hit["url"]
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        name = h.hexdigest() + path.suffix.lower()
        url = f"/make-media/{name}"
        if not self.dry_run and self.client is not None:
            status, _ = self.client._req("HEAD", f"/api/make/media/{name}")
            if status == 404:
                status, res = self.client._req("PUT", f"/api/make/media/{name}", path.read_bytes(), AV_TYPES[path.suffix.lower()])
                if status != 200:
                    raise RuntimeError(f"PUT /api/make/media/{name}: {status} {res}")
                self.uploads.append(str(path))
            elif status != 200:
                raise RuntimeError(f"HEAD /api/make/media/{name}: {status}")
            self.cache[key] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "url": url, "sent": True}
        else:
            self.uploads.append(str(path))
            self.cache.setdefault(key, {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "url": url})
        return url

    def image(self, path: Path, known: dict) -> str | None:
        """A small JPEG copy through studio_api's image upload (the same store and naming as covers in #39)."""
        from tools.planning.calendar import studio_api, studio_data
        try:
            copy = studio_data.small_copy(path)
        except Exception:  # noqa: BLE001 - sips missing (not a Mac): skip the image rather than fail the sync
            return None
        rel = str(copy.relative_to(studio_data.ROOT)) if copy.is_relative_to(studio_data.ROOT) else str(copy)
        known, _ = studio_api.upload_media(None if self.dry_run else self.client, [rel], known, dry_run=self.dry_run, root=studio_data.ROOT)
        self.image_files[rel] = str(path)
        return known.get(rel)

    def frame(self, path: Path, known: dict) -> str | None:
        """A storyboard frame, already small: sent as it is (no second copy on disk), named by its content."""
        from tools.planning.calendar import studio_api
        root = self.p["root"]
        if not path.is_relative_to(root):
            return None
        rel = str(path.relative_to(root))
        known, _ = studio_api.upload_media(None if self.dry_run else self.client, [rel], known, dry_run=self.dry_run, root=root)
        if rel in known:
            self.image_files[rel] = str(path)
        return known.get(rel)

    def save(self):
        if self.dry_run:
            return
        self.p["media_map"].parent.mkdir(parents=True, exist_ok=True)
        self.p["media_map"].write_text(json.dumps(self.cache, indent=1, sort_keys=True), encoding="utf-8")


# ---------- documents -----------------------------------------------------------------------------------------------

def projects(root: Path | None = None) -> dict[str, Path]:
    base = paths(root)["projects"]
    return {p.name: p for p in sorted(base.glob("VID-*")) if (p / "content-manifest.yaml").is_file()}


def cut_dirs(root: Path | None = None) -> list[Path]:
    folder = paths(root)["cuts"]
    return sorted(d for d in folder.iterdir() if (d / "doc.json").is_file()) if folder.is_dir() else []


def newest_cut(name: str, root: Path | None = None) -> dict | None:
    """The newest review cut of a project that still has its video copy here: {version, duration, video}."""
    found = []
    for folder in cut_dirs(root):
        if folder.name.split("--")[0] != name:
            continue
        try:
            doc = json.loads((folder / "doc.json").read_text(encoding="utf-8"))
        except ValueError:
            continue
        video = folder / f"{folder.name}.mp4"
        if video.is_file():
            found.append({"version": doc.get("version") or folder.name.rsplit("--", 1)[-1], "duration": doc.get("duration"), "video": video, "beats": doc.get("beats")})
    return max(found, key=lambda c: vnum(c["version"])) if found else None


def ledger(project: Path) -> dict:
    p = project / "edit/notes-ledger.json"
    if not p.is_file():
        return {"versions": {}, "watches": [], "notes": []}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {"versions": {}, "watches": [], "notes": []}


def overlay_notes(doc: dict, led: dict) -> list[dict]:
    """The ledger's notes on this cut (and open ones from before), shaped as the Video Editor showed them."""
    ids = {b["id"]: b for b in doc.get("beats") or []}
    out = []
    for n in led.get("notes") or []:
        if n.get("version") != doc.get("version") and n.get("status") != "open":
            continue
        b = ids.get(n.get("beat"))
        how = next((h.get("how") or h.get("proposal") for h in reversed(n.get("history") or [])
                    if h.get("event") in ("fixed", "proposed")), n.get("how"))
        out.append({"id": n.get("id"), "version": n.get("version"), "t": n.get("t"), "kind": n.get("kind"),
                    "sid_said": n.get("sid_said"), "status": n.get("status"), "beat": n.get("beat"),
                    "beat_n": b["n"] if b else n.get("beat_n"), "via": n.get("via"), "how": how})
    return out


def cut_doc(folder: Path, media: Media, project: Path | None) -> dict:
    doc = json.loads((folder / "doc.json").read_text(encoding="utf-8"))
    cid = folder.name
    name = doc.get("project") or cid.split("--")[0]
    v = doc.get("version") or cid.rsplit("--", 1)[-1]
    body = {k: x for k, x in doc.items() if k not in ("video_url", "prev_video_url", "sound_urls")}
    body.update(id=cid, project=name, version=v)
    body["video_url"] = media.av(folder / f"{cid}.mp4")
    prev = doc.get("prev_version")
    body["prev_video_url"] = media.av(folder / f"{name}--{prev}.mp4") if prev else None
    sounds = {}
    for c in doc.get("cues") or []:
        s = c.get("sound")
        w = folder.parent / "sounds" / (str(s).replace("/", "--") + ".webm") if s else None
        if s and s not in sounds and w and w.is_file():
            sounds[s] = media.av(w)
    body["sound_urls"] = sounds
    if project is not None:
        led = ledger(project)
        if led.get("notes"):
            body["notes"] = overlay_notes(doc, led)
        body["beat_oks"] = sorted((led.get("studio") or {}).get("beat_oks", {}).get(v, []))
        rnd = (led.get("studio") or {}).get("rounds", {})
        src = next((r for r in rnd.values() if r.get("ready_as") == v), None)
        if src:
            body["round_of"], body["rerendered"] = src.get("version"), src.get("beats") or []
    return body


def last_moved(man: dict) -> str | None:
    """The day the project last changed phase (its newest phase_history entry), else the day it was created."""
    days = [str(m.get("at"))[:10] for m in man.get("phase_history") or [] if isinstance(m, dict) and m.get("at")]
    days = [d for d in days if len(d) == 10 and d[4] == "-"]
    created = str(man.get("created") or "")[:10]
    return max(days) if days else (created if len(created) == 10 and created[4] == "-" else None)


def series_of(man: dict) -> dict | None:
    """Which series a video belongs to and its place in it, from the manifest's series block, so Studio can group a
    series' cuts and say "Part 5 of 8" (Sid couldn't tell them apart in one long list)."""
    s = man.get("series")
    if not isinstance(s, dict) or not (s.get("id") or s.get("title")):
        return None
    def num(x):
        try:
            return int(x)
        except (TypeError, ValueError):
            return None
    return {"id": str(s.get("id") or s.get("title")), "title": str(s.get("title") or s.get("id")),
            "part": num(s.get("part")), "of": num(s.get("of"))}


def poster(folder: Path, cid: str, duration: float | None = None) -> Path | None:
    """A still from the cut (poster.jpg beside its video in .state, never in git), for items with no cover yet.
    Remade only when the video is newer. None without ffmpeg or the video."""
    mp4, out = folder / f"{cid}.mp4", folder / "poster.jpg"
    if not mp4.is_file():
        return None
    if out.is_file() and out.stat().st_mtime >= mp4.stat().st_mtime:
        return out
    if not shutil.which("ffmpeg"):
        return None
    at = min(1.5, (duration or 3) / 2)
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(mp4), "-frames:v", "1",
                        "-vf", "scale=360:-2", "-q:v", "4", str(out)], check=True, timeout=60)
    except (subprocess.SubprocessError, OSError):
        return None
    return out if out.is_file() else None


def build(media: Media, root: Path | None = None, known_images: dict | None = None) -> dict:
    p = paths(root)
    projs = projects(root)
    waiting_text = p["waiting"].read_text(encoding="utf-8") if p["waiting"].is_file() else ""
    known_images = known_images if known_images is not None else {}
    as_of = now_iso()
    cuts, by_project = [], {}
    for folder in cut_dirs(root):
        d = cut_doc(folder, media, projs.get(folder.name.split("--")[0]))
        d["_folder"] = folder
        cuts.append(d)
        by_project.setdefault(d["project"], []).append(d)
    for lst in by_project.values():
        lst.sort(key=lambda d: vnum(d["version"]), reverse=True)
    make, stages = [], []
    from tools.planning.calendar import studio_stages
    for name, proj in projs.items():
        man = load_yaml(proj / "content-manifest.yaml")
        phase = str(man.get("phase") or "research")
        live = phase in LIVE
        if live and not by_project.get(name):
            continue   # published with no cut review to look back at: Published shows it
        waits, nxt = ([], None) if live else waits_and_next(name, man, proj, waiting_text)
        latest = (by_project.get(name) or [None])[0]
        approved = bool(latest) and cut_approved(man.get("approvals"), latest["version"])
        if approved and not live:
            # He approved this cut, so a gate from before the cut (a visual plan) went by on the way here: it does not ask.
            from tools.pipeline import progress as P
            pending = P.pending
            gate = (P.GATE.get(phase) or (None, ""))[1]
            if phase not in ("packaging", "publish_ready") and gate:
                waits = [w for w in waits if w != f"{gate[:1].upper()}{gate[1:]}"]
            first = queued_projects().get(name)
            if first:
                nxt = f"Queued to post, first on {datetime.date.fromisoformat(first[:10]).strftime('%b %-d')}"
            elif not pending((man.get("approvals") or {}).get("packaging")) and phase != "packaging":
                nxt = "Cut and package approved; nothing is queued to post yet"
        if latest and not live and not approved:
            # A cut outranks the manifest's gate: what Sid acts on is the cut (Make shows it as "to review").
            v = latest["version"]
            fixing = sum(1 for n in latest.get("notes") or [] if n.get("version") == v and n.get("status") == "open")
            if fixing:
                nxt = f"Fix your {fixing} note{'s' if fixing != 1 else ''} on cut {v} and re-render those beats"
            else:
                # The phase gate (an angle, a script, a visual plan) is behind the cut: it went by on the way here.
                from tools.pipeline import progress as P
                gate = (P.GATE.get(phase) or (None, ""))[1]
                gate = f"{gate[:1].upper()}{gate[1:]}" if gate else None
                waits = [f"Review cut {v}"] + [w for w in waits if w not in (f"Review cut {v}", gate)]
                nxt = nxt if nxt and "reviews the cut" in nxt.lower() else "Sid reviews the cut"
        # What its Research and Visuals stages produced (the angle and claims; the storyboard with frames from the cut)
        st = studio_stages.build(proj, man, newest_cut(name, root), p["state"], as_of, upload=lambda f: media.frame(f, known_images))
        if st:
            stages.append(st)
        audio, paras = read_along(proj)
        text, source = script_text(proj)
        caps = captions(proj)
        cov, cov_still = [], None
        for c in covers(proj):
            url = media.image(c, known_images)
            if url:
                cov.append({"label": c.stem.replace("--", " · ").replace("-", " "), "url": url})
        if not cov and by_project.get(name):
            latest = by_project[name][0]
            still = poster(latest["_folder"], latest["id"], latest.get("duration"))
            url = media.image(still, known_images) if still else None
            if url:
                cov_still = {"url": url}
        fmt = str(man.get("format") or "")
        from tools.pipeline.project_view import view as project_view
        pv = project_view(man, name, proj)
        make.append({
            "id": name, "kind": "short" if "short" in fmt else "video", "format": fmt or None,
            "title": pv["title"],
            "phase": phase, "phase_label": phase.replace("_", " "), "stage": pv["stage"],
            "visual_style": man.get("visual_style"), "series": series_of(man),
            "idea": (man.get("idea_id") or (man.get("idea") if isinstance(man.get("idea"), str) else None)
                or ((man.get("editorial_intelligence") or {}).get("idea_id") if isinstance(man.get("editorial_intelligence"), dict) else None)),
            "waits_on": waits, "next": nxt, "cut_approved": approved,
            "gate": None if live or latest else gate_of(phase, man, proj), "updated": as_of[:10], "as_of": as_of,
            # when it last changed phase: Studio's board parks a video that has not moved in three weeks
            "moved": last_moved(man),
            "script": {"text": None if paras else text, "source": source, "audio": media.av(audio),
                       "paragraphs": paras, "read_at": datetime.datetime.fromtimestamp(audio.stat().st_mtime).isoformat(timespec="minutes") if audio else None},
            "covers": cov, "captions": caps, "platforms": platforms_of(man, caps),
            "media": {"url": cov[0]["url"]} if cov else cov_still,
            "cuts": [d["id"] for d in by_project.get(name, [])],
        })
    for d in cuts:
        d.pop("_folder", None)
    pings = []
    for d in cuts:
        if d.get("round_of"):
            pings.append({"kind": "cut_ready", "cut": d["id"], "project": d["project"], "version": d["version"],
                          "title": d.get("title"), "rerendered": d.get("rerendered") or [], "at": d.get("updated") or as_of})
    return {"as_of": as_of, "make": make, "cuts": cuts, "pings": pings, "stages": stages}


def writes_of(data: dict) -> list[dict]:
    w = [{"op": "set", "collection": "make", "doc_id": safe_id(d["id"]), "body": d} for d in data["make"]]
    w += [{"op": "set", "collection": "cuts", "doc_id": safe_id(d["id"]), "body": d} for d in data["cuts"]]
    w += [{"op": "set", "collection": "stages", "doc_id": safe_id(d["id"]), "body": d} for d in data.get("stages") or []]
    w += [{"op": "set", "collection": "pings", "doc_id": safe_id(f"cut-ready--{p['cut']}"), "body": p} for p in data["pings"]]
    return w


def sync_writes(client, dry_run: bool, known_images: dict, root: Path | None = None) -> tuple[list[dict], dict]:
    """For studio_api sync: the Make collections' writes (media uploaded first) and a summary.
    These writes replace make/cuts/pings, and the cut reviews are git-ignored (Mac only), so a clone sends nothing."""
    if not cut_dirs(root):
        raise RuntimeError("no cut reviews here (not the Mac?): Make not sent, Studio keeps its last documents")
    media = Media(client, dry_run=dry_run, root=root)
    data = build(media, root, known_images)
    media.save()
    return writes_of(data), {"make": len(data["make"]), "cuts": len(data["cuts"]), "pings": len(data["pings"]), "stages": len(data["stages"]),
                             "media_uploaded": len(media.uploads), "cuts_without_video": sum(1 for c in data["cuts"] if not c.get("video_url"))}


# ---------- Sid's notes coming back ---------------------------------------------------------------------------------

def transcribe(path: Path) -> str | None:
    """Local whisper (the same model read_along checks with); None when it isn't installed."""
    from tools.presenter.voice import read_along as RA
    try:
        return RA.heard(path) or None
    except Exception:  # noqa: BLE001
        return None


def file_notes(doc: dict, project: Path, voice_dir: Path, fetch=None, hear=transcribe) -> dict:
    """File one `cutnotes` document in the project's notes ledger. Returns what was filed and the beats to re-render.
    `fetch(url) -> bytes` gets a voice note from Studio; `hear(path) -> text|None` transcribes it."""
    from tools.editing.longform import notes_ledger as NL
    led = NL.load(str(project))
    v = doc.get("version")
    if v not in led["versions"]:
        led["versions"][v] = {"plan": None, "render": None, "registered_by": "studio pull-notes"}
    studio = led.setdefault("studio", {})
    seen = set(studio.setdefault("filed", []))
    did = doc["_doc_id"]
    if did in seen:
        return {"doc": did, "already": True, "added": [], "beats": [], "oks": []}
    added, beats, oks = [], [], []
    for it in doc.get("items") or []:
        beat = it.get("beat")
        if it.get("kind") == "ok":
            studio.setdefault("beat_oks", {}).setdefault(v, [])
            if beat and beat not in studio["beat_oks"][v]:
                studio["beat_oks"][v].append(beat)
            oks.append(beat)
            continue
        said = (it.get("said") or "").strip()
        audio_path = None
        if it.get("audio") and fetch is not None:
            name = str(it["audio"]).rsplit("/", 1)[-1]
            if re.fullmatch(r"[a-f0-9]{64}\.(webm|mp4|m4a|ogg|wav)", name):
                voice_dir.mkdir(parents=True, exist_ok=True)
                audio_path = voice_dir / name
                if not audio_path.is_file():
                    audio_path.write_bytes(fetch(name))
                if not said:
                    said = (hear(audio_path) or "").strip()
        if not said:
            said = f"(voice note, not transcribed: {audio_path or it.get('audio')})"
        t = float(it.get("t") or 0)
        n = NL.add_note(led, v, NL.fmt(t), said, "other", via="Studio Make tab (Sid)" + (", spoken" if it.get("audio") else ""), beat=beat)
        n["studio_doc"] = did
        if audio_path:
            n["voice_note"] = str(audio_path)
        if it.get("t_end") is not None:
            n["t_end"] = float(it["t_end"])
        added.append(n["id"])
        if beat and beat not in beats:
            beats.append(beat)
    rounds = studio.setdefault("rounds", {})
    r = rounds.setdefault(v, {"version": v, "beats": [], "sent_at": doc.get("sent_at")})
    r["beats"] = sorted(set(r["beats"]) | set(beats), key=lambda b: vnum(b))
    studio["filed"] = sorted(seen | {did})
    NL.save(str(project), led)
    return {"doc": did, "cut": doc.get("cut"), "version": v, "added": added, "beats": beats, "oks": oks}


def rerender_plan(project: Path, v: str, root: Path | None = None) -> dict:
    """Only the beats with open notes on this cut are re-rendered; every other beat is kept as it is."""
    led = ledger(project)
    open_notes = [n for n in led.get("notes") or [] if n.get("version") == v and n.get("status") == "open"]
    beats = sorted({n["beat"] for n in open_notes if n.get("beat")}, key=vnum)
    unplaced = [n["id"] for n in open_notes if not n.get("beat")]
    man = load_yaml(project / "content-manifest.yaml")
    style = man.get("visual_style")
    if style in SKETCH_STYLES:
        how = "rebuild each noted beat's page and reassemble the cut (edit-vertical-short review round); other pages stay"
        cmds = [f"edit-vertical-short: rebuild beat {b} of {project.name} {v}" for b in beats]
    else:
        how = "re-render each noted beat and splice it in (compose-editorial-short review rounds)"
        win = {}
        cut = paths(root)["cuts"] / f"{project.name}--{v}" / "doc.json"
        if cut.is_file():
            win = {b["id"]: (b["start"], b["end"]) for b in json.loads(cut.read_text(encoding="utf-8")).get("beats") or []}
        cmds = [f"python3 -m tools.editing.editorial.splice_beat beat assets/motion/<short>/scenes.json --build <build> "
                f"--old <{v} review render> --from {win.get(b, ('?', '?'))[0]} --to {win.get(b, ('?', '?'))[1]} --out <new render>"
                for b in beats]
    return {"project": project.name, "version": v, "style": style, "rerender": beats, "keep_all_other_beats": True,
            "notes": [n["id"] for n in open_notes], "notes_without_beat": unplaced, "how": how, "steps": cmds,
            "rules": ["propose each fix to Sid first and render on his OK", "never re-render paid narration or twin clips without his OK",
                      "script wording is Sid's: a words note goes to write-short-script"]}


def c_build(a) -> int:
    media = Media(None, dry_run=True)
    data = build(media)
    print(json.dumps({"as_of": data["as_of"], "make": [{k: d[k] for k in ("id", "phase", "stage", "waits_on", "next", "cuts")} for d in data["make"]],
                      "cuts": len(data["cuts"]), "pings": len(data["pings"]), "media_to_upload": len(media.uploads),
                      "cuts_without_video": [c["id"] for c in data["cuts"] if not c.get("video_url")]}, indent=1, ensure_ascii=False))
    return 0


def send(client, dry_run: bool) -> dict:
    """Send the Make collections (make, cuts, pings) to Studio. `client` is None on a dry run."""
    from tools.planning.calendar import studio_api
    mm = paths()["state"] / studio_api.MEDIA_MAP_NAME
    known = json.loads(mm.read_text(encoding="utf-8")) if mm.is_file() else {}
    writes, summary = sync_writes(client, dry_run, known)
    if not dry_run:
        mm.write_text(json.dumps(known, indent=1, sort_keys=True), encoding="utf-8")
        res = client.send_batch(WRITER, int(time.time() * 1000), writes, replace=COLLECTIONS)
        summary["parts"] = len(res)
    return {"ok": True, "dry_run": dry_run, "writes": len(writes), **summary}


def c_sync(a) -> int:
    from tools.planning.calendar import studio_api
    print(json.dumps(send(None if a.dry_run else studio_api.Client(a.url), a.dry_run)))
    return 0


def c_pull_notes(a) -> int:
    from tools.planning.calendar import studio_api
    client = studio_api.Client(a.url)
    docs = client.call("GET", "/api/docs/cutnotes")["docs"]
    projs = projects()
    out = []

    def fetch(name: str) -> bytes:
        req = studio_api.urllib.request.Request(client.url + f"/api/make/voice/{name}", headers={
            "CF-Access-Client-Id": client.client_id, "CF-Access-Client-Secret": client.secret, "User-Agent": studio_api.USER_AGENT})
        with studio_api.urllib.request.urlopen(req, timeout=client.timeout) as res:
            return res.read()

    for row in docs:
        body = dict(row["body"], _doc_id=row["id"])
        proj = projs.get(body.get("project") or str(body.get("cut", "")).split("--")[0])
        if not proj:
            out.append({"doc": row["id"], "error": "no such project here"})
            continue
        if a.dry_run:
            out.append({"doc": row["id"], "cut": body.get("cut"), "would_file": len(body.get("items") or []),
                        "beats": sorted({i.get("beat") for i in body.get("items") or [] if i.get("kind") != "ok"} - {None})})
            continue
        res = file_notes(body, proj, paths()["voice"], fetch=fetch)
        client.call("POST", f"/api/docs/cutnotes/{row['id']}/ack", {"version": row["version"], "delete": True})
        res["plan"] = rerender_plan(proj, body.get("version"))
        out.append(res)
    told = None
    if not a.dry_run and any(r.get("added") or r.get("oks") for r in out):
        # Filing deleted the documents from Studio, so the cut page would go quiet until the next hourly sync.
        # Send the cuts now: each carries its open notes, and the page says "Being fixed".
        try:
            told = send(client, False)["ok"]
        except Exception as e:  # noqa: BLE001  the notes are filed either way; the next sync tells Studio
            told = f"not sent: {e}"
    print(json.dumps({"ok": True, "dry_run": a.dry_run, "docs": len(docs), "filed": out, "studio_told": told}, indent=1, ensure_ascii=False))
    return 0


def c_rerender_plan(a) -> int:
    proj = projects().get(a.project) or Path(a.project).resolve()
    print(json.dumps(rerender_plan(proj, f"v{vnum(a.v):02d}"), indent=1, ensure_ascii=False))
    return 0


def mark_ready(project: Path, prev: str, new: str) -> dict | None:
    """Record that `new` is the re-render of `prev` after Sid's Studio notes; the next sync carries the ping."""
    from tools.editing.longform import notes_ledger as NL
    led = NL.load(str(project))
    r = (led.get("studio") or {}).get("rounds", {}).get(prev)
    if not r:
        return None
    r["ready_as"], r["ready_at"] = new, now_iso()
    NL.save(str(project), led)
    return r


def c_cut_ready(a) -> int:
    """The new cut is built (`beat_review artifact-build PROJECT vNN` wrote its doc and small copy): tie it to the round
    of notes it answers and send the Make collections, which carries the cut_ready ping (#50 turns it into a push)."""
    proj = projects().get(a.project) or Path(a.project).resolve()
    v = f"v{vnum(a.v):02d}"
    prev = a.after or f"v{vnum(v) - 1:02d}"
    if not (paths()["cuts"] / f"{proj.name}--{v}" / "doc.json").is_file():
        raise SystemExit(f"no cut document for {proj.name} {v}: run python3 -m tools.review.cuts.beat_review artifact-build {proj} {v} first")
    r = mark_ready(proj, prev, v)
    if not r:
        print(json.dumps({"warning": f"no Studio notes round on {prev}; the cut goes up without a ping"}))
    a.dry_run = getattr(a, "dry_run", False)
    return c_sync(a)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help="Studio's address (default: STUDIO_URL or the live one)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("build")
    s = sp.add_parser("sync"); s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("pull-notes"); s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("rerender-plan"); s.add_argument("project"); s.add_argument("v")
    s = sp.add_parser("cut-ready"); s.add_argument("project"); s.add_argument("v"); s.add_argument("--after", help="the version the notes were on (default: the one before)")
    a = ap.parse_args()
    return {"build": c_build, "sync": c_sync, "pull-notes": c_pull_notes, "rerender-plan": c_rerender_plan, "cut-ready": c_cut_ready}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
