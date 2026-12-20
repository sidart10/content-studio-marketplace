#!/usr/bin/env python3
"""Find Sid's live posts on their own and tie each to the calendar piece it fills, so nobody asks "did you post this?".

Sid, 2026-11-23: "why do u constantly have me asking have i posted this thats too lame". Studio's Inbox asked about
every planned post whose time had passed; most were already live and recorded, filed under a different calendar item.
This script reads, never writes, every platform, and records what it finds where posted marks already live:

  live posts   releases.yaml rows (the post queue and the daily check record them), the post queue's sent results,
               Instagram's media list (Sid's own client, read only), YouTube uploads (his own OAuth client; the free
               public channel feed when that sign-in fails). LinkedIn and X have no read call here: their own clients
               post through the queue, which records each post, and the daily check's profile sweep finds the rest.
  due pieces   calendar pieces (content_calendar.pieces) still scheduled, ready or approved after their slot.
  matching     same platform; posted between 12 h before and 48 h after the slot; and one strong link: the post queue
               sent it for that video, the release row names that video, or the post's opening words are the piece's
               caption or title (match_posts.score >= 0.88). A post tied to another video never fills the piece. When
               the platform gives a length (YouTube), it must be within 2 s of the piece's master. One clear winner is
               recorded; two or more, or a post two videos both want, is ambiguous.
  recorded     certain: `releases record --unmatched --vid` when the post is in no row yet (then match_posts ties the
               master), and `content_calendar posted <item> --url` with the evidence; a project whose manifest is still
               before publish and now has live rows is moved with `phase.py reconcile` (the manifest is the record, and
               reconcile is the only writer for a live video). Ambiguous or not found: one line in the detect log
               (workspace/4-Resources/content-calendar/detect-log.jsonl), which the daily post check resolves in the
               browser (`resolve`). Nothing goes to Sid.

    W=tools/workspace/with-secrets.sh; D=tools.posting.detect_posts
    $W python3 -m $D run [--dry-run] [--no-reconcile]   # detect, record certain matches, log the rest
    python3 -m $D reconcile [--dry-run]                 # no network: videos with a live post become published
    python3 -m $D pending                               # what the daily check still has to resolve (JSON)
    python3 -m $D resolve ITEM --url URL --evidence "what the profile showed"
    python3 -m $D resolve ITEM --not-posted --note "searched <platform> profile <date>: not there"

Never posts, deletes, edits, likes or schedules anything on any platform.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.paths import checkout_python_env, repo_root
from tools.shared.workspace_layout import resolve_layout
from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402

def _layout():
    return resolve_layout()


def _root_dir() -> Path:
    override = globals().get("ROOT")
    if override is not None:
        return Path(override)
    layout = _layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def _reg_path() -> Path:
    override = globals().get("REG")
    return Path(override) if override is not None else _layout().releases_path


def _queue_path() -> Path:
    override = globals().get("QUEUE")
    return Path(override) if override is not None else _layout().post_queue_path


def _log_path() -> Path:
    override = globals().get("LOG")
    return Path(override) if override is not None else (_layout().calendar_dir / "detect-log.jsonl")


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "REG":
        return _reg_path()
    if name == "QUEUE":
        return _queue_path()
    if name == "LOG":
        return _log_path()
    if name == "ACCOUNTS":
        return _accounts()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


FEED = ""
UTC = dt.timezone.utc
DUE = ("scheduled", "ready", "approved")
FAMILY = {"youtube-shorts": "youtube", "youtube": "youtube", "instagram": "instagram", "x": "x", "linkedin": "linkedin",
          "tiktok": "tiktok", "threads": "threads"}


def _profile_accounts() -> dict[str, str]:
    from tools.shared.workspace_layout import creator_profile
    try:
        h = creator_profile().get("handles") or {}
    except FileNotFoundError:
        return {}
    return {k: h[k] for k in ("youtube", "x", "linkedin", "instagram", "tiktok") if k in h}


def _accounts() -> dict[str, str]:
    override = globals().get("ACCOUNTS")
    return dict(override) if override is not None else _profile_accounts()
EARLY, LATE, GRACE = dt.timedelta(hours=12), dt.timedelta(hours=48), dt.timedelta(minutes=30)
TEXT_SURE = 0.88
TEXT_MAYBE = 0.6   # below this a post in the time window is just another post that day, not a candidate


def sid_tz():
    from zoneinfo import ZoneInfo
    return ZoneInfo("America/Los_Angeles")


# ---------- reading ----------------------------------------------------------------------------------------------
def post_key(platform: str, url: str) -> str:
    """The platform's own id for a post, so the same post read from two places is one post."""
    u = str(url or "")
    pats = {"instagram": r"instagram\.com/(?:reel|p|tv)/([\w-]+)", "youtube": r"(?:youtu\.be/|v=|shorts/)([\w-]{11})",
            "x": r"status/(\d+)", "linkedin": r"(?:ugcPost|activity|share):(\d+)", "tiktok": r"video/(\d+)"}
    m = re.search(pats.get(platform, r"$^"), u)
    return f"{platform}:{m.group(1) if m else u.rstrip('/')}"


def when(v) -> dt.datetime | None:
    """A timestamp as an aware UTC time. releases.yaml keeps posted_at in UTC, sometimes without an offset."""
    if v in (None, ""):
        return None
    if isinstance(v, dt.datetime):
        t = v
    else:
        s = str(v).strip().replace("Z", "+00:00")
        s = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", s)   # Instagram's +0000
        try:
            t = dt.datetime.fromisoformat(s)
        except ValueError:
            return None
    return (t if t.tzinfo else t.replace(tzinfo=UTC)).astimezone(UTC)


def caption_of(row: dict) -> str:
    from tools.posting.match_posts import query
    return query(row) if row.get("note") else ""


def release_posts(rows: list[dict]) -> dict[str, dict]:
    out = {}
    for r in rows:
        if r.get("status") not in ("live", "unmatched", "scheduled") or not r.get("url"):
            continue
        k = post_key(r["platform"], r["url"])
        out[k] = {"key": k, "platform": r["platform"], "url": r["url"], "at": when(r.get("posted_at")), "vid": r.get("vid"),
                  "text": caption_of(r), "release_id": r.get("release_id"), "status": r.get("status"),
                  "scheduled_for": r.get("scheduled_for"), "form": r.get("form"), "sources": ["releases.yaml"]}
    return out


def queue_sent(path: Path | None = None) -> tuple[dict[str, dict], dict[tuple, str]]:
    """{post key: queue entry} for posts the queue sent, and {(project, platform): last error} for ones that failed."""
    path = Path(path) if path is not None else _queue_path()
    if not path.is_file():
        return {}, {}
    state: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        q = state.setdefault(e["id"], {})
        if e["event"] == "queued":
            q.update(spec=e.get("spec") or {}, at=e.get("at"))
        q["status"] = e["event"]
        if e["event"] in ("sent", "failed"):
            q["result"], q["logged_at"] = e.get("result") or {}, e.get("logged_at")
    sent, failed = {}, {}
    for qid, q in state.items():
        spec, res = q.get("spec") or {}, q.get("result") or {}
        plat = FAMILY.get(spec.get("platform"), spec.get("platform"))
        if q.get("status") == "sent" and res.get("url"):
            sent[post_key(plat, res["url"])] = {"id": qid, "project": spec.get("project"), "platform": plat, "url": res["url"],
                                                "at": when(q.get("logged_at"))}
        elif q.get("status") == "failed":
            failed[(spec.get("project"), plat)] = str(res.get("error") or "failed")[:160]
    return sent, failed


def instagram_posts(limit: int = 100) -> list[dict]:
    from tools.posting.platforms.instagram import client
    uid, after, out = client.me()["user_id"], None, []
    while len(out) < limit:
        p = {"fields": "id,permalink,timestamp,caption,media_product_type", "limit": "50"}
        if after:
            p["after"] = after
        r = client._req("GET", f"{client.graph()}/{uid}/media", p)
        out += [{"platform": "instagram", "url": m["permalink"], "at": when(m.get("timestamp")), "text": m.get("caption") or "",
                 "form": "short" if m.get("media_product_type") == "REELS" else "image"} for m in r.get("data", [])]
        after = ((r.get("paging") or {}).get("cursors") or {}).get("after")
        if not (r.get("paging") or {}).get("next") or not after:
            break
    return out


def youtube_posts() -> tuple[list[dict], str]:
    try:
        from tools.posting.platforms.youtube import analytics_client as yt
        return [{"platform": "youtube", "url": f"https://youtube.com/shorts/{v['video_id']}" if v["form"] == "short" else f"https://youtu.be/{v['video_id']}",
                 "at": when(v.get("published_at")), "text": v.get("title") or "", "duration_s": v.get("duration_s"), "form": v["form"]}
                for v in yt.uploads(50)], "youtube-api"
    except Exception as exc:  # noqa: BLE001  the sign-in expires; the public feed still lists every upload
        xml = urllib.request.urlopen(FEED, timeout=20).read().decode("utf-8")
        out = []
        for e in re.findall(r"<entry>(.*?)</entry>", xml, re.S):
            vid = re.search(r"<yt:videoId>(.*?)<", e).group(1)
            out.append({"platform": "youtube", "url": f"https://youtu.be/{vid}", "at": when(re.search(r"<published>(.*?)<", e).group(1)),
                        "text": re.search(r"<title>(.*?)</title>", e).group(1), "form": None})
        return out, f"youtube-feed (sign-in failed: {type(exc).__name__})"


def merge(posts: dict[str, dict], extra: list[dict], source: str) -> list[dict]:
    """Add platform reads to the release posts; returns the ones in no release row (new posts)."""
    new = []
    for p in extra:
        k = post_key(p["platform"], p["url"])
        if k in posts:
            cur = posts[k]
            cur["sources"].append(source)
            cur["live_on_platform"] = True
            for f in ("text", "at", "duration_s"):
                if p.get(f) and not cur.get(f):
                    cur[f] = p[f]
            continue
        posts[k] = {**p, "key": k, "vid": None, "release_id": None, "status": None, "sources": [source], "live_on_platform": True}
        new.append(posts[k])
    return new


# ---------- matching ---------------------------------------------------------------------------------------------
def slot_of(piece: dict) -> tuple[dt.datetime | None, bool]:
    """When the piece was due (Sid's time zone), and whether the slot had a time."""
    if not piece.get("date"):
        return None, False
    t = piece.get("time") or "12:00"
    try:
        local = dt.datetime.fromisoformat(f"{piece['date']}T{t}").replace(tzinfo=sid_tz())
    except ValueError:
        return None, False
    return local.astimezone(UTC), bool(piece.get("time"))


def due_pieces(items: dict, now: dt.datetime) -> list[dict]:
    out = []
    for it in items.values():
        if it.get("status") not in DUE or it.get("platform") not in FAMILY:
            continue
        slot, timed = slot_of(it)
        if slot and slot + GRACE < now:
            out.append({**it, "_slot": slot, "_timed": timed})
    return out


def text_score(post_text: str, piece: dict) -> float:
    from tools.posting.match_posts import score
    texts = [t for t in (piece.get("caption"), piece.get("title")) if t]
    if not post_text or not texts:
        return 0.0
    return max(score(post_text[:300], texts), score(" ".join(texts)[:300], [post_text]))


def judge(piece: dict, posts: list[dict], sent: dict[str, dict], master_s: float | None = None) -> dict:
    """One due piece against every live post: matched (with evidence), ambiguous (with candidates) or not_found."""
    fam = FAMILY[piece["platform"]]
    vid = piece.get("video") or str(piece["id"]).split(":")[0]
    slot, timed = piece["_slot"], piece["_timed"]
    early, late = (EARLY, LATE) if timed else (EARLY + dt.timedelta(hours=12), LATE + dt.timedelta(hours=12))
    cands = []
    for p in posts:
        if p["platform"] != fam or not p.get("at") or p.get("status") == "scheduled" and not p.get("live_on_platform"):
            continue
        if p.get("vid") and p["vid"] != vid:
            continue   # tied to another video (or a personal post): never this piece
        gap = p["at"] - slot
        if gap < -early or gap > late:
            continue
        q = sent.get(p["key"])
        links = []
        if q and q.get("project") == vid:
            links.append(f"the post queue sent it for {vid} ({q['id']})")
        if p.get("vid") == vid:
            links.append(f"releases.yaml ties it to {vid} ({p.get('release_id')})")
        ts = text_score(p.get("text") or "", piece)
        if ts >= TEXT_SURE:
            links.append(f"its opening words match the piece (score {ts:.2f})")
        if master_s and p.get("duration_s") and abs(p["duration_s"] - master_s) > 2:
            continue   # a different length is a different video
        if p.get("duration_s") and master_s:
            links.append(f"same length ({p['duration_s']:.0f} s)")
        hours = round(gap.total_seconds() / 3600, 1)
        cands.append({"url": p["url"], "key": p["key"], "posted_at": p["at"].isoformat(), "hours_from_slot": hours,
                      "text_score": round(ts, 2), "links": links, "in_releases": bool(p.get("release_id")),
                      "rank": (bool(q and q.get("project") == vid), p.get("vid") == vid, ts >= TEXT_SURE, ts, -abs(hours))})
    strong = sorted((c for c in cands if c["links"]), key=lambda c: c["rank"], reverse=True)
    base = {"item": piece["id"], "video": vid, "platform": piece["platform"], "slot": slot.isoformat()}
    if not strong:
        weak = sorted((c for c in cands if c["text_score"] >= TEXT_MAYBE), key=lambda c: c["rank"], reverse=True)[:2]
        return {**base, "verdict": "ambiguous" if weak else "not_found",
                "candidates": [{k: c[k] for k in ("url", "posted_at", "hours_from_slot", "text_score")} for c in weak]}
    top = strong[0]
    rival = next((c for c in strong[1:] if c["rank"][:3] >= top["rank"][:3]), None)
    if rival:
        return {**base, "verdict": "ambiguous", "candidates": [{k: c[k] for k in ("url", "posted_at", "hours_from_slot", "text_score", "links")} for c in (top, rival)]}
    return {**base, "verdict": "matched", "url": top["url"], "key": top["key"], "posted_at": top["posted_at"], "in_releases": top["in_releases"],
            "evidence": f"{'; '.join(top['links'])}; posted {top['hours_from_slot']:+} h from the slot"}


def detect(items: dict, posts: list[dict], sent: dict, now: dt.datetime, masters: dict | None = None) -> list[dict]:
    """Every due piece's verdict. A post two different videos both claim is ambiguous for both."""
    out = [judge(p, posts, sent, (masters or {}).get(p["id"])) for p in due_pieces(items, now)]
    claims: dict[str, set] = {}
    for v in out:
        if v["verdict"] == "matched":
            claims.setdefault(v["key"], set()).add(v["video"])
    for v in out:
        if v["verdict"] == "matched" and len(claims[v["key"]]) > 1:
            v.update(verdict="ambiguous", candidates=[{"url": v["url"], "claimed_by": sorted(claims[v["key"]])}])
    return out


# ---------- the log the daily check resolves ---------------------------------------------------------------------
def log_events(path: Path | None = None) -> list[dict]:
    path = Path(path) if path is not None else _log_path()
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.is_file() else []


def latest(path: Path | None = None) -> dict[str, dict]:
    path = Path(path) if path is not None else _log_path()
    out: dict[str, dict] = {}
    for e in log_events(path):
        out[e["item"]] = e
    return out


def pending(path: Path | None = None, items: dict | None = None) -> list[dict]:
    """Pieces the daily check still has to look for. A piece that is posted now (found, or Sid's mark) drops out."""
    path = Path(path) if path is not None else _log_path()
    out = []
    for e in latest(path).values():
        if e["verdict"] not in ("ambiguous", "not_found"):
            continue
        if items is not None and (items.get(e["item"]) or {}).get("status") not in DUE:
            continue
        out.append(e)
    return sorted(out, key=lambda e: e.get("slot") or "")


def log(verdicts: list[dict], path: Path | None = None, at: str | None = None) -> int:
    """Append a verdict only when it differs from the item's last line (the log is history, not a daily copy)."""
    path = Path(path) if path is not None else _log_path()
    last, n = latest(path), 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for v in verdicts:
            prev = last.get(v["item"]) or {}
            same = prev.get("verdict") == v["verdict"] and prev.get("url") == v.get("url") and \
                [c.get("url") for c in prev.get("candidates") or []] == [c.get("url") for c in v.get("candidates") or []]
            if same:
                continue
            f.write(json.dumps({"at": at or dt.datetime.now(UTC).isoformat(timespec="seconds"), "by": "detect_posts",
                                **{k: v[k] for k in v if k not in ("key", "in_releases")}}, ensure_ascii=False) + "\n")
            n += 1
    return n


# ---------- recording ---------------------------------------------------------------------------------------------
def _projects_dir() -> Path:
    override = globals().get("ROOT")
    if override is not None:
        return Path(override) / "workspace/1-Projects"
    return _layout().projects_dir


def sh(*args: str) -> tuple[bool, str]:
    r = subprocess.run([sys.executable, "-m", *args], capture_output=True, text=True, env=checkout_python_env(), cwd=_root_dir())
    return r.returncode == 0, (r.stdout + r.stderr).strip()[-300:]


def record(v: dict, post: dict) -> list[str]:
    """Write a certain match where posted marks are recorded: the releases bank (if new) and the calendar item."""
    done = []
    plat = FAMILY[v["platform"]]
    if not v["in_releases"]:
        ok, out = sh("tools.posting.releases", "record", "--unmatched", "--vid", v["video"], "--platform", plat,
                     "--account", _accounts().get(plat, plat), "--url", v["url"], "--posted-at", v["posted_at"],
                     "--posted-by", "unknown", *(["--form", post["form"]] if post.get("form") in ("short", "long") else []),
                     "--note", f"detected by detect_posts.py for {v['item']}: {v['evidence']}; caption starts '{(post.get('text') or '')[:80]}'")
        done.append(("release recorded" if ok else f"release record failed: {out}"))
    elif post.get("status") == "scheduled":
        ok, out = sh("tools.posting.releases", "verify", "--url", post["url"])
        done.append("scheduled row verified live" if ok else f"verify failed: {out}")
    day = when(v["posted_at"]).astimezone(sid_tz()).date().isoformat()
    ok, out = sh("tools.planning.calendar.content_calendar", "posted", v["item"], "--url", v["url"], "--date", day,
                 "--evidence", f"detect_posts.py: {v['evidence']}")
    done.append("calendar posted" if ok else f"calendar posted failed: {out}")
    return done


def to_reconcile(rows: list[dict], projects: Path | None = None) -> list[str]:
    """Projects whose manifest is still before publish while releases.yaml has a live post of theirs."""
    projects = _layout().projects_dir if projects is None else Path(projects)
    from tools.pipeline.project_view import LIVE, video_is_live
    live = {r.get("vid") for r in rows if isinstance(r, dict) and r.get("vid") and video_is_live([r], r["vid"])}
    out = []
    for vid in sorted(v for v in live if str(v).startswith("VID-")):
        man = projects / vid / "content-manifest.yaml"
        if man.is_file() and str((yaml.safe_load(man.read_text(encoding="utf-8")) or {}).get("phase")) not in LIVE:
            out.append(vid)
    return out


def master_lengths(items: dict, due: list[dict]) -> dict[str, float]:
    """The master's length for due YouTube pieces, so a platform's video length can confirm or rule out a match."""
    from tools.planning.calendar import studio_data as sd
    out = {}
    for p in due:
        if FAMILY[p["platform"]] != "youtube":
            continue
        proj = _projects_dir() / str(p.get("video") or "")
        parts = str(p["id"]).split(":")
        try:
            spec = sd.post_spec(proj if proj.is_dir() else None, p["platform"], parts[1] if len(parts) == 3 else None, "ready")
        except Exception:  # noqa: BLE001
            spec = None
        if spec and spec.get("master"):
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(proj / spec["master"])],
                               capture_output=True, text=True)
            try:
                out[p["id"]] = float(r.stdout.strip())
            except ValueError:
                pass
    return out


def c_run(a) -> int:
    from tools.planning.calendar import content_calendar as cal
    now = dt.datetime.now(UTC)
    items = cal.pieces(cal.state())
    reg = _reg_path()
    rows = (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or [] if reg.is_file() else []
    posts = release_posts(rows)
    sent, failed = queue_sent()
    for k, q in sent.items():
        if k not in posts:
            posts[k] = {"key": k, "platform": q["platform"], "url": q["url"], "at": q["at"], "vid": None, "text": "",
                        "release_id": None, "status": None, "sources": ["post-queue"]}
    sources, new = {"releases.yaml": len(posts)}, []
    for name, read in (("instagram-api", instagram_posts), ("youtube", youtube_posts)):
        try:
            got = read()
            got, label = got if isinstance(got, tuple) else (got, name)
            new += merge(posts, got, label)
            sources[label] = len(got)
        except Exception as exc:  # noqa: BLE001  one platform failing must not stop the others
            sources[name] = f"failed: {type(exc).__name__}: {str(exc)[:120]}"
    due = due_pieces(items, now)
    verdicts = detect(items, list(posts.values()), sent, now, master_lengths(items, due))
    for v in verdicts:
        if v["verdict"] == "not_found" and (v["video"], FAMILY[v["platform"]]) in failed:
            v["queue_error"] = failed[(v["video"], FAMILY[v["platform"]])]
    matched = [v for v in verdicts if v["verdict"] == "matched"]
    report = {"dry_run": a.dry_run, "sources": sources, "due": len(verdicts), "matched": len(matched),
              "ambiguous": sum(v["verdict"] == "ambiguous" for v in verdicts),
              "not_found": sum(v["verdict"] == "not_found" for v in verdicts),
              "new_posts_in_no_row": [p["url"] for p in new if p.get("at") and now - p["at"] < dt.timedelta(days=14)]}
    if not a.dry_run:
        by_key = {p["key"]: p for p in posts.values()}
        for v in matched:
            v["recorded"] = record(v, by_key[v["key"]])
        report["logged"] = log(verdicts)
        ok, out = sh("tools.posting.match_posts", "match", "--apply")
        report["match_posts"] = "ok" if ok else out
        reg = _reg_path()
        rows = (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or []
    report["reconcile"] = to_reconcile(rows)
    if not a.dry_run and not a.no_reconcile:
        report["reconciled"] = {vid: sh("tools.pipeline.phase", "reconcile", str(_projects_dir() / vid))[0] for vid in report["reconcile"]}
    report["verdicts"] = verdicts
    print(json.dumps(report, indent=1, ensure_ascii=False, default=str))
    return 0


def c_reconcile(a) -> int:
    """No network: move every video that releases.yaml shows live, while its manifest is still before publish, to
    published. The hourly sender runs it, since a post it sends is recorded without `run` ever looking (Sid,
    2026-12-17: Studio's board showed 17 posted videos as still in packaging)."""
    reg = _reg_path()
    rows = (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or []
    todo = to_reconcile(rows)
    done = {} if a.dry_run else {vid: sh("tools.pipeline.phase", "reconcile", str(_projects_dir() / vid))[0] for vid in todo}
    print(json.dumps({"ok": all(done.values()), "reconcile": todo, "reconciled": done}, indent=1))
    return 0 if all(done.values()) else 1


def c_pending(a) -> int:
    from tools.planning.calendar import content_calendar as cal
    print(json.dumps(pending(items=cal.pieces(cal.state())), indent=1, ensure_ascii=False))
    return 0


def c_resolve(a) -> int:
    """The daily check's answer after looking on the profile itself: the post's url, or that it isn't there."""
    from tools.planning.calendar import content_calendar as cal
    it = cal.pieces(cal.state()).get(a.item) or sys.exit(f"unknown calendar item {a.item}")
    if a.not_posted:
        log([{"item": a.item, "video": it.get("video"), "platform": it.get("platform"), "verdict": "not_posted", "note": a.note}])
        print(json.dumps({"ok": True, "item": a.item, "verdict": "not_posted"}))
        return 0
    plat = FAMILY[it["platform"]]
    reg = _reg_path()
    rows = (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or []
    post = release_posts(rows).get(post_key(plat, a.url)) or {"url": a.url, "status": None}
    v = {"item": a.item, "video": it.get("video") or a.item.split(":")[0], "platform": it["platform"], "verdict": "matched",
         "url": a.url, "posted_at": (post.get("at") or when(a.posted_at) or dt.datetime.now(UTC)).isoformat(),
         "in_releases": bool(post.get("release_id")), "evidence": f"resolved by the daily check: {a.evidence}"}
    if not v["in_releases"] and not a.posted_at:
        sys.exit("this post is in no releases.yaml row: pass --posted-at (ISO with zone) from the platform")
    v["recorded"] = record(v, post)
    log([v])
    print(json.dumps({"ok": True, **v}, ensure_ascii=False, default=str))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("run")
    s.add_argument("--dry-run", action="store_true", help="read and match, write nothing")
    s.add_argument("--no-reconcile", action="store_true", help="leave manifests' phase alone")
    sp.add_parser("pending")
    s = sp.add_parser("reconcile", help="no network: mark videos with a live post as published")
    s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("resolve")
    s.add_argument("item")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--url")
    g.add_argument("--not-posted", action="store_true")
    s.add_argument("--evidence", default="seen on the profile")
    s.add_argument("--posted-at", help="with --url, when the post is in no releases.yaml row yet")
    s.add_argument("--note", default="")
    a = ap.parse_args()
    return {"run": c_run, "pending": c_pending, "resolve": c_resolve, "reconcile": c_reconcile}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
