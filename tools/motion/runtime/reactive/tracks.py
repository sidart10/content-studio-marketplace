"""Signal tracks for reactive effects: the one file format every tracker writes, and how a reactor reads it.

The track format (a signal tracker in make-reactive-effects/scripts/ writes it, in the clip's own pixels):
  {"signal": "hands", "width", "height", "every_s",
   "frames": [{"t", "hands": [{"side", "x", "y", "size", ...}]}],
   "summary": {...}}
One list per frame under the signal's name. Each item is one tracked thing in a slot ("side": "left" or "right"
for hands, the side of the FRAME, not the presenter's own left and right, so a cue reads the way the frame looks),
with a point (x, y) and a size (the only depth cue one camera gives: a hand nearer the lens is bigger). Extra fields
(a hand's "open") ride along. A track written before "signal" existed is a hands track.

load() scales a track to the 1080-wide frame; resample() turns it into one row per frame of an effect: gaps up to
GAP_S are bridged (Vision loses a fast hand for a frame or two), longer ones leave the slot absent, and a 3-tap
average takes the tracker's jitter out so a reactor does not shiver with it. Moved here from
compose-editorial-short/scripts/th_effects/_hands.py on 2026-11-11, when reactive effects got their own skill.
"""
import json

SIDES = ("left", "right")
GAP_S = 1.0  # the longest hole bridged between two sightings of the same hand (0.5 until 2026-11-11: Vision drops
#              a hand near the face or beard for most of a second, and the swarm let go of it each time)


def load(path, signal="hands"):
    """Frames of a track file, scaled to the 1080-wide frame, as [{"t", "hands": [...]}] (the slot list keeps the
    name "hands" for every signal, so resample() reads any of them)."""
    d = json.loads(path.read_text())
    if d.get("signal", "hands") != signal:
        raise ValueError(f"{path} is a {d.get('signal')!r} track, not {signal!r}")
    k = 1080 / float(d.get("width") or 1080)
    out = []
    for f in d.get("frames", []):
        hs = [{"side": h["side"], "x": h["x"] * k, "y": h["y"] * k, "size": h["size"] * k, "open": h.get("open", 1.0)}
              for h in f.get(signal, []) if h.get("side") in SIDES]
        out.append({"t": float(f["t"]), "hands": hs})
    return out


def resample(frames, offset, at, n, fps=30, place=None):
    """n rows [lx, ly, lsize, rx, ry, rsize], one per effect frame from `at` (timeline seconds); -1 marks an absent
    hand. `frames` come from load(), `offset` is the scene's start (the track's t 0), `place(x, y)` maps a point of
    the take to the screen (a holding punch-in scales it)."""
    place = place or (lambda x, y: (x, y))
    cols = []
    for side in SIDES:
        seen = sorted((f["t"] + offset, h["x"], h["y"], h["size"]) for f in frames for h in f["hands"] if h["side"] == side)
        col, j = [], 0
        for k in range(n):
            T = at + k / fps
            while j + 1 < len(seen) and seen[j + 1][0] <= T:
                j += 1
            a = seen[j] if seen and seen[j][0] <= T else None
            b = seen[j + 1] if a and j + 1 < len(seen) else (seen[0] if seen and not a else None)
            if a and b and b[0] - a[0] <= GAP_S:
                w = (T - a[0]) / max(1e-6, b[0] - a[0])
                col.append(tuple(a[i] + (b[i] - a[i]) * w for i in (1, 2, 3)))
            elif a and T - a[0] <= GAP_S / 2:
                col.append(a[1:])
            elif b and not a and b[0] - T <= GAP_S / 2:
                col.append(b[1:])
            else:
                col.append(None)
        smooth = []
        for k, v in enumerate(col):
            if v is None:
                smooth.append((-1, -1, -1))
                continue
            near = [c for c in col[max(0, k - 1):k + 2] if c is not None]
            x, y, s = (sum(c[i] for c in near) / len(near) for i in range(3))
            sx, sy = place(x, y)
            smooth.append((round(sx), round(sy), round(s)))
        cols.append(smooth)
    return [[*cols[0][k], *cols[1][k]] for k in range(n)]


def seen_share(rows):
    """Share of frames with at least one hand: an effect reports it, so a take with no usable hands is noticed."""
    return round(sum(1 for r in rows if r[0] >= 0 or r[3] >= 0) / max(1, len(rows)), 2)
