#!/usr/bin/env python3
"""Run every talking-head effect kind through the full check chain and report which pass (the effects library's eval).

    effects_eval.py [--kinds k1,k2] [--starts 0,19] [--out <dir>] [--jobs 1]

For each kind and each slice of the test take (--starts: 0 = normal headroom, 19 = a lean-in where the head fills the
frame), effect_preview.py builds the kind's EXAMPLE with --check and no render: the take check (stray frames, sync),
`hyperframes check` (incl. contrast), the layout check and the motion check (jolts, a take jumping under a graphic).
Writes <out>/effects-eval.json and effects-eval.md: one row per kind with pass or the first problems. A kind is only
as good as its worst slice. Stills and checks are the floor, not the bar: a kind that passes here still needs a full
speed watch (Sid found every sampler glitch at full speed).
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout


import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tools.editing.editorial.th_effects as th_effects  # noqa: E402

def _root() -> Path:
    return engine_root()


def _test_dir() -> Path:
    return resolve_layout().banks_dir / "research/talking-head-test"


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    if name == "TEST":
        return _test_dir()
    raise AttributeError(name)


def problems(log):
    out = []
    for ln in log.splitlines():
        s = ln.strip()
        if s.startswith("✗") or s.startswith("jolt") or s.startswith("take-jump") or "not clean" in s or s.startswith("FAIL"):
            out.append(s[:220])
    return out[:8]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kinds")
    ap.add_argument("--starts", default="0,19")
    tdir = _test_dir()
    ap.add_argument("--out", type=Path, default=tdir / "effects-eval")
    a = ap.parse_args()
    kinds = a.kinds.split(",") if a.kinds else list(th_effects.kinds())
    starts = [float(x) for x in a.starts.split(",")]
    a.out.mkdir(parents=True, exist_ok=True)
    # the examples' images (Sid's covers, the long video's thumbnail) come from earlier previews' assets
    shared = {}
    for f in sorted((tdir / "previews").glob("*/build/assets/covers/*")):
        shared.setdefault(f.name, f)
    rows = []
    for k in kinds:
        dst = tdir / "previews" / k / "build/assets/covers"
        dst.mkdir(parents=True, exist_ok=True)
        for name, f in shared.items():
            if not (dst / name).exists():
                (dst / name).write_bytes(f.read_bytes())
        row = {"kind": k, "slices": {}}
        for st in starts:
            r = subprocess.run([sys.executable, str(HERE / "effect_preview.py"), k, "--start", f"{st:g}", "--out-at", "6", "--no-render"],
                               capture_output=True, text=True)
            log = (tdir / "previews" / k / "check.log")
            text = (log.read_text() if log.exists() else "") + r.stdout + r.stderr
            ok = r.returncode == 0
            row["slices"][f"{st:g}"] = {"pass": ok, "problems": [] if ok else problems(text) or [text.strip().splitlines()[-1][:220] if text.strip() else "failed"]}
            print(f"{k:16} start {st:>4g}: {'pass' if ok else 'FAIL'}", flush=True)
        row["pass"] = all(v["pass"] for v in row["slices"].values())
        rows.append(row)
    rep = {"when": datetime.now().isoformat(timespec="seconds"), "kinds": len(rows), "passing": sum(r["pass"] for r in rows), "rows": rows}
    (a.out / "effects-eval.json").write_text(json.dumps(rep, indent=1))
    md = [f"# Effects eval, {rep['when']}", "", f"{rep['passing']} of {rep['kinds']} kinds pass every check at every slice.", "",
          "| Kind | " + " | ".join(f"start {s:g}" for s in starts) + " |", "|---|" + "---|" * len(starts)]
    for r in rows:
        cells = []
        for s in starts:
            v = r["slices"][f"{s:g}"]
            cells.append("pass" if v["pass"] else "FAIL: " + "; ".join(v["problems"])[:300].replace("|", "/"))
        md.append(f"| `{r['kind']}` | " + " | ".join(cells) + " |")
    (a.out / "effects-eval.md").write_text("\n".join(md) + "\n")
    print(f"{rep['passing']} of {rep['kinds']} pass -> {a.out / 'effects-eval.md'}")


if __name__ == "__main__":
    main()
