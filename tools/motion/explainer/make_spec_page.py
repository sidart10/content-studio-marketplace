#!/usr/bin/env python3
"""Build one 16:9 sketchnote page (1920x1080) from a small JSON spec, in the sketchnote v1 grammar, cued to the
page's own narration.

    make_spec_page.py <spec.json> --project <VID dir> [--out DIR] [--render] [--stills 0,mid,end]
                      [--narration-pattern assets/audio/narration/{n:03d}-calm-steady.mp3]
                      [--objects assets/motion/_objects/cut]

spec: {"id", "lines": [narration line numbers], "items": [...], "push": {"word"|"t", "cx", "cy"}, "tail": 0.35}
item types: obj (a cut-out object PNG), lbl (hand lettering, optional "hl" word on the lime highlighter),
note (sticky note), stamp (verdict stamp), count (number that rolls up). Each item: id, x, y, plus rot, fs, z, w (obj),
src (obj), text, hl, color, kind (stamp), to/prefix/suffix/dur (count), punch, sfx, level_db.
Each item appears at frame 0 when it has no "word"/"t"; otherwise it animates in on that spoken word (whisper word
times on the page's own narration; "after" and "offset" refine it) or at "t" seconds. One sound hit per animated item.

Writes <out>/ (default <project>/assets/motion/<id>/): index.html, cues.json, sfx.json, narration.wav, the kit's
page assets and SFX, and the spec's objects; --render then runs build_short_page.py on it.

Promoted 2026-10-26 from VID-2026-10-openai-hf-incident/scripts-build/make_page.py (its horizontal v3 master was built
with it; WC-11), with the project paths made options. Same output for the same inputs. Start a page from a blank
template instead with new_page.py; Shorts pages use new_short_page.py.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from tools.motion.runtime.gsap_resolver import resolve_gsap_script

ROOT = engine_root()
PLUGIN = ROOT / "studio-plugin"
KIT = ROOT / "tools/motion/explainer/assets/sketchnote-9x16-kit"
BUILD = ROOT / "tools/motion/explainer/build_short_page.py"
MODEL = Path.home() / ".local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"
SFX = {"obj": ("whoosh-short.mp3", -11, None), "lbl": ("pen.wav", -12, 0.4), "note": ("pop.mp3", -10, 0.2),
       "stamp": ("stamp.wav", -7, 0.5), "count": ("click.mp3", -11, 0.2)}
NOTE_BG = {"yellow": "#fde68a", "pink": "#fbcfe8", "blue": "#bfdbfe", "green": "#bbf7d0"}


def resolve_sfx_name(sfx_dir: Path, name: str) -> str | None:
    """Resolve an SFX file in ``sfx_dir``, falling back between ``.mp3`` and ``.wav`` stems."""
    if (sfx_dir / name).is_file():
        return name
    p = Path(name)
    ext = p.suffix.lower()
    alt = f"{p.stem}.wav" if ext == ".mp3" else f"{p.stem}.mp3" if ext == ".wav" else None
    if alt and (sfx_dir / alt).is_file():
        return alt
    return None


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower())


def narration(page, files):
    lst = page / "narr-list.txt"
    lst.write_text("".join(f"file '{f}'\n" for f in files))
    out = page / "narration.wav"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-ar", "48000", "-ac", "2", str(out)])
    lst.unlink()
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)]).decode())
    return out, dur


def word_times(page, wav):
    mono = page / "w16.wav"
    run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-ac", "1", "-ar", "16000", str(mono)])
    run(["whisper-cli", "-m", str(MODEL), "-f", str(mono), "-l", "en", "-ml", "1", "-sow", "-oj", "-of", str(page / "w"), "-np"],
        capture_output=True)
    segs = json.loads((page / "w.json").read_text())["transcription"]
    mono.unlink()
    (page / "w.json").unlink()
    return [(s["offsets"]["from"] / 1000, norm(s["text"])) for s in segs if norm(s["text"])]


def find(words, phrase, after=0.0):
    toks = [norm(t) for t in phrase.split()]
    for i, (t, w) in enumerate(words):
        if t >= after and w == toks[0] and all(i + k < len(words) and words[i + k][1] == toks[k] for k in range(len(toks))):
            return t
    for t, w in words:
        if t >= after and toks[0] in w:
            return t
    sys.exit(f"word {phrase!r} not heard after {after:.2f}s; heard: {' '.join(w for _, w in words)}")


def html(spec, times, dur, gsap_src="assets/gsap.min.js"):
    els, anim = [], []
    for it in spec["items"]:
        i, x, y = it["id"], it["x"], it["y"]
        rot = it.get("rot", 0)
        if it["type"] == "obj":
            els.append(f'SK.obj("{i}", "obj/{it["src"]}.png", {{x:{x}, y:{y}, w:{it["w"]}, rot:{rot}, z:{it.get("z", 2)}}});')
        elif it["type"] == "lbl":
            text = it["text"].replace(it["hl"], f'<span class="hl">{it["hl"]}</span>') if it.get("hl") else it["text"]
            els.append(f'SK.lbl("{i}", {json.dumps(text)}, {{x:{x}, y:{y}, fs:{it.get("fs", 72)}, color:"{it.get("color", "var(--ink)")}", rot:{rot}}});')
        elif it["type"] == "note":
            bg = NOTE_BG[it.get("color", "yellow")]
            els.append(f'SK.add(\'<div class="note" id="{i}" style="left:{x}px;top:{y}px;background:{bg};font-size:{it.get("fs", 64)}px;transform:rotate({rot}deg)">\' + {json.dumps(it["text"])} + \'</div>\');')
        elif it["type"] == "stamp":
            els.append(f'SK.stamp("{i}", {json.dumps(it["text"])}, {{x:{x}, y:{y}, fs:{it.get("fs", 120)}, kind:"{it.get("kind", "red")}"}});')
            anim.append(f'SK.setStamp(tl, "#{i}", {rot or -8});')
            if i not in times:
                anim.append(f'tl.set("#{i}", {{opacity: 1}}, 0);')
        elif it["type"] == "count":
            els.append(f'SK.lbl("{i}", "{it.get("prefix", "")}0{it.get("suffix", "")}", {{x:{x}, y:{y}, fs:{it.get("fs", 160)}}});')
        t = times.get(i)
        if t is None:
            if it["type"] == "count":
                els.append(f'document.getElementById("{i}").textContent = {json.dumps(it.get("prefix", "") + format(it["to"], ",") + it.get("suffix", ""))};')
            continue
        if it["type"] == "stamp":
            anim.append(f'SK.slam(tl, "#{i}", {t:.3f}, 1.6, 0.12);')
        elif it["type"] == "count":
            o = f"c_{i}"
            anim.append(f'tl.set("#{i}", {{opacity: 0}}, 0); tl.set("#{i}", {{opacity: 1}}, {t:.3f});')
            anim.append(f'const {o} = {{v: 0}}; tl.to({o}, {{v: {it["to"]}, duration: {it.get("dur", 0.9)}, ease: "power3.out", '
                        f'onUpdate: () => {{ document.getElementById("{i}").textContent = "{it.get("prefix", "")}" + Math.round({o}.v).toLocaleString("en-US") + "{it.get("suffix", "")}"; }} }}, {t:.3f});')
        elif it["type"] == "note":
            anim.append(f'tl.fromTo("#{i}", {{opacity: 0, scale: 1.5, rotation: {rot - 6}}}, {{opacity: 1, scale: 1, rotation: {rot}, duration: 0.18, ease: "expo.out", immediateRender: true}}, {t:.3f});')
        elif it.get("punch"):
            anim.append(f'tl.set("#{i}", {{opacity: 0}}, 0); SK.punch(tl, "#{i}", {t:.3f}, 0.37, 0.34);')
        else:
            anim.append(f'tl.fromTo("#{i}", {{opacity: 0, y: 40}}, {{opacity: 1, y: 0, duration: 0.26, ease: "expo.out", immediateRender: true}}, {t:.3f});')
    push = spec.get("push")
    if push:
        anim.append(f'tl.set("#cam", SK.camAt(1.0, 960, 540, 960, 540), 0);')
        anim.append(f'tl.to("#cam", Object.assign(SK.camAt(1.04, {push["cx"]}, {push["cy"]}, 960, 540), {{duration: 1.2, ease: "power3.out"}}), {times["__push"]:.3f});')
    body = "\n      ".join(els + ["window.__timelines = window.__timelines || {};", "const tl = gsap.timeline({ paused: true });"] + anim
                         + ["window.__timelines['main'] = tl;", "tl.seek(0);"])
    return f'''<!doctype html>
<html lang="en" data-resolution="landscape">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="{gsap_src}"></script>
    <style>html, body, #root, #cam {{ width: 1920px; height: 1080px; }}</style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{dur:.3f}" data-width="1920" data-height="1080">
      <div id="page" class="clip" data-start="0" data-duration="{dur:.3f}" data-track-index="0">
        <div id="cam" data-layout-allow-overflow="camera sheet larger than the frame for the push-in" data-layout-allow-overlap="objects, notes and stamps layered on one sheet">
          <div id="sheet"></div>
          <div id="items"></div>
          <svg id="ink" class="ink" viewBox="0 0 1920 1080" width="1920" height="1080"></svg>
        </div>
      </div>
    </div>
    <script src="assets/sk.js"></script>
    <style>
      #sheet {{ width: 2720px !important; height: 1880px !important; }}
      .note {{ position: absolute; border: 3px solid #1d1b18; padding: 14px 22px 18px; letter-spacing: 2px; line-height: 1.05;
        box-shadow: 5px 6px 0 rgba(29,27,24,.18); z-index: 30; white-space: nowrap; transform-origin: 50% 50%; }}
    </style>
    <script>
      {body}
    </script>
  </body>
</html>
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--project", type=Path, required=True, help="the VID project folder")
    ap.add_argument("--out", type=Path, help="page folder to write (default <project>/assets/motion/<id>)")
    ap.add_argument("--narration-pattern", default="assets/audio/narration/{n:03d}-calm-steady.mp3",
                    help="per-line narration file, relative to the project; {n} is the line number")
    ap.add_argument("--objects", default="assets/motion/_objects/cut", help="cut-out object PNGs, relative to the project")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--stills", default="")
    ap.add_argument("--gsap-cdn", action="store_true", help="opt in to loading GSAP from CDN when no local GSAP is installed")
    a = ap.parse_args()
    proj = a.project.resolve()
    spec = json.loads(Path(a.spec).read_text())
    page = (a.out or proj / "assets/motion" / spec["id"]).resolve()
    (page / "assets/obj").mkdir(parents=True, exist_ok=True)
    for f in (KIT / "page-assets").iterdir():
        dst = page / "assets" / f.name
        if f.is_dir():
            ignore = shutil.ignore_patterns("gsap-*.min.js", "gsap.min.js") if f.name == "vendor" else None
            shutil.copytree(f, dst, dirs_exist_ok=True, ignore=ignore)
        else:
            shutil.copy(f, dst)
    gsap_path, gsap_source = resolve_gsap_script([page, proj, Path.cwd()], allow_cdn=a.gsap_cdn)
    if gsap_path is not None:
        shutil.copy2(gsap_path, page / "assets/gsap.min.js")
        gsap_src = "assets/gsap.min.js"
    else:
        gsap_src = gsap_source
    shutil.copytree(KIT / "sfx", page / "assets/sfx", dirs_exist_ok=True)
    shutil.copy(KIT / "hyperframes.json", page / "hyperframes.json")
    objects = proj / a.objects
    for it in spec["items"]:
        if it["type"] == "obj":
            shutil.copy(objects / f'{it["src"]}.png', page / "assets/obj" / f'{it["src"]}.png')
    files = [proj / a.narration_pattern.format(n=n) for n in spec["lines"]]
    missing = [str(f) for f in files if not f.is_file()]
    if missing:
        sys.exit(f"narration not found: {missing} (pass --narration-pattern)")
    wav, dur = narration(page, files)
    dur = round(dur + spec.get("tail", 0.35), 3)
    words = word_times(page, wav)
    times, cues, events = {}, [], []
    for it in spec["items"]:
        if "word" in it:
            t = round(find(words, it["word"], it.get("after", 0.0)) + it.get("offset", 0.0), 3)
        elif "t" in it:
            t = it["t"]
        else:
            continue
        times[it["id"]] = t
        cues.append({"id": it["id"], "t": t, "words": it.get("word", ""), "source": "whisper" if "word" in it else "fixed"})
        f, lvl, trim = SFX[it["type"]]
        resolved_sfx = resolve_sfx_name(page / "assets/sfx", it.get("sfx", f))
        if resolved_sfx is None:
            print(f"note: skipping unavailable sfx {it.get('sfx', f)!r} for {it['id']}", file=sys.stderr)
            continue
        ev = {"sfx": resolved_sfx, "level_db": it.get("level_db", lvl), "t": t, "why": f'{it["type"]} {it["id"]}'}
        if trim:
            ev["trim"] = trim
        events.append(ev)
    if spec.get("push"):
        p = spec["push"]
        times["__push"] = round(find(words, p["word"]) if "word" in p else p["t"], 3)
    (page / "index.html").write_text(html(spec, times, dur, gsap_src=gsap_src))
    (page / "cues.json").write_text(json.dumps({"window": {"line": spec["lines"], "duration_s": dur}, "cues": cues}, indent=1))
    (page / "sfx.json").write_text(json.dumps({"narration": str(wav), "duration_s": dur, "events": events}, indent=1))
    print(json.dumps({"page": spec["id"], "out": str(page), "duration_s": dur, "cues": {c["id"]: c["t"] for c in cues}}))
    if a.render:
        run([str(ROOT / ".venv/bin/python"), str(BUILD), str(page), "--stills", a.stills or f"0,{dur / 2:.2f},{dur - 0.1:.2f}"])


if __name__ == "__main__":
    main()
