#!/usr/bin/env python3
"""The trial-reel loop's rules (#46): the 48 h read, the winner pick, Sid's usual, and the records it leaves for Sid.

Every Short goes to Instagram first as a Trial Reel (shown to non-followers); two hooks only when the hook pick was
close. `trial_hooks tick` reads each trial at 48 h and calls in here. Kept apart from trial_hooks.py so the rules can
be read, tested and changed in one place.

The measures, in order (#36 story 57):
  1. skip rate: reels_skip_rate, the share of initial views that left in the first 3 seconds (lower is better);
  2. watch share: average watch time / the Short's length (higher is better);
  3. shares + saves per accounts reached (higher is better).
A trial counts only with at least MIN_VIEWS views. A trial still under it at 48 h is re-read every REREAD until it
gets there or reaches MAX_WAIT; then it is read as it stands and marked "under 300 views".

The pick: a hook beats another on the first measure that differs clearly (skip rate by SKIP_GAP points, watch share by
WATCH_GAP relative, shares + saves per reach by SS_GAP relative and at least SS_MIN_ACTIONS more actions); a measure
that is close passes to the next. The winner beats every other counted hook; otherwise it is too close and the first
choice goes out. One trial alone is its own winner.

Watch share needs the Short's length: from the variant's duration_s (recorded at `open`), else ffprobe of the master
when it is on this machine, else a length an earlier `usual --refresh` measured. In a cloud run with none of those
it is None and the pick passes to shares + saves per reach.

Sid's usual: medians of the same three measures over his live Instagram Reels (trial reels when there are at least
MIN_USUAL of them, else all Reels), read with `usual --refresh` (read-only, treg's free insights call) into
workspace/4-Resources/content-calendar/instagram-usual.json. A winner is above usual when its skip rate is below the
usual one and its watch share or shares + saves per reach is at or above usual. With fewer than MIN_USUAL measured
Reels there is no usual, so nothing is called above it.

What it leaves (Studio #39 isn't built, so these are records Studio will read later; the session brief and
workspace_status count the open ones). workspace/4-Resources/content-calendar/trial-cards.jsonl, append-only:
  - share-trial: the winner is above usual; Sid shares it to followers in the Instagram app (the API can't). Closed by
    itself when trial_hooks sees is_shared_to_feed turn true.
  - post-winner: YouTube Shorts, TikTok and LinkedIn get the winner. Posts already held in the queue with
    --after-hook-test go out by themselves; any platform with nothing held waits here for Sid's send it.
  - reedit-hook-pick: a losing hook, or a lone trial below usual, offered for a re-edit. The options are the
    script's own hook lines that haven't been trialled (Sid's wording, never rewritten) or "Sid writes a new line";
    visuals, cover, caption, music and trims are the agent's. At most MAX_REEDITS per Short.
Nothing here posts, shares, deletes or schedules anything.

    L=tools.analytics.checkpoints.trial_loop
    tools/workspace/with-secrets.sh python3 -m $L usual --refresh   # read Sid's Reels, rewrite the usual (read-only)
    python3 -m $L usual                                             # print the stored usual
    python3 -m $L cards [--open]                                    # the records for Studio's Inbox
    python3 -m $L answer <card-id> --pick <option> --sid-said "his words"   # record Sid's answer (posts nothing)
    python3 -m $L tests-screen                                      # variants, winner and lesson per test (Studio's Tests)
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import statistics
import subprocess
import sys
import uuid
from pathlib import Path

from tools.shared.workspace_layout import resolve_layout


def _cards_path() -> Path:
    override = os.environ.get("TRIAL_CARDS_LOG")
    return Path(override) if override else (resolve_layout().calendar_dir / "trial-cards.jsonl")


def _usual_path() -> Path:
    override = os.environ.get("TRIAL_USUAL_FILE")
    return Path(override) if override else (resolve_layout().calendar_dir / "instagram-usual.json")


def _projects_dir() -> Path:
    override = os.environ.get("TRIAL_PROJECTS_DIR")
    return Path(override) if override else resolve_layout().projects_dir


def _registry_path() -> Path:
    override = os.environ.get("TRIAL_REGISTRY")
    return Path(override) if override else resolve_layout().releases_path


def __getattr__(name: str):
    if name == "CARDS":
        return _cards_path()
    if name == "USUAL":
        return _usual_path()
    if name == "PROJECTS":
        return _projects_dir()
    if name == "REGISTRY":
        return _registry_path()
    if name == "ROOT":
        return resolve_layout().workspace_root
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

READ_AT_H = 48
MIN_VIEWS = 300
REREAD = datetime.timedelta(hours=12)
MAX_WAIT = datetime.timedelta(days=7)
SKIP_GAP = 3.0           # percentage points
WATCH_GAP = 0.10         # relative
SS_GAP = 0.20            # relative
SS_MIN_ACTIONS = 2
MIN_USUAL = 3
MAX_REEDITS = 2
FOLLOW_ON = ("youtube", "tiktok", "linkedin")   # Facebook joins once Sid posts there (#46)
USUAL_STALE = datetime.timedelta(days=7)
METRICS = ("views,reach,saved,shares,likes,comments,total_interactions,ig_reels_avg_watch_time,"
           "ig_reels_video_view_total_time,reels_skip_rate")


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def ts(s: str) -> datetime.datetime:
    d = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)


# ---- measures -------------------------------------------------------------------------------------------------------

def _value(item: dict):
    if "total_value" in item:
        return (item["total_value"] or {}).get("value")
    vals = item.get("values") or []
    return vals[0].get("value") if vals else None


def parse_insights(body: dict) -> dict:
    """An instagram media insights body (Graph API shape, as treg returns it) -> the raw numbers we keep."""
    raw = {d["name"]: _value(d) for d in (body or {}).get("data", [])}
    watch = raw.get("ig_reels_avg_watch_time")
    total = raw.get("ig_reels_video_view_total_time")
    return {"views": raw.get("views"), "reach": raw.get("reach"), "likes": raw.get("likes"), "comments": raw.get("comments"),
            "shares": raw.get("shares"), "saved": raw.get("saved"),
            "avg_watch_s": round(watch / 1000, 2) if isinstance(watch, (int, float)) else None,
            "total_watch_s": round(total / 1000, 1) if isinstance(total, (int, float)) else None,
            "skip_rate": raw.get("reels_skip_rate")}


def measures(m: dict, duration_s: float | None) -> dict:
    """The three ranked measures from one read (None where a number is missing)."""
    reach, watch = m.get("reach"), m.get("avg_watch_s")
    ss = (m.get("shares") or 0) + (m.get("saved") or 0)
    return {"skip_rate": m.get("skip_rate"),
            "watch_share": round(watch / duration_s, 4) if watch is not None and duration_s else None,
            "ss_per_reach": round(ss / reach, 4) if reach else None,
            "ss_actions": ss, "views": m.get("views")}


def counted(x: dict) -> bool:
    return (x.get("views") or 0) >= MIN_VIEWS


def compare(a: dict, b: dict) -> tuple[int, str]:
    """+1 if a beats b, -1 if b beats a, 0 if too close on all three; with the measure that decided it."""
    sa, sb = a.get("skip_rate"), b.get("skip_rate")
    if sa is not None and sb is not None and abs(sa - sb) >= SKIP_GAP:
        return (1 if sa < sb else -1), "skip rate"
    wa, wb = a.get("watch_share"), b.get("watch_share")
    if wa is not None and wb is not None and max(wa, wb) > 0 and abs(wa - wb) >= WATCH_GAP * max(min(wa, wb), 1e-9):
        return (1 if wa > wb else -1), "watch share"
    ra, rb = a.get("ss_per_reach"), b.get("ss_per_reach")
    if ra is not None and rb is not None and abs((a.get("ss_actions") or 0) - (b.get("ss_actions") or 0)) >= SS_MIN_ACTIONS \
            and abs(ra - rb) >= SS_GAP * max(min(ra, rb), 1e-9):
        return (1 if ra > rb else -1), "shares + saves per reach"
    return 0, "too close"


def pct(x) -> str:
    return "?" if x is None else f"{x * 100:.1f}%"


def describe(label: str, x: dict) -> str:
    return (f"{label}: skip {x.get('skip_rate') if x.get('skip_rate') is not None else '?'}%, watch share "
            f"{pct(x.get('watch_share'))}, shares+saves/reach {pct(x.get('ss_per_reach'))}, {x.get('views')} views")


def pick(ms: dict[str, dict], first: str) -> dict:
    """{winner, too_close, reason, decided_by, counted} from {label: measures}."""
    ok = {k: v for k, v in ms.items() if counted(v)}
    if len(ms) == 1:
        (only,) = ms
        return {"winner": only, "too_close": False, "decided_by": "single trial", "counted": list(ok),
                "reason": f"single trial{'' if ok else f' (under {MIN_VIEWS} views)'}"}
    if not ok:
        return {"winner": first, "too_close": True, "decided_by": "views", "counted": [],
                "reason": f"no hook reached {MIN_VIEWS} views; the first choice goes out"}
    if len(ok) == 1:
        (only,) = ok
        return {"winner": only, "too_close": False, "decided_by": "views", "counted": [only],
                "reason": f"only {only} reached {MIN_VIEWS} views"}
    for k in ok:
        results = [compare(ok[k], ok[o]) for o in ok if o != k]
        if all(r[0] == 1 for r in results):
            by = results[0][1] if len({r[1] for r in results}) == 1 else ", ".join(sorted({r[1] for r in results}))
            return {"winner": k, "too_close": False, "decided_by": by, "counted": list(ok),
                    "reason": f"{k} beat every other hook on {by}"}
    return {"winner": first if first in ok else next(iter(ok)), "too_close": True, "decided_by": "too close", "counted": list(ok),
            "reason": "too close on skip rate, watch share and shares + saves per reach; the first choice goes out"}


def vs_usual(x: dict, usual: dict | None) -> dict:
    """{known, above, detail} for one trial's measures against Sid's usual."""
    if not usual or (usual.get("posts") or 0) < MIN_USUAL:
        return {"known": False, "above": False, "detail": f"no usual yet (fewer than {MIN_USUAL} measured Reels)"}
    if not counted(x):
        return {"known": True, "above": False, "detail": f"under {MIN_VIEWS} views, not compared"}
    u = usual["median"]
    skip_better = x.get("skip_rate") is not None and u.get("skip_rate") is not None and x["skip_rate"] < u["skip_rate"]
    watch_ok = x.get("watch_share") is not None and u.get("watch_share") is not None and x["watch_share"] >= u["watch_share"]
    ss_ok = x.get("ss_per_reach") is not None and u.get("ss_per_reach") is not None and x["ss_per_reach"] >= u["ss_per_reach"]
    detail = (f"skip {x.get('skip_rate')}% vs usual {u.get('skip_rate')}%, watch share {pct(x.get('watch_share'))} vs "
              f"{pct(u.get('watch_share'))}, shares+saves/reach {pct(x.get('ss_per_reach'))} vs {pct(u.get('ss_per_reach'))}")
    return {"known": True, "above": bool(skip_better and (watch_ok or ss_ok)), "detail": detail}


def lesson(labels: dict[str, str], ms: dict[str, dict], p: dict) -> str:
    w = p["winner"]
    if len(ms) == 1:
        return f"Single trial: {describe(w, ms[w])}."
    if p["too_close"]:
        return f"Too close to call ({p['reason']}). " + "; ".join(describe(k, v) for k, v in ms.items()) + "."
    losers = [k for k in ms if k != w]
    hook = labels.get(w)
    return (f"{w}{f' ({hook!r})' if hook else ''} won on {p['decided_by']} over {', '.join(losers)}. "
            + "; ".join(describe(k, v) for k, v in ms.items()) + ".")


# ---- Sid's usual ----------------------------------------------------------------------------------------------------

def load_usual() -> dict | None:
    try:
        return json.loads(_usual_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def summarise(posts: list[dict]) -> dict:
    trials = [p for p in posts if p.get("format") == "trial-reel"]
    pool = trials if len(trials) >= MIN_USUAL else posts
    med = {}
    for k in ("skip_rate", "watch_share", "ss_per_reach"):
        vals = [p["measures"][k] for p in pool if p["measures"].get(k) is not None]
        med[k] = round(statistics.median(vals), 4) if vals else None
    return {"pool": "trial reels" if pool is trials else "all reels", "posts": len(pool), "median": med}


def duration_of(master: str | None) -> float | None:
    """The Short's length in seconds from its master (workspace-relative), when the file is on this machine."""
    if not master:
        return None
    p = Path(master)
    p = p if p.is_absolute() else resolve_layout().workspace_root / master
    if not p.is_file():
        return None
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                             capture_output=True, text=True, timeout=30)
        return round(float(out.stdout.strip()), 2)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def reel_rows() -> list[dict]:
    import yaml
    reg = _registry_path()
    rows = (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or [] if reg.exists() else []
    return [r for r in rows if isinstance(r, dict) and r.get("platform") == "instagram" and r.get("status") == "live"
            and r.get("url") and "/reel/" in str(r.get("url"))]


def read_reel(url: str, fixtures: dict | None = None) -> dict:
    """Lifetime insights for one Reel by its permalink. Fixtures: {url: insights body} (recorded treg responses)."""
    if fixtures is not None:
        if url not in fixtures:
            raise LookupError(f"no fixture for {url}")
        f = fixtures[url]
        return dict(parse_insights(f.get("body", f)), media_id=f.get("media_id"), shared_to_feed=f.get("is_shared_to_feed"),
                    source={"fixture": f.get("recorded_from", "fixture")})
    from tools.posting.platforms.instagram import client as ig
    from tools.shared.treg import Treg
    m = ig.find_media(url)
    if not m:
        raise LookupError(f"not found on the account: {url}")
    shared = ig._req("GET", f"{ig.graph()}/{m['id']}", {"fields": "is_shared_to_feed"}).get("is_shared_to_feed")
    res = Treg(caller="measure-video-performance:trial_loop").call("instagram.instagram.media.insights", query={"ig_media_id": m["id"], "metric": METRICS})
    return dict(parse_insights(res.body), media_id=m["id"], shared_to_feed=shared, source={"insights": res.source()})


def refresh_usual(fixtures: dict | None = None, rows: list[dict] | None = None, at: datetime.datetime | None = None) -> dict:
    posts, errors = [], []
    known = {p["url"]: p.get("duration_s") for p in (load_usual() or {}).get("reels") or [] if p.get("duration_s")}
    for r in rows if rows is not None else reel_rows():
        try:
            m = read_reel(r["url"], fixtures)
        except Exception as e:   # noqa: BLE001 - one unreadable Reel doesn't stop the rest
            errors.append({"url": r["url"], "error": str(e)[:200]})
            continue
        d = r.get("duration_s") or duration_of(r.get("master")) or known.get(r["url"])   # a length measured on the Mac is kept
        posts.append({"release_id": r.get("release_id"), "vid": r.get("vid"), "url": r["url"], "format": r.get("format"),
                      "posted_at": str(r.get("posted_at")), "duration_s": d, "metrics": {k: v for k, v in m.items() if k != "source"},
                      "measures": measures(m, d)})
    out = {"updated_at": (at or now()).isoformat(timespec="seconds"), **summarise(posts),
           "note": "lifetime numbers at whatever age each Reel was read; skip rate and watch share are rates, so age matters little",
           "reels": posts, "errors": errors}
    usual_path = _usual_path()
    usual_path.parent.mkdir(parents=True, exist_ok=True)
    usual_path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def usual_for_tick(at: datetime.datetime, fixtures: dict | None = None) -> dict | None:
    """The stored usual, refreshed first when it is older than USUAL_STALE (live runs only)."""
    u = load_usual()
    if fixtures is None and (not u or at - ts(u["updated_at"]) > USUAL_STALE):
        try:
            u = refresh_usual(at=at)
        except Exception:   # noqa: BLE001 - keep the old usual (or none) rather than fail the tick
            pass
    return u


# ---- records for Sid (Studio's Inbox, later) --------------------------------------------------------------------------

def load_cards() -> list[dict]:
    cards_path = _cards_path()
    return [json.loads(l) for l in cards_path.read_text(encoding="utf-8").splitlines() if l.strip()] if cards_path.exists() else []


def cards(open_only: bool = False) -> list[dict]:
    out: dict = {}
    for e in load_cards():
        if e["event"] == "card":
            out[e["card"]] = dict(e, status="open")
        elif e["card"] in out:
            out[e["card"]].update(status=e["event"], closed=e)
    rows = list(out.values())
    return [c for c in rows if c["status"] == "open"] if open_only else rows


def add_card(kind: str, at: datetime.datetime, **fields) -> dict:
    ev = {"logged_at": at.isoformat(timespec="seconds"), "event": "card", "card": f"tc-{uuid.uuid4().hex[:10]}", "kind": kind,
          "source": "trial_loop", **fields}
    cards_path = _cards_path()
    cards_path.parent.mkdir(parents=True, exist_ok=True)
    with cards_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def close_card(card: str, event: str, at: datetime.datetime, **fields) -> None:
    with _cards_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps({"logged_at": at.isoformat(timespec="seconds"), "event": event, "card": card, **fields},
                           ensure_ascii=False) + "\n")


def script_hooks(vid: str) -> dict[str, str]:
    """{hook id: text} from the project's short-script.json (Sid's lines)."""
    try:
        projects = _projects_dir()
        here = projects / vid
        if not here.is_dir() and projects.name == "1-Projects":   # archived since
            here = projects.parent / "5-Archive" / vid
        elif not here.is_dir():
            alt = resolve_layout().archive_dir / vid
            if alt.is_dir():
                here = alt
        d = json.loads((here / "short-script.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {h["id"]: h.get("text", "") for h in d.get("hook_options") or [] if isinstance(h, dict) and h.get("id")}


def hook_text(vid: str, variant: dict, label: str) -> str | None:
    if variant.get("text"):
        return variant["text"]
    hid = (variant.get("hook") or "").split(":")[-1] or label
    return script_hooks(vid).get(hid)


def piece_of(master: str | None) -> str:
    """The piece a master belongs to: its file name before "--" ("short", "part1", "elon2008-p1-hinglish")."""
    name = Path(str(master or "")).name
    return name.split("--")[0] if "--" in name else ""


def _same_piece(a: str, b: str) -> bool:
    main = {"", "short", "main"}   # a project's one Short is recorded as asset "short" or "main"
    return a == b or (a in main and b in main)


def language_of(vid: str, master: str | None) -> str | None:
    """The manifest language version a master belongs to (e.g. "hinglish"), None for the main version."""
    import yaml
    langs = {}
    m = _projects_dir() / vid / "content-manifest.yaml"
    if m.exists():
        try:
            langs = (yaml.safe_load(m.read_text(encoding="utf-8")) or {}).get("languages") or {}
        except yaml.YAMLError:
            langs = {}
    text = str(master or "").lower()
    for lang, row in {**{"hinglish": {}}, **langs}.items():
        path = str((row or {}).get("path") or f"{lang}/").lower()
        if f"-{lang}--" in text or f"/{path}" in f"/{text}" or Path(text).name.startswith(f"{lang}--"):
            return lang
    return None


def follow_on_for(vid: str, master: str | None) -> list[str]:
    """Platforms a winner goes to next. A language version goes only where its manifest names an account other than
    Instagram (Sid 2026-12-19: Hinglish stays on Instagram), so a Hinglish trial makes no post-winner card by default."""
    lang = language_of(vid, master)
    if not lang:
        return list(FOLLOW_ON)
    import yaml
    m = _projects_dir() / vid / "content-manifest.yaml"
    try:
        accounts = ((((yaml.safe_load(m.read_text(encoding="utf-8")) or {}).get("languages") or {}).get(lang) or {})
                    .get("accounts") or {}) if m.exists() else {}
    except yaml.YAMLError:
        accounts = {}
    return [p for p in FOLLOW_ON if p in accounts]


def already_out(vid: str, master: str | None, platforms: list[str]) -> dict[str, str]:
    """{platform: url or queue id} where this piece is already live (releases.yaml, a found "unmatched" post too) or
    queued or sent (post queue),
    so a card never asks to post something that is already out (2026-12-19: 20 stale cards, most already live)."""
    import yaml
    piece, out = piece_of(master), {}
    reg = _registry_path()
    rows = (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or [] if reg.exists() else []
    for r in rows:
        if (isinstance(r, dict) and r.get("vid") == vid and r.get("platform") in platforms and r.get("status") in ("live", "unmatched")
                and r["platform"] not in out and _same_piece(piece, piece_of(r.get("master")) or str(r.get("asset") or ""))):
            out[r["platform"]] = r.get("url") or r.get("release_id") or "live"
    try:
        from tools.posting import post_queue
        items = post_queue.state().values()
    except Exception:   # noqa: BLE001 - no queue log: nothing queued
        items = []
    for i in items:
        spec = i.get("spec") or {}
        if (spec.get("project") == vid and spec.get("platform") in platforms and spec["platform"] not in out
                and i.get("status") in ("queued", "sending", "sent") and not i.get("after_hook_test")
                and _same_piece(piece, piece_of(spec.get("master")))):
            out[spec["platform"]] = i["id"]
    return out


def after_decision(t: dict, at: datetime.datetime, usual: dict | None, held: dict[str, str]) -> list[dict]:
    """The records a decided trial leaves: share ask, follow-on posts, re-edit picks. `held` = {platform: queue id} of
    posts already queued with --after-hook-test for this test."""
    d = t["decision"]
    vid, w = t["vid"], d["winner"]
    wm = (d.get("measures") or {}).get(w) or {}
    url = ((t["snapshots"].get(w) or {}).get("url"))
    made = []
    u = vs_usual(wm, usual)
    if u["above"] and url:
        made.append(add_card("share-trial", at, vid=vid, test=t["test"], label=w, url=url,
                             title=f"Share {vid} {w} to your followers",
                             body=f"The trial beat your usual at 48 h ({u['detail']}). Open the reel in the Instagram app "
                                  f"and tap Share to followers.", main_action="I shared it",
                             options=["I shared it", "Not this one"]))
    platforms = follow_on_for(vid, d["master"])
    held = {p: q for p, q in held.items() if p in platforms}
    out = already_out(vid, d["master"], [p for p in platforms if p not in held])
    waiting = [p for p in platforms if p not in held and p not in out]
    if waiting or held:   # nothing left to post anywhere: no card
        made.append(add_card("post-winner", at, vid=vid, test=t["test"], label=w, master=d["master"],
                             platforms=platforms, held=held, already=out, waiting_send_it=waiting,
                             title=f"Post {vid}'s winner ({w}) to {', '.join(waiting or held)}",
                             body=(f"Held posts go out with {w}'s master by themselves: {', '.join(f'{p} ({q})' for p, q in held.items())}. "
                                   if held else "") +
                                  (f"Already out: {', '.join(out)}. " if out else "") +
                                  (f"Nothing is queued yet for {', '.join(waiting)}; send it queues them with this master." if waiting else ""),
                             main_action="Send it" if waiting else "Nothing to do", options=["Send it", "Not now"] if waiting else []))
    weak = [k for k in t["variants"] if k != w] if len(t["variants"]) > 1 and not d["too_close"] else []
    if len(t["variants"]) == 1 and u["known"] and not u["above"] and counted(wm):
        weak = [w]
    done = sum(1 for c in cards() if c["kind"] == "reedit-hook-pick" and c.get("vid") == vid)
    tried = {(v.get("hook") or "").split(":")[-1] for v in t["variants"].values()} | set(t["variants"])
    untried = {k: v for k, v in script_hooks(vid).items() if k not in tried and v}
    for label in weak:
        if done >= MAX_REEDITS:
            break
        lost = hook_text(vid, t["variants"][label], label)
        made.append(add_card("reedit-hook-pick", at, vid=vid, test=t["test"], label=label, lost_hook=lost,
                             winner=None if label == w else w, winner_hook=None if label == w else hook_text(vid, t["variants"][w], w),
                             measures=(d.get("measures") or {}).get(label), usual=u["detail"] if label == w else None,
                             title=f"Pick a hook line for a re-edit of {vid} ({label})",
                             body=("Below your usual at 48 h. " if label == w else f"Lost to {w}. ") +
                                  "Pick one of your script's untried hook lines, or write a new one. The agent changes only "
                                  "visuals, cover, caption, music and trims by itself.",
                             options=[*(f"{k}: {v}" for k, v in untried.items()), "I'll write a new line", "No re-edit"],
                             main_action="Pick a line", reedit_number=done + 1))
        done += 1
    return made


def close_shared(at: datetime.datetime, shared_urls: set[str]) -> list[str]:
    """Share asks whose reel Instagram now shows on the feed: closed by themselves."""
    out = []
    for c in cards(open_only=True):
        if c["kind"] == "share-trial" and c.get("url") in shared_urls:
            close_card(c["card"], "done", at, by="is_shared_to_feed")
            out.append(c["card"])
    return out


def brief_line() -> str | None:
    """One line for the session brief: open trial records waiting on Sid (stdlib only)."""
    open_ = cards(open_only=True)
    if not open_:
        return None
    n = {k: sum(1 for c in open_ if c["kind"] == k) for k in ("share-trial", "reedit-hook-pick", "post-winner")}
    parts = [f"{n['share-trial']} to share to followers" if n["share-trial"] else "",
             f"{n['reedit-hook-pick']} re-edit hook picks" if n["reedit-hook-pick"] else "",
             f"{n['post-winner']} winners to post elsewhere" if n["post-winner"] else ""]
    return ("Trial reels waiting on Sid (python3 -m tools.analytics.checkpoints.trial_loop cards --open): "
            + ", ".join(p for p in parts if p) + ".")


# ---- CLI ------------------------------------------------------------------------------------------------------------

def c_usual(a) -> int:
    if a.refresh:
        fixtures = json.loads(Path(a.fixtures).read_text()) if a.fixtures else None
        out = refresh_usual(fixtures)
        print(json.dumps({k: out[k] for k in ("updated_at", "pool", "posts", "median", "errors")}, ensure_ascii=False))
    else:
        u = load_usual()
        print(json.dumps({k: u.get(k) for k in ("updated_at", "pool", "posts", "median")} if u else {"usual": None}))
    return 0


def c_cards(a) -> int:
    print(json.dumps(cards(a.open), indent=1, ensure_ascii=False))
    return 0


def c_answer(a) -> int:
    c = next((c for c in cards(open_only=True) if c["card"] == a.card), None)
    if not c:
        sys.exit(f"{a.card} is not an open trial card")
    if not a.sid_said.strip():
        sys.exit("an answer needs Sid's words (--sid-said)")
    if c.get("options"):   # Sid's pick is one of the offered lines, word for word, or its id ("H2"); never an edited line
        by_id = {o.split(":")[0]: o for o in c["options"] if ":" in o}
        a.pick = by_id.get(a.pick, a.pick)
        if a.pick not in c["options"]:
            sys.exit(f"--pick must be one of: {' | '.join(c['options'])}")
    close_card(a.card, "answered", now(), pick=a.pick, sid_said=a.sid_said)
    out = {"ok": True, "card": a.card, "pick": a.pick}
    if c["kind"] == "post-winner" and a.pick == "Send it":
        out["next"] = (f"queue each of {', '.join(c['waiting_send_it'])} with tools.posting.post_queue add, master "
                       f"{c['master']}, --sid-said with his words (publish-video). This command posts nothing.")
    print(json.dumps(out, ensure_ascii=False))
    return 0


def c_tests_screen(a) -> int:
    from tools.analytics.checkpoints import trial_hooks as th
    rows = []
    for t in th.tests().values():
        d = t["decision"] or {}
        rows.append({"test": t["test"], "vid": t["vid"], "rule": t.get("rule", "reach-watch-72h"), "opened": t["logged_at"],
                     "variants": [{"label": k, "hook": hook_text(t["vid"], v, k), "posted": (t["posts"].get(k) or {}).get("url"),
                                   "metrics": (t["snapshots"].get(k) or {}).get("metrics"),
                                   "measures": (d.get("measures") or {}).get(k)} for k, v in t["variants"].items()],
                     "winner": d.get("winner"), "too_close": d.get("too_close"), "vs_usual": d.get("vs_usual"),
                     "lesson": d.get("lesson") or d.get("reason")})
    print(json.dumps(rows, indent=1, ensure_ascii=False))
    return 0


def main() -> int:
    from tools.shared.venv import reexec_in_workspace_venv
    reexec_in_workspace_venv("yaml")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("usual"); s.add_argument("--refresh", action="store_true"); s.add_argument("--fixtures")
    s = sp.add_parser("cards"); s.add_argument("--open", action="store_true")
    s = sp.add_parser("answer"); s.add_argument("card"); s.add_argument("--pick", required=True); s.add_argument("--sid-said", required=True)
    sp.add_parser("tests-screen")
    a = ap.parse_args()
    return {"usual": c_usual, "cards": c_cards, "answer": c_answer, "tests-screen": c_tests_screen}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
