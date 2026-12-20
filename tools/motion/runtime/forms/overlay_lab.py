"""Overlay device samples: render the overlay forms (light_leak, film_burn, place_title, date_stamp, route_progress)
with HyperFrames as ProRes, lay them over trip footage in Resolve on the track above the picture, set the blend
mode by script, and render each sample as a 9:16 mp4 for Sid's keep / maybe / no page.

    python3 -m lib.motion.forms.overlay_lab render-overlays PROJECT        the ProRes overlays -> edit/device-samples/overlays/src/
    python3 -m lib.motion.forms.overlay_lab build PROJECT [--only id,..]    Resolve build + renders (child under a watchdog)
    python3 -m lib.motion.forms.overlay_lab list
(run from studio-plugin/). The text-behind-subject sample is made by edit-vlog/scripts/text_behind_subject.py
(ffmpeg + Apple Vision), not here; `build` keeps its entry in samples.json.

Resolve facts used (DaVinci Resolve 21.1.1, 2026-10-18):
- An alpha ProRes 4444 clip on V2 composites straight over V1 (probe 2026-10-17 #9).
- TimelineItem.SetProperty("CompositeMode", resolve.COMPOSITE_SCREEN) sets the blend (scripting API stub,
  TimelineItemProperties.CompositeMode); light leaks and burns are rendered on black and use Screen.
- Clips that are not 9:16 (956x1280 shared copies) are scaled to cover with ZoomX/ZoomY (Resolve fits by default).
- All work happens in project "ZZ-lab-overlays" inside resolve_turn("overlays"), which saves Sid's project first
  and reopens it afterwards. Never Insert*IntoTimeline.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from tools.shared.paths import engine_root


import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = engine_root()
PLUGIN = ROOT / "studio-plugin"
if PLUGIN.is_dir() and str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))

W, H, FPS = 1080, 1920, 30
LAB = "overlays"
PROJECT = "ZZ-lab-overlays"


def _ov(name):
    from tools.motion.runtime.forms import date_stamp, film_burn, light_leak, place_title, route_progress
    return {
        "leak-cut": (lambda: light_leak.page("cut", seconds=1.4, edge="right"), 1.4),
        "leak-drift": (lambda: light_leak.page("drift", seconds=4.5, edge="left", strength=0.55), 4.5),
        "leak-drift-soft": (lambda: light_leak.page("drift", seconds=4.5, edge="right", strength=0.5, palette="gold"), 4.5),
        "burn": (lambda: film_burn.page(frames=14, edge="right", strength=0.6), film_burn.seconds_for(14)),
        "title-sequoia": (lambda: place_title.page("Sequoia", "California · 8 June", seconds=4.0, top=1130,
                                                   size=108, shade=0.22), 4.0),
        "tag-alcatraz": (lambda: date_stamp.tag("Alcatraz Island", "San Francisco Bay", seconds=3.5, top=1300), 3.5),
        "tag-sequoia": (lambda: date_stamp.tag("Sequoia National Park", "California", seconds=4.5, top=1010, shade=0.3), 4.5),
        "cam-0602": (lambda: date_stamp.camcorder(date_stamp.stamp_date("2024-06-02"), seconds=4.0), 4.0),
        "route-hwy1": (lambda: route_progress.page("San Francisco", "Santa Monica", (1519, 1956), seconds=4.5, side="top", top=330, length=760), 4.5),
    }[name]


# Samples: V1 shots (prep id, seconds into the prep range, frames) and V2.. overlays (overlay, record frame, blend)
SAMPLES = [
    {"id": "overlays-light-leak-cut", "name": "Light leak over a cut",
     "how": "A warm muted leak drawn from soft gradients blooms in from the right edge and peaks on the cut; rendered on black, Screen blend in Resolve.",
     "v1": [("S181", 1.0, 60), ("S215", 0.4, 60)], "ov": [("leak-cut", 60 - 19, "screen")]},
    {"id": "overlays-light-leak-drift", "name": "Light leak drifting along the edge",
     "how": "The same leak held for the whole shot, hugging the left edge at 55 % and wandering slowly up a giant sequoia; Screen blend.",
     "v1": [("S181", 4.5, 135)], "ov": [("leak-drift", 0, "screen")]},
    {"id": "overlays-film-burn", "name": "Film burn over a cut (14 frames)",
     "how": "A 14-frame warm burn (rust rim, amber, cream core) flares from the right edge with a film flicker, centred on the cut; Screen blend.",
     "v1": [("S123", 0.0, 60), ("S149", 0.8, 60)], "ov": [("burn", 60 - 7, "screen")]},
    {"id": "overlays-place-title", "name": "Place title that writes on",
     "how": "'Sequoia' in Newsreader writes on letter by letter from a soft blur, a hairline draws out, a small caps line follows; alpha overlay.",
     "v1": [("S213", 0.5, 120)], "ov": [("title-sequoia", 0, "normal")]},
    {"id": "overlays-location-tag", "name": "Location tag (small caps)",
     "how": "A pin dot, then ALCATRAZ ISLAND tracking in from wide letter-spacing, a quieter region line under it; centred, alpha overlay.",
     "v1": [("S317", 0.3, 105)], "ov": [("tag-alcatraz", 0, "normal")]},
    {"id": "overlays-date-stamp", "name": "Camcorder date stamp",
     "how": "JUN 02 2024 (the clip's real date) in soft amber Inter, steps on like a camera display, holds, steps off; no glow.",
     "v1": [("S149", 0.5, 120)], "ov": [("cam-0602", 0, "normal")]},
    {"id": "overlays-route-progress", "name": "Route progress line",
     "how": "A thin centred line across the sky; a dot travels from San Francisco to Santa Monica with a mile counter 1,519 to 1,956 (the planned route).",
     "v1": [("S357", 0.5, 135)], "ov": [("route-hwy1", 0, "normal")]},
    {"id": "overlays-chapter-opener", "name": "Chapter opener: leak + location tag",
     "how": "Two devices stacked on a Sequoia shot: a gold leak drifting in from the right at 50 % (Screen) under the SEQUOIA NATIONAL PARK tag.",
     "v1": [("S185", 3.0, 135)], "ov": [("leak-drift-soft", 0, "screen"), ("tag-sequoia", 0, "normal")]},
]
EXTRA = [  # made outside Resolve, listed here so samples.json stays complete
    {"id": "overlays-text-behind-subject", "name": "Text behind subject",
     "how": "'Sequoia' sits behind my mom and dad as they walk in: Apple Vision person mattes per frame (on this Mac), word composited between background and people.",
     "file": "overlays-text-behind-subject.mp4"},
]  # overlays-text-behind-joshua-tree dropped in the critic pass 2026-10-18: my mom's face covered most of the word


def proj_dir(p: str) -> Path:
    d = Path(p).resolve()
    if not (d / "content-manifest.yaml").exists():
        raise SystemExit(f"{d}: not a VID project")
    if "agent_vision" not in (d / "content-manifest.yaml").read_text():
        raise SystemExit("no agent_vision consent recorded for this shoot")
    return d


def out_dir(proj: Path) -> Path:
    o = proj / "edit/device-samples" / LAB
    o.mkdir(parents=True, exist_ok=True)
    return o


def render_overlays(proj: Path, only=None) -> dict:
    import tempfile
    from tools.motion.runtime import project, render
    src = out_dir(proj) / "src"
    src.mkdir(exist_ok=True)
    names = sorted({o for s in SAMPLES for o, *_ in s["ov"]})
    done = {}
    for n in names:
        if only and n not in only:
            continue
        fn, secs = _ov(n)
        body, script, css, fonts, assets = fn()
        with tempfile.TemporaryDirectory(prefix=f"ovl-{n}-") as td:
            d = project.make(Path(td) / n, body, script, round(secs, 4), css=css, fonts=fonts or ("Inter",), assets=assets,
                             width=W, height=H, fps=FPS)
            render.render(d, src / f"{n}.mov", fmt="mov", quality="delivery")
        done[n] = str(src / f"{n}.mov")
        print("rendered", n, flush=True)
    return done


def write_samples(proj: Path) -> None:
    o = out_dir(proj)
    devs = []
    for s in SAMPLES + EXTRA:
        f = s.get("file") or f"{s['id']}.mp4"
        if (o / f).exists():
            devs.append({"id": s["id"], "name": s["name"], "family": LAB, "how": s["how"], "file": f})
    tmp = o / "samples.json.tmp"
    json.dump({"devices": devs}, open(tmp, "w"), indent=1)
    os.replace(tmp, o / "samples.json")


def _build(proj: Path, only=None) -> None:
    try:
        from tools.editing.resolve.session import open_project, resolve, resolve_turn
        from tools.editing.resolve.render import render
    except ImportError as exc:
        raise RuntimeError("overlay_lab Resolve build requires optional tools.editing.resolve") from exc
    items = {x["id"]: x for x in json.load(open(proj / "edit/prep/full/prep.json"))["items"]}
    o = out_dir(proj)
    src = o / "src"
    samples = [s for s in SAMPLES if not only or s["id"] in only]
    log = {"built": time.strftime("%Y-%m-%dT%H:%M:%S"), "samples": []}
    with resolve_turn(LAB) as R:
        p = open_project(PROJECT, create=True, settings={"timelineResolutionWidth": W, "timelineResolutionHeight": H,
                                                        "timelineFrameRate": FPS, "colorScienceMode": "davinciYRGB"})
        mp = p.GetMediaPool()
        need_v = sorted({items[s]["work"] for smp in samples for s, *_ in smp["v1"]})
        need_o = sorted({str(src / f"{n}.mov") for smp in samples for n, *_ in smp["ov"]})
        have = {c.GetClipProperty("File Path"): c for c in mp.GetRootFolder().GetClipList()}
        miss = [f for f in need_v + need_o if f not in have]
        if miss:
            mp.ImportMedia(miss)
            have = {c.GetClipProperty("File Path"): c for c in mp.GetRootFolder().GetClipList()}
        for t in [p.GetTimelineByIndex(i) for i in range(1, p.GetTimelineCount() + 1)]:
            if t.GetName() == "overlay-lab":
                mp.DeleteTimelines([t])
        tl = mp.CreateEmptyTimeline("overlay-lab")
        p.SetCurrentTimeline(tl)
        S = tl.GetStartFrame()
        while tl.GetTrackCount("video") < 3:
            tl.AddTrack("video")
        blend = {"screen": R.COMPOSITE_SCREEN, "normal": R.COMPOSITE_NORMAL, "add": R.COMPOSITE_ADD}
        r0 = 0
        for smp in samples:
            rec = {"id": smp["id"], "start": r0, "v1": [], "ov": []}
            r = r0
            for sid, off, n in smp["v1"]:
                x = items[sid]
                a = int(round((x["in"] + off) * FPS))
                it = mp.AppendToTimeline([{"mediaPoolItem": have[x["work"]], "trackIndex": 1, "mediaType": 1,
                                           "startFrame": a, "endFrame": a + n, "recordFrame": S + r}])[0]
                fit = min(W / x["w"], H / x["h"])
                z = max(W / (x["w"] * fit), H / (x["h"] * fit))
                if abs(z - 1) > 1e-3:
                    it.SetProperties({"ZoomX": z, "ZoomY": z})
                rec["v1"].append({"src": sid, "rec": [r, r + n], "zoom": round(z, 4)})
                r += n
            for k, (name, at, mode) in enumerate(smp["ov"]):
                mpi = have[str(src / f"{name}.mov")]
                length = int(mpi.GetClipProperty("Frames") or 0) or (r - r0 - at)
                n = min(length, r - r0 - at)
                it = mp.AppendToTimeline([{"mediaPoolItem": mpi, "trackIndex": 2 + k, "mediaType": 1,
                                           "startFrame": 0, "endFrame": n, "recordFrame": S + r0 + at}])[0]
                ok = it.SetProperty("CompositeMode", blend[mode]) if mode != "normal" else True
                rec["ov"].append({"overlay": name, "track": 2 + k, "rec": [r0 + at, r0 + at + n], "blend": mode,
                                  "set": bool(ok), "read": it.GetProperty("CompositeMode")})
            rec["end"] = r
            log["samples"].append(rec)
            r0 = r + 30
        p.SetCurrentTimeline(tl)
        R.GetProjectManager().SaveProject()
        for rec in log["samples"]:
            f = render(p, tl, str(o), rec["id"], rec["start"], rec["end"] - 1, size=(W, H), fps=FPS)
            rec["file"] = os.path.basename(f)
        R.GetProjectManager().SaveProject()
    old = o / "build-log.json"
    if only and old.exists():  # keep entries for samples this run did not rebuild
        prev = [x for x in json.load(open(old)).get("samples", []) if x["id"] not in only]
        log["samples"] = prev + log["samples"]
    json.dump(log, open(o / "build-log.json", "w"), indent=1)
    write_samples(proj)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("render-overlays", "build", "_build", "samples"):
        x = sub.add_parser(c); x.add_argument("project"); x.add_argument("--only")
        x.add_argument("--timeout", type=int, default=1500)
    sub.add_parser("list")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for s in SAMPLES + EXTRA:
            print(f"{s['id']:34} {s['how']}")
        return 0
    proj = proj_dir(a.project)
    only = set(a.only.split(",")) if a.only else None
    if a.cmd == "render-overlays":
        render_overlays(proj, only); return 0
    if a.cmd == "samples":
        write_samples(proj); return 0
    if a.cmd == "_build":
        _build(proj, only); return 0
    try:
        from tools.editing.resolve.session import run_with_watchdog
    except ImportError as exc:
        raise SystemExit("overlay_lab Resolve build requires optional tools.editing.resolve") from exc
    cmd = [sys.executable, "-m", "lib.motion.forms.overlay_lab", "_build", str(proj)] + (["--only", a.only] if a.only else [])
    os.chdir(PLUGIN)
    return run_with_watchdog(cmd, a.timeout)


if __name__ == "__main__":
    sys.exit(main())
