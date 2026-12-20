"""Synced compare page: a source clip and our rebuild (or a before and an after) played together, frame by frame.

    build_compare(a, b, out_dir, fps=30, offset=0.0, labels=("Source", "Ours"), title=None) -> compare.html
    python3 tools/motion/runtime/compare.py <a.mp4|mov> <b.mp4|mov> --out <dir> [--fps 30] [--offset 0.0]
        [--labels "Before,After"] [--title "..."]
    python3 tools/motion/runtime/compare.py --self-test

Both clips are transcoded to H.264 proxies beside the page (ProRes and alpha renders don't play in a browser; alpha is
flattened over black), then one page plays them side by side, kept in sync on clip A's clock. Clip B can start later or
earlier (`offset`, seconds of B at A's 0 s). Arrow keys step one frame, space plays and pauses, the scrubber seeks,
"Overlay" lays B over A at half opacity and "Difference" shows only what differs. The page is built on the one review
page kit (references/review-pages, tools.review.review_page).

Idea and sync logic adapted from lovisdotio/motion2code templates/compare.html (MIT, commit 0f00328); see
studio-plugin/THIRD_PARTY_NOTICES.md. Output goes wherever the caller says; mmg.py puts it under the spec's renders/,
which git ignores, so footage frames stay local.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root


import argparse
import html
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def _probe(path: Path) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    return int(s["width"]), int(s["height"])


def proxy(src: Path, dest: Path, max_h: int = 1080) -> Path:
    """H.264 proxy that any browser plays: alpha flattened over black, even dimensions, at most max_h tall."""
    w, h = _probe(src)
    scale = min(1.0, max_h / h)
    W, H = int(w * scale) // 2 * 2, int(h * scale) // 2 * 2
    vf = (f"color=c=black:s={W}x{H}[bg];[0:v]scale={W}:{H}:flags=lanczos,format=rgba[fg];"
          "[bg][fg]overlay=shortest=1:format=auto,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-filter_complex", vf, "-map", "[v]", "-an",
                    "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-movflags", "+faststart", str(dest)], check=True)
    return dest


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<style>/* @kit */
.stage {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; position: relative }}
.stage figure {{ margin: 0; display: grid; gap: 6px; justify-items: center }}
.stage video {{ max-width: 100%; max-height: 68vh; width: auto; height: auto; background: var(--screen); border: 1px solid var(--line) }}
.stage.overlay {{ grid-template-columns: 1fr }}
.stage.overlay figure.b {{ position: absolute; inset: 0; pointer-events: none }}
.stage.overlay figure.b video {{ opacity: .5 }}
.stage.overlay.diff figure.b video {{ opacity: 1; mix-blend-mode: difference }}
.stage.overlay figure.b figcaption {{ visibility: hidden }}
.track {{ height: 10px; background: var(--field); border: 1px solid var(--line); cursor: pointer; position: relative }}
.track .fill {{ position: absolute; inset: 0 auto 0 0; width: 0; background: var(--accent) }}
.toolbar label {{ display: flex; gap: 8px; align-items: center }}
.toolbar input {{ width: 80px }}
</style></head><body><main class="page">
<header class="kit-head"><p class="eyebrow">Compare</p><h1>{title}</h1>
<p class="meta">{fps} fps. Arrow keys step one frame, space plays and pauses. B is offset {offset:+.3f} s.</p></header>
<section class="card stack">
<div class="stage" id="stage">
<figure class="a"><video id="va" src="{a}" muted playsinline preload="auto"></video><figcaption class="caps">{la}</figcaption></figure>
<figure class="b"><video id="vb" src="{b}" muted playsinline preload="auto"></video><figcaption class="caps">{lb}</figcaption></figure>
</div>
<div class="track" id="track"><div class="fill" id="fill"></div></div>
<div class="toolbar">
<button id="play" type="button">Play</button><button id="prev" type="button">&larr; Frame</button>
<button id="next" type="button">Frame &rarr;</button>
<button id="overlay" type="button" aria-pressed="false">Overlay</button>
<button id="diff" type="button" aria-pressed="false">Difference</button>
<label class="caps">B offset s <input id="offset" type="number" step="0.0333" value="{offset}"></label>
<span class="count" id="time">0.000 s · frame 0</span>
</div></section></main>
<script>
const FPS = {fps};
const va = document.getElementById('va'), vb = document.getElementById('vb'), stage = document.getElementById('stage');
const fill = document.getElementById('fill'), time = document.getElementById('time'), off = document.getElementById('offset');
const offset = () => parseFloat(off.value) || 0;
const dur = () => Math.min(va.duration || 0, Math.max(0, (vb.duration || 0) - offset())) || va.duration || 0;
function sync(force) {{
  const want = Math.max(0, va.currentTime + offset());
  if (force || Math.abs(vb.currentTime - want) > 0.5 / FPS) vb.currentTime = want;
}}
function tick() {{
  const d = dur(), t = va.currentTime;
  if (d && t >= d && !va.paused) {{ va.pause(); vb.pause(); }}
  if (!va.paused) sync(false);
  if (d) fill.style.width = (Math.min(t, d) / d * 100) + '%';
  time.textContent = t.toFixed(3) + ' s · frame ' + Math.round(t * FPS);
  requestAnimationFrame(tick);
}}
requestAnimationFrame(tick);
function seek(t) {{ va.pause(); vb.pause(); va.currentTime = Math.max(0, Math.min(dur(), t)); sync(true); }}
const step = n => seek(Math.round(va.currentTime * FPS + n) / FPS);
function toggle() {{ if (va.paused) {{ sync(true); va.play(); vb.play(); }} else {{ va.pause(); vb.pause(); sync(true); }} }}
document.getElementById('play').onclick = toggle;
document.getElementById('prev').onclick = () => step(-1);
document.getElementById('next').onclick = () => step(1);
document.getElementById('overlay').onclick = e => {{
  const on = stage.classList.toggle('overlay'); e.currentTarget.setAttribute('aria-pressed', on);
  if (!on) {{ stage.classList.remove('diff'); document.getElementById('diff').setAttribute('aria-pressed', false); }}
}};
document.getElementById('diff').onclick = e => {{
  stage.classList.add('overlay'); document.getElementById('overlay').setAttribute('aria-pressed', true);
  const on = stage.classList.toggle('diff'); e.currentTarget.setAttribute('aria-pressed', on);
}};
off.onchange = () => sync(true);
document.getElementById('track').onclick = e => {{
  const r = e.currentTarget.getBoundingClientRect(); seek((e.clientX - r.left) / r.width * dur());
}};
addEventListener('keydown', e => {{
  if (e.target === off) return;
  if (e.key === 'ArrowLeft') step(-1);
  if (e.key === 'ArrowRight') step(1);
  if (e.key === ' ') {{ e.preventDefault(); toggle(); }}
}});
// a plain file server (python -m http.server) answers without Range requests and the browser then cannot seek:
// load each clip whole as a blob so frame stepping works anywhere
for (const v of [va, vb]) {{
  fetch(v.getAttribute('src')).then(r => r.ok ? r.blob() : Promise.reject()).then(b => {{
    const t = v.currentTime; v.src = URL.createObjectURL(b); v.currentTime = t;
  }}).catch(() => {{}});
}}
</script></body></html>
"""


def build_compare(a, b, out_dir, fps: int = 30, offset: float = 0.0, labels=("Source", "Ours"), title=None) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pa, pb = proxy(Path(a), out_dir / "a.mp4"), proxy(Path(b), out_dir / "b.mp4")
    title = title or f"{Path(a).name} vs {Path(b).name}"
    page = PAGE.format(title=html.escape(title), fps=int(fps), offset=float(offset), a=pa.name, b=pb.name,
                       la=html.escape(labels[0]), lb=html.escape(labels[1]))
    src = out_dir / "compare.src.html"
    src.write_text(page, encoding="utf-8")
    plugin = plugin_root()
    if str(plugin.parent) not in sys.path:
        sys.path.insert(0, str(plugin.parent))
    from tools.review.review_page import build, problems
    bad = problems(page)
    if bad:
        raise SystemExit(f"compare.py: page fails the review-page kit check: {'; '.join(bad)}")
    return build(src, out_dir / "compare.html")


def self_test() -> int:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print(json.dumps({"self_test": "skip", "why": "ffmpeg missing"}))
        return 0
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        a, b = t / "a.mov", t / "b.mov"
        # an alpha ProRes clip like our renders, and a plain one
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=1:r=30",
                        "-vf", "format=yuva444p10le", "-c:v", "prores_ks", "-profile:v", "4444", str(a)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:d=1:r=30",
                        "-c:v", "prores_ks", str(b)], check=True)
        page = build_compare(a, b, t / "out", fps=30, offset=0.1, labels=("Before", "After"), title="self-test")
        text = page.read_text()
        from tools.review.review_page import problems
        src = (t / "out" / "compare.src.html").read_text()
        results.append(("page passes the kit check", problems(src) == []))
        results.append(("both proxies linked", 'src="a.mp4"' in text and 'src="b.mp4"' in text))
        results.append(("kit inlined", "/* @kit */" not in text and "--accent" in text))
        for name in ("a.mp4", "b.mp4"):
            out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                  "stream=codec_name,pix_fmt", "-of", "csv=p=0", str(t / "out" / name)],
                                 capture_output=True, text=True).stdout.strip()
            results.append((f"{name} is browser-playable h264 yuv420p", out == "h264,yuv420p"))
    bad = [n for n, ok in results if not ok]
    print(json.dumps({"self_test": "pass" if not bad else "fail", "checks": len(results), "failed": bad}, indent=1))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("a", nargs="?")
    ap.add_argument("b", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--offset", type=float, default=0.0)
    ap.add_argument("--labels", default="Source,Ours")
    ap.add_argument("--title")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not (a.a and a.b and a.out):
        ap.error("give clip A, clip B and --out")
    labels = tuple((a.labels.split(",") + ["", ""])[:2])
    page = build_compare(a.a, a.b, a.out, fps=a.fps, offset=a.offset, labels=labels, title=a.title)
    print(json.dumps({"page": str(page)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
