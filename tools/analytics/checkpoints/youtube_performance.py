#!/usr/bin/env python3
"""Performance post-page data for one YouTube video: retention curve with script beats, the biggest drop named, hold
at 3 s and 30 s, views against Sid's usual, impressions and CTR (issue #45). Studio's Performance post page reads it.

    tools/workspace/with-secrets.sh python3 -m tools.analytics.checkpoints.youtube_performance show <video id>
    tools/workspace/with-secrets.sh python3 -m tools.analytics.checkpoints.youtube_performance page <video id> [--write]
    tools/workspace/with-secrets.sh python3 -m tools.analytics.checkpoints.youtube_performance reach-sync

Numbers come from Sid's own Google OAuth client (tools/posting/platforms/youtube/analytics_client.py), never treg or
vidIQ: Data API (title, duration, views), Analytics API (the 100-point curve and totals), Reporting API (impressions
and CTR, from the channel_reach_basic_a1 job Sid OK'd on 2026-11-20).

Beats: the project's short-script.json beats (the project from releases.yaml, else the manifest naming the release),
timed by matching each beat's opening words against the project's word timelines (assets/audio/**/timeline*.json,
whisper joined.json); the timeline whose length fits the published video and that matches most beats wins. With no
fitting timeline the beats are spread by their est_seconds over the video's length and marked "estimated".

Biggest drop: the steepest 5-point (5% of the video) fall in audienceWatchRatio after the 3 s mark, named by the beat
it lands in. Shorts loop, so audienceWatchRatio can start above 1.0; holds are read off the same curve.

Usual: the median lifetime views of the channel's previous 20 uploads of the same form (Short or long), from the Data
API. It compares lifetimes of videos of different ages; the page says so.

reach-sync downloads new reach reports into `<workspace>/youtube-reach.json` (per video, per
day: impressions and clicks); later reports for the same day replace earlier ones.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import statistics
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")

from tools.posting.platforms.youtube import analytics_client as yt  # noqa: E402
from tools.posting.platforms.youtube.comment_client import YouTubeError
from tools.shared.workspace_layout import resolve_layout

REACH_REPORT = "channel_reach_basic_a1"
DROP_WINDOW = 5          # points (each 1% of the video)
USUAL_N = 20
SOURCE = {"provider": "youtube-api", "client": "youtube-oauth-direct", "cost_usd": 0}


def _workspace() -> Path:
    return resolve_layout().workspace_root


def _reach_path() -> Path:
    override = os.environ.get("YOUTUBE_REACH_STORE")
    if override:
        return Path(override)
    layout = resolve_layout()
    if layout.mode == "split":
        return layout.ledgers_dir / "youtube-reach.json"
    return layout.workspace_root / "2-Areas/content-creation/youtube-reach.json"


def __getattr__(name: str):
    if name == "WORKSPACE":
        return _workspace()
    if name == "REACH":
        return _reach_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def now_z() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def source(endpoint: str) -> dict:
    return SOURCE | {"endpoint": endpoint, "retrieved_at": now_z()}


# ---------- curve maths ----------
def at(curve: list[list[float]], ratio: float) -> float | None:
    """audienceWatchRatio at an elapsed ratio, linearly interpolated (clamped to the curve's ends)."""
    if not curve:
        return None
    if ratio <= curve[0][0]:
        return curve[0][1]
    for (x0, y0, *_), (x1, y1, *_) in zip(curve, curve[1:]):
        if x0 <= ratio <= x1:
            return y0 + (y1 - y0) * ((ratio - x0) / (x1 - x0) if x1 > x0 else 0)
    return curve[-1][1]


def holds(curve: list[list[float]], duration: float) -> dict:
    out = {}
    for secs in (3, 30):
        out[f"hold_{secs}s"] = round(at(curve, secs / duration), 4) if duration and secs < duration else None
    return out


def biggest_drop(curve: list[list[float]], duration: float, beats: list[dict]) -> dict | None:
    start = 3 / duration if duration else 0
    best = None
    for i in range(len(curve) - DROP_WINDOW):
        a, b = curve[i], curve[i + DROP_WINDOW]
        if a[0] < start:
            continue
        fall = a[1] - b[1]
        if best is None or fall > best[0]:
            best = (fall, a[0], b[0])
    if not best:
        return None
    fall, r0, r1 = best
    mid_s = (r0 + r1) / 2 * duration
    beat = next((b for b in beats if b["start_s"] <= mid_s < b["end_s"]), beats[-1] if beats else None)
    return {"from_s": round(r0 * duration, 1), "to_s": round(r1 * duration, 1), "fall": round(fall, 4),
            "beat": beat and beat["id"], "beat_text": beat and beat["text"][:90]}


# ---------- beats ----------
def _norm(text: str) -> list[str]:
    return [w for w in re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("’", "'")).split() if w]


def _timeline_words(path: Path) -> tuple[list[tuple[str, float]], float] | None:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    if isinstance(d, dict) and isinstance(d.get("words"), list) and d["words"] and "start" in d["words"][0]:
        words = [(w2, float(w["start"])) for w in d["words"] for w2 in _norm(str(w.get("w") or w.get("word") or ""))]
        return words, float(d.get("duration_s") or d["words"][-1]["end"])
    if isinstance(d, dict) and isinstance(d.get("transcription"), list):   # whisper.cpp JSON (joined.json)
        words = [(w2, seg["offsets"]["from"] / 1000) for seg in d["transcription"] for w2 in _norm(seg.get("text", ""))]
        return (words, d["transcription"][-1]["offsets"]["to"] / 1000) if words else None
    return None


def align(beats: list[dict], words: list[tuple[str, float]]) -> list[float | None]:
    """Each beat's start: the first place after the previous beat where at least 3 of its first 4 words appear in order."""
    toks = [w for w, _ in words]
    starts: list[float | None] = []
    cursor = 0
    for b in beats:
        head = _norm(b["text"])[:4]
        found = None
        for i in range(cursor, len(toks)):
            if toks[i] != head[0] and (len(head) < 2 or toks[i] != head[1]):
                continue
            window = toks[i:i + 6]
            if sum(1 for w in head if w in window) >= min(3, len(head)):
                found = i
                break
        starts.append(words[found][1] if found is not None else None)
        if found is not None:
            cursor = found + 1
    return starts


def project_for(video_id: str) -> Path | None:
    rid = f"youtube-{video_id}"
    layout = resolve_layout()
    ws = layout.workspace_root
    try:
        import yaml
        rows = (yaml.safe_load(layout.releases_path.read_text()) or {}).get("rows") or []
        vid = next((r.get("vid") for r in rows if r.get("release_id") == rid and r.get("vid")), None)
    except Exception:
        vid = None
    for base in (layout.projects_dir, layout.archive_dir):
        if vid and (base / vid).is_dir():
            return base / vid
    for manifest in sorted(ws.glob("[15]-*/*/content-manifest.yaml")) + sorted(layout.projects_dir.glob("*/content-manifest.yaml")):
        if rid in manifest.read_text(encoding="utf-8", errors="ignore"):
            return manifest.parent
    return None


def _part_hint(title: str | None) -> str | None:
    m = re.search(r"\bpart\s*(\d+)", title or "", re.I)
    return f"part-{m.group(1)}" if m else None


def beats_for(project: Path | None, duration: float, title: str | None = None) -> tuple[list[dict], dict]:
    """Beats with start_s/end_s on the published video, and where their timing came from."""
    if project is None:
        return [], {"timing": "none", "why": "no project matched this video (releases.yaml vid or a manifest naming it)"}
    scripts = [p for p in project.glob("**/short-script.json") if "_snapshots" not in p.parts]
    timelines = [p for p in list(project.glob("assets/audio/**/timeline*.json")) + list(project.glob("edit/work/*/joined.json"))
                 if "_snapshots" not in p.parts]
    best = None   # (matched, -duration gap, script, timeline, starts)
    for sp in scripts:
        beats = json.loads(sp.read_text(encoding="utf-8")).get("beats") or []
        if not beats:
            continue
        for tp in timelines:
            tl = _timeline_words(tp)
            if not tl or abs(tl[1] - duration) > max(3.0, duration * 0.03):
                continue
            starts = align(beats, tl[0])
            score = (sum(s is not None for s in starts), -abs(tl[1] - duration))
            if best is None or score > best[0]:
                best = (score, sp, tp, beats, starts)
    if best and best[0][0] >= max(2, len(best[3]) // 2):
        (_, sp, tp, beats, starts) = best
        # fill unmatched starts by spreading between known neighbours
        known = [(i, s) for i, s in enumerate(starts) if s is not None]
        for i, s in enumerate(starts):
            if s is None:
                lo = max(((j, t) for j, t in known if j < i), default=(-1, 0.0))
                hi = min(((j, t) for j, t in known if j > i), default=(len(starts), duration))
                starts[i] = lo[1] + (hi[1] - lo[1]) * (i - lo[0]) / (hi[0] - lo[0])
        starts[0] = 0.0
        how = {"timing": "word-timeline", "script": str(sp.relative_to(_workspace())), "timeline": str(tp.relative_to(_workspace())),
               "matched": f"{best[0][0]}/{len(beats)}"}
    else:
        # The script for this video: the part the title names ("Part 1" -> parts/part-1), then the closest length.
        hint = _part_hint(title)
        with_beats = [(p, json.loads(p.read_text(encoding="utf-8")).get("beats") or []) for p in scripts]
        with_beats = [(p, b) for p, b in with_beats if b]
        with_beats.sort(key=lambda pb: (not (hint and hint in pb[0].parts), abs(sum(float(x.get("est_seconds") or 1) for x in pb[1]) - duration)))
        sp = with_beats[0][0] if with_beats else None
        if sp is None:
            return [], {"timing": "none", "why": "project has no short-script.json beats"}
        beats = json.loads(sp.read_text(encoding="utf-8"))["beats"]
        est = [float(b.get("est_seconds") or 1) for b in beats]
        scale, t, starts = duration / sum(est), 0.0, []
        for e in est:
            starts.append(t)
            t += e * scale
        how = {"timing": "estimated", "script": str(sp.relative_to(_workspace())),
               "why": "no word timeline fits the published length; est_seconds spread over it"}
    ends = starts[1:] + [duration]
    return [{"id": b.get("id"), "text": b.get("text", ""), "intent": b.get("intent"), "start_s": round(s, 2), "end_s": round(e, 2)}
            for b, s, e in zip(beats, starts, ends)], how


def beat_losses(curve, duration, beats) -> None:
    for b in beats:
        a, z = at(curve, b["start_s"] / duration), at(curve, b["end_s"] / duration)
        b["watch_ratio_start"], b["watch_ratio_end"] = round(a, 4), round(z, 4)
        b["loss"] = round(a - z, 4)


# ---------- reach (Reporting API) ----------
def load_reach(path: Path | None = None) -> dict:
    path = path or _reach_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"job_id": None, "ingested": {}, "days": {}}


def parse_reach_csv(text: str) -> dict:
    """{video_id: {date: [impressions, clicks]}} summed over the report's other dimensions."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        return {}
    cols = rows[0].keys()
    imp = next((c for c in cols if c.endswith("impressions") and "ctr" not in c), None)
    ctr = next((c for c in cols if c.endswith("impressions_ctr")), None)
    if not imp:
        raise YouTubeError(f"reach report has no impressions column ({', '.join(cols)})")
    vals = [float(r.get(ctr) or 0) for r in rows] if ctr else []
    pct = any(v > 1 for v in vals)   # CTR given as a percent rather than a ratio
    out: dict = {}
    for r in rows:
        n = float(r.get(imp) or 0)
        c = float(r.get(ctr) or 0) / (100 if pct else 1) if ctr else 0
        day = r["date"][:4] + "-" + r["date"][4:6] + "-" + r["date"][6:8] if len(r["date"]) == 8 else r["date"]
        cell = out.setdefault(r["video_id"], {}).setdefault(day, [0.0, 0.0])
        cell[0] += n
        cell[1] += n * c
    return out


def reach_sync(path: Path | None = None) -> dict:
    path = path or _reach_path()
    store = load_reach(path)
    job = next((j for j in yt.jobs() if j.get("reportTypeId") == REACH_REPORT), None)
    if not job:
        return {"ok": False, "error": f"no {REACH_REPORT} reporting job (create one only with Sid's OK)"}
    store["job_id"] = job["id"]
    new = 0
    for rep in sorted(yt.reports(job["id"]), key=lambda r: r.get("createTime", "")):
        if rep["id"] in store["ingested"]:
            continue
        for vid, days in parse_reach_csv(yt.download(rep)).items():
            for day, (n, clicks) in days.items():
                prev = store["days"].setdefault(vid, {}).get(day)
                if prev is None or prev[2] <= rep.get("createTime", ""):
                    store["days"][vid][day] = [n, round(clicks, 3), rep.get("createTime", "")]
        store["ingested"][rep["id"]] = {"start": rep.get("startTime"), "end": rep.get("endTime"), "created": rep.get("createTime")}
        new += 1
    store["synced_at"] = now_z()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return {"ok": True, "job_id": job["id"], "new_reports": new, "videos": len(store["days"]),
            "latest_day": max((d for v in store["days"].values() for d in v), default=None)}


def reach_for(video_id: str, start: str, end: str, path: Path | None = None) -> dict | None:
    path = path or _reach_path()
    days = {d: v for d, v in load_reach(path).get("days", {}).get(video_id, {}).items() if start <= d <= end}
    if not days:
        return None
    n, clicks = sum(v[0] for v in days.values()), sum(v[1] for v in days.values())
    return {"impressions": int(n), "ctr": round(100 * clicks / n, 2) if n else None, "days": len(days),
            "through": max(days), "source": SOURCE | {"endpoint": f"youtubereporting/{REACH_REPORT}"}}


# ---------- the page ----------
def usual(video: dict, uploads: list[dict]) -> dict | None:
    earlier = [u for u in uploads if u["form"] == video["form"] and u["video_id"] != video["video_id"]
               and (u["published_at"] or "") < (video["published_at"] or "") and u.get("views") is not None][:USUAL_N]
    if len(earlier) < 3:
        return None
    med = statistics.median(u["views"] for u in earlier)
    return {"median_views": med, "n": len(earlier), "form": video["form"],
            "x_usual": round(video["views"] / med, 2) if med and video.get("views") is not None else None,
            "basis": f"median lifetime views of the previous {len(earlier)} {video['form']} uploads (ages differ)"}


def page(video_id: str, end: str | None = None) -> dict:
    v = yt.video(video_id)
    start, end = (v["published_at"] or "2020-01-01")[:10], end or date.today().isoformat()
    curve = yt.retention(video_id, start, end)
    tot = yt.totals([video_id], start, end, key=f"totals-{video_id}").get(video_id, {})
    project = project_for(video_id)
    beats, timing = beats_for(project, v["duration_s"], v["title"])
    if curve and beats:
        beat_losses(curve, v["duration_s"], beats)
    reach = reach_for(video_id, start, end)
    try:
        u = usual(v, yt.uploads(60))
    except YouTubeError as exc:
        u = {"error": str(exc)[:200]}
    return {
        "schema_version": 1, "video_id": video_id, "release_id": f"youtube-{video_id}",
        "vid": project.name if project else None, "title": v["title"], "form": v["form"], "published_at": v["published_at"],
        "duration_s": v["duration_s"], "measured_through": end, "built_at": now_z(),
        "views": v["views"], "likes": v["likes"], "comments": v["comments"],
        "avd_seconds": tot.get("averageViewDuration"), "avg_view_percentage": tot.get("averageViewPercentage"),
        "watch_time_minutes": tot.get("estimatedMinutesWatched"), "subscribers_gained": tot.get("subscribersGained"),
        **holds(curve, v["duration_s"]),
        "retention": curve, "beats": beats, "beat_timing": timing,
        "biggest_drop": biggest_drop(curve, v["duration_s"], beats) if curve else None,
        "usual": u,
        "impressions": reach and reach["impressions"], "ctr": reach and reach["ctr"], "reach": reach,
        "missing": [k for k, val in (("retention", curve), ("beats", beats), ("impressions", reach)) if not val],
        "sources": {"video": source("youtube/v3/videos"), "retention": source("youtubeanalytics/v2/reports")},
    }


def checkpoint_metrics(video_id: str, start: str, end: str) -> dict:
    """What a 7d/28d checkpoint stores for a YouTube post: curve, holds, beats with losses, biggest drop, reach."""
    v = yt.video(video_id)
    curve = yt.retention(video_id, start, end)
    metrics: dict = {}
    sources: dict = {}
    if curve:
        beats, timing = beats_for(project_for(video_id), v["duration_s"], v["title"])
        if beats:
            beat_losses(curve, v["duration_s"], beats)
        metrics |= {"retention": curve, **holds(curve, v["duration_s"]), "duration_s": v["duration_s"],
                    "retention_beats": beats or None, "beat_timing": timing,
                    "biggest_drop": biggest_drop(curve, v["duration_s"], beats)}
        sources["retention"] = source("youtubeanalytics/v2/reports")
    reach = reach_for(video_id, start, end)
    if reach:
        metrics |= {"impressions": reach["impressions"], "ctr": reach["ctr"]}
        sources["reach"] = reach["source"] | {"days": reach["days"], "through": reach["through"]}
    return {"metrics": {k: v for k, v in metrics.items() if v is not None}, "sources": sources, "title": v.get("title")}


def page_path(data: dict) -> Path:
    layout = resolve_layout()
    if data.get("vid"):
        proj = next((b / data["vid"] for b in (layout.projects_dir, layout.archive_dir) if (b / data["vid"]).is_dir()), None)
        if proj:
            return proj / "publish/performance" / f"{data['release_id']}.page.json"
    base = layout.ledgers_dir / "performance" if layout.mode == "split" else layout.workspace_root / "2-Areas/content-creation/performance"
    return base / f"{data['release_id']}.page.json"


def spark(curve: list[list[float]], width: int = 50) -> str:
    bars = " ▁▂▃▄▅▆▇█"
    top = max((p[1] for p in curve), default=1) or 1
    pts = [at(curve, i / (width - 1)) or 0 for i in range(width)]
    return "".join(bars[min(8, int(8 * p / top))] for p in pts)


def show(d: dict) -> str:
    pct = lambda x: "–" if x is None else f"{100 * x:.0f}%"
    L = [f"{d['title']}  ({d['form']}, {d['duration_s']:.0f}s, posted {d['published_at'][:10]})",
         f"youtube.com/watch?v={d['video_id']}   project: {d['vid'] or 'not matched'}", ""]
    u = d.get("usual") or {}
    L.append(f"Views {d['views']:,}" + (f"  = {u['x_usual']}x your usual ({u['median_views']:,.0f}, {u['basis']})" if u.get("x_usual") else ""))
    L.append(f"Avg view {d['avd_seconds'] or '–'}s ({round(d['avg_view_percentage'] or 0)}%)   hold at 3s {pct(d['hold_3s'])}   at 30s {pct(d['hold_30s'])}")
    L.append(f"Impressions {d['impressions']:,}  CTR {d['ctr']}%  (through {d['reach']['through']})" if d.get("reach")
             else "Impressions / CTR: not in yet (Reporting API job made 2026-11-20; reports follow daily, run reach-sync)")
    if d["retention"]:
        L += ["", "Retention " + spark(d["retention"])]
    if d.get("biggest_drop"):
        b = d["biggest_drop"]
        L.append(f"Biggest drop {b['from_s']}-{b['to_s']}s (-{100 * b['fall']:.0f} pts) in {b['beat'] or '?'}: \"{b['beat_text'] or ''}\"")
    if d["beats"]:
        L += ["", f"Beats ({d['beat_timing']['timing']}" + (f", {d['beat_timing'].get('matched')} matched" if d['beat_timing'].get('matched') else "") + ")"]
        for b in d["beats"]:
            L.append(f"  {b['id']:>4} {b['start_s']:6.1f}s  {pct(b.get('watch_ratio_start'))} -> {pct(b.get('watch_ratio_end'))}  "
                     f"loss {100 * (b.get('loss') or 0):4.0f}  {b['text'][:60]}")
    elif d["beat_timing"].get("why"):
        L += ["", f"Beats: {d['beat_timing']['why']}"]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="youtube_performance", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("show", "page"):
        s = sub.add_parser(name)
        s.add_argument("video")
        s.add_argument("--end", help="last date (YYYY-MM-DD) counted; default today")
        if name == "page":
            s.add_argument("--write", action="store_true", help="save the page data for Studio")
            s.add_argument("--out", type=Path)
    sub.add_parser("reach-sync")
    a = p.parse_args(argv)
    try:
        if a.cmd == "reach-sync":
            print(json.dumps(reach_sync()))
            return 0
        d = page(a.video.removeprefix("youtube-"), a.end)
        if a.cmd == "show":
            print(show(d))
        else:
            out = a.out or page_path(d)
            if a.write or a.out:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
            print(json.dumps({"ok": True, "written": str(out) if (a.write or a.out) else None, "missing": d["missing"],
                              "biggest_drop": d["biggest_drop"], "hold_3s": d["hold_3s"], "hold_30s": d["hold_30s"]}))
    except YouTubeError as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
