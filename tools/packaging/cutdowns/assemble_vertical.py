#!/usr/bin/env python3
"""Assemble a 1080x1920 Short from a landscape master, switching layout per beat. Local only: ffmpeg and Chrome.

A spec (JSON) lists beats in the order they play. Each beat takes a range of the master and a layout:
  full-face          crop of the master around face_x (0-1 share of the width), zoomed by `zoom`; face_x "auto"
                     frames each shot on the measured face (lib/reframe.py; never a blur; moves only at cuts or eased).
                     A span that shows a landscape page or graphic is refused: use its vertical version with
                     full-graphic-page (Sid, 2026-10-21: graphics are never cropped), the positions logged in the receipt as face_x_auto
  full-graphic-page  a portrait page clip aligned to master time (page_clip + page_t0 = master time of its frame 0)
A flash-forward is just a beat placed first. Audio always comes from the same master range as the picture.

Overlays: burned word captions (from an SRT reconciled with the script) in the caption band, a hook card in the
episode's sketch lettering for the first seconds, and an end card for the last seconds.

  python3 assemble_vertical.py spec.json
  python3 assemble_vertical.py --self-test
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.shared.media import normalize_audio, require_audio
from tools.shared.paths import plugin_root

from tools.packaging.social.social_kit import find_chrome  # noqa: E402
from tools.packaging.cutdowns.make_vertical_clip import WEAK  # noqa: E402

PLUGIN = plugin_root()
INTER = PLUGIN.parent / "tools/editing/legacy/remotion/public/fonts/Inter-Variable.ttf"
FPS = "30000/1001"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True)


def probe_size(path: Path) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip().splitlines()[0].split(",")
    return int(out[0]), int(out[1])


def srt_words(path: Path) -> list[tuple[float, float, str]]:
    words = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", block)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        toks = " ".join(block[m.end():].split()).split()
        for k, t in enumerate(toks):
            words.append((a + (b - a) * k / len(toks), a + (b - a) * (k + 1) / len(toks), t))
    return words


# words a caption line should not end on: articles, prepositions, conjunctions, pronouns that lead into the next word
NO_END = WEAK | {"i", "we", "they", "he", "she", "our", "their", "his", "her", "from", "into", "by", "as", "like", "because", "which",
                 "who", "just", "very", "really", "has", "have", "had", "will", "would", "could", "should", "do", "does", "don't",
                 "it's", "that's", "there", "here", "these", "those", "some", "every", "all", "no", "one", "were", "been", "being"}
NO_SPLIT = {("more", "or"), ("or", "less"), ("as", "well"), ("each", "other"), ("at", "least"), ("of", "course"), ("right", "now"), ("so", "much"),
            ("out", "there"), ("next", "time"), ("last", "week"), ("did", "not"), ("might", "be"), ("can", "be"), ("will", "be"),
            ("might", "have"), ("have", "to"), ("going", "to"), ("want", "to"), ("all", "of"), ("a", "bit"), ("memory", "file"), ("memory", "files"), ("when", "it")}
STARTS = {"and", "but", "or", "so", "because", "which", "that", "who", "when", "where", "if", "to", "for", "with", "in", "on", "from",
          "like", "before", "after", "instead", "than"}


def bare(t: str) -> str:
    return re.sub(r"[^\w']", "", t.lower())


def phrase_chunks(words: list[list], dur: float, target: int = 18, hard: int = 28, gap: float = 0.35) -> list[tuple[float, float, str, list]]:
    """Caption chunks that read as phrases. Each sentence is split on its own with the lowest-cost set of breaks:
    lines near `target` characters, never past `hard`, no one-word orphans ("FROZEN."), no line ending on a word that
    leads into the next ("THAT STUFF THAT I"), and a preference for commas, pauses and breaks before a conjunction."""
    sentences, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.?!][\"')]*$", w[2]):
            sentences.append(cur); cur = []
    if cur:
        sentences.append(cur)
    merged = []
    for ws in sentences:   # a "sentence" that starts lower-case is a caption-block split, not a real one
        if merged and ws[0][2][:1].islower():
            last = merged[-1][-1]
            merged[-1] = merged[-1][:-1] + [[last[0], last[1], last[2].rstrip(".")]] + ws
        else:
            merged.append(ws)
    sentences = merged

    def cost(line: list, nxt) -> float:
        n = len(" ".join(x[2] for x in line))
        c = (n - target) ** 2 / 10
        if n > hard:
            c += 200 + (n - hard) * 40
        if sum(x[2].count('"') for x in line) % 2:
            c += 50
        if len(line) == 1 and nxt is not None or len(line) == 1 and n <= 7:
            c += 45
        if nxt is not None:
            last = line[-1][2]
            if bare(last) in {"it", "them", "me", "us", "him", "you"}:
                c += 15   # an object pronoun can close a phrase ("don't make it")
            elif bare(last) in NO_END:
                c += 60
            if bare(nxt[2]) in {"it", "them", "me", "us", "him", "her", "it.", "up", "out"} or bare(nxt[2]).startswith(("n't", "'")):
                c += 45   # "make | it to the summary": an object pronoun or particle belongs with its verb
            if (bare(last), bare(nxt[2])) in NO_SPLIT:
                c += 60
            if last.endswith((",", ";", ":")):
                c -= 10
            if bare(nxt[2]) in STARTS:
                c -= 5
            if nxt[0] - line[-1][1] > gap:
                c -= 8
        return c

    chunks = []
    for ws in sentences:
        n = len(ws)
        best = [0.0] + [float("inf")] * n
        back = [0] * (n + 1)
        for i in range(1, n + 1):
            for j in range(max(0, i - 9), i):
                c = best[j] + cost(ws[j:i], ws[i] if i < n else None)
                if c < best[i]:
                    best[i], back[i] = c, j
        cuts, i = [], n
        while i > 0:
            cuts.append((back[i], i)); i = back[i]
        chunks += [ws[j:i] for j, i in reversed(cuts)]
    segs = []
    for i, c in enumerate(chunks):
        s, e = c[0][0], c[-1][1]
        nxt = chunks[i + 1][0][0] if i + 1 < len(chunks) else dur
        segs.append((max(s, 0.0), min(max(e + 0.2, s + 0.5), nxt), " ".join(x[2] for x in c), c))
    return segs


def align_times(srt: list, heard: list) -> list:
    """Give the script-true SRT words the times whisper heard them at (SRT block times are spread evenly over the
    block, which makes a word highlight drift). Words whisper missed keep a time interpolated from their matched neighbours."""
    import difflib
    a = [bare(w[2]) for w in srt]
    b = [bare(w[2]) for w in heard]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    times: list = [None] * len(srt)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            times[blk.a + k] = (heard[blk.b + k][0], heard[blk.b + k][1])
    known = [i for i, t in enumerate(times) if t]
    if not known:
        return srt
    out = []
    for i, w in enumerate(srt):
        if times[i]:
            out.append([times[i][0], max(times[i][1], times[i][0] + 0.08), w[2]])
            continue
        lo = max((j for j in known if j < i), default=None)
        hi = min((j for j in known if j > i), default=None)
        if lo is None or hi is None:
            out.append(list(w))
            continue
        t0, t1 = times[lo][1], times[hi][0]
        f0, f1 = (i - lo) / (hi - lo), (i - lo + 1) / (hi - lo)
        out.append([t0 + (t1 - t0) * f0, t0 + (t1 - t0) * f1, w[2]])
    for i in range(1, len(out)):          # keep order
        out[i][0] = max(out[i][0], out[i - 1][0])
    return out


def heard_words(master: Path, a: float, b: float, cache: Path, lead: float) -> list:
    """Local whisper word times for master [a, b], cached next to the spec. Shifted by `lead` (whisper runs early)."""
    key = f"{a:.3f}-{b:.3f}"
    data = json.loads(cache.read_text()) if cache.exists() else {}
    if key not in data:
        from tools.editing.longform.slice_transcribe import transcribe  # noqa: E402
        data[key] = transcribe(str(master), max(a - 0.5, 0), b - a + 1.0, words=True)
        cache.write_text(json.dumps(data))
    return [[s + lead, e + lead, t] for s, e, t in data[key]]


def words_in(words, a: float, b: float, offset: float) -> list[list]:
    """Words whose midpoint falls inside [a, b), shifted onto the Short's timeline."""
    return [[max(0.0, s - a + offset), min(b - a + offset, e - a + offset), t] for s, e, t in words if a <= (s + e) / 2 < b]


def render_png(chrome: str, html: str, out: Path) -> Path:
    h = out.with_suffix(".html")
    h.write_text(html, encoding="utf-8")
    cmd = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
           "--default-background-color=00000000", "--force-device-scale-factor=1", "--window-size=1080,1920",
           f"--user-data-dir={out.parent / ('chrome-' + out.stem)}", f"--screenshot={out}", h.as_uri()]
    for _ in range(3):   # a headless Chrome sometimes hangs for good; kill it and try again
        try:
            subprocess.run(cmd, capture_output=True, timeout=45)
        except subprocess.TimeoutExpired:
            continue
        if out.exists() and out.stat().st_size:
            return out
    raise RuntimeError(f"Chrome did not render {out.name} after 3 tries")


def overlay_css(style: dict, base: Path) -> str:
    sketch = (base / style["font_path"]).resolve().as_uri() if style.get("font_path") else ""
    ink, paper, hl = style.get("ink", "#1d1b18"), style.get("paper", "#fbf8f1"), style.get("highlight", "#d7f27a")
    cap_bg, cap_ink = style.get("caption_bg", "#F3EDE2"), style.get("caption_ink", "#191714")
    cap_bottom = int(style.get("caption_bottom", 250))   # Sid 2026-10-12: lower, off his chin
    return (f"@font-face {{ font-family: CAP; src: url('{INTER.as_uri()}'); }}"
            f"@font-face {{ font-family: SKETCH; src: url('{sketch}'); }}"
            "html,body { margin:0; background:transparent; width:1080px; height:1920px; }"
            f".cap {{ position:absolute; left:50%; transform:translateX(-50%); bottom:345px; max-width:860px; background:{cap_bg}; color:{cap_ink};"
            " font:650 58px/1.15 CAP; padding:18px 28px; text-align:center; border-radius:6px; }"
            # sketch captions: the animation's label lettering (Architects Daughter, uppercase, ink on paper), the spoken word in lime
            f".cap.sketch {{ background:{paper}; color:{ink}; font:400 62px/1.12 SKETCH; text-transform:uppercase; letter-spacing:3px;"
            f" border:4px solid {ink}; border-radius:12px; padding:12px 28px 8px; transform:translateX(-50%) rotate(-0.8deg); bottom:{cap_bottom}px; width:max-content; max-width:900px; text-wrap:balance; }}"
            f".cap.sketch .hl {{ background: linear-gradient(transparent 30%, {hl} 30%, {hl} 92%, transparent 92%); padding:0 6px; }}"
            f".card {{ position:absolute; left:50%; top:250px; transform:translateX(-50%) rotate(-1.2deg); width:max-content; max-width:900px; text-wrap:balance; background:{paper};"
            f" border:5px solid {ink}; border-radius:14px; padding:22px 34px; color:{ink}; font:400 84px/1.08 SKETCH; text-transform:uppercase;"
            " letter-spacing:3px; text-align:center; box-shadow: 8px 10px 0 rgba(29,27,24,.18); }"
            f".card .hl {{ background: linear-gradient(transparent 30%, {hl} 30%, {hl} 92%, transparent 92%); padding:0 10px; }}"
            f".ptr {{ position:absolute; left:50%; top:1190px; transform:translateX(-50%) rotate(-0.8deg); background:{paper}; border:3px solid {ink};"
            f" border-radius:10px; padding:10px 22px 6px; color:{ink}; font:400 42px/1.1 SKETCH; text-transform:uppercase; letter-spacing:2px; white-space:nowrap; }}"
            f".end {{ position:absolute; left:50%; top:1190px; transform:translateX(-50%); background:{paper}; border:4px solid {ink}; border-radius:12px;"
            f" padding:16px 28px; color:{ink}; font:400 60px/1.1 SKETCH; text-transform:uppercase; letter-spacing:2px; white-space:nowrap; }}")


def mark(text: str) -> str:
    """*word* in a card becomes highlighted."""
    return re.sub(r"\*(.+?)\*", r"<span class='hl'>\1</span>", text)


def make_variants(spec: dict, out: Path, rel) -> dict:
    """Platform versions: the Short followed by a ready-made 1080x1920 ending clip (the sketch end card, or Sid's avatar).
    A loop Short has none: its last frame plays straight into its first."""
    variants = {}
    if spec.get("loop"):
        return variants
    for name, clip in (spec.get("outro_clips") or {}).items():
        vout = out.with_name(f"{out.stem}--{name}{out.suffix}")
        run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-i", str(rel(clip)), "-filter_complex",
             f"[0:v]fps={FPS},setsar=1[a];[1:v]fps={FPS},scale=1080:1920,setsar=1[b];[0:a]aresample=48000[c];[1:a]aresample=48000[d];"
             "[a][c][b][d]concat=n=2:v=1:a=1[v][au]", "-map", "[v]", "-map", "[au]", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
             "-r", FPS, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(vout)])
        variants[name] = {"file": vout.name, "outro": clip, "sha256": hashlib.sha256(vout.read_bytes()).hexdigest()}
    return variants


def variants_only(spec_path: Path) -> dict:
    """Re-join an already rendered Short with its current ending clips, without rendering the Short again."""
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    root = spec_path.parent
    rel = lambda p: (root / p).resolve()  # noqa: E731
    out = rel(spec["out"])
    rp = out.with_suffix(".receipt.json")
    receipt = json.loads(rp.read_text(encoding="utf-8"))
    for old in out.parent.glob(f"{out.stem}--*{out.suffix}"):
        if old.stem.split("--")[-1] not in (spec.get("outro_clips") or {}) and not old.stem.endswith("--cover"):
            old.unlink()
    receipt["variants"] = make_variants(spec, out, rel)
    rp.write_text(json.dumps(receipt, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt["variants"]


def assemble(spec_path: Path) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    root = spec_path.parent
    rel = lambda p: (root / p).resolve()  # noqa: E731
    master = rel(spec["master"])
    out = rel(spec["out"])
    require_audio(master)
    style = json.loads(rel(spec["style"]).read_text(encoding="utf-8")) if spec.get("style") else {}
    style_base = rel(spec["style"]).parent if spec.get("style") else root
    W, H = probe_size(master)
    chrome = find_chrome()
    words = srt_words(rel(spec["captions_srt"])) if spec.get("captions_srt") else []
    out.parent.mkdir(parents=True, exist_ok=True)

    loop = bool(spec.get("loop"))
    if loop:  # the loop-shorts experiment (write-short-script rule 39): the last face beat is framed like the first
        fb, lb = spec["beats"][0], spec["beats"][-1]
        if fb["layout"] == lb["layout"] == "full-face":
            for k in ("zoom", "face_x", "face_y0"):
                if k in fb:
                    lb[k] = fb[k]
                else:
                    lb.pop(k, None)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        pieces, audio_parts, caps, t = [], [], [], 0.0
        for i, b in enumerate(spec["beats"]):
            a0, a1 = float(b["start"]), float(b["end"])
            dur = a1 - a0
            p = work / f"v{i:02d}.mp4"
            if b["layout"] == "full-face":
                zoom = float(b.get("zoom", spec.get("face_zoom", 1.0)))
                ch = round(H / zoom / 2) * 2
                cw = round(ch * 9 / 16 / 2) * 2
                fx = b.get("face_x", spec.get("face_x", 0.5))
                if fx == "auto":  # per-shot face track (tools.editing.shared.reframe): jumps at cuts, eased inside a take, eyes on the line
                    from tools.editing.shared import reframe
                    tr = reframe.track(master, a0, a1)
                    pages = [s for s in tr["segments"] if s.get("needs_vertical")]
                    if pages and not b.get("allow_page_crop"):
                        # Sid 2026-10-21: a landscape page or graphic is never cropped into 9:16 (every crop looked
                        # bad); the beat uses the page's vertical version instead
                        raise ValueError(
                            f"beat {i + 1} ({a0:.2f}-{a1:.2f} s) shows a landscape page or graphic at "
                            + ", ".join("%.1f-%.1f s" % (s["start"], s["end"]) for s in pages) + ": never crop it. Make a "
                            "vertical version (design-explainer-motion new_short_page.py, the sketch kit) and use layout "
                            "full-graphic-page for that span; set allow_page_crop: true only if the detector is wrong")
                    crop = reframe.crop_expr(tr, 9, 16, a0, a1, height_frac=1 / zoom)
                    b["face_x_auto"] = [reframe.face_x(tr, s["start"]) for s in tr["segments"]]
                else:
                    cx = float(fx) * W
                    x0 = int(min(max(cx - cw / 2, 0), W - cw))
                    y0 = int(min(max(float(b.get("face_y0", spec.get("face_y0", 0.0))) * H, 0), H - ch))
                    crop = f"{cw}:{ch}:{x0}:{y0}"
                vf = f"crop={crop},scale=1080:1920:flags=lanczos,setsar=1,fps={FPS},format=yuv420p"
                run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a0:.3f}", "-t", f"{dur:.3f}", "-i", str(master), "-an", "-vf", vf,
                     "-c:v", "libx264", "-crf", "14", "-preset", "medium", str(p)])
            elif b["layout"] == "full-graphic-page" and b.get("hold_last"):
                clip = rel(b["page_clip"])
                vf = f"scale=1080:1920:flags=lanczos,setsar=1,fps={FPS},format=yuv420p,tpad=stop_mode=clone:stop_duration={dur + 1:.3f}"
                run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.2", "-i", str(clip), "-an", "-vf", vf, "-t", f"{dur:.3f}",
                     "-c:v", "libx264", "-crf", "14", "-preset", "medium", str(p)])
            elif b["layout"] == "full-graphic-page":
                clip = rel(b["page_clip"])
                ss = a0 - float(b["page_t0"])
                vf = f"scale=1080:1920:flags=lanczos,setsar=1,fps={FPS},format=yuv420p,tpad=stop_mode=clone:stop_duration=2"
                run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(ss, 0):.3f}", "-i", str(clip), "-t", f"{dur:.3f}", "-an", "-vf", vf,
                     "-c:v", "libx264", "-crf", "14", "-preset", "medium", str(p)])
            else:
                raise ValueError(f"layout not supported yet: {b['layout']}")
            pieces.append(p)
            ap = work / f"a{i:02d}.wav"
            # where the master jumps (flash-forward, joined sections) the music bed jumps too: soften both sides more
            prev_end = float(spec["beats"][i - 1]["end"]) if i else None
            nxt_start = float(spec["beats"][i + 1]["start"]) if i + 1 < len(spec["beats"]) else None
            fin = 0.12 if prev_end is not None and abs(a0 - prev_end) > 0.05 else 0.03
            fout = 0.12 if nxt_start is not None and abs(nxt_start - a1) > 0.05 else 0.03
            run(["ffmpeg", "-v", "error", "-xerror", "-y", "-ss", f"{a0:.3f}", "-t", f"{dur:.3f}", "-i", str(master), "-map", "0:a:0", "-ac", "2", "-ar", "48000",
                 "-af", f"afade=t=in:d={fin}:curve=qsin,afade=t=out:st={max(dur - fout, 0):.3f}:d={fout}:curve=qsin", str(ap)])
            require_audio(ap, expected_s=dur)
            audio_parts.append(ap)
            seg_words = words_in(words, a0, a1, 0.0)
            if seg_words and spec.get("word_timing", "whisper") == "whisper":
                heard = heard_words(master, a0, a1, spec_path.with_name("heard-words.json"), float(spec.get("whisper_lead", 0.12)))
                heard = [[s - a0, e - a0, w] for s, e, w in heard]
                seg_words = [[min(max(s, 0.0), dur), min(max(e, 0.0), dur), w] for s, e, w in align_times(seg_words, heard)]
            caps += [[s + t, e + t, w] for s, e, w in seg_words]
            t += dur
        total = t
        (work / "v.txt").write_text("".join(f"file '{p}'\n" for p in pieces))
        (work / "a.txt").write_text("".join(f"file '{p}'\n" for p in audio_parts))
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "v.txt"), "-c", "copy", str(work / "picture.mp4")])
        joined_audio = work / "joined.wav"
        run(["ffmpeg", "-v", "error", "-xerror", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "a.txt"),
             "-map", "0:a:0", "-c:a", "copy", str(joined_audio)])
        normalize_audio(joined_audio, work / "sound.wav", ceiling_db=-1.6)

        css = overlay_css(style, style_base)
        page = lambda body: f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body>{body}</body></html>'  # noqa: E731
        hook = spec.get("hook_card") or {}
        end = {} if loop else (spec.get("end_card") or {})
        ptr = spec.get("pointer") or {}
        hook_until = float(hook.get("seconds", 0)) if hook.get("text") else 0.0
        end_from = total - float(end.get("seconds", 0)) if end.get("text") else total + 1
        # caption chunks, hidden while the hook card is up
        segs = [s for s in phrase_chunks(caps, total) if s[1] > hook_until + 0.05] if caps else []
        lines, cur, n, jobs = [], 0.0, 0, []
        blank = render_png(chrome, page(""), work / "blank.png")
        hook_png = render_png(chrome, page(f"<div class='card'>{mark(hook['text'])}</div>"), work / "hook.png") if hook_until else None
        # over a page the end card sits under the drawing; over his face it moves up to the hook card's spot, clear of his eyes
        end_top = 250 if spec["beats"][-1]["layout"] == "full-face" else 1190
        end_png = render_png(chrome, page(f"<div class='end' style='top:{end_top}px'>{end['text']}</div>"), work / "end.png") if end.get("text") else None
        # a loop Short's full-video pointer: a small line before the final sentence, never an end card
        ptr_png = render_png(chrome, page(f"<div class='ptr' style='top:{end_top}px'>{ptr['text']}</div>"), work / "ptr.png") \
            if ptr.get("text") else None
        sketch_caps = spec.get("caption_style", style.get("caption_style", "sketch")) == "sketch"
        for i, (s, e, txt, cw) in enumerate(segs):
            s = max(s, hook_until)
            if s > cur + 0.01:
                lines += [f"file '{blank}'", f"duration {s - cur:.3f}"]
            if not sketch_caps:
                img = work / f"c{n:03d}.png"
                jobs.append((page(f"<div class='cap'>{txt}</div>"), img))
                n += 1
                lines += [f"file '{img}'", f"duration {e - s:.3f}"]
            else:
                # one frame per spoken word: the chunk stays up, the word being said gets the lime highlight
                ws = cw
                at = s
                for j, w in enumerate(ws):
                    till = e if j == len(ws) - 1 else max(min(ws[j + 1][0], e), at)
                    if till - at < 0.01:
                        continue
                    body = " ".join(f"<span class='hl'>{x[2]}</span>" if k == j else x[2] for k, x in enumerate(ws))
                    img = work / f"c{n:03d}.png"
                    jobs.append((page(f"<div class='cap sketch'>{body}</div>"), img))
                    n += 1
                    lines += [f"file '{img}'", f"duration {till - at:.3f}"]
                    at = till
            cur = e
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=6) as pool:   # one headless Chrome per caption frame; run them side by side
            list(pool.map(lambda j: render_png(chrome, j[0], j[1]), jobs))
        if total > cur:
            lines += [f"file '{blank}'", f"duration {total - cur:.3f}"]
        lines.append(f"file '{blank}'")
        (work / "caps.txt").write_text("\n".join(lines) + "\n")
        inputs = ["-i", str(work / "picture.mp4"), "-i", str(work / "sound.wav"), "-f", "concat", "-safe", "0", "-i", str(work / "caps.txt")]
        fc = f"[2:v]format=rgba,fps={FPS}[cap];[0:v][cap]overlay=0:0:shortest=1[v1]"
        last = "v1"
        k = 3
        if hook_png:
            inputs += ["-loop", "1", "-i", str(hook_png)]
            fc += f";[{k}:v]format=rgba[hk];[{last}][hk]overlay=0:0:enable='lt(t,{hook_until:.3f})':shortest=1[v2]"
            last, k = "v2", k + 1
        if end_png:
            inputs += ["-loop", "1", "-i", str(end_png)]
            fc += f";[{k}:v]format=rgba[ed];[{last}][ed]overlay=0:0:enable='gte(t,{end_from:.3f})':shortest=1[v3]"
            last, k = "v3", k + 1
        if ptr_png:
            inputs += ["-loop", "1", "-i", str(ptr_png)]
            fc += (f";[{k}:v]format=rgba[pt];[{last}][pt]overlay=0:0:enable='between(t,{float(ptr['from_s']):.3f},"
                   f"{float(ptr['until_s']):.3f})':shortest=1[v4]")
            last, k = "v4", k + 1
        fc += f";[{last}]format=yuv420p[vout]"
        run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fc, "-map", "[vout]", "-map", "1:a", "-t", f"{total:.3f}",
             "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-r", FPS, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)])

    variants = make_variants(spec, out, rel)
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    receipt = {"out": spec["out"], "sha256": sha, "seconds": round(total, 3), "beats": spec["beats"], "caption_chunks": len(segs), "captions": [[round(a, 2), round(b, 2), x] for a, b, x, _ in segs],
               "hook_card": hook.get("text"), "end_card": end.get("text"), "master": spec["master"], "variants": variants,
               **({"loop": {"experiment": "loop-shorts", "pointer": ptr or None}} if loop else {})}
    out.with_suffix(".receipt.json").write_text(json.dumps(receipt, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt


def self_test() -> int:
    with tempfile.TemporaryDirectory() as d:
        dp = Path(d)
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30000/1001:duration=4",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(dp / "m.mp4")])
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30000/1001:duration=4", "-c:v", "libx264", str(dp / "p.mp4")])
        (dp / "c.srt").write_text("1\n00:00:00,200 --> 00:00:03,500\nthe model is not learning about you\n")
        spec = {"master": "m.mp4", "out": "out/s.mp4", "captions_srt": "c.srt", "word_timing": "srt", "face_x": 0.5, "face_zoom": 1.2,
                "beats": [{"start": 2.0, "end": 3.0, "layout": "full-graphic-page", "page_clip": "p.mp4", "page_t0": 0.0},
                          {"start": 0.0, "end": 2.0, "layout": "full-face"}, {"start": 2.0, "end": 4.0, "layout": "full-graphic-page", "page_clip": "p.mp4", "page_t0": 0.0}],
                "hook_card": {"text": "your AI *isn't* learning", "seconds": 1.0}, "end_card": {"text": "full video on my channel", "seconds": 1.0}}
        (dp / "spec.json").write_text(json.dumps(spec))
        r = assemble(dp / "spec.json")
        w, h = probe_size(dp / "out/s.mp4")
        assert (w, h) == (1080, 1920), (w, h)
        assert abs(r["seconds"] - 5.0) < 0.05, r
        # a loop Short: no end card or variants even when the spec still names them, the last face beat framed like
        # the first, the pointer laid over the body
        lp = dict(spec, out="out/loop.mp4", loop=True, outro_clips={"youtube": "p.mp4"},
                  beats=[{"start": 0.0, "end": 1.5, "layout": "full-face", "zoom": 1.3, "face_x": 0.4},
                         {"start": 2.0, "end": 3.0, "layout": "full-graphic-page", "page_clip": "p.mp4", "page_t0": 0.0},
                         {"start": 1.5, "end": 3.0, "layout": "full-face"}],
                  pointer={"text": "full video on my channel", "from_s": 1.0, "until_s": 2.5})
        (dp / "loop.json").write_text(json.dumps(lp))
        r = assemble(dp / "loop.json")
        assert r["end_card"] is None and r["variants"] == {} and r["loop"]["pointer"]["text"], r
        assert r["beats"][-1].get("zoom") == 1.3 and r["beats"][-1].get("face_x") == 0.4, r["beats"][-1]
        assert abs(r["seconds"] - 4.0) < 0.05, r
    print(json.dumps({"ok": True, "self_test": "passed"}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", type=Path)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--variants-only", action="store_true", help="only re-join the rendered Short with its ending clips")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.spec:
        ap.error("spec.json is required")
    if a.variants_only:
        print(json.dumps(variants_only(a.spec.resolve()), ensure_ascii=False))
        return 0
    print(json.dumps(assemble(a.spec.resolve()), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
