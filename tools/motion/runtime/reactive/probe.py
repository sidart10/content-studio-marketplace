"""Does a reactive effect answer its signal? Reruns each reactor's flight from a built page outside the browser.

The answer test: for every 1 s window in which the reactor should be answering live (its PRESENT_JS true on at
least half the frames), rerun the flight with the signal muted in that window (MUTE_JS) and measure how far the
elements end up from where they really were at the window's end (mean px over elements alive in both runs). The
effect passes when the median window moves them at least MIN_PX. Then the reactor's own PROBE_JS checks, if any.

Why: Sid's first real swarm (2026-11-11) passed every layout, motion and determinism check, yet his hands moved the
flock 1-2 px; he saw it at once ("nothing is happening to the birds"). This test measures exactly that.
"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

from . import REACTORS

MIN_PX = 25
MARK_RE = re.compile(r"/\*reactive:([\w-]+):([\w-]+)\*/ const C = (\{.*?\});\n", re.S)


def effects_in(index_html):
    """[(reactor name, eid, C)] for every reactor placed on the page."""
    return [(m.group(1), m.group(2), json.loads(m.group(3))) for m in MARK_RE.finditer(Path(index_html).read_text())]


def run(reactor, C, min_px=MIN_PX):
    """One reactor's report: {"answer": {...}, "checks": {...}, "pass": bool}."""
    js = f"""
const SIM = {reactor.SIM_JS};
const PRESENT = {reactor.PRESENT_JS};
const MUTE = {reactor.MUTE_JS};
const PROBE = {getattr(reactor, "PROBE_JS", "null")};
const C = {json.dumps(C)};
const real = SIM(C), {{ P, S, N, FR }} = real;
const windows = [];
for (let f0 = 0; f0 + 30 <= FR - 1; f0 += 30) {{
    let on = 0; for (let f = f0; f < f0 + 30; f++) if (PRESENT(C, f)) on++;
    if (on < 15) continue;
    const D = MUTE(C, f0, f0 + 30); D.frames = f0 + 31;
    const m = SIM(D), f = f0 + 30;
    let sum = 0, k = 0;
    for (let i = 0; i < N; i++) {{
        const a = (f * N + i) * S, b = (f * N + i) * m.S;
        if (P[a + S - 1] === 0 || m.P[b + m.S - 1] === 0) continue;
        sum += Math.hypot(P[a] - m.P[b], P[a + 1] - m.P[b + 1]); k++;
    }}
    windows.push([+(f0 / 30).toFixed(1), k ? Math.round(sum / k) : 0]);
}}
const checks = PROBE ? PROBE(C, real) : {{}};
console.log(JSON.stringify({{ windows, checks }}));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as fh:
        fh.write(js)
    r = subprocess.run(["node", fh.name], capture_output=True, text=True)
    Path(fh.name).unlink(missing_ok=True)
    if r.returncode:
        raise RuntimeError(f"{reactor.NAME} probe failed in node: {r.stderr[-600:]}")
    d = json.loads(r.stdout)
    moved = sorted(w[1] for w in d["windows"])
    med = moved[len(moved) // 2] if moved else None
    answer = {"windows": d["windows"], "median_px": med, "min_px": min_px,
              "pass": med is not None and med >= min_px,
              "note": ("no window where it should answer the signal: nothing to measure (is the signal tracked?)"
                       if med is None else f"muting the signal for 1 s moves it {med} px (median), needs {min_px}")}
    ok = answer["pass"] and all(c.get("pass", True) for c in d["checks"].values())
    return {"answer": answer, "checks": d["checks"], "pass": ok}


def probe_page(index_html, min_px=MIN_PX):
    found = effects_in(index_html)
    out = {"page": str(index_html), "effects": []}
    for name, eid, C in found:
        rep = run(REACTORS[name], C, min_px)
        out["effects"].append({"reactor": name, "eid": eid, **rep})
    out["pass"] = bool(found) and all(e["pass"] for e in out["effects"])
    if not found:
        out["note"] = "no reactive effect on this page (no /*reactive:...*/ marker)"
    return out
