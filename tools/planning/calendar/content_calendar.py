#!/usr/bin/env python3
"""Content calendar bank: every post on every platform, when it goes out, how it is doing, and Sid's notes on it.
Follows the bank contract (studio-plugin/references/bank-contract.md): an append-only history.jsonl is the source of
truth; catalog.md, catalog.json and content-calendar.db are generated from it.

Run from the workspace root:

  C=tools.planning.calendar.content_calendar
  python3 -m $C sync                                   # read every VID manifest + publish/muse; log what changed (agent events)
  python3 -m $C plan --date 2026-10-20 --platform x --sid-said "his words" [--video VID-...] [--format x-post] [--title ...]
        [--pillar 1-4] [--stage tofu|mofu|bofu] [--hook-theme T] [--ask A] [--provisional] [--piece KEY] [--idea ID]
        [--points-to "that day's Short"] [--resource PATH] [--why "one line"] [--plan-slot PLAN.json:S5]
        # refuses a slot already planned (same date, platform, format, title); retire it first to plan it again
  python3 -m $C firm SLOT --sid-said "his words" [--title ..] [--date ..] [--moment ID] [--drop]   # a provisional (content-tree) slot after the cut
  python3 -m $C schedule ITEM --date 2026-10-20 [--time 09:00] --sid-said "his words"
  python3 -m $C posted ITEM --url URL --date 2026-10-14 [--evidence "where this was verified"]
  python3 -m $C metrics ITEM --views 1200 [--likes 80] [--comments 9] [--shares 3] --source vidiq|browser|studio|api|youtube-feed|treg
  python3 -m $C note ITEM --said "Sid's words" [--kind copy] [--thread ID]       # a comment on a post (review-note contract)
  python3 -m $C note-status NOTE --status proposed|accepted|declined|done [--said "Sid's words"] [--text ...]
  python3 -m $C link-doc --doc-id ID --url URL [--parts JSON]   # the Content calendar Claude Doc and its part ids
  python3 -m $C pull-youtube                          # free YouTube views from the public channel feed; flags live-but-unrecorded uploads
  python3 -m $C pull-releases                         # newest numbers per live post from publish-video's releases bank
  python3 -m $C retire ITEM --reason "why"            # hide a wrong item (agent event; history keeps it)
  python3 -m $C status [--month 2026-10]
  python3 -m $C catalog                                # regenerate catalog.md, catalog.json, content-calendar.db
  python3 -m $C doc-md [--month 2026-10]               # markdown for the doc's Posts table
  python3 -m $C widget [--month 2026-10]               # the month-grid widget module (one line) for the doc
  python3 -m $C previews --week 2026-10-12             # the platform-preview widget module for one week
  python3 -m $C artifact --out FILE.html               # the whole calendar as one page (review page kit inlined); offline fallback, Studio is primary
  python3 -m $C self-test                             # fixtures in a temp dir; never touches the real bank

Items are keyed `<VID>:<platform>` (a video's own post on that platform), `<VID>:<packaging.social id>`,
`<POST id>:<platform>` (a stand-alone post from write-social-posts standalone_post.py), or
`slot-YYYYMMDD-<platform>-<n>` (a slot Sid planned). Sync only logs agent events (`seen`), never Sid's decisions;
plan/schedule need his words. A date Sid did not set and the manifest does not hold stays empty: it is never guessed.

Formats are lib.content_types names (x-post, x-long-post, short, cutdown-short, ...); old rows are read through
normalize, never rewritten. A planned slot and the item that sync later finds for it are one piece: a slot with a `video`
takes that video's project item on the same platform; a stand-alone slot takes the POST item whose post.yaml `slot` is
this plan slot (`plan_slot`), or one of the same idea. Formats match by family (an x-post slot takes the video's X long
post; cutdown-short and trial-reel slots take Short items). Sync records `fills: <slot id>` on the item (an agent event;
matching is not a decision), and rows(), the catalog and Studio (pieces()) show the piece once, with the slot's planned
date, pillar, stage and piece key. A slot planned from a content tree carries `provisional: true` until `firm` records
Sid's call on it. The catalog's type and funnel tables count once per piece (the slot's piece, else video or post id).
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import repo_root, plugin_root
from tools.shared.workspace_layout import creator_profile, resolve_layout

from tools.shared.io import atomic_write_json, now_local_seconds as now  # noqa: E402
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402
from tools.review import review_page  # noqa: E402
from tools.planning.calendar import content_types as ct  # noqa: E402

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402

PLATFORMS = ["youtube", "youtube-shorts", "x", "linkedin", "instagram", "tiktok", "threads"]
STATUSES = ["in-production", "draft", "ready", "planned", "scheduled", "posted"]
STAGES = ["tofu", "mofu", "bofu"]   # funnel stage; pillars 1-4.
TARGET_MIX = {"tofu": 60, "mofu": 30, "bofu": 10}
MUSE_FILES = {"instagram.txt": "instagram", "tiktok.txt": "tiktok", "x.txt": "x", "linkedin.txt": "linkedin", "threads.txt": "threads"}
from zoneinfo import ZoneInfo


def bank_dir() -> Path:
    override = globals().get("BANK")
    if override is not None:
        return Path(override)
    env = os.environ.get("CONTENT_CALENDAR_BANK")
    if env:
        return Path(env)
    return resolve_layout().calendar_dir


def _history_path() -> Path:
    override = globals().get("HISTORY")
    if override is not None:
        return Path(override)
    return bank_dir() / "history.jsonl"


def _projects_dir() -> Path:
    override = globals().get("PROJECTS")
    if override is not None:
        return Path(override)
    return resolve_layout().projects_dir


def _archive_dir() -> Path:
    override = globals().get("PROJECTS")
    if override is not None:
        return Path(override).parent / "5-Archive"
    return resolve_layout().archive_dir


def _standalone_dir() -> Path:
    override = globals().get("STANDALONE")
    if override is not None:
        return Path(override)
    env = os.environ.get("STANDALONE_POSTS_PROJECT")
    if env:
        return Path(env) / "posts"
    layout = resolve_layout()
    name_dir = "standalone-posts" if layout.mode == "split" else "PROJ-2026-10-standalone-posts"
    return layout.projects_dir / name_dir / "posts"


def _releases_path() -> Path:
    override = globals().get("RELEASES")
    if override is not None:
        return Path(override)
    return resolve_layout().releases_path


def _idea_history_path() -> Path:
    override = globals().get("IDEA_HISTORY")
    if override is not None:
        return Path(override)
    env = os.environ.get("IDEA_BANK_DIR")
    if env:
        return Path(env) / "history.jsonl"
    return resolve_layout().banks_dir / "idea-bank/history.jsonl"


def _targets_file() -> Path:
    override = globals().get("TARGETS_FILE")
    if override is not None:
        return Path(override)
    return bank_dir() / "targets.json"


def creator_tz() -> ZoneInfo:
    override = globals().get("SID_TZ")
    if override is not None:
        return override
    return ZoneInfo(creator_profile()["timezone"])


def _youtube_feed_url() -> str | None:
    override = globals().get("FEED")
    if override is not None:
        return str(override)
    profile = creator_profile()
    if profile["mode"] == "split":
        for ch in profile["channels"].values():
            if isinstance(ch, dict) and ch.get("platform") == "youtube" and ch.get("subject_id"):
                return f"https://www.youtube.com/feeds/videos.xml?channel_id={ch['subject_id']}"
        return None
    channel_id = profile.get("youtube_channel_id")
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}" if channel_id else None


def _platform_handle(platform: str) -> str:
    profile = creator_profile()
    labels = profile.get("handle_labels") or {}
    if platform in labels:
        return str(labels[platform])
    return str(profile["handles"].get(platform) or profile.get("handle") or profile.get("brand_name") or "")


def __getattr__(name: str):
    if name == "ROOT":
        layout = resolve_layout()
        return layout.workspace_root if layout.mode == "split" else repo_root()
    if name == "PROJECTS":
        return _projects_dir()
    if name == "BANK":
        return bank_dir()
    if name == "HISTORY":
        return _history_path()
    if name == "IDEA_HISTORY":
        return _idea_history_path()
    if name == "STANDALONE":
        return _standalone_dir()
    if name == "RELEASES":
        return _releases_path()
    if name == "TARGETS_FILE":
        return _targets_file()
    if name == "SID_TZ":
        return creator_tz()
    if name == "FEED":
        return _youtube_feed_url()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# ---------- history
def load() -> list[dict]:
    hist = _history_path()
    if not hist.is_file():
        return []
    return [json.loads(line) for line in hist.read_text(encoding="utf-8").splitlines() if line.strip()]


def append(ev: dict) -> dict:
    bdir = bank_dir()
    bdir.mkdir(parents=True, exist_ok=True)
    ev = {"at": now(), **ev}
    with open(_history_path(), "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def state(events: list[dict] | None = None) -> dict:
    """Fold history into {items, notes, doc}. Later events win field by field."""
    items: dict = {}
    notes: dict = {}
    doc = None
    moved: dict[str, list] = {}   # a post re-tied to its piece keeps its numbers under the new item id
    for e in events if events is not None else load():
        kind, iid = e["event"], e.get("item")
        if kind in ("seen", "planned") and iid:
            it = items.setdefault(iid, dict(id=iid, metrics=[], decisions=[]))
            it.update({k: v for k, v in e.get("fields", {}).items()})
            if kind == "planned":
                it["decisions"].append(dict(at=e["at"], event="planned", sid_said=e.get("sid_said")))
        elif kind == "scheduled" and iid in items:
            items[iid].update(date=e["date"], time=e.get("time"), status="scheduled")
            items[iid]["decisions"].append(dict(at=e["at"], event="scheduled", sid_said=e.get("sid_said")))
        elif kind == "posted" and iid in items:
            items[iid].update(date=e["date"], url=e["url"], status="posted", posted_evidence=e.get("evidence"))
        elif kind == "metrics" and iid in items:
            items[iid]["metrics"].append({k: e.get(k) for k in ("at", "views", "likes", "comments", "shares", "source",
                                                                   "measured_at", "extra")})
        elif kind == "note":
            notes[e["note"]] = dict(id=e["note"], item=iid, surface="social", sid_said=e["sid_said"], kind=e.get("kind", "copy"),
                                    thread=e.get("thread"), status="open", history=[dict(at=e["at"], event="added", by="sid")])
        elif kind == "note-status" and e.get("note") in notes:
            n = notes[e["note"]]
            n["status"] = e["status"]
            n["history"].append({k: v for k, v in e.items() if k not in ("event", "note")})
        elif kind == "firmed" and iid in items:   # Sid's call on a provisional slot (content tree): keep it, change it
            items[iid].update({**e.get("fields", {}), "provisional": False})
            items[iid]["decisions"].append(dict(at=e["at"], event="firmed", sid_said=e.get("sid_said")))
        elif kind == "retired" and iid in items:   # a wrong item id (history is append-only): hide it, keep the record
            gone = items.pop(iid)
            m = re.match(r"post now tracked as (\S+)", e.get("reason") or "")
            carried = gone.get("metrics", []) + moved.pop(iid, [])   # an id can change more than once
            if m and carried:
                moved.setdefault(m.group(1), []).extend(carried)
        elif kind == "doc":
            doc = dict(doc_id=e["doc_id"], url=e["url"], at=e["at"], parts=e.get("parts") or (doc or {}).get("parts") or {})
    for iid, ms in moved.items():
        if iid in items:
            items[iid]["metrics"] = sorted(ms + items[iid]["metrics"], key=lambda x: str(x.get("at") or ""))   # "at" is when it was logged, one clock
    return dict(items=items, notes=notes, doc=doc)


def need(st: dict, iid: str) -> dict:
    if iid not in st["items"]:
        sys.exit(f"unknown item {iid}; run sync, or plan it first")
    return st["items"][iid]


# ---------- sync from projects
def clean_title(t) -> str | None:
    """One title cleaner for every view (tools/pipeline/project_view.py): choice notes and status words removed."""
    from tools.pipeline.project_view import clean_title as _clean
    return _clean(t)


def read_text(p: Path) -> str | None:
    if not p.is_file() or p.suffix.lower() not in (".md", ".txt"):
        return None                                   # carousels and cards are images: no caption text to show
    return p.read_text(encoding="utf-8", errors="replace").strip()


def project_items(proj: Path) -> list[tuple[str, dict]]:
    m = yaml.safe_load((proj / "content-manifest.yaml").read_text(encoding="utf-8")) or {}
    fmt = m.get("format") or ""
    short = "short" in fmt
    pub = m.get("publish") or {}
    pk = m.get("packaging") or {}
    muse = proj / "publish/muse"
    h1 = re.search(r"^# (.+)$", read_text(proj / "script.md") or "", re.MULTILINE)
    script_title = re.sub(r"^SCRIPT:\s*|\s*\(working title\)$", "", h1.group(1)).strip() if h1 else None
    title = (clean_title(pk.get("title")) or read_text(muse / "youtube-title.txt") or read_text(proj / "publish/captions/youtube-title.txt")
             or script_title or proj.name)
    vid, out = proj.name, []
    url = pub.get("published_url") or pub.get("youtube_url") or pub.get("url")
    published = pub.get("status", "").startswith("published") or bool(url)
    when = pub.get("published_at")
    date = str(when)[:10] if when else None
    status = "posted" if published else {"ready": "ready", "posting": "ready", "approved": "ready"}.get(pub.get("status"), "in-production")
    main = "youtube-shorts" if short else "youtube"
    out.append((f"{vid}:{main}", dict(video=vid, platform=main, format="short" if short else "long-form", title=title, status=status,
                                      date=date, url=url, caption=read_text(muse / "youtube-description.txt") or read_text(proj / "publish/description.txt"),
                                      source="content-manifest.yaml publish")))
    if muse.is_dir():
        for fname, platform in MUSE_FILES.items():
            cap = read_text(muse / fname)
            if cap:
                out.append((f"{vid}:{platform}", dict(video=vid, platform=platform, format="short" if short else "clip", title=title,
                                                      status="ready" if status != "in-production" else "draft",
                                                      caption=cap, source=f"publish/muse/{fname}")))
    for s in pk.get("social") or []:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        cap = read_text(proj / s["path"]) if s.get("path") else None
        st = s.get("status", "draft")
        plats = s.get("platform") if isinstance(s.get("platform"), list) else [s.get("platform")]
        for plat in plats:                            # one piece posted to several platforms = one item per platform
            iid = f"{vid}:{s['id']}" if len(plats) == 1 else f"{vid}:{s['id']}:{plat}"
            out.append((iid, dict(video=vid, platform=plat, format=s.get("format"), title=title,
                                  status="posted" if st == "published" else st, caption=(cap or "")[:4000] or None,
                                  source=f"packaging.social {s['id']}")))
    return out


CAL_PLATFORM = {"x": "x", "linkedin": "linkedin"}


def standalone_items() -> list[tuple[str, dict]]:
    """Stand-alone posts (write-social-posts standalone_post.py): one item `<POST id>:<platform>` per draft, with that
    piece's real format (lib.content_types names), its idea, and, for the platform its plan slot was for (post.yaml
    `slot`), the slot's date and `plan_slot` (PLAN:S<n>), which link_slots uses to fill the calendar slot. Without its
    draft file a post is in production; post.yaml carries ready/posted, which Sid set."""
    out = []
    sdir = _standalone_dir()
    for path in sorted(sdir.glob("POST-*/post.yaml")) if sdir.is_dir() else []:
        d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        plats = d.get("platforms") or {}
        slot = d.get("slot") if isinstance(d.get("slot"), dict) else {}
        for plat, v in plats.items():
            cap = read_text(path.parent / v.get("draft", f"{plat}.md"))
            st = v.get("status") or "draft"
            mine = bool(slot.get("id")) and (slot.get("platform") == plat or (not slot.get("platform") and len(plats) == 1))
            f = dict(video=d["id"], platform=CAL_PLATFORM.get(plat, plat), format=ct.normalize(v.get("format"), plat) or v.get("format") or "post",
                     title=d.get("title") or d["id"], status=st if cap or st == "posted" else "in-production", url=v.get("url"),
                     caption=(cap or "")[:4000] or None, source=f"stand-alone post {d['id']}", idea=d.get("idea"))
            if mine:
                f.update(plan_slot=f"{slot.get('plan')}:{slot['id']}", date=slot.get("date"))
            out.append((f"{d['id']}:{plat}", {k: x for k, x in f.items() if x is not None}))
    return out


def release_items(st: dict) -> list[tuple[str, dict]]:
    """Every verified live post in releases.yaml (publish-video's registry) as a posted item. A release of a video's own
    main post fills that video's `<VID>:<platform>` item; any other asset (a Short cut from it, a native upload) is its own
    item `<VID>:<asset>:<platform>`."""
    rel = _releases_path()
    if not rel.is_file():
        return []
    rows = (yaml.safe_load(rel.read_text(encoding="utf-8")) or {}).get("rows") or []
    out = []
    claimed: dict[str, str] = {}   # main item -> the release url that filled it in this pass (one main item per platform)
    for r in rows:
        if r.get("status") not in ("live", "unmatched", "scheduled"):   # unmatched = live on the platform, not yet tied to a master
            continue
        plat = r["platform"]
        vid = r.get("vid") or r.get("project_id") or r.get("release_id")
        url = r.get("url") or ""
        short = r.get("form") == "short"
        main = f"{vid}:{'youtube-shorts' if plat == 'youtube' and short else plat}"
        cur = st["items"].get(main, {})
        # A release fills the video's main item when that item already holds this url, or when it is still open and no
        # other release took it in this pass; any further release on the platform is its own item. Without the claim
        # check, a fresh sync folded every release of one platform into the main item and the next sync split them out.
        fills_main = bool(url) and (
            cur.get("url") == url or (main in st["items"] and cur.get("status") != "posted" and main not in claimed
                                      and not any(o.get("url") == url for o in st["items"].values() if o is not cur))
        )
        iid = main if fills_main and claimed.get(main, url) == url else f"{vid}:{r['release_id'] if r.get('asset') in (None, 'personal-post') else r['asset']}:{plat}"   # unmatched rows have no asset yet
        # A stand-alone post's own release (asset post-<id>-<platform>--<kind>, from standalone_post.py export) fills that
        # post's item, so the drafted piece and its live post show once (Sid, 2026-10-22: "why agents rewrite code" twice).
        m = re.match(r"post-(\d{4}-\d{2}-.+)-(x|linkedin|instagram)(?:-article-paste)?--[a-z-]+$", str(r.get("asset") or ""))
        own = f"POST-{m.group(1)}:{plat}" if m and m.group(2) == plat else None
        if not own and url:   # a post that went out as a video (asset muse-glasses-demo) already holds its live url in post.yaml
            own = next((k for k, o in st["items"].items() if k.startswith("POST-") and k.endswith(f":{plat}") and o.get("url") == url), None)
        if own and own in st["items"] and claimed.get(own, url) == url \
                and st["items"][own].get("url") in (None, url):
            iid = own
            claimed[own] = url
        if iid == main and url:
            claimed[main] = url
        when = None
        if r.get("status") == "scheduled" and r.get("scheduled_for"):
            try:   # the platform's go-live time, shown in Sid's time zone
                when = datetime.datetime.fromisoformat(str(r["scheduled_for"]).replace("Z", "+00:00")).astimezone(creator_tz())
            except ValueError:
                when = None
        posted_day = None
        if r.get("status") != "scheduled" and r.get("posted_at"):
            try:   # treg and the daily check store posted_at in UTC without an offset; the calendar day is Sid's (Pacific)
                t = datetime.datetime.fromisoformat(str(r["posted_at"]).replace("Z", "+00:00"))
                posted_day = (t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)).astimezone(creator_tz()).date().isoformat()
            except ValueError:
                posted_day = None
        fields = dict(video=vid, platform="youtube-shorts" if plat == "youtube" and short else plat, format=r.get("form"),
                      time=when.strftime("%H:%M") if when else None,
                      status="scheduled" if r.get("status") == "scheduled" else "posted",
                      date=when.date().isoformat() if when else posted_day or str(r.get("scheduled_for") if r.get("status") == "scheduled" else r.get("posted_at"))[:10],
                      url=(url or None), account=r.get("account"),
                      title=cur.get("title") or vid, source=f"releases.yaml {r['release_id']}")
        if own and iid == own:   # the post's own item keeps its post id, format and title; the release adds status, date, url
            for k in ("video", "format", "title"):
                fields.pop(k, None)
        out.append((iid, {k: v for k, v in fields.items() if v is not None}))   # a value the registry lacks never blanks the manifest's
    return out


def gone_items(st: dict) -> list[tuple[str, str]]:
    """Items still shown as posted whose release is now deleted or broken in releases.yaml (release_items skips those rows,
    so without this the item stayed 'posted' forever)."""
    rel = _releases_path()
    if not rel.is_file():
        return []
    rows = (yaml.safe_load(rel.read_text(encoding="utf-8")) or {}).get("rows") or []
    live = {r.get("url") for r in rows if r.get("url") and r.get("status") in ("live", "unmatched", "scheduled")}
    gone = {r.get("url"): f"release {r['release_id']} is {r['status']}" for r in rows if r.get("url") and r.get("status") in ("deleted", "broken") and r.get("url") not in live}
    return [(iid, gone[it["url"]]) for iid, it in st["items"].items() if it.get("url") in gone and it.get("status") in ("posted", "scheduled")]


def cmd_sync(a) -> int:
    st = state()
    changed = 0
    sdir = _standalone_dir()
    projs = [(proj, project_items(proj)) for base in (_projects_dir(), _archive_dir())
             for proj in sorted(base.glob("VID-*")) if (proj / "content-manifest.yaml").is_file()]
    projs.append((sdir, standalone_items()))
    known = {"items": {**{iid: f for _, items in projs for iid, f in items}, **st["items"]}}   # so a release finds its video's item
    fresh = list(dict(release_items(known)).items())
    now_at = {f["url"]: iid for iid, f in fresh if f.get("url")}
    for iid, it in list(st["items"].items()):   # a post re-tied to its piece (match_posts.py) gets a new item id: retire the old one
        if it.get("url") in now_at and now_at[it["url"]] != iid and str(it.get("source", "")).startswith("releases.yaml"):
            append(dict(event="retired", item=iid, reason=f"post now tracked as {now_at[it['url']]}", by="agent"))
            changed += 1
    for iid, fields in fresh:                                      # verified live posts first: they win over manifest guesses
        cur = st["items"].get(iid, {})
        diff = {k: v for k, v in fields.items() if cur.get(k) != v}
        if diff:
            append(dict(event="seen", item=iid, video=fields.get("video"), fields=diff, by="agent"))
            changed += 1
    st = state()
    for proj, items in projs:
        for iid, fields in items:
            cur = st["items"].get(iid, {})
            # a status or date that a later posted/scheduled event set is not overwritten by an older manifest value
            if cur.get("source", "").startswith("releases.yaml"):
                fields = {k: v for k, v in fields.items() if k in ("caption",) or cur.get(k) is None   # the registry owns status/date/url
                          or (proj == sdir and k in ("video", "format", "title"))}   # a post's own words name it
            if cur.get("status") in ("posted", "scheduled") and fields.get("status") not in ("posted",):
                fields.pop("status", None)
            if cur.get("date") and not fields.get("date"):
                fields.pop("date", None)
            diff = {k: v for k, v in fields.items() if cur.get(k) != v}
            if diff:
                append(dict(event="seen", item=iid, video=fields.get("video") or cur.get("video"), fields=diff, by="agent"))
                changed += 1
    st = state()
    for iid, reason in gone_items(st):                             # a post deleted or broken on its platform leaves the calendar
        append(dict(event="retired", item=iid, reason=reason, by="agent"))
        changed += 1
    st = state()
    for iid, slot in link_slots(st):
        append(dict(event="seen", item=iid, video=st["items"][iid].get("video"), fields=dict(fills=slot), by="agent"))
        changed += 1
    print(f"sync: {changed} item(s) new or changed")
    return 0


def family(fmt, platform: str | None = None) -> str | None:
    """lib.content_types' slot-matching family (an x-post slot takes the X long post; cutdown-short and trial-reel are
    Shorts); a bare post is text; an unknown name is its own family; empty = unknown, fits any."""
    f = str(fmt or "").strip().lower()
    if not f or f == "none":
        return None
    return ct.family(f, platform) or ("text" if f in ct.POSTLIKE else f)


def slot_ref(ref) -> tuple:
    """PLAN:S<n> -> (plan, S<n>)"""
    plan, _, sid = str(ref or "").rpartition(":")
    return plan, sid


def link_slots(st: dict) -> list[tuple[str, str]]:
    """New `fills` links: each planned slot, not yet filled, takes one unlinked item on its platform whose format family
    fits (an unknown format fits any): for a slot with a video, that video's project item; for a stand-alone slot, the
    POST item whose post.yaml `slot` is this plan slot (plan_slot, or the same slot id and date), or one of the same idea.
    Prefers the plan-slot match, then the exact format, then the nearest date. Existing links never move, so a second
    sync finds nothing new."""
    items = st["items"]
    filled = {it["fills"] for it in items.values() if it.get("fills")}
    free = [it for it in items.values() if not it["id"].startswith("slot-") and not it.get("fills") and it.get("video")]
    out, taken = [], set()

    def day(d):
        try:
            return datetime.date.fromisoformat(str(d)[:10])
        except ValueError:
            return None

    def same_slot(s, it):
        if not (s.get("plan_slot") and it.get("plan_slot")):
            return False
        (sp, si), (ip, ii) = slot_ref(s["plan_slot"]), slot_ref(it["plan_slot"])
        return (sp, si) == (ip, ii) or (si == ii and str(s.get("date")) == str(it.get("date")))   # a plan file that moved

    def fits(s, it):
        if it.get("platform") != s.get("platform"):
            return False
        if s.get("video"):
            return it.get("video") == s["video"]
        return str(it.get("source", "")).startswith("stand-alone post") and (same_slot(s, it) or bool(s.get("idea")) and it.get("idea") == s["idea"])

    slots = sorted((it for it in items.values() if it["id"].startswith("slot-") and (it.get("video") or it.get("plan_slot") or it.get("idea"))
                    and it["id"] not in filled), key=lambda s: (s.get("date") or "9999", s["id"]))
    for s in slots:
        fs = family(s.get("format"), s.get("platform"))
        cands = [it for it in free if it["id"] not in taken and fits(s, it)
                 and (fs is None or family(it.get("format"), it.get("platform")) in (None, fs))]
        if not cands:
            continue
        sd = day(s.get("date"))

        def rank(it):
            d = day(it.get("date"))
            return (0 if same_slot(s, it) else 1, 0 if str(it.get("format")) == str(s.get("format")) else 1,
                    abs((d - sd).days) if d and sd else 10 ** 6, it["id"])
        best = min(cands, key=rank)
        taken.add(best["id"])
        out.append((best["id"], s["id"]))
    return out


def pieces(st: dict) -> dict:
    """Items as pieces: a filled slot folds into the project item that fills it (the slot row disappears). The piece keeps
    the project item's status and url; the slot gives its planned date (unless the item is already posted or scheduled
    with its own date), pillar, stage, hook theme, ask, provisional flag and Sid's planned decision."""
    items = {k: dict(v) for k, v in st["items"].items()}
    for it in list(items.values()):
        sid = it.get("fills")
        slot = items.get(sid) if sid and sid.startswith("slot-") else None
        if not slot:
            continue
        if not (it.get("status") in ("posted", "scheduled") and it.get("date")):
            it["date"], it["time"] = slot.get("date") or it.get("date"), slot.get("time") or it.get("time")
            if slot.get("status") == "scheduled":
                it["status"] = "scheduled"
        for k in ("pillar", "stage", "hook_theme", "ask", "provisional", "piece", "idea", "points_to", "resource", "why"):
            if it.get(k) is None and slot.get(k) is not None:
                it[k] = slot[k]
        it["slot"] = sid
        it["decisions"] = slot.get("decisions", []) + it.get("decisions", [])
        del items[sid]
    # One live post is one piece. A planned piece that detect_posts.py found live (a `posted` event with the post's url)
    # and the item its releases.yaml row made (<VID>:<asset>:<platform>) are the same post: keep the planned piece, with
    # the release's numbers. Before this, the release showed as posted and the planned piece stayed "scheduled" in the
    # past, which is what made Studio ask "did you post this?" (Sid, 2026-11-23).
    by_url: dict[str, list[str]] = {}
    for iid, it in items.items():
        if it.get("status") == "posted" and it.get("url"):
            by_url.setdefault(it["url"], []).append(iid)
    for ids in by_url.values():
        if len(ids) < 2:
            continue
        keep, *rest = sorted(ids, key=lambda i: (str(items[i].get("source") or "").startswith("releases.yaml"),
                                                  not items[i].get("slot"), i.count(":") != 1, i))
        k = items[keep]
        for r in rest:
            o = items.pop(r)
            if not k.get("metrics") and o.get("metrics"):
                k["metrics"] = o["metrics"]
            for f in ("account", "date", "format", "video"):
                if k.get(f) is None and o.get(f) is not None:
                    k[f] = o[f]
            k.setdefault("same_post", []).append(r)
    return items


# ---------- Sid's calls and outcomes
def cmd_plan(a) -> int:
    if a.platform not in PLATFORMS:
        sys.exit(f"platform must be one of {', '.join(PLATFORMS)}")
    st = state()
    dup = planned_match(st, a.date, a.platform, a.format, a.title)
    if dup:
        sys.exit(f"already planned: {dup} ({a.date} {a.platform} {a.format} {a.title!r}); retire it first to plan it again")
    n = 1 + sum(1 for i in st["items"] if i.startswith(f"slot-{a.date.replace('-', '')}-{a.platform}-"))
    while f"slot-{a.date.replace('-', '')}-{a.platform}-{n}" in st["items"]:
        n += 1
    iid = f"slot-{a.date.replace('-', '')}-{a.platform}-{n}"
    fields = dict(video=a.video, platform=a.platform, format=a.format, title=a.title, status="planned", date=a.date)
    fields.update({k: getattr(a, k, None) for k in ("pillar", "stage", "hook_theme", "ask", "piece", "idea", "points_to", "resource", "why", "plan_slot")
                   if getattr(a, k, None)})
    if getattr(a, "provisional", False):
        fields["provisional"] = True                  # from a content tree: firmed or dropped after the cut (`firm`)
    append(dict(event="planned", item=iid, video=a.video, sid_said=a.sid_said, fields=fields))
    print(f"planned {iid}")
    return 0


def planned_match(st: dict, date, platform, fmt, title) -> str | None:
    """The slot already planned for this date, platform, format (normalized) and title, if any (retired ones are gone)."""
    want = ct.normalize(fmt, platform) or fmt
    for iid, it in st["items"].items():
        if (iid.startswith("slot-") and it.get("date") == date and it.get("platform") == platform
                and (ct.normalize(it.get("format"), platform) or it.get("format")) == want and (it.get("title") or None) == (title or None)):
            return iid
    return None


def cmd_firm(a) -> int:
    """Sid's call on a provisional slot after the cut (find-short-moments): keep it as it is, change its title, date or
    format to the real moment, or drop it. Needs his words."""
    it = need(state(), a.item)
    if not it.get("provisional"):
        sys.exit(f"{a.item} is not provisional")
    if a.drop:
        append(dict(event="retired", item=a.item, reason=f"dropped from the content tree: {a.sid_said}", sid_said=a.sid_said, by="sid"))
        print(f"{a.item}: dropped")
        return 0
    fields = {k: v for k, v in (("title", a.title), ("date", a.date), ("format", a.format), ("moment", a.moment)) if v}
    append(dict(event="firmed", item=a.item, sid_said=a.sid_said, fields=fields))
    print(f"{a.item}: firmed {fields or ''}".rstrip())
    return 0


def cmd_schedule(a) -> int:
    need(state(), a.item)
    append(dict(event="scheduled", item=a.item, date=a.date, time=a.time, sid_said=a.sid_said))
    print(f"{a.item} scheduled {a.date} {a.time or ''}".rstrip())
    return 0


def cmd_posted(a) -> int:
    need(state(), a.item)
    append(dict(event="posted", item=a.item, url=a.url, date=a.date, evidence=a.evidence, by="agent"))
    print(f"{a.item} posted {a.date}")
    return 0


def cmd_metrics(a) -> int:
    it = need(state(), a.item)
    if it.get("status") != "posted":
        sys.exit(f"{a.item} is not posted; metrics belong to posted items")
    append(dict(event="metrics", item=a.item, views=a.views, likes=a.likes, comments=a.comments, shares=a.shares, source=a.source))
    print(f"{a.item}: {a.views} views")
    return 0


def cmd_note(a) -> int:
    st = state()
    need(st, a.item)
    nid = f"N{len(st['notes']) + 1:03d}"
    append(dict(event="note", note=nid, item=a.item, sid_said=a.said, kind=a.kind, thread=a.thread))
    print(f"{nid} added on {a.item}")
    return 0


def cmd_note_status(a) -> int:
    st = state()
    n = st["notes"].get(a.note) or sys.exit(f"no note {a.note}")
    if a.status in ("accepted", "declined") and not a.said:
        sys.exit("accepted/declined need Sid's words (--said)")
    if a.status == "done" and n["status"] != "accepted":
        sys.exit(f"{a.note} is {n['status']}; only a note Sid accepted can be done")
    append(dict(event="note-status", note=a.note, status=a.status, sid_said=a.said, text=a.text,
                by="sid" if a.status in ("accepted", "declined") else "agent"))
    print(f"{a.note} {a.status}")
    return 0


def cmd_link_doc(a) -> int:
    append(dict(event="doc", doc_id=a.doc_id, url=a.url, parts=json.loads(a.parts) if a.parts else None))
    print("linked calendar doc")
    return 0


# ---------- views
def strategy_labels() -> dict:
    """{VID: {pillar, stage}} from each manifest's optional `strategy:` block (new-video-project template)."""
    out = {}
    for mf in sorted(_projects_dir().glob("VID-*/content-manifest.yaml")) + sorted(_archive_dir().glob("VID-*/content-manifest.yaml")):
        s = (yaml.safe_load(mf.read_text(encoding="utf-8")) or {}).get("strategy") or {}
        lab = {k: str(s[k]) for k in ("pillar", "stage") if isinstance(s, dict) and s.get(k) not in (None, "")}
        if lab:
            out[mf.parent.name] = lab
    return out


def idea_labels() -> dict:
    """{VID or POST id: {pillar, stage}} from the idea bank's classify and promote events (read-only; the idea bank owns
    them); a video's manifest `strategy:` block wins field by field (it is the project's own call)."""
    path = _idea_history_path()
    if not path.is_file():
        return strategy_labels()
    lab, link = {}, {}
    for line in path.read_text(encoding="utf-8").splitlines():
        e = json.loads(line) if line.strip() else {}
        if e.get("event") == "classify":
            lab.setdefault(e["idea"], {}).update({k: e[k] for k in ("pillar", "stage") if e.get(k)})
        elif e.get("event") == "promote":
            link[e["idea"]] = e.get("post") or e.get("video")
    out = {target: dict(lab[idea]) for idea, target in link.items() if target and idea in lab}
    for vid, s in strategy_labels().items():
        out[vid] = {**out.get(vid, {}), **s}
    return out


def latest(it: dict) -> dict:
    return it["metrics"][-1] if it.get("metrics") else {}


def rows(st: dict, month: str | None = None) -> list[dict]:
    out = []
    labels = idea_labels()
    for it in pieces(st).values():
        if month and (it.get("date") or "")[:7] != month:
            continue
        m = latest(it)
        out.append(dict(id=it["id"], video=it.get("video"), platform=it.get("platform"), format=it.get("format"),
                        title=it.get("title"), status=it.get("status"), date=it.get("date"), time=it.get("time"), url=it.get("url"),
                        views=m.get("views"), likes=m.get("likes"), comments=m.get("comments"), pulled_at=m.get("at"),
                        caption=it.get("caption"),
                        pillar=it.get("pillar") or labels.get(it.get("video"), {}).get("pillar"),
                        stage=it.get("stage") or labels.get(it.get("video"), {}).get("stage"),
                        hook_theme=it.get("hook_theme"), ask=it.get("ask"), provisional=bool(it.get("provisional")), slot=it.get("slot"),
                        piece=it.get("piece"), idea=it.get("idea"), resource=it.get("resource"),
                        open_notes=sum(1 for n in st["notes"].values() if n["item"] in (it["id"], it.get("slot")) and n["status"] in ("open", "proposed", "accepted"))))
    return sorted(out, key=lambda r: (r["date"] or "9999", r["video"] or "", PLATFORMS.index(r["platform"]) if r["platform"] in PLATFORMS else 99))


def cmd_pull_youtube(a) -> int:
    """Views for every posted YouTube item from YouTube's public channel feed (free, no vidIQ credits), and a list of
    uploads that are live on the channel but recorded nowhere (not in releases.yaml or the calendar)."""
    import re as _re
    import urllib.request
    feed_url = _youtube_feed_url()
    if not feed_url:
        print("pull-youtube: skipped (no youtube channel subject_id configured)")
        return 0
    xml = urllib.request.urlopen(feed_url, timeout=20).read().decode("utf-8")
    feed = {}
    for e in _re.findall(r"<entry>(.*?)</entry>", xml, _re.S):
        vid = _re.search(r"<yt:videoId>(.*?)<", e).group(1)
        views = _re.search(r'views="(\d+)"', e)
        likes = _re.search(r'starRating count="(\d+)"', e)
        feed[vid] = dict(title=_re.search(r"<title>(.*?)</title>", e).group(1), published=_re.search(r"<published>(.*?)<", e).group(1)[:10],
                         views=int(views.group(1)) if views else None, likes=int(likes.group(1)) if likes else None)
    st = state()
    known = set()
    for it in st["items"].values():
        m = _re.search(r"(?:youtu\.be/|v=|shorts/)([\w-]{11})", it.get("url") or "")
        if m and it.get("status") == "posted":
            known.add(m.group(1))
            f = feed.get(m.group(1))
            if f and f["views"] is not None:
                append(dict(event="metrics", item=it["id"], views=f["views"], likes=f["likes"], comments=None, shares=None, source="youtube-feed"))
                print(f"{it['id']}: {f['views']} views")
    missing = [(v, f) for v, f in feed.items() if v not in known]
    for v, f in missing:
        print(f"LIVE BUT NOT RECORDED: {f['published']} https://youtu.be/{v} {f['title']}")
    return 0


def cmd_pull_releases(a) -> int:
    """Copy the newest numbers each live post has in the published-content bank (publish-video's
    2-Areas/content-creation/history.jsonl, filled by `pull_post_metrics.py --record` through treg and by the daily
    post check) onto its calendar item. One bank, so the calendar and the releases catalog never disagree; an
    already-copied measurement is not copied twice."""
    bank = _releases_path().parent / "history.jsonl"
    if not bank.is_file():
        print("pull-releases: no releases history yet")
        return 0
    newest: dict = {}
    for line in bank.read_text(encoding="utf-8").splitlines():
        e = json.loads(line) if line.strip() else {}
        if e.get("event") == "metrics" and e.get("release_id"):
            when = e.get("measured_at") or e.get("at") or ""
            if when >= (newest.get(e["release_id"], {}).get("measured_at") or newest.get(e["release_id"], {}).get("at") or ""):
                newest[e["release_id"]] = e
    st = state()
    copied = 0
    for it in st["items"].values():
        src = it.get("source") or ""
        if not src.startswith("releases.yaml "):
            continue
        e = newest.get(src.split(" ", 1)[1])
        if not e:
            continue
        when = e.get("measured_at") or e.get("at")
        if any(m.get("measured_at") == when for m in it.get("metrics") or []):
            continue
        append(dict(event="metrics", item=it["id"], views=e.get("views"), likes=e.get("likes"), comments=e.get("comments"),
                    shares=e.get("shares"), extra=e.get("extra"), source=e.get("source"), measured_at=when,
                    release_id=e["release_id"]))
        copied += 1
        print(f"{it['id']}: {e.get('views')} views ({e.get('source')})")
    print(f"pull-releases: {copied} item(s) updated from the releases bank")
    return 0


def cmd_retire(a) -> int:
    need(state(), a.item)
    append(dict(event="retired", item=a.item, reason=a.reason, by="agent"))
    print(f"{a.item}: retired ({a.reason})")
    return 0


def cmd_status(a) -> int:
    st = state()
    for r in rows(st, a.month):
        perf = f"{r['views']} views (pulled {r['pulled_at']})" if r["views"] is not None else ""
        print(f"{r['date'] or 'no date':10} {r['status']:<13} {r['platform']:<15} {r['id']:<58} {perf}")
    print(f"{len(st['notes'])} note(s), {sum(1 for n in st['notes'].values() if n['status'] in ('open', 'proposed', 'accepted'))} open")
    return 0


def cmd_catalog(a) -> int:
    st = state()
    allrows = rows(st)
    bdir = bank_dir()
    atomic_write_json(bdir / "catalog.json", dict(generated_at=now(), doc=st["doc"], items=allrows, notes=list(st["notes"].values())),
                      ensure_ascii=False)
    md = ["# Content calendar catalog", "", "Generated by content_calendar.py catalog from history.jsonl. Do not edit.", "",
          "| Date | Platform | Item | Status | Pillar | Stage | Views | Pulled |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    md += [f"| {r['date'] or '—'} | {r['platform']} | {r['id']}{' (fills ' + r['slot'] + ')' if r['slot'] else ''} | {r['status']}{' (provisional)' if r['provisional'] else ''} | {r['pillar'] or '—'} | {r['stage'] or '—'} | "
           f"{r['views'] if r['views'] is not None else '—'} | {r['pulled_at'] or '—'} |" for r in allrows]
    md += mix_section(allrows)
    md += type_section(allrows)
    (bdir / "catalog.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    db = bdir / "content-calendar.db"
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    con.execute("create table events (at text, event text, item text, body text)")
    con.executemany("insert into events values (?,?,?,?)", [(e["at"], e["event"], e.get("item"), json.dumps(e, ensure_ascii=False)) for e in load()])
    con.execute("create table items (id text primary key, video text, platform text, format text, title text, status text, date text, url text, views int, pulled_at text)")
    con.executemany("insert into items values (?,?,?,?,?,?,?,?,?,?)",
                    [(r["id"], r["video"], r["platform"], r["format"], r["title"], r["status"], r["date"], r["url"], r["views"], r["pulled_at"]) for r in allrows])
    con.commit(); con.close()
    print(f"catalog: {len(allrows)} items")
    return 0


def piece_type(r: dict) -> str:
    """The content type of a calendar row in lib.content_types' names (old rows read through normalize, never rewritten);
    a name it can't tell stays as stored."""
    return ct.normalize(r.get("format"), r.get("platform"), r.get("id")) or r.get("format") or "post"


def piece_of(r: dict) -> str:
    """One piece across its platforms, as month_plan.piece_key: the slot's piece (scoped to its video), else the video or
    post id, else the item id."""
    if r.get("piece"):
        return f"{r['video']}:{r['piece']}" if r.get("video") else r["piece"]
    return r.get("video") or r["id"]


def type_section(allrows: list[dict]) -> list[str]:
    """Pieces per content type per week (the last 6 weeks with anything dated) against Sid's weekly targets."""
    try:
        tfile = _targets_file()
        tg = json.loads(tfile.read_text(encoding="utf-8")) if tfile.is_file() else {}
    except (OSError, ValueError):
        tg = {}
    per = tg.get("per_week") or {}
    weeks: dict = {}
    for r in allrows:
        if not r.get("date"):
            continue
        wk = "%d-W%02d" % datetime.date.fromisoformat(r["date"][:10]).isocalendar()[:2]
        weeks.setdefault(wk, {}).setdefault(piece_type(r), set()).add(piece_of(r))
    if not weeks:
        return []
    types = sorted(set(per) | {t for w in weeks.values() for t in w})
    md = ["", "## Content types by week", "",
          ("Targets from targets.json" + (" (proposed, not yet set by Sid)" if tg.get("status") != "set" else "") + ". "
           if per else "No targets.json yet; plan-content-month proposes them. ") + "Counted once per piece, not per platform.", "",
          "| Type | " + " | ".join(sorted(weeks)[-6:]) + " | Target a week |", "| --- |" + " --- |" * (len(sorted(weeks)[-6:]) + 1)]
    for t in types:
        md.append(f"| {t} | " + " | ".join(str(len(weeks[w].get(t, ()))) for w in sorted(weeks)[-6:]) + f" | {per.get(t, '—')} |")
    return md


def mix_section(allrows: list[dict]) -> list[str]:
    """Funnel mix per month (by distinct piece: video or post id, not per platform) against the target."""
    months = sorted({(r["date"] or "")[:7] for r in allrows if r["date"]})
    tg = dict(TARGET_MIX)
    if not any(r.get("resource") for r in allrows):   # no real resource yet: BOFU's share is planned as MOFU (month_plan.check)
        tg["mofu"] += tg.pop("bofu"); tg["bofu"] = 0
    md = ["", "## Funnel mix by month", "", f"Target: TOFU {tg['tofu']}%, MOFU {tg['mofu']}%, BOFU {tg['bofu']}%"
          + (" (BOFU folded into MOFU until a slot has a real resource)" if not tg["bofu"] else "") + ". "
          "Counted once per piece. Stage comes from the manifest's strategy, the idea bank (classify) or the planned slot.", "",
          "| Month | Pieces | TOFU | MOFU | BOFU | No stage |", "| --- | --- | --- | --- | --- | --- |"]
    for m in months[-6:]:
        pieces = {}
        for r in allrows:
            if (r["date"] or "")[:7] == m:
                if piece_type(r) not in ("ig-story", "yt-community-post"):   # these point at other pieces; not in the mix
                    pieces.setdefault(piece_of(r), r["stage"])
        n = len(pieces)
        if not n:
            continue
        c = {s: sum(v == s for v in pieces.values()) for s in STAGES}
        none = sum(v is None for v in pieces.values())
        md.append(f"| {m} | {n} | " + " | ".join(f"{c[s]} ({round(100 * c[s] / n)}%)" for s in STAGES) + f" | {none} |")
    return md


def cell(s) -> str:
    return "—" if s in (None, "") else str(s).replace("|", "\\|").replace("\n", " ")


def cmd_doc_md(a) -> int:
    st = state()
    allr = rows(st)
    rs = [r for r in allr if r["date"] and (not a.month or r["date"][:7] == a.month)]
    waiting = [r for r in allr if not r["date"] and r["status"] in ("ready", "planned", "scheduled")]
    drafts = [r for r in allr if not r["date"] and r["status"] == "draft"]
    making = [r for r in allr if r["status"] == "in-production"]
    short = lambda v: re.sub(r"^VID-\d{4}-\d{2}-", "", v or "")  # noqa: E731
    lines = ["| Date | Platform | Video | Status | Views · likes | Numbers pulled | Link |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rs + waiting:
        perf = "—" if r["views"] is None else f"{r['views']:,} · {r['likes'] if r['likes'] is not None else '—'}"
        link = f"[open]({r['url']})" if r["url"] else "—"
        lines.append(f"| {cell(r['date'] or 'not dated')} | {r['platform']} | {cell(short(r['video']))} | {r['status']} | {perf} | {cell(r['pulled_at'])} | {link} |")
    lines += ["", f"Not shown: {len(drafts)} draft social pieces "
              f"({', '.join(sorted({short(r['video']) for r in drafts})) or 'none'}) and {len(making)} videos still in production."]
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


PLATFORM_COLOR = {"youtube": 1, "youtube-shorts": 1, "x": 2, "linkedin": 3, "instagram": 4, "tiktok": 5, "threads": 6}
PLATFORM_SHORT = {"youtube": "YT", "youtube-shorts": "Sh", "x": "X", "linkedin": "in", "instagram": "IG", "tiktok": "TT", "threads": "Th"}


def cmd_widget(a) -> int:
    """A month grid: one cell per day, one chip per post, coloured by platform; every chip is stamped with its row."""
    month = a.month or datetime.date.today().strftime("%Y-%m")
    data = [dict(id=r["id"], date=r["date"], day=int(r["date"][8:10]), platform=r["platform"], tag=PLATFORM_SHORT.get(r["platform"], r["platform"]),
                 hue=PLATFORM_COLOR.get(r["platform"], 7), status=r["status"],
                 label=(f"{r['views']:,} views" if r["views"] is not None else (r["title"] or r["id"]))[:18],
                 views=r["views"]) for r in rows(state(), month) if r["date"]]
    y, mo = int(month[:4]), int(month[5:7])
    first = datetime.date(y, mo, 1)
    days = ((first.replace(month=mo % 12 + 1, year=y + (mo == 12))) - first).days
    lead = first.weekday()  # Monday = 0
    weeks = (lead + days + 6) // 7
    title = first.strftime("%B %Y")
    cw, ch, top = 104, 92, 84
    height = top + weeks * ch + 24
    code = (
        "export default () => <claude.Visualize data-claude-component='content-calendar-month' "
        f"sources={{{{rows:{{kind:'data', data:{json.dumps(data, ensure_ascii=False)}}}}}}}>"
        "{({rows, datum}) => { "
        f"const cw = {cw}, ch = {ch}, y0 = {top}, lead = {lead}, days = {days}; "
        "const ink = 'var(--cds-text-primary)', quiet = 'var(--cds-text-secondary)', grid = 'var(--cds-chart-grid)'; "
        "const cx = d => 16 + ((lead + d - 1) % 7) * cw, cy = d => y0 + Math.floor((lead + d - 1) / 7) * ch; "
        "const hue = h => ['var(--cds-chart-categorical-1)','var(--cds-chart-categorical-2)','var(--cds-chart-categorical-3)','var(--cds-chart-categorical-4)','var(--cds-chart-categorical-5)','var(--cds-chart-categorical-6)','var(--cds-chart-categorical-7)'].at(h - 1); "
        "const slot = r => rows.filter(o => o.day === r.day).indexOf(r); "
        f"return <svg viewBox='0 0 760 {height}' role='img' aria-label='Content calendar, {title}' fontSize='11.5'>"
        f"<text data-claude-text-id='title' x='16' y='30' fontSize='15' fontWeight='600' fill={{ink}}>Posts in {title}</text>"
        "<text data-claude-text-id='key' x='16' y='50' fontSize='11.5' fill={quiet}>YT long-form · Sh Short · X · in LinkedIn · IG · TT TikTok · dashed = not posted yet</text>"
        "<g data-claude-anchor='weekdays'>"
        + "".join(f"<text data-claude-text-id='wd-{d.lower()}' x='{16 + i * cw + 6}' y='{top - 8}' fontSize='11.5' fill={{quiet}}>{d}</text>"
                  for i, d in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]))
        + "</g>"
        "<g data-claude-anchor='days'>{Array.from({length: days}, (_, i) => i + 1).map(d => <g key={d}>"
        "<rect x={cx(d)} y={cy(d)} width={cw - 4} height={ch - 4} rx='6' fill='none' stroke={grid}/>"
        "<text x={cx(d) + 6} y={cy(d) + 15} fontSize='11' fill={quiet}>{d}</text></g>)}</g>"
        "{rows.map(r => { const k = slot(r), x = cx(r.day) + 4, y = cy(r.day) + 22 + k * 22, done = r.status === 'posted'; "
        "return k > 2 ? null : <g key={r.id} data-claude-anchor={`post-${r.id}`}>"
        "<rect x={x} y={y} width={cw - 12} height='18' rx='4' fill={hue(r.hue)} fillOpacity={done ? 0.3 : 0.08} stroke={hue(r.hue)} strokeWidth={done ? 1.5 : 1} strokeDasharray={done ? 'none' : '3 2'} {...datum(r)}/>"
        "<text x={x + 5} y={y + 13} fontSize='10.5' fontWeight='600' fill={ink} {...datum(r, 'tag')}>{r.tag}</text>"
        "<text x={x + 28} y={y + 13} fontSize='10.5' fill={ink} {...datum(r, 'label')}>{r.label.slice(0, 9)}</text></g>; })}"
        "</svg>; }}</claude.Visualize>;"
    )
    print(code)
    return 0


def wrap(text: str, width: int, lines: int) -> list[str]:
    words, out, cur = (text or "").split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            out.append(cur); cur = w
            if len(out) == lines:
                break
        else:
            cur = (cur + " " + w).strip()
    if len(out) < lines and cur:
        out.append(cur)
    if len(out) == lines and len(" ".join(out)) < len(" ".join(words)):
        out[-1] = out[-1][: max(0, width - 1)] + "…"
    return out


def cmd_previews(a) -> int:
    """Platform-look mock-ups (text only) of every post dated in one week, three per row."""
    start = datetime.date.fromisoformat(a.week)
    start -= datetime.timedelta(days=start.weekday())
    end = start + datetime.timedelta(days=7)
    rs = [r for r in rows(state()) if r["date"] and start.isoformat() <= r["date"] < end.isoformat()]
    if a.include_undated:
        rs += [r for r in rows(state()) if not r["date"] and r["status"] in ("ready", "planned", "scheduled")][:12]
    cards = []
    for r in rs:
        body = re.sub(r"^---\n.*?\n---\n", "", r["caption"] or "", flags=re.DOTALL)
        body = "\n".join(l for l in body.splitlines() if l.strip() and not l.lstrip().startswith(("#", "<!--", ">", "|"))
                         and "do not post" not in l.lower()) or r["title"] or ""
        lines = wrap(body.replace("\n", " "), 31, 7)
        cards.append(dict(id=r["id"], platform=r["platform"], tag=PLATFORM_SHORT.get(r["platform"], r["platform"]),
                          hue=PLATFORM_COLOR.get(r["platform"], 7), date=r["date"] or "not dated", status=r["status"],
                          handle=_platform_handle(r["platform"]),
                          l1=(lines + [""] * 7)[0], l2=(lines + [""] * 7)[1], l3=(lines + [""] * 7)[2], l4=(lines + [""] * 7)[3],
                          l5=(lines + [""] * 7)[4], l6=(lines + [""] * 7)[5], l7=(lines + [""] * 7)[6]))
    n = len(cards)
    rowsn = max(1, (n + 2) // 3)
    cw, chh = 232, 196
    height = 64 + rowsn * (chh + 16) + 8
    label = f"week of {start.isoformat()}"
    code = (
        "export default () => <claude.Visualize data-claude-component='content-calendar-previews' "
        f"sources={{{{rows:{{kind:'data', data:{json.dumps(cards, ensure_ascii=False)}}}}}}}>"
        "{({rows, datum}) => { "
        f"const cw = {cw}, chh = {chh}; "
        "const ink = 'var(--cds-text-primary)', quiet = 'var(--cds-text-secondary)', edge = 'var(--cds-chart-axis)'; "
        "const hue = h => ['var(--cds-chart-categorical-1)','var(--cds-chart-categorical-2)','var(--cds-chart-categorical-3)','var(--cds-chart-categorical-4)','var(--cds-chart-categorical-5)','var(--cds-chart-categorical-6)','var(--cds-chart-categorical-7)'].at(h - 1); "
        "const px = i => 16 + (i % 3) * (cw + 12), py = i => 64 + Math.floor(i / 3) * (chh + 16); "
        f"return <svg viewBox='0 0 760 {height}' role='img' aria-label='Post previews, {label}' fontSize='11.5'>"
        f"<text data-claude-text-id='title' x='16' y='30' fontSize='15' fontWeight='600' fill={{ink}}>How each post reads, {label}</text>"
        "<text data-claude-text-id='sub' x='16' y='48' fontSize='11.5' fill={quiet}>Text only: the caption as it will post. Comment on a card to change it.</text>"
        "{rows.map((r, i) => <g key={r.id} data-claude-anchor={`card-${r.id}`}>"
        "<rect x={px(i)} y={py(i)} width={cw} height={chh} rx='10' fill='none' stroke={edge} strokeWidth='1'/>"
        "<rect x={px(i)} y={py(i)} width={cw} height='6' rx='3' fill={hue(r.hue)} {...datum(r, 'platform')}/>"
        "<circle cx={px(i) + 22} cy={py(i) + 30} r='12' fill={hue(r.hue)} fillOpacity='0.2' stroke={hue(r.hue)}/>"
        "<text x={px(i) + 22} y={py(i) + 34} textAnchor='middle' fontSize='10' fontWeight='600' fill={ink} {...datum(r, 'tag')}>{r.tag}</text>"
        "<text x={px(i) + 42} y={py(i) + 27} fontSize='11.5' fontWeight='600' fill={ink} {...datum(r, 'handle')}>{r.handle}</text>"
        "<text x={px(i) + 42} y={py(i) + 42} fontSize='10.5' fill={quiet} {...datum(r, 'date')}>{r.date} · {r.status}</text>"
        "<text x={px(i) + 12} y={py(i) + 70} fontSize='11.5' fill={ink} {...datum(r, 'l1')}>{r.l1}</text>"
        "<text x={px(i) + 12} y={py(i) + 88} fontSize='11.5' fill={ink} {...datum(r, 'l2')}>{r.l2}</text>"
        "<text x={px(i) + 12} y={py(i) + 106} fontSize='11.5' fill={ink} {...datum(r, 'l3')}>{r.l3}</text>"
        "<text x={px(i) + 12} y={py(i) + 124} fontSize='11.5' fill={ink} {...datum(r, 'l4')}>{r.l4}</text>"
        "<text x={px(i) + 12} y={py(i) + 142} fontSize='11.5' fill={ink} {...datum(r, 'l5')}>{r.l5}</text>"
        "<text x={px(i) + 12} y={py(i) + 160} fontSize='11.5' fill={ink} {...datum(r, 'l6')}>{r.l6}</text>"
        "<text x={px(i) + 12} y={py(i) + 178} fontSize='11.5' fill={ink} {...datum(r, 'l7')}>{r.l7}</text>"
        "</g>)}"
        "</svg>; }}</claude.Visualize>;"
    )
    print(code)
    return 0


def cmd_artifact(a) -> int:
    """Calendar, posts and previews in one self-contained page (data built in) for a Claude Code artifact."""
    st = state()
    data = dict(as_of=datetime.date.today().isoformat(), items=rows(st))
    tpl = ((plugin_root() / "skills/track-content-calendar") / "assets" / "calendar-artifact.html").read_text(encoding="utf-8")
    html = tpl.replace("<script>", "<script>window.__CALENDAR__ = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";</script>\n<script>", 1)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    review_page.build(out, out)   # inline the review page kit (references/review-pages/kit.css)
    print(f"wrote {a.out} ({len(html.encode()) // 1024} KiB, {len(data['items'])} items): publish it as an artifact")
    return 0


def self_test() -> int:
    """Slot filling (stand-alone and video), duplicate refusal and family matching, on fixtures in a temp dir."""
    import tempfile
    global BANK, HISTORY, STANDALONE, PROJECTS, RELEASES, TARGETS_FILE
    keys = ("BANK", "HISTORY", "STANDALONE", "PROJECTS", "RELEASES", "TARGETS_FILE")
    saved_overrides = {k: globals()[k] for k in keys if k in globals()}
    old_idea_env = os.environ.get("IDEA_BANK_DIR")
    checks = {}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        BANK, PROJECTS, RELEASES = t / "cal", t / "projects", t / "releases.yaml"
        HISTORY, STANDALONE, TARGETS_FILE = BANK / "history.jsonl", t / "posts", BANK / "targets.json"
        os.environ["IDEA_BANK_DIR"] = str(t / "ideas")
        try:
            post = STANDALONE / "POST-2099-01-fixture"
            post.mkdir(parents=True)
            (post / "x.md").write_text("A long post.\n", encoding="utf-8")
            (post / "post.yaml").write_text(yaml.safe_dump(dict(id="POST-2099-01-fixture", idea="fixture-idea", title="Fixture",
                slot=dict(plan="plans/p.json", id="S1", date="2099-01-05", platform="x"),
                platforms=dict(x=dict(format="x-long-post", draft="x.md", status="draft")))), encoding="utf-8")
            vid = PROJECTS / "VID-2099-01-fixture"
            (vid / "publish/muse").mkdir(parents=True)
            (vid / "content-manifest.yaml").write_text(yaml.safe_dump(dict(format="youtube-long", packaging=dict(
                social=[dict(id="x-long", platform="x", format="long-post", status="draft")]))), encoding="utf-8")
            (vid / "publish/muse/tiktok.txt").write_text("caption\n", encoding="utf-8")
            plan = lambda **k: cmd_plan(argparse.Namespace(**{**dict(video=None, format="x-post", title=None, sid_said="test", pillar="1",
                                                                     stage="tofu", provisional=False), **k}))
            plan(date="2099-01-05", platform="x", format="x-post", title="Fixture", plan_slot="plans/p.json:S1", idea="fixture-idea")
            plan(date="2099-01-06", platform="x", video="VID-2099-01-fixture", title="Video X post", piece="x-post-act1")
            plan(date="2099-01-07", platform="tiktok", video="VID-2099-01-fixture", format="cutdown-short", title="Cut", piece="short-act1")
            try:
                plan(date="2099-01-05", platform="x", format="post", title="Fixture")   # legacy "post" on X is the same x-post
                checks["duplicate_refused"] = False
            except SystemExit as e:
                checks["duplicate_refused"] = "already planned" in str(e) and sum(1 for _ in load()) == 3
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()):
                cmd_sync(argparse.Namespace())
            st = state()
            fills = {iid: it.get("fills") for iid, it in st["items"].items() if it.get("fills")}
            checks["slot_fills_from_post"] = fills.get("POST-2099-01-fixture:x") == "slot-20990105-x-1"
            checks["x_post_slot_takes_video_long_post"] = fills.get("VID-2099-01-fixture:x-long") == "slot-20990106-x-1"
            checks["cutdown_slot_takes_clip"] = fills.get("VID-2099-01-fixture:tiktok") == "slot-20990107-tiktok-1"
            checks["post_item_real_format"] = st["items"]["POST-2099-01-fixture:x"]["format"] == "x-long-post"
            with contextlib.redirect_stdout(io.StringIO()) as out:
                cmd_sync(argparse.Namespace())
            checks["second_sync_quiet"] = "0 item(s)" in out.getvalue()
            rs = rows(state())
            checks["piece_shown_once"] = not any(r["id"].startswith("slot-") for r in rs) and any(r.get("piece") == "short-act1" for r in rs)
            checks["family"] = (family("x-long-post", "x") == family("x-post", "x") == family("post", "x") == "text"
                                and family("trial-reel") == family("clip") == "short" and family(None) is None)
            checks["mix_folds_bofu"] = any("BOFU 0%" in line for line in mix_section(rs))
        finally:
            for k in keys:
                if k in saved_overrides:
                    globals()[k] = saved_overrides[k]
                else:
                    globals().pop(k, None)
            os.environ.pop("IDEA_BANK_DIR", None) if old_idea_env is None else os.environ.__setitem__("IDEA_BANK_DIR", old_idea_env)
    ok = all(checks.values())
    print(json.dumps(dict(passed=ok, checks=checks)))
    return 0 if ok else 1


def main() -> int:
    if sys.argv[1:2] in (["self-test"], ["--self-test"]):
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync")
    p = sub.add_parser("plan"); p.add_argument("--date", required=True); p.add_argument("--platform", required=True)
    p.add_argument("--video"); p.add_argument("--format", default="post"); p.add_argument("--title"); p.add_argument("--sid-said", required=True)
    p.add_argument("--pillar", choices=["1", "2", "3", "4"]); p.add_argument("--stage", choices=STAGES)
    p.add_argument("--hook-theme"); p.add_argument("--ask"); p.add_argument("--provisional", action="store_true", help="a content-tree slot, firmed after the cut")
    p.add_argument("--piece", help="groups one piece's platform slots"); p.add_argument("--idea", help="the idea-bank id")
    p.add_argument("--points-to", help="ig-story / yt-community-post: that day's Short or post"); p.add_argument("--resource", help="BOFU: the real resource")
    p.add_argument("--why"); p.add_argument("--plan-slot", help="PLAN.json:S<n>, the month-plan slot this records")
    p = sub.add_parser("firm"); p.add_argument("item"); p.add_argument("--sid-said", required=True); p.add_argument("--drop", action="store_true")
    p.add_argument("--title"); p.add_argument("--date"); p.add_argument("--format"); p.add_argument("--moment", help="the moments.json id that replaces it")
    p = sub.add_parser("schedule"); p.add_argument("item"); p.add_argument("--date", required=True); p.add_argument("--time"); p.add_argument("--sid-said", required=True)
    p = sub.add_parser("posted"); p.add_argument("item"); p.add_argument("--url", required=True); p.add_argument("--date", required=True); p.add_argument("--evidence")
    p = sub.add_parser("metrics"); p.add_argument("item"); p.add_argument("--views", type=int, required=True)
    p.add_argument("--likes", type=int); p.add_argument("--comments", type=int); p.add_argument("--shares", type=int)
    p.add_argument("--source", required=True, choices=["vidiq", "browser", "studio", "api", "youtube-feed", "treg"])
    p = sub.add_parser("note"); p.add_argument("item"); p.add_argument("--said", required=True)
    p.add_argument("--kind", default="copy", choices=["copy", "visual", "timing", "platform", "question", "other"]); p.add_argument("--thread")
    p = sub.add_parser("note-status"); p.add_argument("note"); p.add_argument("--status", required=True, choices=["proposed", "accepted", "declined", "answered", "done"])
    p.add_argument("--said"); p.add_argument("--text")
    p = sub.add_parser("link-doc"); p.add_argument("--doc-id", required=True); p.add_argument("--url", required=True)
    p.add_argument("--parts", help='JSON of the doc part ids, e.g. {"main_tab":..,"main_body":..,"month_widget":..,"previews_widget":..}')
    p = sub.add_parser("status"); p.add_argument("--month")
    sub.add_parser("catalog")
    sub.add_parser("pull-youtube")
    sub.add_parser("pull-releases")
    p = sub.add_parser("retire"); p.add_argument("item"); p.add_argument("--reason", required=True)
    p = sub.add_parser("doc-md"); p.add_argument("--month")
    p = sub.add_parser("widget"); p.add_argument("--month")
    p = sub.add_parser("previews"); p.add_argument("--week", required=True); p.add_argument("--include-undated", action="store_true")
    p = sub.add_parser("artifact"); p.add_argument("--out", required=True)
    a = ap.parse_args()
    return dict(sync=cmd_sync, plan=cmd_plan, firm=cmd_firm, schedule=cmd_schedule, posted=cmd_posted, metrics=cmd_metrics, note=cmd_note,
                note_status=cmd_note_status, link_doc=cmd_link_doc, status=cmd_status, catalog=cmd_catalog,
                doc_md=cmd_doc_md, pull_youtube=cmd_pull_youtube, pull_releases=cmd_pull_releases, retire=cmd_retire, widget=cmd_widget, previews=cmd_previews, artifact=cmd_artifact)[a.cmd.replace("-", "_")](a)


if __name__ == "__main__":
    sys.exit(main())
