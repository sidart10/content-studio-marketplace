#!/usr/bin/env python3
"""Studio: the one page the creator opens for content. Four tabs:
Ideas (the ideas run writes those collections), Calendar, In production and Published. This script builds the data
for the last three from the banks that already own it, and turns it into ArtifactData batches for the page's database.
The page's layout stays fixed; runs only change its data.

Run from the workspace root:

  S=tools.planning.calendar.studio_data
  python3 -m $S build                         # .state/studio/studio-data.json + .state/studio/media/*.jpg to upload
  python3 -m $S pending-media                 # media files not uploaded to the page yet (JSON list of paths)
  python3 -m $S record-media --map FILE.json  # {"<media path>": "<asset url>"} from the Artifact asset upload result
  python3 -m $S sync-batch --versions V.json --out-prefix .state/studio/batch [--live .state/studio/live] [--date YYYY-MM-DD]

Sources: the content calendar bank (every post on every platform, its caption, date, status and latest numbers), the
published-content bank (releases), each VID project's manifest (phase, format, title, idea) and its exports/master
covers and thumbnails, and stand-alone posts (social-derivatives standalone_post.py). Media are small JPEG copies of
finished covers and thumbnails only (already public), plus the approved channel profile picture.

Collections: `pieces` (one per post per platform, with its preview data), `projects` (one per video or stand-alone
post, with its stage), `meta/studio`. `sync-batch` writes 50 per batch with if_version and deletes pieces and projects
that no longer exist.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import re
import statistics
import shutil
import subprocess
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root

from tools.shared.io import atomic_write_json  # noqa: E402
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402
from tools.shared.workspace_layout import creator_profile, resolve_layout  # noqa: E402

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402

HERE = Path(__file__).resolve().parent


def _root_dir() -> Path:
    override = globals().get("ROOT")
    if override is not None:
        return Path(override)
    layout = resolve_layout()
    return layout.workspace_root if layout.mode == "split" else engine_root()


def _state_dir() -> Path:
    override = globals().get("STATE")
    if override is not None:
        return Path(override)
    return resolve_layout().state_dir / "studio"


def _media_dir() -> Path:
    override = globals().get("MEDIA")
    if override is not None:
        return Path(override)
    return _state_dir() / "media"


def _assets_path() -> Path:
    override = globals().get("ASSETS")
    if override is not None:
        return Path(override)
    return _state_dir() / "assets.json"


def _data_path() -> Path:
    override = globals().get("DATA")
    if override is not None:
        return Path(override)
    return _state_dir() / "studio-data.json"


def _projects_dir() -> Path:
    override = globals().get("PROJECTS")
    if override is not None:
        return Path(override)
    return resolve_layout().projects_dir


def _standalone_dir() -> Path:
    override = globals().get("STANDALONE")
    if override is not None:
        return Path(override)
    layout = resolve_layout()
    name_dir = "standalone-posts" if layout.mode == "split" else "PROJ-2026-10-standalone-posts"
    return layout.projects_dir / name_dir


def _profile_pic() -> Path:
    return resolve_layout().brand_dir / "channel-upload/2-profile-picture.png"


def _thumb_studio_dir() -> Path:
    return resolve_layout().banks_dir / "thumbnail-studio/videos"


def _queue_path() -> Path:
    override = globals().get("QUEUE")
    if override is not None:
        return Path(override)
    return resolve_layout().post_queue_path


def _release_history_path() -> Path:
    override = globals().get("RELEASE_HISTORY")
    if override is not None:
        return Path(override)
    return resolve_layout().releases_path.parent / "history.jsonl"


def _accounts() -> dict[str, str]:
    override = globals().get("ACCOUNTS")
    if override is not None:
        return override
    profile = creator_profile()
    handles = dict(profile.get("handles") or {})
    if "youtube" in handles and "youtube-shorts" not in handles:
        handles["youtube-shorts"] = handles["youtube"]
    return handles


def _account_aliases() -> dict[str, tuple[str, ...]]:
    override = globals().get("ACCOUNT_ALIASES")
    if override is not None:
        return override
    return dict(creator_profile().get("account_aliases") or {})


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "STATE":
        return _state_dir()
    if name == "MEDIA":
        return _media_dir()
    if name == "ASSETS":
        return _assets_path()
    if name == "DATA":
        return _data_path()
    if name == "PROJECTS":
        return _projects_dir()
    if name == "STANDALONE":
        return _standalone_dir()
    if name == "PROFILE":
        return _profile_pic()
    if name == "THUMB_STUDIO":
        return _thumb_studio_dir()
    if name == "QUEUE":
        return _queue_path()
    if name == "RELEASE_HISTORY":
        return _release_history_path()
    if name == "ACCOUNTS":
        return _accounts()
    if name == "ACCOUNT_ALIASES":
        return _account_aliases()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


PAGE = ""
# The page's stage columns, in order, from validate_episode.py PHASE_TO_STAGE (production folds into visuals).
COLUMNS = [("research", "Research"), ("script", "Script"), ("visuals", "Visuals"), ("edit", "Edit"),
           ("packaging", "Package"), ("publish", "Ready to post"), ("live", "Live")]
STAGE_TO_COLUMN = {"research": "research", "script": "script", "visuals": "visuals", "production": "visuals",
                   "edit": "edit", "packaging": "packaging", "publish": "publish"}
LIVE = ("published", "measurement", "archived")
VERTICAL = ("youtube-shorts", "instagram", "tiktok")


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def humanize(vid: str) -> str:
    return re.sub(r"^(VID|POST)-\d{4}-\d{2}-", "", vid).replace("-", " ").capitalize()


def project_title(proj: Path, cal=None) -> str:
    """The same title the board and the Make tab show (tools/pipeline/project_view.py): one read of the manifest."""
    from tools.pipeline.project_view import read
    return read(proj)["title"]


def project_status(proj: Path, man: dict | None = None) -> dict:
    """What Studio's projects collection says about one project: title, phase and column, from project_view (the
    board reads the same; tools/workspace/tests/test_status_agree.py fails when they differ)."""
    from tools.pipeline.project_view import read, view
    v = view(man, proj.name, proj) if man is not None else read(proj)
    return {"title": v["title"], "phase": v["phase"].replace("_", " "), "column": v["stage"]}


def masters(proj: Path) -> list[Path]:
    """Finished covers and thumbnails, best source first: the promoted masters, then the thumbnail studio's finals
    (registered after its likeness and honesty checks, so safe to show), then the project's publish/cover files.
    Concept renders and footage stills are never used: they may hold unapproved likeness or family frames."""
    folder = proj / "exports/master"
    out = sorted(p for p in folder.glob("*.png") if "--cover" in p.name or "--thumbnail" in p.name) if folder.is_dir() else []
    if not out:
        finals = _thumb_studio_dir() / proj.name / "finals"
        out = sorted(finals.glob("*.png")) if finals.is_dir() else []
    if not out:
        out = sorted(p for p in list((proj / "publish/cover").glob("cover-*.png")) + list((proj / "publish").glob("cover-*.png"))
                     if "covers-" not in p.name)
    return out


def pick_media(files: list[Path], asset: str | None, vertical: bool) -> Path | None:
    aspect = "9x16" if vertical else "16x9"
    def rank(p: Path) -> tuple:
        n = p.name
        return (0 if asset and n.startswith(asset + "--") else 1, 0 if aspect in n else 1,
                0 if "--thumbnail" in n else 1, 1 if re.search(r"--cover-[b-z]--", n) else 0, n)
    pool = sorted(files, key=rank)
    if not pool:
        return None
    best = pool[0]
    if asset and not best.name.startswith(asset + "--") and aspect not in best.name:
        return None
    return best


def slides_for(proj: Path | None, asset: str | None) -> list[Path]:
    """The real images of a carousel or a quote-card set (social-derivatives output), so the preview shows them."""
    if not proj or not asset:
        return []
    social = proj / "publish/social"
    if asset.startswith("carousel-"):
        return sorted((social / "carousels" / asset[len("carousel-"):] / "png").glob("slide-*.png"))[:10]
    if asset.endswith("--carousel"):
        return sorted((social / "carousels" / asset[: -len("--carousel")] / "png").glob("slide-*.png"))[:10]
    if asset == "quote-cards":
        return sorted((social / "cards" / "png").glob("*.png"))[:6]
    return []


POST_PLATFORM = {"youtube-shorts": "youtube", "youtube": "youtube", "x": "x", "linkedin": "linkedin", "instagram": "instagram", "tiktok": "tiktok"}
MUSE_FILE = {"x": "x.txt", "linkedin": "linkedin.txt", "instagram": "instagram.txt", "tiktok": "tiktok.txt", "youtube": "youtube-description.txt"}


def post_spec(proj: Path | None, platform: str | None, asset: str | None, status: str | None) -> dict | None:
    """What post_content.py would send for a piece not live yet: the newest promoted master (the music master when
    there is one, Sid 2026-10-18 "one music master"), the platform's caption file, and for carousels the slides or
    PDF. None when something is missing; `post_content.py plan` checks the rest before anything is queued."""
    if not proj or status in ("posted", None) or platform not in POST_PLATFORM:
        return None
    plat = POST_PLATFORM[platform]
    muse = proj / "publish/muse"
    caption = muse / MUSE_FILE[plat]
    if not caption.is_file():   # newer projects keep their captions in publish/captions/ (youtube.txt is the description)
        caption = proj / "publish/captions" / ("youtube.txt" if plat == "youtube" else MUSE_FILE[plat])
    if asset and (asset.startswith("carousel-") or asset.endswith("--carousel")):
        slug = asset.replace("carousel-", "", 1).replace("--carousel", "")
        folder = proj / "publish/social/carousels" / slug
        cap = folder / f"{plat}.txt"   # the post's own caption; the copy/*.md files hold whole drafts, not one caption
        if not cap.is_file():
            return None
        if plat == "linkedin" and (folder / f"{slug}.pdf").is_file():
            return {"project": proj.name, "platform": plat, "document": str((folder / f"{slug}.pdf").relative_to(proj)), "caption_file": str(cap.relative_to(proj))}
        if plat == "instagram":
            slides = sorted((folder / "png").glob("slide-*.png"))[:10]
            if len(slides) >= 2:
                return {"project": proj.name, "platform": plat, "images": [str(x.relative_to(proj)) for x in slides], "caption_file": str(cap.relative_to(proj))}
        return None
    if not caption.is_file():
        return None
    if plat == "x":
        return {"project": proj.name, "platform": "x", "caption_file": str(caption.relative_to(proj))}   # text only through treg
    short = platform in ("youtube-shorts", "instagram", "tiktok") or any("9x16" in f.name for f in (proj / "exports/master").glob("*--publish-master--*.mp4"))
    aspect = "9x16" if short else "16x9"
    pool = [f for f in (proj / "exports/master").glob(f"*--publish-master--{aspect}--r*.mp4") if not asset or f.name.startswith(asset + "-")]
    if not pool:
        return None
    if not asset:   # the video's own post: its main master is the longest one, not a cut-down
        biggest = max(f.stat().st_size for f in pool)
        pool = [f for f in pool if f.stat().st_size >= biggest * 0.9]
    pick = max(pool, key=lambda f: ("-music--" in f.name, "-youtube--" in f.name and plat == "youtube", f.name))
    spec = {"project": proj.name, "platform": plat, "master": str(pick.relative_to(proj)), "caption_file": str(caption.relative_to(proj))}
    if plat == "youtube":
        title = muse / "youtube-title.txt"
        if not title.is_file():
            title = proj / "publish/captions/youtube-title.txt"
        if not title.is_file():
            return None
        spec["title_file"] = str(title.relative_to(proj))
    return spec


REPLY_KEY = {"x": "reply", "linkedin": "first_comment"}


def standalone_spec(post_id: str, platform: str | None, status: str | None, root: Path | None = None) -> tuple[dict | None, str | None]:
    """A standalone post (PROJ-2026-10-standalone-posts/posts/POST-*) on X or LinkedIn: its approved body from
    publish/social/, its picture, and the source link as the self-reply or first comment. Returns (spec, why_not)."""
    import yaml
    root = root or _standalone_dir()
    folder = root / "posts" / post_id
    if status in ("posted", None) or platform not in ("x", "linkedin") or not (folder / "post.yaml").is_file():
        return None, None
    plan = ((yaml.safe_load((folder / "post.yaml").read_text(encoding="utf-8")) or {}).get("platforms") or {}).get(platform) or {}
    body = plan.get("body")
    if not body or not (root / body).is_file():
        return None, "its approved text isn't in publish/social yet"
    spec = {"project": root.name, "platform": platform, "caption_file": body}
    img = (plan.get("image") or {}).get("path")
    if img:
        pic = folder / img
        if not pic.is_file():
            return None, f"its picture {img} is missing"
        spec["images"] = [str(pic.relative_to(root))]
        if platform == "linkedin" and (plan["image"].get("alt") or "").strip():
            spec["alt_text"] = plan["image"]["alt"].strip()   # LinkedIn takes the picture's alt text; X's client has no field for it
    link = plan.get(REPLY_KEY[platform])
    if link:
        reply = Path(body).parent / f"{platform}-reply.txt"
        if not (root / reply).is_file():
            return None, f"its {'first comment' if platform == 'linkedin' else 'self-reply'} with the link isn't written yet"
        spec["reply_file"] = str(reply)
    return spec, None


def caption_of_live_reel(pieces: list[dict]) -> None:
    """A video's caption pieces (`<sN>-instagram-caption`, `-tiktok-caption`, `-youtube-description`) are the words of
    its Short, not posts of their own: once the Short is live on that platform they are live too, never "Ready to post"."""
    fam = lambda pl: "youtube" if pl in ("youtube", "youtube-shorts") else pl
    live = {(p["project"], fam(p["platform"])): p for p in pieces if p.get("status") == "posted" and p.get("url")}
    for p in pieces:
        asset = p["id"].split(":")[1] if p["id"].count(":") >= 1 else ""
        if p.get("status") in ("ready", "approved", "scheduled") and re.search(r"-(caption|description)$", asset):
            src = live.get((p["project"], fam(p["platform"])))
            if src:
                p.update(status="posted", url=src["url"], date=p.get("date") or src.get("date"))
                p.pop("post_spec", None)
                p.pop("check", None)


RELEASE_ID = re.compile(r"^(x|linkedin|instagram|tiktok|youtube|threads)-[A-Za-z0-9_-]{6,}$")   # an unmatched post's id, not a name
KIND = {"text-post": "Post", "post": "Post", "thread": "Thread", "image": "Image", "quote-card": "Quote card", "long-post": "Post",
        "article": "Article", "long": None, "long-form": None}


def piece_label(asset: str | None, fmt: str | None = None) -> str | None:
    """A short name for one piece of a project (a Short cut, a carousel, a post), so the calendar can tell them apart.
    The kind comes from the post's form (releases.yaml / packaging), never assumed to be a Short."""
    if asset in ("quote-cards",):
        return "Quote cards"
    f = str(fmt or "").lower()
    kind = "Carousel" if "carousel" in (asset or "") or f.startswith("carousel") else KIND.get(f, "Short" if f in ("short", "reel", "clip", "") else f.replace("-", " ").capitalize())
    if not asset or asset in ("short", "None") or asset.startswith("social-copy") or asset in ("longform-native", "longform", "explainer", "explainer-music", "vlog"):
        return None if kind in (None, "Short") else kind
    if RELEASE_ID.match(asset):
        return kind
    name = re.sub(r"--(text-post|thread|image|carousel|reel|short)$", "", asset)
    name = re.sub(r"^s\d+-|^carousel-|-(music|youtube)$", "", name).replace("-", " ").strip()
    if not kind:
        return None
    if kind != "Short" and name.lower().replace(" ", "") in ("x" + kind.lower().replace(" ", ""), "xtextpost", "linkedinpost", "textpost", "post"):
        return kind
    return f"{kind}: {name}" if name else kind


def project_files(proj: Path) -> list[dict]:
    """What a project is made of, for Studio's project drawer: the script and post captions as text (they open in the
    page), the newest masters, covers and social pieces as names with size and date (their bytes stay on the Mac)."""
    out: list[dict] = []
    left = [24000]   # keep one project document small

    def add(path: Path, label: str, text: bool = False):
        if not path.is_file():
            return
        st = path.stat()
        f = {"label": label, "path": str(path.relative_to(proj)), "updated": datetime.date.fromtimestamp(st.st_mtime).strftime("%b %-d")}
        if text and left[0] > 0:
            body = path.read_text(encoding="utf-8", errors="replace").strip()[:min(6000, left[0])]
            left[0] -= len(body)
            f["text"] = body
        else:
            f["size"] = f"{st.st_size / 1e6:.1f} MB" if st.st_size > 1e6 else f"{max(1, st.st_size // 1000)} KB"
        out.append(f)

    add(proj / "script.md", "Script", True)
    for folder in ("publish/captions", "publish/muse"):
        for f in sorted((proj / folder).glob("*.txt")):
            name = f.stem.replace("youtube-description", "youtube").replace("-", " ")
            add(f, f"Caption: {name.replace('youtube title', 'YouTube title').capitalize()}", True)
    master = proj / "exports/master"
    newest: dict[str, Path] = {}
    for f in sorted(master.glob("*--publish-master--*.mp4")):   # newest revision of each scene and aspect
        newest[re.sub(r"--r\d+\.mp4$", "", f.name)] = f
    for key, f in sorted(newest.items()):
        add(f, "Master: " + key.replace("--publish-master--", " ").replace("-", " "))
    covers: dict[str, Path] = {}
    for f in sorted(master.glob("*--cover*.png")):   # newest revision of each cover
        covers[re.sub(r"--r\d+$", "", f.stem)] = f
    for key, f in sorted(covers.items()):
        add(f, "Cover: " + key.split("--", 1)[1].replace("--", " ").replace("-", " "))
    for f in sorted((proj / "publish/social").glob("*/*/*.pdf"))[:6]:
        add(f, "Carousel PDF: " + f.stem.replace("-", " "))
    add(proj / "publish/publish-package.md", "Publish package", True)
    return out


def queued_posts(pieces: list[dict], projs: dict, titles: dict) -> None:
    """Posts waiting in publish-video's post queue (post_queue.py) show as scheduled at their time: the matching piece
    that isn't live yet takes the slot, otherwise the queue entry is its own piece."""
    qpath = _queue_path()
    if not qpath.is_file():
        return
    state: dict[str, dict] = {}
    for line in qpath.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        if e["event"] == "queued":
            state[e["id"]] = dict(e, status="queued")
        elif e["id"] in state:
            state[e["id"]]["status"] = e["event"]
    for q in state.values():
        if q["status"] != "queued":
            continue
        spec, at = q["spec"], datetime.datetime.fromisoformat(q["at"]).astimezone()
        plat = spec["platform"]
        cal_plat = "youtube-shorts" if plat == "youtube" and "9x16" in str(spec.get("master")) else plat
        match = next((p for p in pieces if p["project"] == spec["project"] and p["platform"] in (plat, cal_plat)
                      and p["status"] not in ("posted", "scheduled")), None)
        if not match:
            match = {"id": f"{spec['project']}:queue-{q['id']}", "project": spec["project"], "title": titles.get(spec["project"]) or humanize(spec["project"]),
                     "label": None, "platform": cal_plat, "format": "short" if "9x16" in str(spec.get("master")) else None,
                     "account": _accounts().get(cal_plat), "caption": None, "media": None, "slides": [], "metrics": {}, "url": None,
                     "pillar": None, "stage": None}
            proj = projs.get(spec["project"])
            cap = proj / spec["caption_file"] if proj and spec.get("caption_file") else None
            if cap and cap.is_file():
                match["caption"] = cap.read_text(encoding="utf-8").strip()[:4000]
            pieces.append(match)
        if not match.get("label") and spec.get("master"):
            scene = Path(spec["master"]).name.split("--publish-master--")[0]
            match["label"] = piece_label(scene, "short" if "9x16" in spec["master"] else "long")
        match.update(status="scheduled", date=at.date().isoformat(), time=at.strftime("%H:%M"), queue=q["id"])
        match.pop("post_spec", None)


def scheduled_elsewhere(pieces: list[dict], projs: dict, titles: dict) -> None:
    """Posts waiting in a platform's own scheduler (set up through Muse or by hand; posting-queue.json) show on their
    day as scheduled, unless that piece is already live or scheduled on that platform."""
    mp = load("match_posts", engine_root() / "tools/posting/match_posts.py")
    today = datetime.date.today().isoformat()
    for vid, proj in projs.items():
        for m in mp.muse_schedule(proj):
            if m["at"][:10] < today:
                continue   # its day has passed: the daily check finds it live (or reports it missing)
            cal = "youtube-shorts" if m["platform"] == "youtube" else m["platform"]
            if any(p["project"] == vid and p["platform"] in (cal, m["platform"]) and p["status"] in ("posted", "scheduled")
                   and (m["asset"] in p["id"].split(":") or (p.get("label") or "") == piece_label(m["asset"], "short")) for p in pieces):
                continue
            pieces.append({"id": f"{vid}:{m['asset']}:{cal}:sched", "project": vid, "title": titles.get(vid) or humanize(vid),
                           "label": piece_label(m["asset"], "short"), "platform": cal, "format": "short", "status": "scheduled",
                           "date": m["at"][:10], "time": (m["at"][11:16] if m["at"][11:16] not in ("", "00:00") else None), "url": None, "account": _accounts().get(cal),
                           "caption": None, "media": None, "slides": [], "metrics": {}, "pillar": None, "stage": None,
                           "via": f"in the {m['platform']} scheduler ({m['via']})"})


FORM_NAME = {"short": "Shorts and Reels", "long": "Long videos", "carousel": "Carousels", "text-post": "Text posts",
             "thread": "Threads", "image": "Images", "reel": "Shorts and Reels"}


def analytics(titles: dict, releases_dir: Path | None = None) -> dict:
    """Studio's Analytics tab: every live post's latest numbers from the releases bank (publish-video releases.py
    catalog), grouped by platform, form and video, each post against its usual (the median of the same platform and
    form, as weekly_review.py measures it), and daily totals from the metric history. Personal posts are left out."""
    wr = load("weekly_review", engine_root() / "tools/analytics/weekly_review.py")
    catalog_path = Path(releases_dir) / "catalog.json" if releases_dir is not None else wr.CATALOG
    history_path = Path(releases_dir) / "history.jsonl" if releases_dir is not None else _release_history_path()
    catalog = json.loads(catalog_path.read_text(encoding="utf-8")) if catalog_path.is_file() else {}
    rows = [r for r in wr.posts(catalog) if r.get("status") in ("live", "unmatched") and r.get("asset") != "personal-post"]
    posts = []
    for r in rows:
        m = r.get("metrics") or {}
        avp = m.get("avg_view_percentage")
        posts.append({"url": r.get("url"), "platform": r["platform"], "form": r.get("form") or "unknown", "vid": r.get("vid"),
                      "title": titles.get(r.get("vid")) or (humanize(r["vid"]) if r.get("vid") else "Not matched"),
                      "label": piece_label(r.get("asset"), r.get("form")), "date": r.get("posted_date"),
                      "views": m.get("views"), "likes": m.get("likes"), "comments": m.get("comments"), "shares": m.get("shares"),
                      "saves": m.get("saves"), "reach": m.get("reach"), "impressions": m.get("impressions"),
                      "watch_min": m.get("watch_time_minutes"), "avd_s": m.get("avd_seconds"),
                      "avg_view_pct": avp if avp is None or avp <= 100 else None, "avg_view_pct_bad": avp is not None and avp > 100,
                      "subs": m.get("subscribers_gained"), "pulled": m.get("measured_at"),
                      # engagement only when the platform reported its counts (LinkedIn/X browser reads give views only)
                      "eng": wr.eng(m) if any(m.get(k) is not None for k in ("likes", "comments", "shares", "saves")) else None})
    by_key: dict = {}
    for p in posts:
        if p["views"] is not None:
            by_key.setdefault((p["platform"], p["form"]), []).append(p["views"])
    med = {k: statistics.median(v) for k, v in by_key.items() if len(v) >= wr.MIN_GROUP}
    for p in posts:
        k = (p["platform"], p["form"])
        p["x_usual"] = round(p["views"] / med[k], 2) if p["views"] is not None and med.get(k) else None
    series: dict = {}   # date -> {release: latest views that day}, carried forward
    series_at: dict = {}   # (date, release) -> latest UTC reading timestamp
    followers: dict = {}   # platform -> [{date, count}] (releases.py followers, recorded by the daily check)
    if history_path.is_file():
        hist_lines = history_path.read_bytes().decode("utf-8", "surrogateescape").split("\n")
        for line in hist_lines:
            if '"followers"' in line:
                e = json.loads(line)
                if e.get("event") == "followers":
                    when = datetime.datetime.fromisoformat(str(e["measured_at"]).replace("Z", "+00:00"))
                    when_utc = when.astimezone(datetime.timezone.utc) if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)
                    day = (when.astimezone() if when.tzinfo else when).date().isoformat()
                    # only the channel account per platform (a second account, e.g. a vlog channel, must not overwrite it);
                    # within a day the latest reading wins by measured_at, not file order
                    norm = lambda s: re.sub(r"^(@|in/)", "", str(s or "").lower())
                    own = {norm(h) for h in (_accounts().get(e["platform"]), *_account_aliases().get(e["platform"], ())) if h}
                    if own and e.get("account") and norm(e["account"]) not in own:
                        continue
                    pts = followers.setdefault(e["platform"], [])
                    old = next((x for x in pts if x["date"] == day), None)
                    if old and old["_at"] > when_utc:
                        continue
                    pts[:] = [x for x in pts if x["date"] != day] + [{"date": day, "count": e["count"], "account": e.get("account"), "_at": when_utc}]
        live_ids = {r.get("release_id") for r in rows}
        for line in hist_lines:
            if '"metrics"' not in line:
                continue
            e = json.loads(line)
            if e.get("event") != "metrics" or e.get("views") is None or e.get("release_id") not in live_ids:
                continue
            when = datetime.datetime.fromisoformat(str(e.get("measured_at") or e["at"]).replace("Z", "+00:00"))
            when_utc = when.astimezone(datetime.timezone.utc) if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)
            day = (when.astimezone() if when.tzinfo else when).date().isoformat()
            key = (day, e["release_id"])
            if key in series_at and series_at[key] > when_utc:
                continue
            series_at[key] = when_utc
            series.setdefault(day, {})[e["release_id"]] = e["views"]
    carry, line_out = {}, []
    for d in sorted(series):
        carry.update(series[d])
        line_out.append({"date": d, "views": sum(carry.values()), "posts": len(carry)})
    return {"posts": posts, "usual": [{"platform": k[0], "form": k[1], "median": v, "posts": len(by_key[k])} for k, v in sorted(med.items())],
            "series": line_out, "forms": FORM_NAME, "followers": {k: [{f: x[f] for f in ("date", "count", "account")} for x in sorted(v, key=lambda x: x["date"])] for k, v in followers.items()},
            "personal_left_out": sum(1 for r in wr.posts(catalog, include_personal=True) if r.get("asset") == "personal-post")}


def small_copy(src: Path) -> Path:
    digest = hashlib.sha256(f"{src}:{src.stat().st_mtime_ns}".encode()).hexdigest()[:16]
    media_dir = _media_dir()
    out = media_dir / f"{digest}.jpg"
    if not out.exists():
        media_dir.mkdir(parents=True, exist_ok=True)
        if shutil.which("sips"):   # the Mac: also reads HEIC
            subprocess.run(["sips", "-Z", "720", "-s", "format", "jpeg", "-s", "formatOptions", "72", str(src), "--out", str(out)],
                           check=True, capture_output=True)
        else:   # the cloud (Linux) has no sips; 2026-11-27 the daily check's Studio sync failed on it
            from PIL import Image
            with Image.open(src) as im:
                im.thumbnail((720, 720))
                im.convert("RGB").save(out, "JPEG", quality=72)
    return out


def rel(p: Path) -> str:
    root = _root_dir()
    return str(p.relative_to(root)) if p.is_relative_to(root) else str(p)


PICTURES = (".png", ".jpg", ".jpeg", ".webp")


def standalone_media(post_id: str, platform: str | None, root: Path | None = None) -> tuple[list[Path], bool]:
    """What a standalone post looks like, for its sheet in Studio: (pictures, attached). The piece's rendered carousel
    or card first, then the picture its plan names (`image.path`: it goes out with the post), then the finished
    pictures in images/final/ (made for the post; shown, but they only go out once the plan names one)."""
    import yaml
    root = root or _standalone_dir()
    folder = root / "posts" / post_id
    if not (folder / "post.yaml").is_file():
        return [], False
    plan = ((yaml.safe_load((folder / "post.yaml").read_text(encoding="utf-8")) or {}).get("platforms") or {}).get(platform) or {}
    rendered = root / plan["media"] if isinstance(plan.get("media"), str) else None   # export --render's folder
    if rendered and rendered.is_dir():
        slides = sorted((rendered / "png").glob("*.png")) or sorted(rendered.glob("*.png"))
        if slides:
            return slides[:10], True
    img = (plan.get("image") or {}).get("path")
    if img:
        return ([folder / img], True) if (folder / img).is_file() else ([], False)
    final = folder / "images/final"
    return (sorted(f for f in final.iterdir() if f.suffix.lower() in PICTURES)[:10] if final.is_dir() else []), False


def build(releases_dir: Path | None = None) -> dict:
    cal = load("content_calendar", HERE / "content_calendar.py")
    st = cal.state()
    assets_p = _assets_path()
    assets = json.loads(assets_p.read_text(encoding="utf-8")) if assets_p.exists() else {}
    layout = resolve_layout()
    proj_override = globals().get("PROJECTS")
    bases = (Path(proj_override).parent / "5-Archive", Path(proj_override)) if proj_override is not None else (layout.archive_dir, layout.projects_dir)
    projs = {p.name: p for base in bases
             for p in sorted(base.glob("VID-*")) if (p / "content-manifest.yaml").is_file()}
    titles = {vid: project_title(p, cal) for vid, p in projs.items()}
    media_files: dict[str, str] = {}

    def media_for(src: Path | None) -> dict | None:
        if not src:
            return None
        copy = small_copy(src)
        media_files[rel(copy)] = rel(src)
        return {"file": rel(copy), "url": assets.get(rel(copy)), "aspect": "9x16" if "9x16" in src.name else "16x9"}

    notes = {}
    registry = (_root_dir() / "workspace" / "2-Areas/content-creation/releases.yaml") if globals().get("ROOT") is not None else resolve_layout().releases_path
    if registry.is_file():
        for r in (yaml.safe_load(registry.read_text(encoding="utf-8")) or {}).get("rows") or []:
            m = re.search(r'starts "(.+?)"|title "(.+?)"', r.get("note") or "")
            if m:
                notes[r.get("url")] = (m.group(1) or m.group(2)) + "…"
    pieces = []
    labels = cal.idea_labels()   # pillar / stage from the idea bank (data only; Studio's layout is unchanged)
    for it in cal.pieces(st).values():   # a planned slot and the project item that fills it are one piece
        vid = it.get("video") or ""
        parts = it["id"].split(":")
        accts = _accounts()
        asset = parts[1] if len(parts) == 3 or (len(parts) == 2 and parts[1] not in accts) else None
        platform = it.get("platform")
        m = cal.latest(it)
        extra = m.get("extra") or {}
        src = pick_media(masters(projs[vid]), asset, platform in VERTICAL) if vid in projs else None
        own = it.get("title") if it.get("title") and not str(it.get("title")).startswith(("VID-", "POST-", "None")) else None
        title = titles.get(vid) or own or ("Not matched to a video yet" if vid in ("", "None") else humanize(vid))   # a video's pieces carry its one title
        pieces.append({"id": it["id"], "project": vid, "title": title, "label": piece_label(asset, it.get("format")), "platform": platform, "format": it.get("format"),
                       "status": it.get("status"), "date": it.get("date"), "time": it.get("time"), "url": it.get("url"),
                       "pillar": it.get("pillar") or labels.get(vid, {}).get("pillar"), "stage": it.get("stage") or labels.get(vid, {}).get("stage"),
                       "account": it.get("account") or _accounts().get(platform), "caption": (it.get("caption") or notes.get(it.get("url")) or "")[:4000] or None,
                       "media": media_for(src), "slides": [m2 for m2 in (media_for(f) for f in slides_for(projs.get(vid), asset)) if m2],
                       "metrics": {k: v for k, v in {"views": m.get("views"), "likes": m.get("likes"), "comments": m.get("comments"),
                                                     "shares": m.get("shares"), "reach": extra.get("reach"), "saves": extra.get("saves"),
                                                     "pulled_at": m.get("measured_at") or m.get("at"), "source": m.get("source")}.items() if v is not None}})
        if it.get("slot") or it.get("provisional"):   # only on linked or provisional pieces (keeps every other document unchanged)
            pieces[-1].update({k: v for k, v in (("slot", it.get("slot")), ("provisional", it.get("provisional") or None)) if v})
    for p in pieces:   # only pieces that can be posted carry a post_spec (keeps every other document unchanged)
        if str(p["project"]).startswith("POST-"):
            pics, attached = standalone_media(p["project"], p["platform"])   # a post is its picture too, not only its caption
            shown = [m2 for m2 in (media_for(f) for f in pics) if m2]
            for m2 in shown:
                m2["aspect"] = "free"   # a chart or a grid keeps its own shape
            if len(shown) == 1:
                p["media"] = shown[0]
            elif shown:
                p["slides"] = shown
            if shown and not attached and p["status"] != "posted":
                p["picture_unattached"] = True   # the sheet says the post goes out as text until the plan names it
            spec, why = standalone_spec(p["project"], p["platform"], p["status"])
            if why and p["status"] in ("ready", "approved"):
                p["post_block"] = why   # the sheet says why it can't post, instead of only offering Copy
        else:
            spec = post_spec(projs.get(p["project"]), p["platform"], p["id"].split(":")[1] if p["id"].count(":") == 2 or (p["id"].count(":") == 1 and p["id"].split(":")[1] not in _accounts()) else None, p["status"])
        if spec:
            p["post_spec"] = spec
    caption_of_live_reel(pieces)
    queued_posts(pieces, projs, titles)
    scheduled_elsewhere(pieces, projs, titles)
    # A planned post whose time has passed is found live by detect_posts.py, never asked about (Sid, 2026-11-23: "why do
    # u constantly have me asking have i posted this"). One it could not find carries what the agent knows, for display only.
    try:
        from tools.posting.detect_posts import DUE, latest
        log = latest()
        for p in pieces:
            e = log.get(p["id"])
            if e and p["status"] in DUE and e["verdict"] in ("not_found", "ambiguous", "not_posted"):
                p["check"] = {"state": e["verdict"], "since": e.get("at"), "why": e.get("queue_error") or e.get("note") or None}
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"warning": "detect_log_unreadable", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
    projects = []
    for vid, proj in projs.items():
        man = yaml.safe_load((proj / "content-manifest.yaml").read_text(encoding="utf-8")) or {}
        phase = str(man.get("phase") or "research")
        mine = [p for p in pieces if p["project"] == vid]
        live = [p for p in mine if p["status"] == "posted"]
        column = project_status(proj, man)["column"]   # the manifest wins; the board reads the same (project_view.py)
        short = "short" in str(man.get("format") or "")
        projects.append({"id": vid, "kind": "short" if short else "video", "title": titles[vid], "phase": phase.replace("_", " "),
                         "column": column, "idea": man.get("idea_id") or (man.get("idea") if isinstance(man.get("idea"), str) else None),
                         "first_posted": min((p["date"] for p in live if p["date"]), default=None),
                         "views": sum(p["metrics"]["views"] for p in live if p["metrics"].get("views") is not None) if any(p["metrics"].get("views") is not None for p in live) else None,
                         "posts": len(live), "drafts": sum(1 for p in mine if p["status"] in ("draft", "ready")),
                         "media": media_for(pick_media(masters(proj), None, short)), "files": project_files(proj)})
    sdir = _standalone_dir()
    for path in sorted(sdir.glob("POST-*/post.yaml")) if sdir.is_dir() else []:
        d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        statuses = [v.get("status") for v in (d.get("platforms") or {}).values()]
        column = "live" if statuses and all(s == "posted" for s in statuses) else "publish" if statuses and all(s in ("ready", "posted") for s in statuses) else "script"
        projects.append({"id": d["id"], "kind": "post", "title": d.get("title") or humanize(d["id"]), "phase": "drafting" if column == "script" else column,
                         "column": column, "idea": d.get("idea"), "first_posted": None, "views": 0,
                         "posts": statuses.count("posted"), "drafts": sum(1 for s in statuses if s in ("draft", "ready")), "media": None})
    try:   # where each piece is on each platform (publish-video match_posts.py), for the project drawer
        cov = load("match_posts", engine_root() / "tools/posting/match_posts.py").coverage()["projects"]
    except Exception as exc:   # report it: a silent failure just made the coverage table vanish
        print(json.dumps({"warning": "coverage_failed", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        cov = {}
    for pr in projects:
        grid = cov.get(pr["id"])
        if grid:
            pr["coverage"] = [{"piece": piece_label(a, g.get("kind")) or ("Main video" if g.get("kind") in ("long", None) or a in ("short", "main", "explainer") else a),
                               "platforms": g["platforms"]} for a, g in grid.items()]
    personal_urls = {r["url"] for r in ((yaml.safe_load(registry.read_text(encoding="utf-8")) or {}).get("rows") or [])
                     if r.get("asset") == "personal-post"} if registry.is_file() else set()
    personal = [p for p in pieces if p.get("url") in personal_urls]
    for p in personal:   # personal posts (no video): their own group, not "not matched"
        p.update(project="personal", title="Personal post", label="Personal post")
    if personal:
        projects.append({"id": "personal", "kind": "post", "title": "Personal posts (not channel content)", "phase": "live", "column": "live",
                         "idea": None, "first_posted": min((p["date"] for p in personal if p.get("date")), default=None),
                         "views": sum(p["metrics"].get("views") or 0 for p in personal), "posts": len(personal), "drafts": 0, "media": None})
    stats = analytics(titles, releases_dir=releases_dir)
    prof_pic = _profile_pic()
    profile = media_for(prof_pic) if prof_pic.is_file() else None
    data = {"as_of": datetime.datetime.now().astimezone().isoformat(timespec="minutes"), "profile": profile,
            "columns": COLUMNS, "pieces": pieces, "projects": projects, "media_files": media_files, "analytics": stats}
    atomic_write_json(_data_path(), data, ensure_ascii=False)
    return data


def c_build(a) -> int:
    d = build()
    assets_p = _assets_path()
    known = json.loads(assets_p.read_text(encoding="utf-8")) if assets_p.exists() else {}
    pending = [f for f in d["media_files"] if f not in known]
    print(json.dumps({"ok": True, "out": rel(_data_path()), "pieces": len(d["pieces"]), "projects": len(d["projects"]),
                      "media": len(d["media_files"]), "media_to_upload": len(pending)}))
    return 0


def c_pending(a) -> int:
    assets_p = _assets_path()
    d = json.loads(_data_path().read_text(encoding="utf-8"))
    known = json.loads(assets_p.read_text(encoding="utf-8")) if assets_p.exists() else {}
    print(json.dumps([str(_root_dir() / f) for f in d["media_files"] if f not in known]))
    return 0


def c_record(a) -> int:
    assets_p = _assets_path()
    known = json.loads(assets_p.read_text(encoding="utf-8")) if assets_p.exists() else {}
    for path, url in json.loads(Path(a.map).read_text(encoding="utf-8")).items():
        known[rel(Path(path).resolve()) if Path(path).is_absolute() else path] = url
    atomic_write_json(assets_p, known)
    build()
    print(json.dumps({"ok": True, "recorded": len(known)}))
    return 0


def c_sync(a) -> int:
    d = build()
    versions = json.loads(Path(a.versions).read_text(encoding="utf-8"))
    docs = _state_dir() / "batch-docs"
    docs.mkdir(parents=True, exist_ok=True)
    writes = []

    def put(collection: str, doc_id: str, body: dict) -> None:
        safe = re.sub(r"[^A-Za-z0-9_\-.~:@+]", "-", doc_id)
        size = len(json.dumps(body, ensure_ascii=False).encode("utf-8"))
        if size > 900_000:   # the artifact database refuses documents near 1 MiB; one oversized doc fails its whole batch
            raise SystemExit(json.dumps({"ok": False, "error": "doc_too_large", "doc": f"{collection}/{safe}", "bytes": size}))
        path = docs / f"{collection}--{safe}.json"
        atomic_write_json(path, body, ensure_ascii=False)
        live = Path(a.live) / collection / f"{safe}.json" if a.live else None
        if live and live.is_file() and (versions.get(collection) or {}).get(safe):
            try:
                if json.loads(live.read_text(encoding="utf-8")) == json.loads(json.dumps(body, ensure_ascii=False)):
                    return safe   # the page already has exactly this document
            except ValueError:
                pass
        entry = {"op": "set", "collection": collection, "doc_id": safe, "file_path": str(path)}
        if (versions.get(collection) or {}).get(safe):
            entry["if_version"] = versions[collection][safe]
        writes.append(entry)
        return safe

    keep = {"pieces": {put("pieces", p["id"], p) for p in d["pieces"]},
            "projects": {put("projects", p["id"], p) for p in d["projects"]}}
    for collection, ids in keep.items():
        for doc_id, version in (versions.get(collection) or {}).items():
            if doc_id not in ids:
                writes.append({"op": "delete", "collection": collection, "doc_id": doc_id, "if_version": version})
    put("meta", "studio", {"as_of": d["as_of"], "profile": (d["profile"] or {}).get("url"), "columns": d["columns"]})
    put("meta", "analytics", {"as_of": d["as_of"], **d["analytics"]})
    try:   # routines health for Studio (#53): a routine missing after a machine move shows as a problem
        from tools.workspace.routines import health
    except (ImportError, ModuleNotFoundError) as exc:
        put("meta", "health", {"as_of": d["as_of"], "routines": {"passed": False, "error": str(exc)}})
    else:
        try:
            put("meta", "health", {"as_of": d["as_of"], "routines": health()})
        except Exception as exc:  # noqa: BLE001
            put("meta", "health", {"as_of": d["as_of"], "routines": {"passed": False, "error": str(exc)}})
    files = []
    for n in range(0, len(writes), 50):
        out = Path(f"{a.out_prefix}-{n // 50 + 1}.json")
        out.write_text(json.dumps(writes[n:n + 50]), encoding="utf-8")
        files.append(rel(out))
    print(json.dumps({"ok": True, "writes": len(writes), "batches": files, "deletes": sum(1 for w in writes if w["op"] == "delete"),
                      "missing_media_urls": sum(1 for p in d["pieces"] + d["projects"] if p.get("media") and not p["media"].get("url"))}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("build")
    sp.add_parser("pending-media")
    s = sp.add_parser("record-media"); s.add_argument("--map", required=True)
    s = sp.add_parser("sync-batch"); s.add_argument("--versions", required=True); s.add_argument("--out-prefix", required=True); s.add_argument("--date")
    s.add_argument("--live", help="folder where step 3 saved the live documents (ArtifactData list out_dir); unchanged ones are skipped")
    a = ap.parse_args()
    return {"build": c_build, "pending-media": c_pending, "record-media": c_record, "sync-batch": c_sync}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
