#!/usr/bin/env python3
"""Cursor zoom: turn a screen recording's click log into punch_in.py keys (the `pan` mode of a `full-screen` beat in
plan-short-visuals/references/vertical-layouts.md), so the camera zooms toward where the agent clicked.

    python3 cursor_zoom.py --log demo.cursor.json --src demo.mp4 --out keys.json [--summary zoom.json]
        [--out-size 1080x1920] [--zoom 1.8] [--offset 0]
    python3 punch_in.py --src demo.mp4 --keys keys.json --out demo-zoom.mp4
    python3 cursor_zoom.py --self-test

The log is written by gather-broll/scripts/screen_record.py from the agent's OWN clicks (Sid, 2026-10-21: no
system event tap, no keystroke logging): {version, crop, samples: [{t, x, y, kind}]}, x/y normalised 0-1 in the
recording. Without --src pass --source-size WxH and --duration.

Method (restated from Recordly's documented behaviour, AGPL, no code copied; our rules win where they differ):
- Clicks 2.5 s or less apart form one cluster. Its zoom region runs from the first click - 0.5 s to the last
  click + 0.5 s; the camera arrives (settles) at the region start, so the zoom never lands on the press.
- Focus = the strongest click: double 1500 > select 1300 > dropdown 1200 > field 1100 > plain click 900; ties go
  to the last click.
- Zoom about 1.8x of the resting view (1.4x at most for a landscape recording, Sid 2026-10-21: it is already
  cropped to 9:16, so more zoom over-magnifies; record demos vertical). Resting view: the whole frame for a vertical recording; for a landscape
  recording adapted to 9:16, the widest 9:16 crop, never wider than 960 source px per 1080p of source
  (vertical-layouts.md `full-screen` zoom rule). Never past --max-upscale (4x) of the output width.
- Follow with a 25 % safe-zone inset: the camera holds while the next click lands inside the inner box of the
  current crop, otherwise it pans just enough to bring it inside.
- Regions whose gap (after the previous one's minimum hold) is 1.35 s or less pan directly instead of zooming
  out and back in; so does any pair whose out-and-in would break the camera budget.
Our limits (craft-canon §5 camera budget, vertical-layouts.md):
- a zoom lasts 0.55 s x |log2 ratio|, 0.30-0.94 s (not Recordly's 1.5 s / 1.0 s); every pan no faster than
  300 source px/s at the peak of the ease (smoothstep peaks at 1.5x its average speed); a zoom toward a point
  inside the view is a zoom, not a pan, and any sideways travel beyond that is timed as a pan;
- at least 2.6 s from the end of one move to the start of the next, at most 5 move starts in any 15 s;
  a region that would break either is merged with its neighbour (or widened) and the plan is redone;
- a move under 1.25x with almost no travel is dropped (it reads as a wobble);
- when the resting crop of a landscape source cannot reach a far click in time at 300 px/s, the camera reframes
  on a cut (one frame) instead; a click the budget still cannot reach is listed in clicks_missed_by_budget;
- a move longer than 600 source px (at 1920 wide) is a cut, not a pan, wherever a cut fits (Sid 2026-10-21: a
  long slow pan across empty screen reads weak); the pan stays only when no cut fits.
Easing is punch_in.py's smoothstep (ease in-out), in line with the canon's power3.inOut for zooms.

Output keys: [{t, cx, cy, w, note}] in source pixels (punch_in.py's format); two equal keys = a hold.
The summary lists regions, moves and checks (gaps, moves per 15 s, pan speed, clicks in view at click time). The
same log can drive the HyperFrames `cursor-zoom-follow` component (make-motion-graphics ui-recreation form).
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

WEIGHTS = {"double": 1500, "select": 1300, "dropdown": 1200, "field": 1100, "click": 900}
CLUSTER_GAP_S = 2.5     # Recordly: clicks this close form one zoom region
PAD_S = 0.5             # Recordly: region = first click - 0.5 s .. last click + 0.5 s
DIRECT_PAN_GAP_S = 1.35  # Recordly: regions this close pan directly
ZOOM = 1.8              # Recordly default zoom
SAFE_INSET = 0.25       # Recordly: follow safe-zone inset
CAM_GAP_S = 2.6         # craft-canon §5: end of one move to start of the next
CAM_WINDOW_S, CAM_MAX_IN_WINDOW = 15.0, 5
PUSH_MIN = 1.25         # craft-canon §5: under this a zoom reads as a wobble
PAN_PX_S = 300.0        # vertical-layouts.md: pan no faster than ~300 source px/s
MAX_CROP_W_1080P = 960  # vertical-layouts.md: 9:16 crop no wider than 960 source px (per 1080p of source)
MIN_MOVE_S = 0.30
PRESS_CLEAR_S = 0.15    # a move ends at least this long before the press it serves
SAME_PLACE_HOLD_S = 4.0  # next region in the same place within this gap: just hold
SMOOTH_PEAK = 1.5       # punch_in.py's smoothstep peaks at 1.5x its average speed
CUT_S = 1 / 30          # a reframe on a cut (landscape source, target too far to pan in time)
LONG_PAN_PX = 600.0     # Sid 2026-10-21: a pan longer than this (source px at 1920) across empty screen reads weak; cut
LANDSCAPE_ZOOM = 1.4    # Sid 2026-10-21: landscape recordings are already cropped to 9:16, so zoom less (record vertical)


def zoom_s(ratio: float) -> float:
    """craft-canon §5 (same as mmg.py zoom_min_s): 0.55 s x |log2 ratio|, 0.30-0.94 s."""
    return min(0.94, max(0.30, 0.55 * abs(math.log2(ratio))))


def smooth(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


class Geo:
    def __init__(self, W: int, H: int, OW: int, OH: int, zoom: float, max_upscale: float):
        self.W, self.H, self.a = W, H, OW / OH
        full = min(W, H * self.a)
        self.adapting = W / H > self.a * 1.05            # landscape (or wider) source cropped to the output
        if self.adapting:
            zoom = min(zoom, LANDSCAPE_ZOOM)
        self.long_pan = LONG_PAN_PX * max(W, H) / 1920
        self.cap = MAX_CROP_W_1080P * max(W, H) / 1920 if self.adapting else None
        self.base_w = min(full, self.cap) if self.cap else full
        self.zoom_w = min(self.base_w, max(self.base_w / zoom, OW / max_upscale))

    def clamp(self, cx: float, cy: float, w: float) -> dict:
        w = min(w, self.base_w)
        h = w / self.a
        return {"cx": min(max(cx, w / 2), self.W - w / 2), "cy": min(max(cy, h / 2), self.H - h / 2), "w": w}

    def fit(self, w: float, pts: list[tuple[float, float]], prefer: tuple[float, float]) -> dict:
        """Box of width w closest to `prefer` with every point in the inner safe box, else in view (5 % margin),
        else centred on the points."""
        h = w / self.a
        for z in (0.5 - SAFE_INSET, 0.45):
            lo_x, hi_x = max(p[0] for p in pts) - w * z, min(p[0] for p in pts) + w * z
            lo_y, hi_y = max(p[1] for p in pts) - h * z, min(p[1] for p in pts) + h * z
            if lo_x <= hi_x and lo_y <= hi_y:
                return self.clamp(min(max(prefer[0], lo_x), hi_x), min(max(prefer[1], lo_y), hi_y), w)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return self.clamp((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, w)

    def inside(self, b: dict, p, inset: float = 0.0) -> bool:
        hw, hh = b["w"] / 2 * (1 - 2 * inset), b["w"] / self.a / 2 * (1 - 2 * inset)
        return abs(p[0] - b["cx"]) <= hw + 1e-6 and abs(p[1] - b["cy"]) <= hh + 1e-6

    def move_s(self, f: dict, t: dict) -> tuple[float, float, float]:
        """(duration, zoom ratio, sideways travel timed as a pan)."""
        ratio = max(f["w"], t["w"]) / min(f["w"], t["w"])
        dist = math.hypot(t["cx"] - f["cx"], t["cy"] - f["cy"])
        travel = dist
        if ratio > 1.02:
            # A zoom whose fixed point lies inside the wider view is a pure zoom toward that point.
            k = f["w"] - t["w"]
            px, py = (t["cx"] * f["w"] - f["cx"] * t["w"]) / k, (t["cy"] * f["w"] - f["cy"] * t["w"]) / k
            if self.inside(f if f["w"] > t["w"] else t, (px, py)):
                travel = 0.0
        d = max(MIN_MOVE_S, travel * SMOOTH_PEAK / PAN_PX_S, zoom_s(ratio) if ratio > 1.02 else 0.0)
        return d, ratio, travel

    def is_wobble(self, f: dict, t: dict) -> bool:
        ratio = max(f["w"], t["w"]) / min(f["w"], t["w"])
        return ratio < PUSH_MIN and math.hypot(t["cx"] - f["cx"], t["cy"] - f["cy"]) < 0.03 * self.W


def clusters(samples: list[dict], W: int, H: int, offset: float) -> list[dict]:
    pts = sorted(({"t": s["t"] - offset, "x": s["x"] * W, "y": s["y"] * H, "kind": s.get("kind", "click"),
                   "note": s.get("note")} for s in samples
                  if s.get("in_crop", True) and 0 <= s["x"] <= 1 and 0 <= s["y"] <= 1), key=lambda s: s["t"])
    out: list[list[dict]] = []
    for p in pts:
        if out and p["t"] - out[-1][-1]["t"] <= CLUSTER_GAP_S:
            out[-1].append(p)
        else:
            out.append([p])
    return [region(c) for c in out]


def region(clicks: list[dict]) -> dict:
    focus = max(enumerate(clicks), key=lambda ic: (WEIGHTS.get(ic[1]["kind"], 900), ic[0]))[1]
    return {"clicks": clicks, "start": clicks[0]["t"] - PAD_S, "end": clicks[-1]["t"] + PAD_S, "focus": focus,
            "widen": 1.0}


def merge(a: dict, b: dict) -> dict:
    r = region(sorted(a["clicks"] + b["clicks"], key=lambda c: c["t"]))
    r["widen"] = max(a["widen"], b["widen"])
    return r


def plan(regions: list[dict], g: Geo, duration: float):
    """Schedule moves for the regions. Returns (moves, conflict, initial box, misses); conflict is None,
    ("merge", k) or ("widen", k)."""
    moves: list[dict] = []
    misses: list[float] = []
    last_end = -1e9
    first = regions[0]["clicks"][0] if regions else {"x": g.W / 2, "y": g.H / 2}
    cur = g.clamp(first["x"], first["y"], g.base_w)
    init = dict(cur)

    def budget_ok(t0):
        return t0 >= last_end + CAM_GAP_S - 1e-6 and \
            sum(1 for m in moves if t0 - m["t0"] < CAM_WINDOW_S) + 1 <= CAM_MAX_IN_WINDOW

    def add(t0, t1, frm, to, kind, note):
        nonlocal last_end
        ratio, travel = g.move_s(frm, to)[1:]
        if kind == "cut":
            travel = 0.0
        elif ratio > 1.02:
            kind = "zoom-in" if to["w"] < frm["w"] else "zoom-out"
        else:
            kind = "pan"
        moves.append({"t0": round(t0, 3), "t1": round(t1, 3), "kind": kind, "from": frm, "to": to,
                      "ratio": round(ratio, 3), "travel_px": round(travel, 1), "note": note})
        last_end = t1

    for k, R in enumerate(regions):
        w = min(g.base_w, g.zoom_w * R["widen"])
        if g.base_w / w < PUSH_MIN:
            w = g.base_w                                  # a widened zoom under 1.25x is a wobble: stay wide
        focus = (R["focus"]["x"], R["focus"]["y"])
        early_clicks = [c for c in R["clicks"] if c["t"] <= R["start"] + CAM_GAP_S + MIN_MOVE_S]
        early = [(c["x"], c["y"]) for c in early_clicks]
        prefer = focus if R["focus"] in early_clicks else early[0]
        target = g.fit(w, early + ([focus] if prefer == focus else []), prefer)
        first_t = R["clicks"][0]["t"]
        note = R["focus"].get("note") or "click"
        if k == 0:
            if not g.is_wobble(cur, target):
                d = g.move_s(cur, target)[0]
                t1 = max(R["start"], d)
                add(t1 - d, t1, cur, target, "zoom-in", note)
                cur = target
        else:
            P = regions[k - 1]
            held = max(P["end"], last_end + CAM_GAP_S)       # earliest the camera may move again
            gap = R["start"] - held
            same = g.inside(cur, focus, SAFE_INSET) and all(g.inside(cur, p) for p in early) and \
                R["start"] - P["end"] <= SAME_PLACE_HOLD_S
            if not (same or g.is_wobble(cur, target)):
                base = g.clamp(cur["cx"], cur["cy"], g.base_w)
                d_out, d_in = g.move_s(cur, base)[0], g.move_s(base, target)[0]
                out_in_ok = cur["w"] < g.base_w - 1 and held + d_out + CAM_GAP_S <= R["start"] - d_in and \
                    budget_ok(held) and sum(1 for m in moves if R["start"] - d_in - m["t0"] < CAM_WINDOW_S) + 2 <= CAM_MAX_IN_WINDOW
                d_pan, _, travel = g.move_s(cur, target)
                t0p = max(held, P["clicks"][-1]["t"] + PRESS_CLEAR_S, R["start"] - d_pan)
                pan_ok = t0p + d_pan <= first_t - PRESS_CLEAR_S and budget_ok(t0p)
                t0c = max(held, P["clicks"][-1]["t"] + PRESS_CLEAR_S)
                cut_ok = t0c + CUT_S <= first_t - PRESS_CLEAR_S and budget_ok(t0c)
                pan_long = travel > g.long_pan
                xs = [c["x"] for c in P["clicks"] + R["clicks"]]
                ys = [c["y"] for c in P["clicks"] + R["clicks"]]
                merged_fits = max(xs) - min(xs) <= g.base_w * 0.9 and max(ys) - min(ys) <= g.base_w / g.a * 0.9
                if pan_ok and not (pan_long and cut_ok) and (gap <= DIRECT_PAN_GAP_S or not out_in_ok):
                    add(t0p, t0p + d_pan, cur, target, "pan", note)
                    cur = target
                elif out_in_ok:
                    add(held, held + d_out, cur, base, "zoom-out", "context")
                    if not g.is_wobble(base, target):
                        add(R["start"] - d_in, R["start"], base, target, "zoom-in", note)
                        cur = target
                    else:
                        cur = base
                elif (not merged_fits or pan_long) and cut_ok:
                    tc = max(t0c, R["start"] - CUT_S)            # too far to pan in time, or a long empty pan:
                    add(tc, tc + CUT_S, cur, target, "cut", note)   # reframe on a cut, just before the action
                    cur = target
                elif pan_ok:                                      # a long pan only when no cut fits
                    add(t0p, t0p + d_pan, cur, target, "pan", note)
                    cur = target
                else:
                    return moves, ("merge", k), init, misses
        # Follow inside the region: a click outside the inner safe box pans just enough to bring it inside.
        for i, c in enumerate(R["clicks"]):
            p = (c["x"], c["y"])
            if g.inside(cur, p, SAFE_INSET):
                continue
            nxt = g.fit(cur["w"], [p], (cur["cx"], cur["cy"]))
            if g.is_wobble(cur, nxt) and g.inside(cur, p):
                continue
            d, _, travel = g.move_s(cur, nxt)
            prev_t = R["clicks"][i - 1]["t"] if i else R["start"]
            t0 = max(last_end + CAM_GAP_S, prev_t + PRESS_CLEAR_S)
            long_ = travel > g.long_pan
            if not long_ and t0 + d <= c["t"] - PRESS_CLEAR_S and budget_ok(t0):
                add(t0, t0 + d, cur, nxt, "pan", c.get("note") or "follow")
                cur = nxt
            elif g.inside(cur, p, 0.03):
                continue                                      # visible, just not centred: hold
            elif long_ and t0 + CUT_S <= c["t"] - PRESS_CLEAR_S and budget_ok(t0):
                add(t0, t0 + CUT_S, cur, nxt, "cut", c.get("note") or "follow")   # long move: cut, don't pan
                cur = nxt
            elif long_ and t0 + d <= c["t"] - PRESS_CLEAR_S and budget_ok(t0):
                add(t0, t0 + d, cur, nxt, "pan", c.get("note") or "follow")       # no cut fits: the pan stands
                cur = nxt
            elif cur["w"] < g.base_w - 1:
                return moves, ("widen", k), init, misses
            elif t0 + CUT_S <= c["t"] - PRESS_CLEAR_S and budget_ok(t0):
                add(t0, t0 + CUT_S, cur, nxt, "cut", c.get("note") or "follow")
                cur = nxt
            else:
                misses.append(c["t"])                         # the budget wins; reported in the checks
    if regions and cur["w"] < g.base_w - 1:
        base = g.clamp(cur["cx"], cur["cy"], g.base_w)
        d = g.move_s(cur, base)[0]
        t0 = max(regions[-1]["end"], last_end + CAM_GAP_S)
        if t0 + d <= duration and budget_ok(t0):
            add(t0, t0 + d, cur, base, "zoom-out", "end")
    return moves, None, init, misses


def budget_conflict(moves: list[dict], regions: list[dict]):
    starts = [m["t0"] for m in moves]
    for i, t in enumerate(starts):
        if sum(1 for u in starts[i:] if u - t < CAM_WINDOW_S) > CAM_MAX_IN_WINDOW:
            inwin = [k for k in range(1, len(regions)) if t <= regions[k]["start"] < t + CAM_WINDOW_S]
            if inwin:
                k = min(inwin, key=lambda k: regions[k]["start"] - regions[k - 1]["end"])
                return ("merge", k)
            ks = [k for k, r in enumerate(regions) if r["start"] <= t + CAM_WINDOW_S and r["end"] >= t]
            return ("widen", ks[0] if ks else 0)
    return None


def box_at(t: float, keys: list[dict]) -> dict:
    if t <= keys[0]["t"]:
        return keys[0]
    if t >= keys[-1]["t"]:
        return keys[-1]
    i = max(j for j in range(len(keys)) if keys[j]["t"] <= t)
    a, b = keys[i], keys[i + 1]
    s = smooth((t - a["t"]) / (b["t"] - a["t"]))
    return {k: a[k] + (b[k] - a[k]) * s for k in ("cx", "cy", "w")}


def compute(log: dict, W: int, H: int, duration: float, out_size=(1080, 1920), zoom=ZOOM, max_upscale=4.0,
            offset=None) -> tuple[list[dict], dict]:
    g = Geo(W, H, out_size[0], out_size[1], zoom, max_upscale)
    off = log.get("video_offset_s", 0.0) if offset is None else offset
    regions = clusters(log.get("samples", []), W, H, off)
    accepted = None
    for _ in range(200):
        moves, conflict, init, misses = plan(regions, g, duration)
        if conflict is None:
            conflict = budget_conflict(moves, regions)
        if conflict is None:
            break
        kind, k = conflict
        if kind == "merge":
            regions[k - 1:k + 1] = [merge(regions[k - 1], regions[k])]
        elif g.zoom_w * regions[k]["widen"] < g.base_w - 1:
            regions[k]["widen"] *= 1.25
        elif k > 0:
            regions[k - 1:k + 1] = [merge(regions[k - 1], regions[k])]
        else:
            accepted = conflict
            break
    keys = [{"t": 0.0, **{k: round(v, 1) for k, v in init.items()}, "note": "wide"}]
    for m in moves:
        for t, b, note in ((m["t0"], m["from"], f"{m['kind']} start"), (m["t1"], m["to"], f"{m['kind']}: {m['note']}")):
            k = {"t": round(max(t, 0.0), 3), **{kk: round(v, 1) for kk, v in b.items()}, "note": note}
            if keys[-1]["t"] == k["t"]:
                keys[-1] = k
            else:
                keys.append(k)
    if duration > keys[-1]["t"]:
        keys.append({**keys[-1], "t": round(duration, 3), "note": "hold to end"})
    # Checks, measured on the keys as punch_in.py will play them.
    clicks = [c for r in regions for c in r["clicks"]]
    in_view = sum(1 for c in clicks if g.inside(box_at(c["t"], keys), (c["x"], c["y"])))
    in_safe = sum(1 for c in clicks if g.inside(box_at(c["t"], keys), (c["x"], c["y"]), SAFE_INSET))
    gaps = [b["t0"] - a["t1"] for a, b in zip(moves, moves[1:])]
    starts = [m["t0"] for m in moves]
    busiest = max((sum(1 for u in starts[i:] if u - t < CAM_WINDOW_S) for i, t in enumerate(starts)), default=0)
    speeds = [m["travel_px"] * SMOOTH_PEAK / (m["t1"] - m["t0"]) for m in moves if m["t1"] > m["t0"] and m["kind"] != "cut"]
    zoom_ok = all(m["t1"] - m["t0"] + 2e-3 >= zoom_s(m["ratio"]) for m in moves if m["ratio"] > 1.02 and m["kind"] != "cut")
    summary = {
        "source": [W, H], "out_size": list(out_size), "duration_s": round(duration, 3), "offset_s": off,
        "resting_w": round(g.base_w, 1), "zoom_w": round(g.zoom_w, 1), "zoom": round(g.base_w / g.zoom_w, 3),
        "adapting_landscape": g.adapting, "crop_cap_w": g.cap,
        "regions": [{"t0": round(r["start"], 3), "t1": round(r["end"], 3), "clicks": len(r["clicks"]),
                     "focus": {"t": r["focus"]["t"], "x": round(r["focus"]["x"], 1), "y": round(r["focus"]["y"], 1),
                               "kind": r["focus"]["kind"], "note": r["focus"].get("note")}} for r in regions],
        "moves": [{k: (v if not isinstance(v, dict) else {kk: round(vv, 1) for kk, vv in v.items()})
                   for k, v in m.items()} for m in moves],
        "checks": {
            "clicks": len(clicks), "clicks_in_view": in_view, "clicks_in_safe_box": in_safe,
            "min_gap_between_moves_s": round(min(gaps), 3) if gaps else None,
            "gap_ok": all(x >= CAM_GAP_S - 1e-6 for x in gaps),
            "max_moves_in_15s": busiest, "busy_ok": busiest <= CAM_MAX_IN_WINDOW,
            "max_pan_peak_px_s": round(max(speeds), 1) if speeds else 0.0,
            "pan_ok": all(s <= PAN_PX_S + 0.5 for s in speeds), "zoom_duration_ok": zoom_ok,
            "max_crop_w": round(max(k["w"] for k in keys), 1),
            "crop_ok": g.cap is None or max(k["w"] for k in keys) <= g.cap + 1e-6,
            "resting_positions": len({(k["cx"], k["cy"], k["w"]) for k in keys}),
            "cuts": sum(1 for m in moves if m["kind"] == "cut"),
            "clicks_missed_by_budget": misses, "unresolved": accepted,
        },
    }
    return keys, summary


def probe(src: str) -> tuple[int, int, float]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", src],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    return int(d["streams"][0]["width"]), int(d["streams"][0]["height"]), float(d["format"]["duration"])


def self_test() -> None:
    def log(*clicks):
        return {"version": 1, "crop": {"x": 0, "y": 0, "w": 1, "h": 1},
                "samples": [{"t": t, "x": x, "y": y, "kind": k} for t, x, y, k in clicks]}

    def ok(name, cond, info=""):
        if not cond:
            raise AssertionError(f"{name}: {info}")
        print(f"  ok  {name}")

    def sane(s):
        c = s["checks"]
        return c["gap_ok"] and c["busy_ok"] and c["pan_ok"] and c["zoom_duration_ok"] and c["crop_ok"]

    # 1. one click, vertical recording: zoom in, settle 0.5 s before the press, hold 2.6 s, zoom out.
    keys, s = compute(log((3.0, 0.5, 0.4, "click")), 1080, 1920, 10.0)
    m = s["moves"]
    ok("single click: zoom in then out", [x["kind"] for x in m] == ["zoom-in", "zoom-out"], m)
    ok("single click: 1.8x, canon duration", abs(m[0]["ratio"] - 1.8) < 0.01 and abs(m[0]["t1"] - m[0]["t0"] - zoom_s(1.8)) < 1e-3, m[0])
    ok("single click: settled 0.5 s before the press", m[0]["t1"] == 2.5, m[0])
    ok("single click: zoom-out after the 2.6 s gap", abs(m[1]["t0"] - (2.5 + CAM_GAP_S)) < 1e-6, m[1])
    ok("single click: in view, budget ok", s["checks"]["clicks_in_view"] == 1 and sane(s), s["checks"])
    # 2. a burst of clicks: one region, focus on the strongest (the double click).
    keys, s = compute(log((2.0, 0.4, 0.3, "click"), (3.0, 0.45, 0.35, "field"), (4.2, 0.5, 0.33, "double"),
                          (5.5, 0.42, 0.36, "click")), 1080, 1920, 12.0)
    ok("burst: one region of 4 clicks", len(s["regions"]) == 1 and s["regions"][0]["clicks"] == 4, s["regions"])
    ok("burst: focus is the double click", s["regions"][0]["focus"]["kind"] == "double", s["regions"][0])
    ok("burst: region 1.5-6.0 s", s["regions"][0]["t0"] == 1.5 and s["regions"][0]["t1"] == 6.0, s["regions"][0])
    ok("burst: all clicks in the safe box, budget ok", s["checks"]["clicks_in_safe_box"] == 4 and sane(s), s["checks"])
    # 3. two clusters 1.2 s apart (after the first one's 2.6 s minimum hold): one direct pan, no zoom-out between.
    keys, s = compute(log((2.0, 0.35, 0.35, "click"), (3.0, 0.35, 0.35, "click"), (5.8, 0.55, 0.5, "click")),
                      1080, 1920, 12.0)
    kinds = [x["kind"] for x in s["moves"]]
    ok("two clusters 1.2 s apart: zoom-in, pan, zoom-out", kinds == ["zoom-in", "pan", "zoom-out"], kinds)
    pan = s["moves"][1]
    ok("pan: no faster than 300 px/s, lands before the press",
       pan["travel_px"] * SMOOTH_PEAK / (pan["t1"] - pan["t0"]) <= PAN_PX_S + 0.5 and pan["t1"] <= 5.8 - PRESS_CLEAR_S, pan)
    ok("pan: both clusters in view, budget ok", s["checks"]["clicks_in_view"] == 3 and sane(s), s["checks"])
    # 4. a cluster at the frame edge: the window is clamped inside the frame and still holds the click.
    keys, s = compute(log((3.0, 0.98, 0.02, "click")), 1080, 1920, 8.0)
    ins = all(k["cx"] - k["w"] / 2 >= -0.1 and k["cx"] + k["w"] / 2 <= 1080.1 and
              k["cy"] - k["w"] / (1080 / 1920) / 2 >= -0.1 for k in keys)
    ok("edge: window clamped inside the frame", ins, keys)
    ok("edge: click in view", s["checks"]["clicks_in_view"] == 1, s["checks"])
    # 5. landscape 1920x1080 to 9:16: resting crop is the widest 9:16 (607 px, under the 960 cap).
    keys, s = compute(log((2.0, 0.8, 0.5, "click"), (9.0, 0.2, 0.5, "click")), 1920, 1080, 14.0)
    ok("landscape: resting crop 607 px, cap 960", abs(s["resting_w"] - 607.5) < 0.1 and s["crop_cap_w"] == 960, s)
    ok("landscape: both clicks in view, budget ok", s["checks"]["clicks_in_view"] == 2 and sane(s), s["checks"])
    # 6. a 4K landscape to square: the 960-per-1080p cap (1920 px at 4K) limits the resting crop.
    _, s = compute(log((2.0, 0.5, 0.5, "click")), 3840, 2160, 6.0, out_size=(1080, 1080))
    ok("4K square: resting crop capped at 1920 px", s["resting_w"] == 1920 and s["checks"]["crop_ok"], s)
    # 7. clicks every 3 s jumping across the frame: the budget holds (merges or widens instead of chasing).
    xs = [0.15, 0.85, 0.2, 0.8, 0.15, 0.85, 0.2, 0.8]
    _, s = compute(log(*[(1.0 + 3.0 * i, x, 0.2 + 0.08 * i, "click") for i, x in enumerate(xs)]), 1080, 1920, 28.0)
    ok("busy clicks: gaps >= 2.6 s, <= 5 moves in 15 s, pans <= 300 px/s", sane(s), s["checks"])
    _, s = compute(log(*[(1.0 + 3.0 * i, x, 0.2 + 0.08 * i, "click") for i, x in enumerate(xs)]), 1920, 1080, 28.0)
    ok("busy clicks, landscape: budget holds, far jumps reframe on cuts, misses listed",
       sane(s) and s["checks"]["cuts"] >= 1 and
       s["checks"]["clicks_in_view"] + len(s["checks"]["clicks_missed_by_budget"]) == 8, s["checks"])
    # 8. clock offset from a late ffmpeg start shifts the clicks.
    lg = log((3.0, 0.5, 0.5, "click"))
    lg["video_offset_s"] = 0.6
    _, s = compute(lg, 1080, 1920, 10.0)
    ok("offset: region moves 0.6 s earlier", s["regions"][0]["t0"] == 1.9, s["regions"])
    # 9. Sid 2026-10-21: landscape recordings zoom at most 1.4x; long moves cut instead of panning across empty screen.
    g = Geo(1920, 1080, 1080, 1920, ZOOM, 4.0)
    ok("landscape: zoom capped at 1.4x of the resting crop", abs(g.base_w / g.zoom_w - LANDSCAPE_ZOOM) < 0.01, (g.base_w, g.zoom_w))
    _, s = compute(log((2.0, 0.08, 0.5, "click"), (9.0, 0.92, 0.5, "click")), 1920, 1080, 14.0)
    kinds = [m["kind"] for m in s["moves"]]
    long_pans = [m for m in s["moves"] if m["kind"] == "pan" and m["travel_px"] > LONG_PAN_PX]
    ok("far apart clicks: no long pan across the screen (a cut, or zoom out and in)", not long_pans and sane(s), kinds)
    print("cursor_zoom self-test: PASS")


def main() -> int:
    if "--self-test" in sys.argv:
        self_test()
        return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", required=True, help="<id>.cursor.json from screen_record.py")
    ap.add_argument("--src", help="the recording (for its size and length)")
    ap.add_argument("--source-size", help="WxH when --src is not given")
    ap.add_argument("--duration", type=float, help="seconds, when --src is not given")
    ap.add_argument("--out", required=True, help="punch_in.py keys JSON")
    ap.add_argument("--summary", help="write the regions/moves/checks summary here (also printed)")
    ap.add_argument("--out-size", default="1080x1920")
    ap.add_argument("--zoom", type=float, default=ZOOM)
    ap.add_argument("--max-upscale", type=float, default=4.0)
    ap.add_argument("--offset", type=float, default=None, help="seconds to subtract from click times "
                                                               "(default: the log's video_offset_s)")
    a = ap.parse_args()
    if a.src:
        W, H, dur = probe(a.src)
    elif a.source_size and a.duration:
        W, H = (int(v) for v in a.source_size.lower().split("x"))
        dur = a.duration
    else:
        sys.exit("pass --src, or --source-size and --duration")
    if a.duration:
        dur = a.duration
    OW, OH = (int(v) for v in a.out_size.lower().split("x"))
    keys, summary = compute(json.loads(Path(a.log).read_text()), W, H, dur, (OW, OH), a.zoom, a.max_upscale, a.offset)
    Path(a.out).write_text(json.dumps(keys, indent=1) + "\n")
    text = json.dumps(summary, indent=1)
    if a.summary:
        Path(a.summary).write_text(text + "\n")
    print(text)
    c = summary["checks"]
    return 0 if c["gap_ok"] and c["busy_ok"] and c["pan_ok"] and c["crop_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
