#!/usr/bin/env python3
"""Hook tests on Instagram Trial Reels, run without Sid (2026-11-17: "i woudl not liek to do these thinsg mnaullay").

One Short, two to four hooks on the same locked body, each its own master, each posted as an auto Trial Reel (shown to
non-followers; Instagram shares it with followers itself if it performs). This reads each hook's numbers at the same
age, names a winner only on a clear gap, writes the result to the hook bank and the project's memory, and tells the
post queue which master the other platforms get (`post_queue.py add --after-hook-test`).

An append-only log, workspace/4-Resources/content-calendar/hook-tests.jsonl (opened / posted / snapshot / decided).

    T=tools.analytics.checkpoints.trial_hooks
    python3 -m $T open <test-id> --vid VID-... --variants '{"H1": {"hook": "VID-...:H1", "master": "exports/master/a.mp4"},
                                                          "V1": {"hook": "VID-...:V1", "master": "exports/master/b.mp4"}}' \
        --first-choice H1 --sid-said "his words" [--decide-at-hours 72] [--margin 0.2] [--min-reach 100]
    python3 -m $T posted <test-id> <label> <url> [--at ISO]   # a hook posted outside the queue
    tools/workspace/with-secrets.sh python3 -m $T tick       # snapshot every hook that reached its age; decide full sets
    python3 -m $T winner <test-id>                           # {decided, winner, master, reason} for the queue
    python3 -m $T status [<test-id>]
    python3 -m $T report [--since-hours 24]                  # decisions to tell Sid, one line each (daily post check)

Where a hook's post comes from: the post queue's `sent` event for the item queued with `--hook-test <id> --variant <label>`
(its url and send time), or a `posted` event here. The hourly post-queue run calls `tick` before it sends anything, so
a decision lands within the hour and held posts go out on the next run.

Fair comparison: hooks go out a day apart (near-duplicates posted back to back get throttled; hook-principles.md §7),
so each hook is snapshotted when it reaches --decide-at-hours (default 72) of its own age, and the decision waits until
every hook has its snapshot. Lifetime insights at matching ages, never one hook's 5 days against another's 3.

The rule: a hook wins only if it beats every other hook clearly, meaning it leads on reach or on average watch time by
--margin (default 20%) and is not more than 10% behind on the other. Fewer than --min-reach accounts reached on the best
hook, or no clear leader, is "too close": the first choice goes out and the hook bank gets the numbers with that note.
A test that still has no decision 10 days after it opened is closed the same way, so a held post never stalls.

Every trial reel, not only hook tests (Sid 2026-11-17: "start doing that for existing reels as well ... save in our
database"): the daily checkpoint sweep records a 72h Performance Checkpoint for each Instagram row with format
trial-reel (publish/performance/<release>@72h.json, beside its 24h / 7d / 28d). `tick` then writes that 72h result
to the hook bank under the Short's picked hook (`result --at trial`, once per release; hooks in a test are written at
the decision instead), and checks once a day for 28 days whether Instagram has shared the reel with followers
(is_shared_to_feed), logging the day it does (`shared` event). `trials` lists every trial reel with both.

The trial-reel loop (#46, 2026-11-19): tests opened now carry rule "trial-48h". Each hook is read at 48 h on skip
rate, then watch share, then shares + saves per reach, with at least 300 views (re-read every 12 h until it has them,
for up to 7 days), and the winner is compared with Sid's usual. The rules and the records it leaves for Sid (share the
winner to followers, post it elsewhere, pick a hook line for a re-edit) live in trial_loop.py. A test may have one
hook: every Short goes out as a trial, and a lone trial reel posted from LOOP_START on that is in no test is adopted
as a one-hook test by `tick` (`adopt <release-id>` pulls in an older one). Tests opened before keep the 72 h
reach / watch-time rule below.

Reads only: the media id and is_shared_to_feed through Sid's own Instagram app (IG_ACCESS_TOKEN), the numbers through
treg's free instagram.media.insights. Never posts, shares or deletes anything.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

from tools.analytics.checkpoints import trial_loop as tl
from tools.shared.paths import checkout_python_env
from tools.shared.workspace_layout import resolve_layout


def _log_path() -> Path:
    override = os.environ.get("TRIAL_HOOKS_LOG")
    return Path(override) if override else (resolve_layout().calendar_dir / "hook-tests.jsonl")


def _projects_dir() -> Path:
    override = os.environ.get("TRIAL_PROJECTS_DIR")
    return Path(override) if override else resolve_layout().projects_dir


def _registry_path() -> Path:
    override = os.environ.get("TRIAL_REGISTRY")
    return Path(override) if override else resolve_layout().releases_path


def __getattr__(name: str):
    if name == "LOG":
        return _log_path()
    if name == "PROJECTS":
        return _projects_dir()
    if name == "REGISTRY":
        return _registry_path()
    if name == "ROOT":
        return resolve_layout().workspace_root
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def project_of(vid: str) -> Path:
    """The video's folder: active, or archived once archived (its trial records moved with it)."""
    projects = _projects_dir()
    here = projects / vid
    there = projects.parent / "5-Archive" / vid
    if not here.is_dir() and projects.name == "1-Projects" and there.is_dir():
        return there
    alt_archive = resolve_layout().archive_dir / vid
    if not here.is_dir() and alt_archive.is_dir():
        return alt_archive
    return here
FEED_CHECK_EVERY = datetime.timedelta(hours=20)
FEED_CHECK_FOR = datetime.timedelta(days=28)
BEHIND_OK = 0.10           # a winner may trail the other measure by at most this much
TIMEOUT = datetime.timedelta(days=10)
METRICS = tl.METRICS   # as pull_post_metrics, plus total view time and skip rate (#46)
RULE = "trial-48h"
LOOP_START = datetime.datetime(2026, 11, 20, tzinfo=datetime.timezone.utc)   # lone trial reels from here on are adopted


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def ts(s: str) -> datetime.datetime:
    d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)


def load() -> list[dict]:
    log = _log_path()
    return [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()] if log.exists() else []


def append(ev: dict, at: datetime.datetime | None = None) -> None:
    log = _log_path()
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"logged_at": (at or now()).isoformat(timespec="seconds"), **ev}, ensure_ascii=False) + "\n")


def queue_posts() -> dict:
    """{(test, label): {url, posted_at, status}} from the post queue's items tagged with a hook test."""
    from tools.posting import post_queue
    out = {}
    for i in post_queue.state().values():
        if not i.get("hook_test"):
            continue
        last = i.get("last") or {}
        res = last.get("result") or {}
        out[(i["hook_test"], i["variant"])] = {"status": i["status"], "url": res.get("url"),
                                               "posted_at": last.get("logged_at") if i["status"] == "sent" else None}
    return out


def tests() -> dict:
    """Every test with its hooks: posts, snapshots and the decision folded in."""
    out: dict = {}
    for e in load():
        if "test" not in e:   # single-trial-reel events (release_logged, feed_check, shared)
            continue
        t = out.get(e["test"])
        if e["event"] == "opened":
            out[e["test"]] = dict(e, posts={}, snapshots={}, decision=None)
        elif t is None:
            continue
        elif e["event"] == "posted":
            t["posts"][e["label"]] = {"status": "sent", "url": e["url"], "posted_at": e["posted_at"]}
        elif e["event"] == "snapshot":
            t["snapshots"][e["label"]] = e
        elif e["event"] == "read":   # a 48 h read still under 300 views (trial-48h)
            t.setdefault("reads", {})[e["label"]] = e
        elif e["event"] == "decided":
            t["decision"] = e
    for (test, label), p in queue_posts().items():
        if test in out and label not in out[test]["posts"]:
            out[test]["posts"][label] = p
    return out


def _value(item: dict):
    if "total_value" in item:
        return (item["total_value"] or {}).get("value")
    vals = item.get("values") or []
    return vals[0].get("value") if vals else None


def fetch(url: str, fixtures: dict | None = None) -> dict:
    """Lifetime insights for one Reel: reach, views, avg_watch_s, likes, comments, shares, saved, shared_to_feed.
    The media id and is_shared_to_feed come from Sid's own Instagram app (it can read media); the numbers come through
    treg's free instagram.media.insights, the same call the daily pull uses, because Sid's own app has no insights
    permission (code 10, checked 2026-11-17)."""
    if fixtures is not None and url in fixtures and not ("body" in fixtures[url] or "data" in fixtures[url]):
        return dict(fixtures[url])   # a flat metrics fixture (the older tests)
    return tl.read_reel(url, fixtures)   # recorded insights bodies, or live: treg's free insights call


def beats(a: dict, b: dict, margin: float) -> bool:
    ra, rb, wa, wb = a.get("reach") or 0, b.get("reach") or 0, a.get("avg_watch_s") or 0, b.get("avg_watch_s") or 0
    reach_lead = ra >= rb * (1 + margin) and ra > rb
    watch_lead = wa >= wb * (1 + margin) and wa > wb
    return (reach_lead and wa >= wb * (1 - BEHIND_OK)) or (watch_lead and ra >= rb * (1 - BEHIND_OK))


def duration(t: dict, label: str) -> float | None:
    v = t["variants"][label]
    return v.get("duration_s") or tl.duration_of(v.get("master"))


def decide_48h(t: dict, usual: dict | None) -> dict:
    """The #46 pick: winner, too_close, reason, plus each hook's measures, the winner against usual and the lesson."""
    ms = {k: tl.measures(v["metrics"], duration(t, k)) for k, v in t["snapshots"].items()}
    p = tl.pick(ms, t["first_choice"])
    labels = {k: tl.hook_text(t["vid"], t["variants"][k], k) for k in ms}
    u = tl.vs_usual(ms[p["winner"]], usual) if p["winner"] in ms else {"known": False, "above": False, "detail": "no numbers"}
    return {**p, "measures": ms, "vs_usual": u, "lesson": tl.lesson(labels, ms, p)}


def decide(t: dict) -> tuple[str, bool, str]:
    """(winner label, too_close, reason) from the snapshots of the hooks that went out (tests before trial-48h)."""
    snaps = {k: v["metrics"] for k, v in t["snapshots"].items()}
    first = t["first_choice"]
    if len(snaps) == 1:
        (only,) = snaps
        return only, False, f"only {only} went out"
    best = max(snaps, key=lambda k: (snaps[k].get("reach") or 0, snaps[k].get("avg_watch_s") or 0))
    if (snaps[best].get("reach") or 0) < t["min_reach"]:
        return first, True, f"too few viewers to call it (best reach {snaps[best].get('reach') or 0} < {t['min_reach']})"
    for k in snaps:
        if all(beats(snaps[k], snaps[o], t["margin"]) for o in snaps if o != k):
            return k, False, f"{k} beat every other hook by {round(t['margin'] * 100)}%+ on reach or watch time"
    return first, True, "too close to call; the first choice goes out"


def line(t: dict) -> str:
    d = t["decision"]
    if d.get("lesson"):
        u = (d.get("vs_usual") or {})
        usual = "above usual" if u.get("above") else ("not above usual" if u.get("known") else "no usual yet")
        return f"{t['test']} ({t['vid']}): {d['winner']} " + ("goes out (too close)" if d["too_close"] else "won") + \
            f", {usual}. {d['lesson']}"
    snaps = d.get("metrics") or {}
    nums = "; ".join(f"{k}: reach {m.get('reach')}, watch {m.get('avg_watch_s')} s" for k, m in snaps.items())
    head = f"{t['test']} ({t['vid']}): {d['winner']} " + ("goes out (too close)" if d["too_close"] else "won")
    return f"{head}. {d['reason']}. {nums}".strip()


def record_result(t: dict) -> None:
    """Hook bank result per hook, and a dated entry in the project's memory.md."""
    d = t["decision"]
    for label, m in (d.get("metrics") or {}).items():
        hook = t["variants"][label].get("hook")
        if not hook:
            continue
        note = f"trial {t['test']} at {t['snapshots'][label]['age_h']} h: " + \
               ("winner" if label == d["winner"] and not d["too_close"] else "too close" if d["too_close"] else "lost")
        cmd = [sys.executable, "-m", "tools.writing.scripts.hook_bank", "result", hook, "--at", "trial", "--note", note]
        for flag, key in (("--views", "views"), ("--reach", "reach"), ("--avg-watch", "avg_watch_s")):
            if m.get(key) is not None:
                cmd += [flag, str(m[key])]
        for flag, key in (("--skip-rate", "skip_rate"), ("--watch-share", "watch_share"), ("--ss-per-reach", "ss_per_reach")):
            val = ((d.get("measures") or {}).get(label) or {}).get(key)
            if val is not None:
                cmd += [flag, str(val)]
        subprocess.run(cmd, capture_output=True, text=True, env=checkout_python_env())
    mem = project_of(t["vid"]) / "memory.md"
    if mem.parent.is_dir():
        with mem.open("a", encoding="utf-8") as f:
            f.write(f"\n---\n\n## {d['logged_at'][:10]} — Hook test {t['test']} decided (automatic)\n\n"
                    f"Decision: {line(t)}\nWhy: " + ("trial_loop.py rule (48 h: skip rate, then watch share, then shares + "
                    "saves per reach, 300 views each, against Sid's usual). " if t.get("rule") == RULE else
                    f"trial_hooks.py rule (clear {round(t['margin'] * 100)}% lead on reach or watch time at matching ages, else "
                    "the first choice). ") + f"The held posts on other platforms go out with {d['winner']}'s master.\n")


def c_open(a) -> int:
    variants = json.loads(a.variants)
    if not 1 <= len(variants) <= 4:
        sys.exit("a trial needs one to four hooks (two only when the hook pick was close)")
    if a.first_choice not in variants:
        sys.exit(f"--first-choice {a.first_choice} is not one of {', '.join(variants)}")
    for k, v in variants.items():
        if not v.get("master"):
            sys.exit(f"hook {k} needs a master")
    if not a.sid_said.strip():
        sys.exit("a hook test needs Sid's words (--sid-said)")
    if a.test in tests():
        sys.exit(f"hook test {a.test} already exists")
    for k, v in variants.items():
        v.setdefault("duration_s", tl.duration_of(v["master"]))   # for watch share; None when the master isn't here
    append({"event": "opened", "test": a.test, "vid": a.vid, "variants": variants, "first_choice": a.first_choice,
            "decide_at_hours": a.decide_at_hours, "margin": a.margin, "min_reach": a.min_reach, "sid_said": a.sid_said,
            **({"rule": RULE} if a.decide_at_hours == tl.READ_AT_H else {})})
    print(json.dumps({"ok": True, "test": a.test}))
    return 0


def c_posted(a) -> int:
    t = tests().get(a.test)
    if not t or a.label not in t["variants"]:
        sys.exit(f"{a.label} is not a hook in test {a.test}")
    append({"event": "posted", "test": a.test, "label": a.label, "url": a.url,
            "posted_at": ts(a.at).isoformat(timespec="seconds") if a.at else now().isoformat(timespec="seconds")})
    print(json.dumps({"ok": True}))
    return 0


def adopt(r: dict, at: datetime.datetime) -> str:
    """A lone trial reel (in no test) as a one-hook trial-48h test, posted at its release time."""
    hook = picked_hook(r["vid"]) or f"{r['vid']}:H1"
    label = hook.split(":")[-1]
    test = f"trial-{r['release_id']}"
    append({"event": "opened", "test": test, "vid": r["vid"], "first_choice": label, "decide_at_hours": tl.READ_AT_H,
            "variants": {label: {"hook": hook, "master": r.get("master"), "duration_s": tl.duration_of(r.get("master"))}},
            "margin": 0.2, "min_reach": 100, "rule": RULE, "adopted": r["release_id"],
            "sid_said": f"adopted from release {r['release_id']} (every Short goes out as a trial, #46)"}, at)
    append({"event": "posted", "test": test, "label": label, "url": r["url"], "posted_at": ts(str(r["posted_at"])).isoformat(timespec="seconds")}, at)
    return test


def adopt_new(at: datetime.datetime) -> list[str]:
    in_tests = {p.get("url") for t in tests().values() for p in t["posts"].values()}
    adopted = {t.get("adopted") for t in tests().values()}
    return [adopt(r, at) for r in trial_rows() if r["url"] not in in_tests and r["release_id"] not in adopted
            and ts(str(r.get("posted_at"))) >= LOOP_START]


def held_posts(test: str) -> dict[str, str]:
    """{platform: queue id} of posts held for this test's winner (--after-hook-test)."""
    from tools.posting import post_queue
    return {i["spec"]["platform"]: i["id"] for i in post_queue.state().values()
            if i.get("after_hook_test") == test and i.get("status") in ("queued", "sending", "sent")}


def tick(at: datetime.datetime | None = None, fixtures: dict | None = None, usual: dict | None = None) -> dict:
    at = at or now()
    snapped, decided, errors, records = [], [], [], []
    usual = usual if usual is not None else tl.usual_for_tick(at, fixtures)
    for t in tests().values():
        if t["decision"]:
            continue
        opened = ts(t["logged_at"])
        for label in t["variants"]:
            p = t["posts"].get(label) or {}
            if label in t["snapshots"] or p.get("status") != "sent" or not p.get("url"):
                continue
            age = (at - ts(p["posted_at"])).total_seconds() / 3600
            if age < t["decide_at_hours"]:
                continue
            last = (t.get("reads") or {}).get(label)
            if t.get("rule") == RULE and last and at - ts(last["logged_at"]) < tl.REREAD:
                continue
            try:
                m = fetch(p["url"], fixtures)
            except Exception as e:   # noqa: BLE001 - a failed read is retried next run
                errors.append({"test": t["test"], "label": label, "error": str(e)[:300]})
                continue
            under = t.get("rule") == RULE and (m.get("views") or 0) < tl.MIN_VIEWS
            if under and age < t["decide_at_hours"] + tl.MAX_WAIT.total_seconds() / 3600:
                ev = {"event": "read", "test": t["test"], "label": label, "age_h": round(age, 1), "views": m.get("views")}
                append(ev, at)
                t.setdefault("reads", {})[label] = dict(ev, logged_at=at.isoformat(timespec="seconds"))
                continue
            ev = {"event": "snapshot", "test": t["test"], "label": label, "url": p["url"], "age_h": round(age, 1), "metrics": m,
                  **({"under_min_views": True} if under else {})}
            append(ev, at)
            t["snapshots"][label] = ev
            snapped.append(f"{t['test']}:{label}")
        statuses = {label: (t["posts"].get(label) or {}).get("status") for label in t["variants"]}
        pending = [k for k, s in statuses.items() if s in (None, "queued", "sending") or (s == "sent" and k not in t["snapshots"])]
        timed_out = at - opened >= TIMEOUT
        if pending and not timed_out:
            continue
        extra = {}
        if t["snapshots"] and t.get("rule") == RULE:
            r48 = decide_48h(t, usual)
            winner, close, reason = r48["winner"], r48["too_close"], r48["reason"]
            extra = {k: r48[k] for k in ("measures", "vs_usual", "lesson", "decided_by")} | {"rule": RULE}
        elif t["snapshots"]:
            winner, close, reason = decide(t)
        else:
            winner, close, reason = t["first_choice"], True, "no hook had numbers to compare"
        if pending:
            reason += f" (closed after {TIMEOUT.days} days; {', '.join(pending)} never reached the check)"
        ages = [s["age_h"] for s in t["snapshots"].values()]
        if ages and max(ages) - min(ages) > 6:
            reason += f" (snapshot ages {min(ages)}-{max(ages)} h)"
        ev = {"event": "decided", "test": t["test"], "winner": winner, "too_close": close, "reason": reason,
              "master": t["variants"][winner]["master"], "metrics": {k: v["metrics"] for k, v in t["snapshots"].items()},
              **extra, "logged_at": at.isoformat(timespec="seconds")}
        append({k: v for k, v in ev.items() if k != "logged_at"}, at)
        t["decision"] = ev
        record_result(t)
        decided.append(line(t))
        if t.get("rule") == RULE:
            try:
                held = held_posts(t["test"])
            except Exception:   # noqa: BLE001 - no queue log: nothing is held
                held = {}
            records += [f"{c['kind']} {c['card']} ({c['vid']} {c['label']})" for c in tl.after_decision(t, at, usual, held)]
    return {"ok": True, "snapshots": snapped, "decided": decided, "records": records, "errors": errors}


def trial_rows() -> list[dict]:
    import yaml
    reg = _registry_path()
    rows = (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or [] if reg.exists() else []
    return [r for r in rows if isinstance(r, dict) and r.get("platform") == "instagram" and r.get("format") == "trial-reel"
            and r.get("status") == "live" and r.get("url")]


def picked_hook(vid: str) -> str | None:
    try:
        sel = json.loads((project_of(vid) / "short-script.json").read_text(encoding="utf-8")).get("selected_hook_id")
    except (OSError, ValueError):
        return None
    return f"{vid}:{sel}" if sel else None


def shared_to_feed(url: str) -> bool | None:
    from tools.posting.platforms.instagram import client as ig
    m = ig.find_media(url)
    return ig._req("GET", f"{ig.graph()}/{m['id']}", {"fields": "is_shared_to_feed"}).get("is_shared_to_feed") if m else None


def sweep_releases(at: datetime.datetime, feed_check=shared_to_feed) -> dict:
    """Single trial reels: their 72h checkpoint into the hook bank, and the day Instagram shares them with followers."""
    events = load()
    logged = {e["release_id"] for e in events if e["event"] == "release_logged"}
    shared = {e["release_id"] for e in events if e["event"] == "shared"}
    checked = {}
    for e in events:
        if e["event"] == "feed_check":
            checked[e["release_id"]] = ts(e["logged_at"])
    in_tests = {p.get("url") for t in tests().values() for p in t["posts"].values()}
    out = {"hook_bank": [], "shared": [], "errors": []}
    for r in trial_rows():
        rid, vid = r["release_id"], r["vid"]
        rec = project_of(vid) / "publish/performance" / f"{rid}@72h.json"
        if rid not in logged and r["url"] not in in_tests and rec.is_file():
            m = (json.loads(rec.read_text(encoding="utf-8")).get("metrics") or {})
            hook = picked_hook(vid)
            if hook:
                watch = m.get("avg_watch_time_ms")
                cmd = [sys.executable, "-m", "tools.writing.scripts.hook_bank", "result", hook, "--at", "trial",
                       "--note", f"single trial reel {rid} ({r.get('asset')}) at 72h"]
                for flag, val in (("--views", m.get("views")), ("--reach", m.get("reach")),
                                  ("--avg-watch", round(watch / 1000, 2) if isinstance(watch, (int, float)) else None)):
                    if val is not None:
                        cmd += [flag, str(val)]
                res = subprocess.run(cmd, capture_output=True, text=True, env=checkout_python_env())
                if res.returncode:
                    out["errors"].append({"release_id": rid, "error": (res.stderr or res.stdout).strip()[-200:]})
                    continue
            ws_root = resolve_layout().workspace_root
            rel_base = ws_root.parent if (ws_root / "1-Projects").is_dir() else ws_root
            cp_rel = str(rec.relative_to(rel_base)) if rec.is_relative_to(rel_base) else str(rec)
            append({"event": "release_logged", "release_id": rid, "hook": hook, "checkpoint": cp_rel}, at)
            out["hook_bank"].append(f"{rid} -> {hook}")
        posted = ts(str(r.get("posted_at")))
        if rid in shared or at - posted > FEED_CHECK_FOR or (rid in checked and at - checked[rid] < FEED_CHECK_EVERY):
            continue
        try:
            now_shared = feed_check(r["url"])
        except Exception as e:   # noqa: BLE001 - retried on the next run
            out["errors"].append({"release_id": rid, "error": str(e)[:200]})
            continue
        append({"event": "feed_check", "release_id": rid, "shared_to_feed": now_shared}, at)
        if now_shared:
            append({"event": "shared", "release_id": rid, "vid": vid, "url": r["url"],
                    "age_h": round((at - posted).total_seconds() / 3600, 1)}, at)
            out["shared"].append(f"{rid} ({vid}) shared with followers at about {round((at - posted).total_seconds() / 3600)} h")
    return out


def c_trials(a) -> int:
    events = load()
    shared = {e["release_id"]: e for e in events if e["event"] == "shared"}
    logged = {e["release_id"]: e for e in events if e["event"] == "release_logged"}
    rows = []
    for r in trial_rows():
        rec = project_of(r["vid"]) / "publish/performance" / f"{r['release_id']}@72h.json"
        m = json.loads(rec.read_text(encoding="utf-8")).get("metrics") if rec.is_file() else None
        rows.append({"release_id": r["release_id"], "vid": r["vid"], "asset": r.get("asset"), "posted_at": r.get("posted_at"),
                     "at_72h": m, "hook_bank": (logged.get(r["release_id"]) or {}).get("hook"),
                     "shared_to_followers_at_h": (shared.get(r["release_id"]) or {}).get("age_h")})
    print(json.dumps(rows, indent=1, ensure_ascii=False))
    return 0


def c_tick(a) -> int:
    fixtures = json.loads(Path(a.fixtures).read_text()) if a.fixtures else None
    at = ts(a.now) if a.now else now()
    usual = json.loads(Path(a.usual).read_text()) if a.usual else None
    adopted = [] if a.tests_only else adopt_new(at)
    out = tick(at, fixtures, usual)
    out["adopted"] = adopted
    if not a.tests_only:
        feed = (lambda url: (fixtures.get(url) or {}).get("is_shared_to_feed")) if fixtures is not None else shared_to_feed
        out["trial_reels"] = sweep_releases(at, feed)
    shared = {e["url"] for e in load() if e["event"] == "shared"} | \
             {s["url"] for t in tests().values() for s in t["snapshots"].values() if (s.get("metrics") or {}).get("shared_to_feed")}
    out["share_asks_closed"] = tl.close_shared(at, shared)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def winner(test: str) -> dict:
    t = tests().get(test)
    if not t:
        return {"known": False, "decided": False}
    d = t["decision"]
    if not d:
        return {"known": True, "decided": False, "first_choice": t["first_choice"],
                "first_choice_master": t["variants"][t["first_choice"]]["master"]}
    return {"known": True, "decided": True, "winner": d["winner"], "master": d["master"], "too_close": d["too_close"], "reason": d["reason"]}


def c_adopt(a) -> int:
    r = next((r for r in trial_rows() if r["release_id"] == a.release_id), None)
    if not r:
        sys.exit(f"{a.release_id} is not a live Instagram trial reel in releases.yaml")
    if a.release_id in {t.get("adopted") for t in tests().values()}:
        sys.exit(f"{a.release_id} is already a trial")
    print(json.dumps({"ok": True, "test": adopt(r, now())}))
    return 0


def c_winner(a) -> int:
    print(json.dumps(winner(a.test)))
    return 0


def c_status(a) -> int:
    rows = [t for t in tests().values() if not a.test or t["test"] == a.test]
    for t in rows:
        t.pop("event", None)
    print(json.dumps(rows, indent=1, ensure_ascii=False))
    return 0


def c_report(a) -> int:
    since = now() - datetime.timedelta(hours=a.since_hours)
    out = [line(t) for t in tests().values() if t["decision"] and ts(t["decision"]["logged_at"]) >= since]
    print("\n".join(out) if out else "no hook tests decided")
    return 0


def main() -> int:
    from tools.shared.venv import reexec_in_workspace_venv
    reexec_in_workspace_venv("yaml")   # releases.yaml
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("open"); s.add_argument("test"); s.add_argument("--vid", required=True); s.add_argument("--variants", required=True)
    s.add_argument("--first-choice", required=True); s.add_argument("--sid-said", required=True)
    s.add_argument("--decide-at-hours", type=float, default=tl.READ_AT_H, help="48 = the trial-48h rule (#46); other values keep the old rule")
    s.add_argument("--margin", type=float, default=0.2)
    s.add_argument("--min-reach", type=int, default=100)
    s = sp.add_parser("posted"); s.add_argument("test"); s.add_argument("label"); s.add_argument("url"); s.add_argument("--at")
    s = sp.add_parser("tick"); s.add_argument("--now"); s.add_argument("--fixtures", help="JSON {url: metrics or recorded insights body} instead of Instagram")
    s.add_argument("--usual", help="a usual JSON (trial_loop usual) instead of the stored one")
    s.add_argument("--tests-only", action="store_true", help="skip the single-trial-reel sweep")
    sp.add_parser("trials")
    s = sp.add_parser("adopt"); s.add_argument("release_id")
    s = sp.add_parser("winner"); s.add_argument("test")
    s = sp.add_parser("status"); s.add_argument("test", nargs="?")
    s = sp.add_parser("report"); s.add_argument("--since-hours", type=float, default=24)
    a = ap.parse_args()
    return {"open": c_open, "posted": c_posted, "tick": c_tick, "adopt": c_adopt, "trials": c_trials, "winner": c_winner, "status": c_status, "report": c_report}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
