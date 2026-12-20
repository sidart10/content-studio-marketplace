#!/usr/bin/env python3
"""Weekly performance review: how every live post did, across platforms, formats and videos, from the published-content
bank (`catalog.json` beside `releases.yaml`, rebuilt by `releases.py catalog`). Sid asked on 2026-10-18 for
analysis across TikTok, LinkedIn, X and the rest, not only collected numbers.

    python3 -m tools.analytics.weekly_review [--date 2026-10-25] [--out FILE.md] [--json FILE.json] [--propose]
    python3 -m tools.analytics.weekly_review --self-test

Looks at posts first posted in the last 28 days. For each post it uses the latest numbers in the bank and when they were
pulled. Reports: totals and medians per platform and per format, each post's views against the median of its own
platform and format ("x usual": a YouTube Short against YouTube Shorts, never against long-form; format is the
release row's `format` in lib.content_types names when it has one, so x-post and x-long-post and short and trial-reel stay
apart, else its old form), views by funnel stage (the row's stage, else the content calendar's for that url), its leads (comments,
shares, saves, subscribers or follows gained; a field the platform didn't report is listed as missing, never counted as
0), the top and bottom posts, each video's total across platforms, posts with no numbers yet, and scheduled posts
coming up. It states numbers only; the agent running the review writes the takeaways and proposes learnings with
`learnings.py`, never changing a rule by itself.

Promotion rule (approved 2026-10-18): a Short at PROMOTE_X times or more its platform's Shorts median, read at its 7d or
28d check (a Performance Checkpoint, or bank numbers pulled at least 7 days after posting), is listed as a long-form
candidate. Nothing is written by default. --propose adds each candidate once to the idea bank as an agent-sourced
long-form idea with the numbers as evidence (`idea_bank.py add --source agent`, then `evidence --kind own-work`). It is
a proposal for Sid, never a Sid decision and never a project.

Experiments (`experiments.json` beside `releases.yaml`; the first is loop-shorts, Sid 2026-10-22): for each
running experiment, per platform, the arm's posts (release rows with that `experiment`) against the control (Shorts on
the same platform with no experiment, posted in the experiment's window), on the experiment's metrics read at 7 days or
later: YouTube average view percentage (over 100 % means replays), Instagram average watch time / duration, and views.
It reports the medians, the ratio and the decision rule's verdict once min_n arm posts have a read; Sid decides.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

from tools.planning.calendar import content_types as ct  # noqa: E402
from tools.shared.paths import checkout_python_env  # noqa: E402
from tools.shared.workspace_layout import resolve_layout  # noqa: E402

PROMOTE_X = 3.0      # a Short at 3x its usual becomes a long-form candidate (Sid, 2026-10-18)
MIN_GROUP = 3        # a "usual" needs at least this many measured posts of that platform and form
LEADS = ("comments", "shares", "saves", "follows")


def _catalog_path() -> Path:
    return resolve_layout().releases_path.parent / "catalog.json"


def _out_dir() -> Path:
    return resolve_layout().banks_dir / "performance-reviews"


def _projects_dir() -> Path:
    return resolve_layout().projects_dir


def _cal_catalog_path() -> Path:
    override = os.environ.get("CONTENT_CALENDAR_BANK")
    return (Path(override) if override else resolve_layout().calendar_dir) / "catalog.json"


def _experiments_path() -> Path:
    return resolve_layout().releases_path.parent / "experiments.json"


def _workspace_dir() -> Path:
    return resolve_layout().workspace_root


def __getattr__(name: str):
    if name == "CATALOG":
        return _catalog_path()
    if name == "OUT_DIR":
        return _out_dir()
    if name == "PROJECTS":
        return _projects_dir()
    if name == "CAL_CATALOG":
        return _cal_catalog_path()
    if name == "EXPERIMENTS":
        return _experiments_path()
    if name == "WORKSPACE":
        return _workspace_dir()
    if name == "ROOT":
        return resolve_layout().workspace_root
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def posts(catalog: dict, include_personal: bool = False) -> list[dict]:
    """Every post in the catalog. Personal posts (asset personal-post, no channel video) are left out by default so
    medians and "x your usual" match Studio's Analytics."""
    out = []
    for video in catalog.get("videos") or []:
        if video.get("vid") == "personal" and not include_personal:
            continue
        for rows in (video.get("platforms") or {}).values():
            for r in rows:
                out.append({**r, "vid": video.get("vid")})
    for r in catalog.get("unmatched") or []:
        out.append({**r, "vid": r.get("vid")})
    return out


def eng(m: dict) -> float | None:
    views = m.get("views")
    if not views:
        return None
    return round(100 * sum((m.get(k) or 0) for k in ("likes", "comments", "shares", "saves")) / views, 1)


def leads(m: dict) -> dict:
    """Comments, shares, saves and subscribers/follows gained, as reported. Absent fields are listed, never zeroed."""
    follows = m.get("subscribers_gained", m.get("follows"))
    vals = {"comments": m.get("comments"), "shares": m.get("shares"), "saves": m.get("saves"), "follows": follows}
    got = {k: v for k, v in vals.items() if v is not None}
    return {**vals, "total": sum(got.values()) if got else None, "missing": [k for k in LEADS if vals[k] is None]}


def form_key(r: dict) -> tuple:
    """(platform, type): the row's `format` in lib.content_types names when the release has one (so x-post and
    x-long-post, short and trial-reel stay apart), else its old form (long, short, text-post, thread, carousel)."""
    if r.get("format"):
        return (r.get("platform"), ct.normalize(r["format"], r.get("platform"), r.get("asset")) or r["format"])
    return (r.get("platform"), r.get("form") or "unknown")


def calendar_stages(path: Path | None = None) -> dict:
    """{url: stage} from the content calendar's catalog (read-only), for rows that carry no stage of their own."""
    path = path or _cal_catalog_path()
    try:
        items = json.loads(path.read_text(encoding="utf-8")).get("items") or [] if path.is_file() else []
    except (OSError, ValueError):
        return {}
    return {i["url"]: i["stage"] for i in items if i.get("url") and i.get("stage")}


def checkpoint_read(r: dict, projects: Path) -> dict | None:
    """The post's latest 7d/28d read: a Performance Checkpoint if one exists, else bank numbers pulled >= 7 days after posting."""
    for window in ("28d", "7d"):
        f = projects / str(r.get("vid")) / "publish/performance" / f"{r.get('release_id')}@{window}.json"
        if not f.is_file() and projects.name == "1-Projects":   # archived since: its checkpoints moved with it
            f = projects.parent / "5-Archive" / f.relative_to(projects)
        if r.get("vid") and r.get("release_id") and f.is_file():
            cp = json.loads(f.read_text(encoding="utf-8"))
            if (cp.get("metrics") or {}).get("views") is not None:
                return {"check": window, "views": cp["metrics"]["views"], "source": f"checkpoint {cp.get('performance_id')}"}
    m = r.get("metrics") or {}
    posted, pulled = r.get("posted_at") or r.get("posted_date"), m.get("measured_at")
    if not (posted and pulled):
        return None
    age = (datetime.datetime.fromisoformat(str(pulled).replace("Z", "+00:00")).date() - datetime.date.fromisoformat(str(posted)[:10])).days
    if age < 7:
        return None
    return {"check": "28d" if age >= 28 else "7d", "views": m["views"], "source": f"bank pull {pulled} ({age} days after posting)"}


def promotions(measured: list, med: dict, sizes: dict, projects: Path) -> list:
    out = []
    for r in measured:
        k = form_key(r)
        if k[1] != "short" or sizes.get(k, 0) < MIN_GROUP or not med.get(k):
            continue
        read = checkpoint_read(r, projects)
        if not read:
            continue
        x = round(read["views"] / med[k], 2)
        if x >= PROMOTE_X:
            out.append({"release_id": r.get("release_id"), "vid": r.get("vid"), "platform": r["platform"], "url": r.get("url"),
                        "posted_date": r.get("posted_date"), "name": post_name(r), "check": read["check"], "views": read["views"], "x_usual": x,
                        "median": med[k], "group_size": sizes[k], "read": read["source"], "leads": leads(r["metrics"])})
    return sorted(out, key=lambda c: -c["x_usual"])


def post_name(r: dict, workspace: Path | None = None) -> str:
    """What Sid calls a post: its project's working title, else the words the daily check quoted from it (its title or
    opening line), else its release id. An idea named "youtube-7kwGmF7lamU" told him nothing (Sid, 2026-11-28)."""
    import re
    workspace = workspace or _workspace_dir()
    vid = r.get("vid")
    if vid:
        for m in sorted(workspace.glob(f"*/{vid}/content-manifest.yaml")):
            t = re.search(r'^working_title:\s*["\']?(.+?)["\']?\s*$', m.read_text(encoding="utf-8", errors="replace"), re.M)
            if t:
                return t.group(1).strip()
    note = str(r.get("note") or "")
    q = re.search(r'"([^"]{6,140})', note) or re.search(r"'(.{6,140}?)'(?=[\s,.;)]|$)", note)
    if q:
        words = q.group(1).strip().rstrip(".")
        return words if len(words) <= 70 else words[:67].rsplit(" ", 1)[0] + "…"
    return (vid or r.get("release_id") or "a post").removeprefix("VID-")


PLATFORM_NAME = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram", "x": "X", "linkedin": "LinkedIn"}


def propose(cands: list, idea_bank: Path | None = None) -> list:
    """Add each candidate once to the idea bank as an agent-sourced long-form idea. Never a Sid decision."""
    done = []
    idea_command = [str(idea_bank)] if idea_bank is not None else ["-m", "tools.research.ideas.idea_bank"]
    child_env = checkout_python_env() if idea_bank is None else None
    for c in cands:
        idea = f"longform-from-{c['release_id']}".lower()
        subject = c.get("name") or (c["vid"] or c["release_id"]).removeprefix("VID-")
        plat = PLATFORM_NAME.get(c["platform"], c["platform"])
        lead = c["leads"]
        detail = (f"{c['platform']} Short {c['url']} at {c['x_usual']}x its usual ({c['views']:,} views vs a median of "
                  f"{c['median']:,.0f} across {c['group_size']} {c['platform']} Shorts) at its {c['check']} check; leads "
                  + ", ".join(f"{k} {lead[k]}" for k in LEADS if lead[k] is not None)
                  + (f"; not reported: {', '.join(lead['missing'])}" if lead["missing"] else "") + f". Read from {c['read']}.")
        add = subprocess.run([sys.executable, *idea_command, "add", f"Long-form version of \u201c{subject}\u201d", "--id", idea,
                              "--source", "agent", "--format", "long-form", "--source-ref", c["url"] or c["release_id"],
                              "--platform", c["platform"], "--tag", "short-promotion", "--no-similar",
                              "--angle", f"Your {plat} Short \u201c{subject}\u201d got {c['x_usual']}x your usual views; go deeper on it as a long video",
                              "--note", "Proposed by weekly_review.py --propose (Short >= 3x its usual). Not a Sid decision."],
                             capture_output=True, text=True, check=False, env=child_env)
        if "already in the bank" in (add.stderr + add.stdout):
            done.append({"idea": idea, "status": "already proposed"})
            continue
        if add.returncode:
            done.append({"idea": idea, "status": "failed", "error": (add.stderr or add.stdout).strip()[-300:]})
            continue
        ev = subprocess.run([sys.executable, *idea_command, "evidence", idea, "--kind", "own-work", "--detail", detail,
                             "--metric", str(c["views"]), "--source", c["url"] or c["release_id"]],
                            capture_output=True, text=True, check=False, env=child_env)
        done.append({"idea": idea, "status": "added" if ev.returncode == 0 else "added, evidence failed"})
    return done


def _duration(r: dict, workspace: Path | None = None) -> float | None:
    """The master's length from its verify.json (promote_master.py), for watch time / duration."""
    if not r.get("master"):
        return None
    workspace = workspace or _workspace_dir()
    v = (workspace / r["master"]).with_suffix(".verify.json")
    try:
        return float(json.loads(v.read_text(encoding="utf-8"))["format"]["duration_s"])
    except (OSError, KeyError, ValueError, TypeError):
        return None


def _read_7d(r: dict) -> bool:
    m = r.get("metrics") or {}
    if not m.get("measured_at") or not r.get("posted_date"):
        return False
    pulled = datetime.date.fromisoformat(str(m["measured_at"])[:10])
    return (pulled - datetime.date.fromisoformat(r["posted_date"])).days >= 7


def experiment_metric(r: dict, workspace: Path | None = None):
    """The experiment's watch number for one post: YouTube avg view % ; Instagram avg watch s / duration s."""
    m = r.get("metrics") or {}
    if r.get("platform") == "youtube":
        return m.get("avg_view_percentage")
    if r.get("platform") == "instagram" and m.get("avg_watch_time_ms") is not None:
        d = _duration(r, workspace or _workspace_dir())
        return round(m["avg_watch_time_ms"] / 1000 / d, 3) if d else None
    return None


def experiments(rows: list, day: datetime.date, registry: dict | None = None, workspace: Path | None = None) -> list:
    """Arm against control per platform for each running experiment. Numbers only, plus the rule's verdict."""
    workspace = workspace or _workspace_dir()
    if registry is None:
        try:
            registry = json.loads(_experiments_path().read_text(encoding="utf-8"))
        except OSError:
            return []
    out = []
    for name, ex in (registry.get("experiments") or {}).items():
        if ex.get("status") != "running":
            continue
        start = datetime.date.fromisoformat(ex["started"])
        window = start - datetime.timedelta(days=28)
        shorts = [r for r in rows if r.get("form") == "short" and r.get("status") in ("live", "unmatched")
                  and r.get("posted_date") and window <= datetime.date.fromisoformat(r["posted_date"]) <= day]
        res = {"experiment": name, "started": ex["started"], "platforms": {}}
        for plat in ("youtube", "instagram"):
            arm = [r for r in shorts if r["platform"] == plat and r.get("experiment") == name]
            ctl = [r for r in shorts if r["platform"] == plat and not r.get("experiment")]
            ripe = lambda rs: [r for r in rs if _read_7d(r)]  # noqa: E731
            a_w = [v for v in (experiment_metric(r, workspace) for r in ripe(arm)) if v is not None]
            c_w = [v for v in (experiment_metric(r, workspace) for r in ripe(ctl)) if v is not None]
            a_v = [r["metrics"]["views"] for r in ripe(arm) if (r.get("metrics") or {}).get("views") is not None]
            c_v = [r["metrics"]["views"] for r in ripe(ctl) if (r.get("metrics") or {}).get("views") is not None]
            med = lambda xs: statistics.median(xs) if xs else None  # noqa: E731
            ratio = lambda a, c: round(a / c, 2) if a is not None and c else None  # noqa: E731
            p = {"arm_posts": len(arm), "arm_read": len(a_w), "control_read": len(c_w),
                 "arm_watch": med(a_w), "control_watch": med(c_w), "watch_ratio": ratio(med(a_w), med(c_w)),
                 "arm_views": med(a_v), "control_views": med(c_v), "views_ratio": ratio(med(a_v), med(c_v)),
                 "arm": [r.get("url") for r in arm]}
            res["platforms"][plat] = p
        yt, ig = res["platforms"]["youtube"], res["platforms"]["instagram"]
        n = int(ex.get("min_n") or 6)
        if yt["arm_read"] < n:
            res["verdict"] = f"running: {yt['arm_read']} of {n} loop Shorts have a 7-day YouTube read"
        elif yt["watch_ratio"] is not None and yt["watch_ratio"] < 1.05:
            res["verdict"] = "drop (YouTube watch ratio under 1.05): for Sid to decide"
        elif (yt["watch_ratio"] or 0) >= 1.15 and (ig["watch_ratio"] is None or ig["watch_ratio"] >= 1.0) \
                and (yt["views_ratio"] is None or yt["views_ratio"] >= 0.8):
            res["verdict"] = "keep (rule met): for Sid to decide"
        else:
            res["verdict"] = "extend to 10 loop Shorts (between the keep and drop lines)"
        out.append(res)
    return out


def build(day: datetime.date, catalog: dict | None = None, projects: Path | None = None, stages: dict | None = None,
          registry: dict | None = None) -> dict:
    projects = projects if projects is not None else _projects_dir()
    catalog = catalog if catalog is not None else json.loads(_catalog_path().read_text(encoding="utf-8"))
    stages = calendar_stages() if stages is None else stages
    rows = posts(catalog)
    since = day - datetime.timedelta(days=28)
    week = day - datetime.timedelta(days=7)
    live = [r for r in rows if r.get("status") in ("live", "unmatched") and r.get("posted_date") and since <= datetime.date.fromisoformat(r["posted_date"]) <= day]
    scheduled = [r for r in rows if r.get("status") == "scheduled"]
    measured = [r for r in live if (r.get("metrics") or {}).get("views") is not None]
    # The usual is per platform AND form: a YouTube Short is judged against YouTube Shorts, never against long-form.
    by_key: dict = {}
    for r in measured:
        by_key.setdefault(form_key(r), []).append(r["metrics"]["views"])
    med = {k: statistics.median(v) for k, v in by_key.items()}
    sizes = {k: len(v) for k, v in by_key.items()}
    for r in measured:
        r["x_usual"] = round(r["metrics"]["views"] / med[form_key(r)], 2) if med[form_key(r)] else None
        r["engagement_pct"] = eng(r["metrics"])
        r["leads"] = leads(r["metrics"])
        r["type"] = form_key(r)[1]
        r["stage"] = r.get("stage") or stages.get(r.get("url"))

    def group(key):
        out = {}
        for r in measured:
            k = key(r) or "unknown"
            g = out.setdefault(k, {"posts": 0, "views": 0, "list": []})
            g["posts"] += 1
            g["views"] += r["metrics"]["views"]
            g["list"].append(r["metrics"]["views"])
        return {k: {"posts": v["posts"], "views": v["views"], "median": statistics.median(v["list"])} for k, v in sorted(out.items(), key=lambda kv: -kv[1]["views"])}

    slim = lambda r: {k: r.get(k) for k in ("release_id", "platform", "vid", "form", "type", "stage", "posted_date", "url", "x_usual", "engagement_pct", "leads")} | {"views": r["metrics"]["views"], "pulled": r["metrics"].get("measured_at")}
    ranked = sorted(measured, key=lambda r: -(r.get("x_usual") or 0))
    return {"date": day.isoformat(), "window_days": 28,
            "posts_live": len(live), "posts_measured": len(measured),
            "this_week": sum(1 for r in live if datetime.date.fromisoformat(r["posted_date"]) > week),
            "by_platform": group(lambda r: r["platform"]), "by_form": group(lambda r: r.get("type")),
            "by_stage": group(lambda r: r.get("stage") or "no stage"),
            "usual": {f"{p} {f}": {"posts": sizes[(p, f)], "median": med[(p, f)]} for p, f in sorted(med, key=str)},
            "leads": [slim(r) for r in sorted(measured, key=lambda r: -(r["leads"]["total"] or 0))],
            "promotion_candidates": promotions(measured, med, sizes, projects),
            "by_video": group(lambda r: r.get("vid") or "not matched"),
            "top": [slim(r) for r in ranked[:5]], "bottom": [slim(r) for r in ranked[-5:]][::-1],
            "no_numbers": [{k: r.get(k) for k in ("platform", "vid", "posted_date", "url")} for r in live if r not in measured],
            "scheduled": [{k: r.get(k) for k in ("platform", "vid", "scheduled_for", "url")} for r in sorted(scheduled, key=lambda r: str(r.get("scheduled_for")))],
            "experiments": experiments(rows, day, registry)}


def markdown(d: dict) -> str:
    L = [f"# Weekly performance review, {d['date']}", "",
         f"{d['posts_live']} posts live from the last {d['window_days']} days ({d['this_week']} new this week); {d['posts_measured']} have numbers.", ""]
    for title, key in (("By platform", "by_platform"), ("By format", "by_form"), ("By funnel stage", "by_stage"), ("By video", "by_video")):
        L += [f"## {title}", "", "| | Posts | Views | Median views |", "|---|---:|---:|---:|"]
        L += [f"| {k} | {v['posts']} | {v['views']:,} | {v['median']:,.0f} |" for k, v in d[key].items()] + [""]
    L += ["## The usual (median views per platform and format)", "", "Format is the release's content type when it has one, else its old form.", "",
          "| Platform and format | Posts | Median views |", "|---|---:|---:|"]
    L += [f"| {k} | {v['posts']} | {v['median']:,.0f} |" for k, v in d["usual"].items()] + [""]
    for title, key in (("Best against their usual", "top"), ("Weakest against their usual", "bottom")):
        L += [f"## {title}", "", "| Platform | Form | Video | Posted | Views | x usual | Engagement % |", "|---|---|---|---|---:|---:|---:|"]
        L += [f"| [{r['platform']}]({r['url']}) | {r['form'] or '–'} | {r['vid'] or 'not matched'} | {r['posted_date']} | {r['views']:,} | {r['x_usual']} | {r['engagement_pct'] if r['engagement_pct'] is not None else '–'} |" for r in d[key]] + [""]
    cell = lambda v: "missing" if v is None else f"{v:,}"
    L += ["## Leads per post", "", "Comments, shares, saves and subscribers or follows gained, next to views. \"missing\" means the platform did not report it, not zero.", "",
          "| Platform | Form | Video | Views | Comments | Shares | Saves | Subs/follows | Leads |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    L += [f"| [{r['platform']}]({r['url']}) | {r['form'] or '–'} | {r['vid'] or 'not matched'} | {r['views']:,} | {cell(r['leads']['comments'])} | {cell(r['leads']['shares'])} | {cell(r['leads']['saves'])} | {cell(r['leads']['follows'])} | {cell(r['leads']['total'])} |" for r in d["leads"]] + [""]
    L += ["## Long-form candidates (Shorts at 3x their usual)", ""]
    if d["promotion_candidates"]:
        L += ["Proposals for Sid, not decisions. `weekly_review.py --propose` adds them to the idea bank as agent ideas.", "",
              "| Platform | Video | Check | Views | x usual | Leads | Read from |", "|---|---|---|---:|---:|---:|---|"]
        L += [f"| [{c['platform']}]({c['url']}) | {c['vid'] or 'not matched'} | {c['check']} | {c['views']:,} | {c['x_usual']} | {cell(c['leads']['total'])} | {c['read']} |" for c in d["promotion_candidates"]] + [""]
    else:
        L += [f"None this week (needs a Short at {PROMOTE_X:g}x the median of at least {MIN_GROUP} same-platform Shorts, read at 7d or later).", ""]
    if d["no_numbers"]:
        L += ["## No numbers yet", ""] + [f"- {r['platform']} {r['posted_date']} {r['url']}" for r in d["no_numbers"]] + [""]
    if d["scheduled"]:
        L += ["## Scheduled", ""] + [f"- {str(r['scheduled_for'])[:16]} {r['platform']}, {r['vid'] or 'not matched'}" for r in d["scheduled"]] + [""]
    for ex in d.get("experiments") or []:
        L += [f"## Experiment: {ex['experiment']} (since {ex['started']})", "",
              "Arm against control, read at 7 days or later. YouTube watch = average view % (over 100 means replays); "
              "Instagram watch = average watch time / length.", "",
              "| Platform | Arm posts | Arm read | Control read | Arm watch | Control watch | Watch ratio | Views ratio |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
        f = lambda v: "–" if v is None else (f"{v:,.2f}" if isinstance(v, float) else f"{v:,}")  # noqa: E731
        L += [f"| {pl} | {p['arm_posts']} | {p['arm_read']} | {p['control_read']} | {f(p['arm_watch'])} | {f(p['control_watch'])} | "
              f"{f(p['watch_ratio'])} | {f(p['views_ratio'])} |" for pl, p in ex["platforms"].items()]
        L += ["", f"Rule: {ex['verdict']}.", ""]
    L += ["## Takeaways", "", "_Written by the review run: what worked, what didn't, and the learnings proposed with learnings.py._", ""]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--propose", action="store_true", help="add long-form candidates to the idea bank (agent source); default writes nothing there")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    day = datetime.date.fromisoformat(a.date) if a.date else datetime.date.today()
    d = build(day)
    if a.propose:
        d["proposed"] = propose(d["promotion_candidates"])
    out = a.out or _out_dir() / f"{day.isoformat()}-weekly-review.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(markdown(d), encoding="utf-8")
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)  # a fresh cloud clone has no .state/performance/
        a.json.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    ws_root = _workspace_dir()
    rel_base = ws_root.parent if (ws_root / "1-Projects").is_dir() else ws_root
    print(json.dumps({"ok": True, "out": str(out.relative_to(rel_base) if out.is_relative_to(rel_base) else out), "posts_live": d["posts_live"],
                      "measured": d["posts_measured"], "no_numbers": len(d["no_numbers"]), "scheduled": len(d["scheduled"]),
                      "promotion_candidates": [c["release_id"] for c in d["promotion_candidates"]],
                      "proposed": d.get("proposed", "dry run: add --propose to write candidates to the idea bank")}))
    return 0


def self_test() -> int:
    import os
    import tempfile
    day = datetime.date(2026, 10, 25)
    pulled = "2026-10-25T07:00:00Z"
    def row(i, platform, form, views, posted="2026-10-10", **m):
        return {"release_id": f"{platform}-{i}", "platform": platform, "form": form, "status": "live", "posted_date": posted,
                "url": f"https://example.test/{i}", "metrics": {"views": views, "measured_at": pulled, **m}}
    rows = [row("L1", "youtube", "long", 9000, comments=40, shares=5, subscribers_gained=12),
            row("L2", "youtube", "long", 11000, comments=30, shares=4, subscribers_gained=9),
            row("S1", "youtube", "short", 300, comments=1, shares=0),
            row("S2", "youtube", "short", 400, comments=2, shares=1),
            row("S3", "youtube", "short", 2000, comments=25, shares=9, subscribers_gained=6),
            row("S4", "youtube", "short", 1800, posted="2026-10-22", comments=3, shares=1),  # 3 days old: no 7d read yet
            row("T1", "tiktok", "short", 5000, comments=4, shares=2)]
    catalog = {"videos": [{"vid": "VID-2026-10-test", "platforms": {"all": rows}}]}
    with tempfile.TemporaryDirectory() as tmp:
        d = build(day, catalog, Path(tmp), {})
        x = {r["release_id"]: r["x_usual"] for r in d["leads"]}
        assert d["usual"]["youtube short"]["median"] == 1100, d["usual"]       # per form: long-form doesn't inflate it
        assert x["youtube-S3"] == round(2000 / 1100, 2), x                      # not 2000 / the blended median
        lead = next(r["leads"] for r in d["leads"] if r["release_id"] == "youtube-S1")
        assert lead["saves"] is None and "saves" in lead["missing"] and "follows" in lead["missing"] and lead["total"] == 1, lead
        assert d["promotion_candidates"] == [], d["promotion_candidates"]      # 2000/1100 < 3x; S4 too young; TikTok n=1
        rows[4]["metrics"]["views"] = 5000                                     # S3 now 5000 vs median 1100
        d = build(day, catalog, Path(tmp), {})
        cands = d["promotion_candidates"]
        assert [c["release_id"] for c in cands] == ["youtube-S3"] and cands[0]["check"] == "7d", cands
        assert "missing" in markdown(d) and "Long-form candidates" in markdown(d)
        cp = Path(tmp) / "VID-2026-10-test/publish/performance/youtube-S3@28d.json"
        cp.parent.mkdir(parents=True)
        cp.write_text(json.dumps({"performance_id": "youtube-S3@28d", "metrics": {"views": 6000}}))
        c = build(day, catalog, Path(tmp), {})["promotion_candidates"][0]
        assert c["check"] == "28d" and c["views"] == 6000, c                   # a checkpoint beats the bank pull
        # medians by the release's format: x-post and x-long-post apart, trial-reel apart from short; stage from the calendar
        typed = [row("X1", "x", "text-post", 100, format="x-post"), row("X2", "x", "text-post", 900, format="x-long-post"),
                 row("X3", "x", "text-post", 300), row("R1", "instagram", "short", 50, format="trial-reel"), row("R2", "instagram", "short", 500)]
        for r in typed:
            r["format"] = r["metrics"].pop("format", None)
        t = build(day, {"videos": [{"vid": "VID-2026-10-t", "platforms": {"all": typed}}]}, Path(tmp), {"https://example.test/X2": "mofu"})
        assert {"x x-post", "x x-long-post", "x text-post", "instagram trial-reel", "instagram short"} == set(t["usual"]), t["usual"]
        assert t["by_stage"]["mofu"]["posts"] == 1 and t["by_stage"]["no stage"]["posts"] == 4, t["by_stage"]
        assert "By funnel stage" in markdown(t)
        # the loop-shorts experiment: arm against control, 7-day reads only, the rule's verdict once min_n are read
        reg = {"experiments": {"loop-shorts": {"started": "2026-10-01", "status": "running", "min_n": 2}}}
        ex_rows = [dict(row(f"A{i}", "youtube", "short", 1000, posted="2026-10-05", avg_view_percentage=v), experiment="loop-shorts")
                   for i, v in enumerate((120.0, 110.0))]
        ex_rows += [row(f"C{i}", "youtube", "short", 1000, posted="2026-10-05", avg_view_percentage=v) for i, v in enumerate((80.0, 90.0, 100.0))]
        ex_rows += [dict(row("A9", "youtube", "short", 1000, posted="2026-10-23", avg_view_percentage=300.0), experiment="loop-shorts")]
        e = build(day, {"videos": [{"vid": "VID-x", "platforms": {"all": ex_rows}}]}, Path(tmp), {}, reg)["experiments"][0]
        y = e["platforms"]["youtube"]
        assert y["arm_posts"] == 3 and y["arm_read"] == 2 and y["arm_watch"] == 115.0 and y["control_watch"] == 90.0, y
        assert y["watch_ratio"] == round(115 / 90, 2) and e["verdict"].startswith("keep"), e
        assert "Experiment: loop-shorts" in markdown(build(day, {"videos": [{"vid": "VID-x", "platforms": {"all": ex_rows}}]}, Path(tmp), {}, reg))
        os.environ["IDEA_BANK_DIR"] = str(Path(tmp) / "bank")
        (Path(tmp) / "bank").mkdir()
        first, again = propose([c]), propose([c])
        assert first[0]["status"] == "added", first
        assert again[0]["status"] == "already proposed", again
        events = [json.loads(l) for l in (Path(tmp) / "bank/history.jsonl").read_text().splitlines()]
        idea = next(e for e in events if e["event"] == "idea")
        assert idea["source"] == "agent" and idea["formats"] == ["long-form"] and not any(e["event"] == "decide" for e in events), events
        assert any(e["event"] == "evidence" and e["metric"] == 6000 for e in events), events
    print(json.dumps({"ok": True, "self_test": "weekly_review"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
