#!/usr/bin/env python3
"""Step a built composition frame by frame and fail on motion that snaps instead of moving (free, local).

    check_motion.py <scenes.json> --build <build> [--fps 30] [--from S] [--to S] [--json out.json]

Stills and the layout check (check_layout.py, every 0.2 s) cannot see a jump that happens between two frames, and
that is exactly what Sid kept seeing at full speed: icons that leap a whole slot when one is deleted (jiggle-delete,
sampler v03 N011 "there are glitches here"), the take punching in under a word that sits behind the head (N008 "the
masking glitch"), the take snapping out of an app window (v01 N002 "my photo is not aligned"). Two rules, measured in
headless Chrome by seeking the GSAP timeline to every frame:

  jolt        a visible, on-screen effect element (inside a scene's behind or front layer, opacity at least 0.6)
              that was at rest (under 2 px the frame before) moves more than --jump px in one frame, and that first
              frame is its fastest (the next one is no bigger). Covers a one-frame leap and a move that starts at
              full speed (an expo.out or a linear move from rest); an ease-in whip that accelerates passes: jiggle-delete's icons slid
              34 px in their first frame when a neighbour was deleted, which reads as a glitch at full speed. Things
              already in view should ease in and out (sine.inOut, power2.inOut); expo.out is for entrances that fade in.
  take-jump   the take (#<sid>-base) changes scale or position in one frame while an effect element is visible: a
              hard punch-in or snap under a graphic, so the graphic and the presenter stop lining up. Skipped while an
              opaque full-frame effect marked data-covers-frame hides the take.

Elements appearing or disappearing are not snaps (an opacity change is fine). Writes <build>/motion-check.json; exit 1
on any finding. Run after check_layout.py, before render.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import glob
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.editing.editorial.check_layout import CHROME  # noqa: E402  desktop Chrome, else hyperframes' headless shell
# the repair each finding asks for, written for the agent that reads motion-check.json (2026-10-22)
RULE_FIX = {
    "jolt": "the element starts at full speed from rest: ease it in (sine.inOut or power2.inOut) or, for an entrance, "
            "fade it in while it moves (expo.out only on entrances that fade)",
    "take-jump": "the take punches in or snaps under a graphic: tween its scale and position over at least 0.3 s, or "
                 "cover the change with an opaque full-frame effect marked data-covers-frame",
}

JS = r"""
const puppeteer = require('puppeteer-core');
const cfg = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
(async () => {
  const browser = await puppeteer.launch({ executablePath: cfg.chrome, headless: 'new', args: ['--allow-file-access-from-files', '--hide-scrollbars'] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  await page.goto('file://' + cfg.index, { waitUntil: 'load' });
  await page.waitForFunction(() => !!(window.__timelines && window.__timelines.main), { timeout: 30000, polling: 200 });
  const out = [];
  for (const t of cfg.times) {
    out.push(await page.evaluate((t) => {
      window.__timelines.main.seek(t, false);
      const op = (el) => { let o = 1; for (let e = el; e && e !== document.body; e = e.parentElement) {
        const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return 0; o *= +cs.opacity; } return o; };
      const els = {};
      document.querySelectorAll('[id$="-bh"] [id], [id$="-fr"] [id]').forEach((el) => {
        const r = el.getBoundingClientRect();
        if (r.width < 4 || r.height < 4) return;
        if (r.right <= 0 || r.bottom <= 0 || r.left >= 1080 || r.top >= 1920) return;  // off-screen moves are unseen
        const o = op(el);
        if (o < 0.6) return;
        els[el.id] = [Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2), Math.round(r.width), Math.round(r.height)];
      });
      // an opaque full-frame effect (data-covers-frame: reel-feed's screen, title-card) hides the take under it
      let covered = false;
      document.querySelectorAll('[data-covers-frame]').forEach((el) => {
        const r = el.getBoundingClientRect();
        if (op(el) >= 0.95 && r.left <= 0 && r.top <= 0 && r.right >= 1080 && r.bottom >= 1920) covered = true;
      });
      const takes = {};
      document.querySelectorAll('[id$="-base"]').forEach((el) => { takes[el.id] = getComputedStyle(el).transform; });
      return { t, els, takes, covered };
    }, t));
  }
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""


def puppeteer_dir():
    hits = sorted(glob.glob(os.path.expanduser("~/.npm/_npx/*/node_modules/puppeteer-core")), key=os.path.getmtime)
    if not hits:
        sys.exit("puppeteer-core not found in the npx cache; run `npx --yes hyperframes@0.8.124 check` once to install it")
    return str(Path(hits[-1]).parent)


def matrix(tr):
    if not tr or tr == "none":
        return (1.0, 0.0, 0.0)
    v = [float(x) for x in tr[tr.index("(") + 1:-1].split(",")]
    return (round(v[0], 4), round(v[4], 1), round(v[5], 1))  # scale x, translate x, translate y


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenes", type=Path)
    ap.add_argument("--build", type=Path, required=True)
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--from", dest="t0", type=float, default=0.0)
    ap.add_argument("--to", dest="t1", type=float)
    ap.add_argument("--jump", type=float, default=20.0)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    cfg = json.loads(a.scenes.read_text())
    t1 = a.t1 if a.t1 is not None else float(cfg["total_s"])
    times = [round(a.t0 + i / a.fps, 4) for i in range(int((t1 - a.t0) * a.fps))]
    build = a.build.resolve()
    with tempfile.TemporaryDirectory() as td:
        js, conf = Path(td) / "probe.js", Path(td) / "cfg.json"
        js.write_text(JS)
        conf.write_text(json.dumps({"chrome": CHROME, "index": str(build / "index.html"), "times": times}))
        r = subprocess.run(["node", str(js), str(conf)], capture_output=True, text=True, env={**os.environ, "NODE_PATH": puppeteer_dir()})
    if r.returncode:
        sys.exit(f"browser probe failed: {r.stderr[-800:]}")
    fr = json.loads(r.stdout)
    findings = []
    for k in range(1, len(fr) - 2):
        a0, a1, a2, a3 = fr[k - 1], fr[k], fr[k + 1], fr[k + 2]
        for eid, p1 in a1["els"].items():
            if eid not in a0["els"] or eid not in a2["els"] or eid not in a3["els"]:
                continue
            p0, p2, p3 = a0["els"][eid], a2["els"][eid], a3["els"][eid]
            jump = max(abs(p2[0] - p1[0]), abs(p2[1] - p1[1]))
            before = max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1]))
            after = max(abs(p3[0] - p2[0]), abs(p3[1] - p2[1]))
            grew = abs(p2[2] - p1[2]) > 4 or abs(p2[3] - p1[3]) > 4  # a bar filling or a card scaling is not a move
            # a jolt starts at full speed: the first moving frame is the fastest (a leap, an out-ease or a linear move
            # from rest). A long ease-in whip (reel-feed's 1920 px flick) moves over 20 px in its first frame too, but
            # it accelerates, so the next frame is bigger
            if jump > a.jump and before < 2 and not grew and after <= jump:
                findings.append({"rule": "jolt", "t": a2["t"], "element": eid, "jump_px": jump, "fix": RULE_FIX["jolt"]})
        if a1["els"] and not (a1.get("covered") or a2.get("covered")):
            for sid, tr in a2["takes"].items():
                m1, m2 = matrix(a1["takes"].get(sid)), matrix(tr)
                m0, m3 = matrix(a0["takes"].get(sid)), matrix(a3["takes"].get(sid))
                d = abs(m2[0] - m1[0]) > 0.02 or abs(m2[1] - m1[1]) > 20 or abs(m2[2] - m1[2]) > 20
                still = m0 == m1 and m2 == m3
                if d and still:
                    findings.append({"rule": "take-jump", "t": a2["t"], "element": sid, "from": m1, "to": m2,
                                     "graphics_on_screen": len(a1["els"]), "fix": RULE_FIX["take-jump"]})
    rep = {"frames": len(fr), "fps": a.fps, "findings": findings}
    (build / "motion-check.json").write_text(json.dumps(rep, indent=1))
    if a.json:
        a.json.write_text(json.dumps(rep, indent=1))
    for f in findings:
        print(f"{f['rule']:10} {f['t']:7.2f}s  {f['element']}  " + (f"{f['jump_px']} px in its first frame of motion" if f["rule"] == "jolt" else f"{f['from']} -> {f['to']}")
              + f"\n           fix: {f['fix']}")
    print(f"{'FAIL' if findings else 'PASS'}: {len(fr)} frames, {len(findings)} motion finding(s) -> {build / 'motion-check.json'}")
    sys.exit(1 if findings else 0)


if __name__ == "__main__":
    main()
