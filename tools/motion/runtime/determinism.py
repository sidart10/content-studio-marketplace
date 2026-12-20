#!/usr/bin/env python3
"""Determinism for every motion path: a code lint and the seek-order proof. Free, local.

    python3 tools/motion/runtime/determinism.py lint BUILD/index.html [--profile strict|composed]
    python3 tools/motion/runtime/determinism.py seek BUILD_DIR [--json OUT]
    python3 tools/motion/runtime/determinism.py --self-test
    from tools.motion.runtime.determinism import lint, seek_check

Every frame must be a pure function of time, so a seek to any t gives the same picture in the preview, the render and
across render workers (craft-canon §9; the @N01ennn study's "a frame is a function of its number"). Until 2026-10-22
only make-motion-graphics checked this (mmg.py DET_LINT and the probe's seek-order fingerprint); editorial Shorts,
talking-head effects and sketchnote pages had no check at all. This module is the one home for both:

- `lint(html, profile)` reads the code. `strict` (make-motion-graphics builds) fails every listed pattern. `composed`
  (compose-editorial-short, sketchnote pages) reports two patterns those builders use on purpose as info instead:
  relative "+=" / "-=" tween values (the editorial lift-outs, build_composition.py) and a seeded Math.random override
  (th_effects/pixi_fx.py swaps in a seeded generator while Pixi builds, then restores it). The lint reads code; it
  cannot tell whether those two actually leak state.
- `seek_check(build_dir)` is the proof: probe.py seeks the same five moments forward, backward and interleaved and
  fingerprints every element and canvas; any difference blocks as `nondeterministic-seek`. It needs Chrome; without
  it the result says `ran: false`, never a pass.

Findings carry a fix line, so the agent that reads them knows the repair.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root


import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

# (pattern, name, fix). Moved from mmg.py DET_LINT on 2026-10-22; mmg.py's det_lint wraps lint(profile="strict").
LINT = [
    (r"Math\.random", "Math.random", "use a seeded generator (mulberry32 from a fixed seed) or a value derived from t"),
    (r"\bnew Date\b|\bDate\.now\b", "Date", "derive every value from the timeline time, never the clock"),
    (r"performance\.now", "performance.now", "derive every value from the timeline time, never the clock"),
    (r"\bsetTimeout\s*\(", "setTimeout", "put the change on the timeline (tl.set or a tween at its time)"),
    (r"\bsetInterval\s*\(", "setInterval", "put the change on the timeline (a tween with repeat)"),
    (r"requestAnimationFrame", "requestAnimationFrame", "drive it from the timeline's onUpdate with the tween's time"),
    (r"@keyframes", "CSS @keyframes", "replace the CSS animation with a GSAP tween on the paused timeline"),
    (r"(?<![-\w])animation(?:-name)?\s*:", "CSS animation", "replace the CSS animation with a GSAP tween"),
    (r"(?<![-\w])transition\s*:", "CSS transition", "remove the CSS transition; tween the property on the timeline"),
    (r"\btl\.call\s*\(", "tl.call (use tl.set for state)", "tl.call does not run on a backward seek: use tl.set"),
    (r"fonts\.googleapis|fonts\.gstatic", "remote font", "copy the font into build/assets (lib/motion/versions.py)"),
    (r"""(?:src|href)\s*=\s*["']https?://|url\(\s*["']?https?://|fetch\s*\(""", "network request",
     "copy the file into build/assets; nothing loads from the network at render"),
    # a relative tween value reads its start on first render, so frames depend on seek order (the route_map final
    # hold, 2026-10-18); a "+=" position argument after the vars is fine and is not matched here
    (r"""[\w"']\s*:\s*["'][+-]=""", 'relative "+=" / "-=" tween value',
     "write the absolute end value (or fromTo with both ends) so the start never depends on seek order"),
]
RELATIVE = 'relative "+=" / "-=" tween value'
# th_effects/pixi_fx.py: `const saved = Math.random; Math.random = r; ... Math.random = saved;` around a seeded r
SEEDED_RANDOM = re.compile(r"const\s+(\w+)\s*=\s*Math\.random\s*;\s*Math\.random\s*=\s*\w+\s*;.*?Math\.random\s*=\s*\1",
                           re.S)
PROFILES = ("strict", "composed")
SEEK_CHECKS = {"nondeterministic-seek": "block", "page-error": "block", "asset-missing": "block",
               "fonts-unloaded": "review"}
SEEK_FIX = {
    "nondeterministic-seek": "make every frame a pure function of time: no onUpdate that adds up, no counter or "
                             "state kept between seeks, absolute tween values",
    "page-error": "fix the script error the page threw; a throwing page renders whatever state it stopped in",
    "asset-missing": "copy the file into the build or fix its relative path; nothing may load from outside it",
    "fonts-unloaded": "embed the font in build/assets with @font-face; a fallback font changes every text box",
}


def lint(html_text: str, profile: str = "strict") -> list[dict]:
    """[{name, severity, fix}] for the non-deterministic patterns in a build's index.html."""
    if profile not in PROFILES:
        raise ValueError(f"profile must be one of {PROFILES}")
    seeded = bool(SEEDED_RANDOM.search(html_text))
    out = []
    for pat, name, fix in LINT:
        if not re.search(pat, html_text):
            continue
        sev = "block"
        if profile == "composed" and name == RELATIVE:
            sev = "info"
        if profile == "composed" and name == "Math.random" and seeded:
            stripped = SEEDED_RANDOM.sub("", html_text)
            sev = "block" if re.search(pat, stripped) else "info"
        out.append({"name": name, "severity": sev, "fix": fix})
    return out


def lint_names(html_text: str, profile: str = "strict") -> list[str]:
    """The blocking pattern names only (mmg.py's det_lint shape)."""
    return [f["name"] for f in lint(html_text, profile) if f["severity"] == "block"]


def seek_check(build_dir, out=None, step: float = 2.0) -> dict:
    """Run the probe's seek-order fingerprint on a built page (window.__timelines.main). Keeps only the determinism
    and page-health flags; layout flags belong to each path's own checker."""
    from tools.motion.runtime import probe as P
    build_dir = Path(build_dir)
    try:
        P.chromes()
        P.node_path()
    except P.ProbeError as e:
        return {"ran": False, "passed": None, "why": str(e), "flags": []}
    try:
        rep = P.probe(build_dir, step=step)
    except P.ProbeError as e:  # no window.__timelines.main, or the page never loads: not run, never a pass
        why = str(e)
        if "Waiting failed" in why or "__timelines" in why:
            why = "the page has no window.__timelines.main (or it never registered), so it could not be seeked"
        return {"ran": False, "passed": None, "why": why[:300], "flags": []}
    flags = []
    for f in rep.get("flags") or []:
        if f["check"] in SEEK_CHECKS:
            flags.append({**f, "severity": SEEK_CHECKS[f["check"]], "fix": f.get("fix") or SEEK_FIX[f["check"]]})
    ran = bool((rep.get("determinism") or {}).get("ran"))
    res = {"ran": ran, "passed": ran and not any(f["severity"] == "block" for f in flags),
           "orders": (rep.get("determinism") or {}).get("orders"), "flags": flags}
    if not ran:
        res["why"] = "the page has no window.__timelines.main, so the probe could not seek it"
    if out:
        Path(out).write_text(json.dumps(res, indent=1) + "\n")
    return res


# ---------------------------------------------------------------- self-test
def self_test() -> int:
    results = []

    def ok(name, cond, info=""):
        results.append((name, bool(cond), info))

    rel = 'tl.to("#a", { y: "-=480", duration: 1 }, 0);'
    seeded = ("const r = mulberry32(7); const saved = Math.random; Math.random = r; app.build(); "
              "Math.random = saved;")
    ok("strict blocks a relative tween", lint_names(rel) == [RELATIVE])
    ok("composed keeps a relative tween as info", lint(rel, "composed")[0]["severity"] == "info")
    ok("strict blocks Math.random even when seeded", "Math.random" in lint_names(seeded))
    ok("composed allows the seeded override", not lint_names(seeded, "composed"))
    ok("composed still blocks a bare Math.random beside it",
       "Math.random" in lint_names(seeded + " x = Math.random();", "composed"))
    ok("composed still blocks timers and CSS animation",
       set(lint_names("setTimeout(f, 3); .a { transition: all 1s }", "composed")) == {"setTimeout", "CSS transition"})
    ok("a position argument is not a relative value", not lint_names('tl.to("#a", { y: 10 }, "+=0.5");'))
    ok("every finding has a fix", all(f["fix"] for f in lint(rel + seeded + "setInterval(f)")))

    # the proof, on two tiny builds (skipped without Chrome)
    from tools.motion.runtime import probe as P
    try:
        P.chromes()
        P.node_path()
        chrome = True
    except P.ProbeError:
        chrome = False
    if chrome:
        from tools.motion.runtime.project import make
        with tempfile.TemporaryDirectory(prefix="motion-det-") as td:
            body = '<div id="a" style="position:absolute;left:100px;top:100px;width:80px;height:80px;background:#222"></div>' \
                   '<div id="n" style="position:absolute;left:400px;top:100px;font:600 40px Inter">0</div>'
            clean = 'tl.to("#a", { x: 600, duration: 2, ease: "sine.inOut" }, 0);'
            dirty = clean + ' let k = 0; tl.to({}, { duration: 2, onUpdate: () => { ' \
                            'document.querySelector("#n").textContent = ++k; } }, 0);'
            for name, script in (("clean", clean), ("dirty", dirty)):
                make(Path(td) / name, body, script, 2.0)
            c, d = seek_check(Path(td) / "clean"), seek_check(Path(td) / "dirty")
            ok("seek_check passes a pure build", c["ran"] and c["passed"], c)
            ok("seek_check blocks state carried between seeks",
               d["ran"] and not d["passed"] and any(f["check"] == "nondeterministic-seek" for f in d["flags"]), d)
    bad = [(n, i) for n, c, i in results if not c]
    print(json.dumps({"self_test": "pass" if not bad else "fail", "checks": len(results), "chrome": chrome,
                      "failed": [n for n, _ in bad], **({"detail": {n: i for n, i in bad}} if bad else {})},
                     indent=1, default=str))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    li = sub.add_parser("lint", help="lint a build's index.html")
    li.add_argument("html", type=Path)
    li.add_argument("--profile", choices=PROFILES, default="strict")
    se = sub.add_parser("seek", help="the seek-order proof on a build folder")
    se.add_argument("build", type=Path)
    se.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.cmd == "lint":
        found = lint(a.html.read_text(), a.profile)
        print(json.dumps(found, indent=1))
        return 1 if any(f["severity"] == "block" for f in found) else 0
    if a.cmd == "seek":
        res = seek_check(a.build, a.json)
        print(json.dumps(res, indent=1))
        return 0 if res["passed"] else 1
    ap.error("lint, seek or --self-test")


if __name__ == "__main__":
    sys.exit(main())
