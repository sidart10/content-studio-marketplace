"""The swarm reactor: a flock that flies around the presenter in depth and answers his hands (PixiJS, runtime "pixi").

  swarm   a few hundred small birds (or paper planes, or sparks) run a flocking simulation: each one steers away from its
          neighbours, matches their heading and stays with the group. They circle the presenter on a tilted ring, so
          half the loop passes behind him (drawn under the cut-out) and half in front. His hands part the flock and
          carry it along as they move; cues on spoken words make it burst from his hands, gather into a ball around
          a palm, ring his head or scatter.

The first reactor of make-reactive-effects (spec: that skill's references/reactors/swarm.md). Placed on a talking-head
take by compose-editorial-short/scripts/th_effects/swarm.py, the `swarm` kind.

Technique learned from a reference reel (a flocking simulation composited around a talking head, hands steering it,
2026-11-11). The reel's look and footage are not copied: our birds are drawn flat, from above, in the editorial
kit's paper and accent (Sid on the first build, paper planes: "they don't look like lil birds, there is no detail to
them"). Each has a forked tail, body, head, beak and two wings that beat and bank.

How it stays frame-exact: a simulation carries state from frame to frame, which a seekable canvas may not. So the
whole flight is simulated once at page load (seeded, 30 steps a second, hand positions baked in from hand_track.py)
into one array, and renderAt(u) only reads and draws frame u. Seeking in any order gives the same picture.

Depth is staged, not measured: one camera gives no real distance. A plane's z comes from the simulation; z < 0 draws
in the behind layer (the cut-out covers it), z >= 0 in front. Front planes steer round the face and are never drawn
on it.
"""
from .stage import js_json

NAME = "swarm"
SIGNALS = ("hands",)   # the tracks it reads (tracks.py)
GAIN = "pull"          # the cfg key that scales its answer to the hands; the probe sets it to 0 for the no-signal run
RUNTIME = "pixi"

FPS = 30
SHAPES = ("plane", "spark", "bird")
DOES = ("free", "gather", "halo", "scatter")
ENTER = ("hands", "edge")

EXAMPLE = {"kind": "swarm", "count": 160, "cues": [{"at": 2.5, "do": "gather", "hand": "right"}, {"at": 4.2, "do": "free"}]}


def cues(e, at, dur):
    """Cues as [seconds from the effect's start, do, hand], in time order, with a closing scatter."""
    cs = sorted((max(0.0, float(c["at"]) - at), c["do"], c.get("hand", "both")) for c in e.get("cues", []))
    if not cs or cs[0][0] > 0:
        cs.insert(0, (0.0, "free", "both"))
    if not any(c[1] == "scatter" for c in cs):
        cs.append((max(0.0, dur - float(e.get("scatter_s", 0.9))), "scatter", "both"))
    return [[round(c[0], 3), DOES.index(c[1]), {"left": 0, "right": 1, "both": 2}[c[2]]] for c in cs]


def config(e, at, dur, rows, face, top, accent):
    """The simulation's input C. rows: tracks.resample() of the hands, on screen; face: [cx, cy, rx, ry] of the head
    oval on screen; top: the head top's y on screen; accent: the theme accent as an int."""
    shape = e.get("shape", "bird")
    return {
        "n": int(e.get("count", 220)), "frames": int(dur * FPS) + 2, "dur": round(dur, 3), "seed": int(e.get("seed", 7)),
        "shape": SHAPES.index(shape), "size": float(e.get("size", 40 if shape == "bird" else 34)),
        "enter": ENTER.index(e.get("from", "hands")), "cues": cues(e, at, dur), "hands": rows,
        "face": [round(v) for v in face], "top": round(top),
        "accent": accent, "paper": 0xFAFAF8, GAIN: float(e.get("hand_pull", 1.0)), "steer": float(e.get("steer", 1.0)),
    }


# For the probe's answer test. PRESENT_JS: frames where the flock should be answering the hands live (a hand is
# tracked and the cue is free or halo; a gather uses the hand as its target and has its own test, PROBE_JS).
# MUTE_JS: a copy of C with the hands removed from frames f0 to f1, the "what if he had not moved" run.
PRESENT_JS = r"""(C, f) => {
    const h = C.hands[Math.min(f, C.hands.length - 1)];
    let mode = C.cues[0][1]; for (const q of C.cues) if (q[0] * 30 <= f) mode = q[1];
    return (h[0] >= 0 || h[3] >= 0) && (mode === 0 || mode === 2);
}"""
MUTE_JS = r"""(C, f0, f1) => {
    const D = Object.assign({}, C);
    D.hands = C.hands.map((r, f) => f >= f0 && f < f1 ? [-1, -1, -1, -1, -1, -1] : r);
    return D;
}"""


# The swarm's own probe measurement: does a gathered ball hold the palm? From 1 s after each gather cue to the next
# cue, the share of the flock within two ball radii of the palm and how far that ball's centre sits from it. On Sid's
# take v1 failed (centre 179 px off, median, ball radius 160); v2 passed (78 px, the whole flock in the ball).
PROBE_JS = r"""(C, sim) => {
    const { P, S, N } = sim, out = {};
    C.cues.forEach((c, ci) => {
        if (c[1] !== 1) return;
        const nxt = C.cues[ci + 1], f0 = Math.round((c[0] + 1) * 30), f1 = nxt ? Math.round(nxt[0] * 30) : sim.FR - 1;
        const offs = [], ins = [], rhos = [];
        for (let f = f0; f < f1; f += 3) {
            const r = C.hands[Math.min(f, C.hands.length - 1)], k = c[2] === 1 ? 1 : 0;
            const h = r[k * 3] >= 0 ? [r[k * 3], r[k * 3 + 1], r[k * 3 + 2]] : r[(1 - k) * 3] >= 0 ? [r[(1 - k) * 3], r[(1 - k) * 3 + 1], r[(1 - k) * 3 + 2]] : null;
            if (!h) continue;
            const rho = Math.max(90, h[2] * 1.25);
            let x = 0, y = 0, n = 0, born = 0;
            for (let i = 0; i < N; i++) {
                const o = (f * N + i) * S; if (P[o + S - 1] === 0) continue; born++;
                if (Math.hypot(P[o] - h[0], P[o + 1] - h[1]) < rho * 2) { x += P[o]; y += P[o + 1]; n++; }
            }
            if (!born) continue;
            ins.push(n / born); rhos.push(rho);
            offs.push(n ? Math.hypot(x / n - h[0], y / n - h[1]) : rho * 4);
        }
        if (!offs.length) { out[`gather@${c[0].toFixed(1)}s`] = { value: null, pass: true, note: "no hand tracked during the gather" }; return; }
        const med = a => a.slice().sort((p, q) => p - q)[a.length >> 1];
        const off = med(offs), inb = med(ins), rho = med(rhos);
        out[`gather@${c[0].toFixed(1)}s`] = { value: { centre_off_px: Math.round(off), in_ball: +inb.toFixed(2), ball_radius_px: Math.round(rho) },
            pass: off <= rho && inb >= 0.8, note: "the ball's centre within one ball radius of the palm, 80% of the flock in it" };
    });
    return out;
}"""


def lint(e, i):
    errs = []
    n = e.get("count", 220)
    if not isinstance(n, int) or not 20 <= n <= 400:
        errs.append(f"effect {i} swarm count must be a whole number from 20 to 400 (the flight is simulated at page load)")
    if e.get("shape", "bird") not in SHAPES:
        errs.append(f"effect {i} swarm shape must be one of {', '.join(SHAPES)}")
    if e.get("from", "hands") not in ENTER:
        errs.append(f"effect {i} swarm from must be one of {', '.join(ENTER)}")
    st = e.get("steer", 1.0)
    if not isinstance(st, (int, float)) or not 0 <= st <= 3:
        errs.append(f"effect {i} swarm steer must be a number from 0 (hands never draw the flock) to 3")
    if "at" in e and "out" in e and float(e["out"]) - float(e["at"]) > 40:
        errs.append(f"effect {i} swarm runs over 40 s; split it into two swarms")
    last = None
    for c in e.get("cues", []):
        if c.get("do") not in DOES:
            errs.append(f"effect {i} swarm cue do must be one of {', '.join(DOES)}")
        if c.get("hand", "both") not in ("left", "right", "both"):
            errs.append(f"effect {i} swarm cue hand must be left, right or both (the side of the frame)")
        if c.get("at") is None:
            errs.append(f"effect {i} swarm cue needs at (seconds on the timeline, its spoken word)")
            continue
        if "at" in e and float(c["at"]) < float(e["at"]):
            errs.append(f"effect {i} swarm cue at {c['at']} is before the effect's cue")
        if last is not None and float(c["at"]) < last:
            errs.append(f"effect {i} swarm cues must be in time order")
        last = float(c["at"])
    return errs


# The simulation: C -> {P, S}. P holds S numbers per plane per frame: x, y, z, heading, bank, alpha.
# One self-contained function: it only reads C, so the same flight comes out on every page load.
SIM_JS = r"""function (C) {
    const N = C.n, FR = C.frames, S = 6, P = new Float32Array(FR * N * S);
    let s = (C.seed * 2654435761) >>> 0;
    const r = () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;
    const px = new Float32Array(N), py = new Float32Array(N), pz = new Float32Array(N);
    const vx = new Float32Array(N), vy = new Float32Array(N), vz = new Float32Array(N);
    const born = new Int32Array(N), bank = new Float32Array(N), ph = new Float32Array(N);
    const [fx, fy, frx, fry] = C.face;
    const VMAX = 15, VMIN = 6, FMAX = 0.7, ZR = 430;
    const hand = (f, k) => { const h = C.hands[Math.min(f, C.hands.length - 1)]; return h[k * 3] < 0 ? null : [h[k * 3], h[k * 3 + 1], h[k * 3 + 2]]; };
    const pick = (f, want) => {               // the hand a cue asks for, else the other one, else none
        const order = want === 1 ? [1, 0] : [0, 1];
        for (const k of order) { const h = hand(f, k); if (h) return h; }
        return null;
    };
    for (let i = 0; i < N; i++) { born[i] = Math.floor(r() * 0.7 * 30); ph[i] = r(); }
    const cueAt = f => { let c = C.cues[0]; for (const q of C.cues) if (q[0] * 30 <= f) c = q; return c; };
    const ax = new Float32Array(N), ay = new Float32Array(N), az = new Float32Array(N), fast = new Uint8Array(N);
    // the hands' own push and the gathered ball's ride with the palm, kept apart from the steering above so its
    // cap (FMAX) does not drown them: on Sid's first real take (2026-11-11) the hands moved the flock 1-2 px
    const hx = new Float32Array(N), hy = new Float32Array(N), gx = new Float32Array(N), gy = new Float32Array(N), gv = new Float32Array(N);
    const HMAX = 3.0 * C.pull;
    // steering: each hand's attention rises with its speed (full at 10 px/frame) and fades about half a second after
    // it stops, so a moving hand draws the free flock and a resting one does not (Sid, v1: "nothing is happening")
    const att = [0, 0];
    for (let f = 0; f < FR; f++) {
        const cue = cueAt(f), mode = cue[1], since = f - cue[0] * 30;
        for (let hk = 0; hk < 2; hk++) {
            const h = hand(f, hk), p = hand(Math.max(0, f - 1), hk);
            const spd = h && p ? Math.hypot(h[0] - p[0], h[1] - p[1]) : 0;
            att[hk] = h ? Math.max(att[hk] * 0.96, Math.min(1, spd / 10)) : att[hk] * 0.85;
        }
        let zc = 0, zn = 0;                    // the flock's mean depth: a gathered ball swirls round its own centre
        if (mode === 1) { for (let i = 0; i < N; i++) if (f > born[i]) { zc += pz[i]; zn++; } zc /= Math.max(1, zn); }
        for (let i = 0; i < N; i++) {
            if (f === born[i]) {                // enters from a palm (alternating hands) or from the nearer frame edge
                const h = C.enter === 0 ? pick(f, i % 2) : null;
                const a = r() * 6.2832, up = -0.6 - r() * 0.8;
                if (h) { px[i] = h[0] + Math.cos(a) * h[2] * 0.25; py[i] = h[1] + Math.sin(a) * h[2] * 0.25; pz[i] = (r() - 0.5) * 60; }
                else { const left = i % 2 === 0; px[i] = left ? -50 : 1130; py[i] = 500 + r() * 700; pz[i] = (r() - 0.5) * ZR; }
                vx[i] = h ? Math.cos(a) * 7 : (px[i] < 0 ? 9 : -9); vy[i] = h ? up * 9 : (r() - 0.5) * 4; vz[i] = (r() - 0.5) * 6;
            }
        }
        for (let i = 0; i < N; i++) {
            ax[i] = ay[i] = az[i] = hx[i] = hy[i] = gx[i] = gy[i] = gv[i] = 0;
            if (f < born[i]) continue;
            // the three flocking rules, over neighbours within 110 px
            let sx = 0, sy = 0, sz = 0, mx = 0, my = 0, mz = 0, cx = 0, cy = 0, cz = 0, k = 0;
            for (let j = 0; j < N; j++) {
                if (j === i || f < born[j]) continue;
                const dx = px[i] - px[j], dy = py[i] - py[j], dz = pz[i] - pz[j], d2 = dx * dx + dy * dy + dz * dz;
                if (d2 > 12100) continue;
                k++; mx += vx[j]; my += vy[j]; mz += vz[j]; cx += px[j]; cy += py[j]; cz += pz[j];
                if (d2 < 2500) { const w = 1 / (d2 + 40); sx += dx * w; sy += dy * w; sz += dz * w; }
            }
            if (k) {
                ax[i] += sx * 7 + (mx / k - vx[i]) * 0.05 + (cx / k - px[i]) * 0.0016;
                ay[i] += sy * 7 + (my / k - vy[i]) * 0.05 + (cy / k - py[i]) * 0.0016;
                az[i] += sz * 7 + (mz / k - vz[i]) * 0.05 + (cz / k - pz[i]) * 0.0016;
            }
            // where this cue sends it
            let tx, ty, tz, gain = 0.02, far = false;
            const th = f / 30 * 1.15 + ph[i] * 2.6;                  // 5.5 s a lap; the flock strings out along the ring
            const want = cue[2] === 2 ? i % 2 : cue[2], g = mode === 1 ? pick(f, want) : null;
            if (mode === 1 && g) {                                    // a ball around the palm, swirling
                const rho = Math.max(90, g[2] * 1.25);
                const dx = px[i] - g[0], dy = py[i] - g[1], dz = pz[i], d = Math.hypot(dx, dy, dz) + 0.001;
                // the ball rides with the palm: planes in it move with the hand each frame, so it cannot overshoot
                // when the hand turns (it lagged 225-275 px behind a turning palm before)
                // only the same hand in both frames, and never more than 40 px a frame: when the asked-for hand drops
                // out, pick() falls back to the other one, which must not yank the ball across the frame
                const gk = hand(f, want) ? want : 1 - want, gp = hand(Math.max(0, f - 1), gk) || g;
                const ride = Math.max(0, Math.min(1, (rho * 2.5 - d) / rho));
                const mx = g[0] - gp[0], my = g[1] - gp[1], mv = Math.hypot(mx, my), km = mv > 40 ? 40 / mv : 1;
                gx[i] = mx * km * ride; gy[i] = my * km * ride;
                gv[i] = d > rho * 2 ? 20 : 10;   // a 15 px/frame swirl needs more pull than the cap allows and spun out
                const pull = Math.max(-1, Math.min(3, (d - rho) / rho)); far = d > rho * 2;
                ax[i] -= dx / d * pull * 0.9 * C.pull; ay[i] -= dy / d * pull * 0.9 * C.pull; az[i] -= dz / d * pull * 0.9 * C.pull;
                // the swirl turns round the ball's own depth (zc), not z 0: measured from 0, a ball sitting behind him
                // gave every plane the same sideways push and slid 150-250 px off the palm (v1 and the first v2)
                const sz = pz[i] - zc;
                ax[i] += (sz * 0.9 - dy * 0.25) / d * 0.5; ay[i] += dx * 0.25 / d * 0.5; az[i] += -dx * 0.9 / d * 0.5;
                gain = 0;
            } else if (mode === 2) {                                  // a ring round the crown
                const a = f / 30 * 2.2 + ph[i] * 6.2832, R = frx + 120;
                tx = fx + Math.cos(a) * R; tz = Math.sin(a) * R; ty = C.top - 30 + Math.sin(a) * 46; gain = 0.05; far = Math.hypot(tx - px[i], ty - py[i]) > 260;
            } else if (mode === 3) {                                  // out of frame, away from the presenter
                const dx = px[i] - 540, dy = py[i] - 900, d = Math.hypot(dx, dy) + 0.001;
                ax[i] += dx / d * 1.1; ay[i] += dy / d * 1.1 - 0.25; gain = 0;
            } else {                                                  // the tilted ring: behind the head, across the chest
                tx = fx + Math.cos(th) * 470; tz = Math.sin(th) * ZR;
                ty = fy + fry * 0.2 + Math.sin(th) * (fry + 250) + Math.sin(th * 2.3 + ph[i] * 6) * 60;
            }
            fast[i] = far ? 1 : 0;                                    // a plane far from where a cue sends it hurries
            // a moving hand draws the free flock off its ring toward a point just ahead of the hand (full pull out to
            // 420 px, fading to 620); the push off the palm below keeps them swirling round it, not landing on it
            if (mode === 0 && C.steer > 0) {
                let lure = 0;
                for (let hk = 0; hk < 2; hk++) {
                    if (att[hk] < 0.05) continue;
                    const h = hand(f, hk); if (!h) continue;
                    const p = hand(Math.max(0, f - 1), hk) || h;
                    const lx = h[0] + (h[0] - p[0]) * 8, ly = h[1] + (h[1] - p[1]) * 8;
                    const dx = lx - px[i], dy = ly - py[i], d = Math.hypot(dx, dy) + 0.001;
                    if (d > 620) continue;
                    const w = att[hk] * Math.min(1, (620 - d) / 200) * C.steer * Math.min(1, C.pull);
                    hx[i] += dx / d * w * 1.4; hy[i] += dy / d * w * 1.4; az[i] -= pz[i] * 0.01 * w;
                    lure = Math.max(lure, w);
                }
                gain *= 1 - Math.min(0.9, lure);                      // the ring lets go while a hand leads
            }
            if (gain) { ax[i] += (tx - px[i]) * gain; ay[i] += (ty - py[i]) * gain; az[i] += (tz - pz[i]) * gain; }
            // the hands part the flock and carry it along (not while it is gathered on one, nor while it leaves):
            // a push off the palm, and a moving hand pulls nearby planes to its own velocity
            if (mode !== 3 && !(mode === 1 && g)) for (let hk = 0; hk < 2; hk++) {
                const h = hand(f, hk); if (!h) continue;
                const dx = px[i] - h[0], dy = py[i] - h[1], dz = pz[i] * 0.6, d = Math.hypot(dx, dy, dz) + 0.001;
                const R = Math.max(200, h[2] * 3.2);
                if (d > R) continue;
                const w = (1 - d / R) * C.pull, p = hand(Math.max(0, f - 1), hk) || h;
                const hvx = h[0] - p[0], hvy = h[1] - p[1], moving = Math.min(1, Math.hypot(hvx, hvy) / 8);
                hx[i] += dx / d * w * 2.6 + (hvx - vx[i]) * w * 0.5 * moving;
                hy[i] += dy / d * w * 2.6 + (hvy - vy[i]) * w * 0.5 * moving;
                if (w > 0.15) fast[i] = 1;                            // flung planes may outrun the flock for a moment
            }
            // front planes steer round the face; the frame's edges and the caption band turn them back
            if (pz[i] > -60 && mode !== 3) {
                const qx = (px[i] - fx) / (frx + 70), qy = (py[i] - fy) / (fry + 70), q = qx * qx + qy * qy;
                if (q < 1) {
                    const d = Math.sqrt(q) + 0.001, w = (1 - q) * 3;
                    // a gathered ball near his face slips behind the head (the cut-out covers it) rather than being
                    // shoved sideways: on Sid's take the shove kept the ball 150-200 px off a palm held by his face
                    if (gv[i]) az[i] -= w * 0.8; else { ax[i] += qx / d * w; ay[i] += qy / d * w; az[i] -= w * 0.8; }
                }
            }
            if (mode !== 3) {
                if (px[i] < 30) ax[i] += 0.5; if (px[i] > 1050) ax[i] -= 0.5;
                if (py[i] < 110) ay[i] += 0.5; if (py[i] > 1400) ay[i] -= 0.6;
                if (pz[i] < -ZR) az[i] += 0.4; if (pz[i] > ZR) az[i] -= 0.4;
            }
        }
        for (let i = 0; i < N; i++) {
            const o = (f * N + i) * S;
            if (f < born[i]) { P[o + 5] = 0; continue; }
            const a = Math.hypot(ax[i], ay[i], az[i]), lim = mode === 3 ? 1.6 : fast[i] ? 2.4 : mode === 0 ? FMAX : gv[i] ? 1.8 : 1.3;
            const kf = a > lim ? lim / a : 1;
            const h0 = Math.atan2(vy[i], vx[i]);
            vx[i] += ax[i] * kf; vy[i] += ay[i] * kf; vz[i] += az[i] * kf;
            const ha = Math.hypot(hx[i], hy[i]), kh = ha > HMAX ? HMAX / ha : 1;   // the hands, under their own cap
            vx[i] += hx[i] * kh; vy[i] += hy[i] * kh;
            const v = Math.hypot(vx[i], vy[i], vz[i]) + 0.001, vmax = mode === 3 ? 26 : gv[i] ? gv[i] : fast[i] ? 26 : VMAX;
            const kv = v > vmax ? vmax / v : v < VMIN ? VMIN / v : 1;
            vx[i] *= kv; vy[i] *= kv; vz[i] *= kv;
            px[i] += vx[i] + gx[i]; py[i] += vy[i] + gy[i]; pz[i] += vz[i];
            const h1 = Math.atan2(vy[i], vx[i]);
            let dh = h1 - h0; if (dh > Math.PI) dh -= 6.2832; if (dh < -Math.PI) dh += 6.2832;
            bank[i] += (Math.max(-0.7, Math.min(0.7, dh * 5)) - bank[i]) * 0.25;
            const fadeIn = Math.min(1, (f - born[i] + 1) / 6);
            const fadeOut = mode === 3 ? Math.max(0, 1 - since / 20) : 1;
            P[o] = px[i]; P[o + 1] = py[i]; P[o + 2] = pz[i]; P[o + 3] = h1; P[o + 4] = bank[i]; P[o + 5] = fadeIn * fadeOut;
        }
    }
    return { P, S, N, FR };
}"""

# The drawing: (C, sim, back, fore) -> renderAt(u). Redraws both canvases from the stored flight for time u.
DRAW_JS = r"""function (C, sim, back, fore) {
    const { P, S, N, FR } = sim, [fx, fy, frx, fry] = C.face;
    const mix = (a, b, t) => {
        const ar = a >> 16, ag = (a >> 8) & 255, ab = a & 255, br = b >> 16, bg = (b >> 8) & 255, bb = b & 255;
        return (Math.round(ar + (br - ar) * t) << 16) | (Math.round(ag + (bg - ag) * t) << 8) | Math.round(ab + (bb - ab) * t);
    };
    // three tints of the kit: paper, a pale accent and the accent; each plane's far wing is a shade darker
    const tints = [C.paper, mix(C.paper, C.accent, 0.45), C.accent];
    const shade = tints.map(c => mix(c, 0x191714, 0.28)), dark = tints.map(c => mix(c, 0x191714, 0.38));
    return function renderAt(u) {
        const ff = Math.max(0, Math.min(FR - 1.001, u * 30)), f0 = Math.floor(ff), w = ff - f0;
        back.g.clear(); fore.g.clear();
        for (let i = 0; i < N; i++) {
            const a = (f0 * N + i) * S, b = a + N * S;
            let al = P[a + 5] + (P[b + 5] - P[a + 5]) * w;
            if (al <= 0.01 || P[a + 5] === 0) continue;                // not born at f0: no position to blend from
            const x = P[a] + (P[b] - P[a]) * w, y = P[a + 1] + (P[b + 1] - P[a + 1]) * w, z = P[a + 2] + (P[b + 2] - P[a + 2]) * w;
            let dh = P[b + 3] - P[a + 3]; if (dh > Math.PI) dh -= 6.2832; if (dh < -Math.PI) dh += 6.2832;
            const hd = P[a + 3] + dh * w, bk = P[a + 4] + (P[b + 4] - P[a + 4]) * w;
            const near = z >= 0, g = near ? fore.g : back.g;
            const depth = (z + 430) / 860;                              // 0 far, 1 near
            const sc = 0.62 + depth * 0.9;
            if (near) {                                                 // never on the face
                const qx = (x - fx) / (frx + 34), qy = (y - fy) / (fry + 34), q = qx * qx + qy * qy;
                al *= Math.max(0, Math.min(1, (q - 1) / 0.35));
            } else al *= 0.82 + 0.18 * depth / 0.5;                      // far ones sit back a little
            if (al <= 0.01) continue;
            const t = i % 3, c = Math.cos(hd), s = Math.sin(hd), L = C.size * sc;
            if (C.shape === 1) {                                        // spark: a short streak and a bright head
                g.moveTo(x - c * L * 1.6, y - s * L * 1.6).lineTo(x, y).stroke({ color: tints[t], width: Math.max(1.5, L * 0.16), alpha: al * 0.55, cap: "round" });
                g.circle(x, y, L * 0.2).fill({ color: tints[t], alpha: al });
                continue;
            }
            if (C.shape === 2) {                                        // bird, seen from above: forked tail, body, head, beak, two flapping wings
                const R = (lx, ly) => [x + (lx * c - ly * s) * L, y + (lx * s + ly * c) * L];
                const P2 = pts => { const o = []; for (const [lx, ly] of pts) { const q = R(lx, ly); o.push(q[0], q[1]); } return o; };
                const fl = Math.sin(u * 6.2832 * (3.1 + (i % 5) * 0.22) + i * 1.7);   // wingbeat, its own pace per bird
                const span = 0.7 + 0.3 * fl, sw = 0.16 * (1 - fl);                      // wings shorten and sweep back on the upstroke
                const body = dark[t], wing = tints[t], prim = shade[t];
                g.poly(P2([[-0.2, -0.06], [-0.64, -0.2], [-0.5, 0], [-0.64, 0.2], [-0.2, 0.06]])).fill({ color: prim, alpha: al });
                for (const sd of [-1, 1]) {                             // long pointed wings, swept back: coverts, then primaries
                    const k = span * (1 - sd * bk * 0.5);
                    const wrist = [0.3 - sw * 0.3, sd * 0.46 * k], tip = [-0.34 - sw, sd * 1.12 * k], tr = [-0.14 - sw * 0.5, sd * 0.5 * k];
                    g.poly(P2([[0.22, sd * 0.08], wrist, tr, [-0.16, sd * 0.08]])).fill({ color: wing, alpha: al });
                    g.poly(P2([wrist, [0.1 - sw * 0.7, sd * 0.86 * k], tip, [-0.3 - sw * 0.8, sd * 0.8 * k], tr])).fill({ color: prim, alpha: al });
                    if (L > 30) {                                       // near birds show the wing bar
                        const a0 = R(wrist[0] - 0.05, wrist[1]), a1 = R(tr[0] + 0.03, tr[1]);
                        g.moveTo(a0[0], a0[1]).lineTo(a1[0], a1[1]).stroke({ color: C.paper, width: Math.max(1, L * 0.03), alpha: al * 0.6 });
                    }
                }
                g.poly(P2([[0.36, 0], [0.26, -0.13], [0.02, -0.16], [-0.2, -0.1], [-0.32, 0], [-0.2, 0.1], [0.02, 0.16], [0.26, 0.13]])).fill({ color: body, alpha: al });
                const hq = R(0.36, 0);
                g.circle(hq[0], hq[1], L * 0.125).fill({ color: body, alpha: al });
                g.poly(P2([[0.46, -0.04], [0.6, 0], [0.46, 0.04]])).fill({ color: 0x191714, alpha: al });
                continue;
            }
            // paper plane: nose, two wings (a banking plane shows more of one), a centre fold
            const W = L * 0.42, wl = W * (1 + bk), wr = W * (1 - bk);
            const nx = x + c * L * 0.6, ny = y + s * L * 0.6, tx = x - c * L * 0.4, ty = y - s * L * 0.4;
            const kx = x - c * L * 0.22, ky = y - s * L * 0.22;
            g.poly([nx, ny, tx + s * wl, ty - c * wl, kx, ky]).fill({ color: tints[t], alpha: al });
            g.poly([nx, ny, tx - s * wr, ty + c * wr, kx, ky]).fill({ color: shade[t], alpha: al });
        }
        back.app.render(); fore.app.render();
    };
}"""
