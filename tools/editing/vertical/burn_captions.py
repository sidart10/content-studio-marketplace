#!/usr/bin/env python3
"""Burn script-exact word captions onto a joined vertical Short (generalised from the pilot's captions_v3).

- Words: the plan's beat texts (the locked script) plus each played sample's real words with its label (REAL ME ...).
  Whisper (local whisper.cpp, free) supplies timing only, aligned to those words with difflib; never the wording.
- Cues: at most 2 lines of about 26 characters, broken at punctuation, never ending on a weak word, no one-word
  orphans, at most 2.6 s, never across a beat or label change; a cue lingers at most 0.25 s after its last word.
- Look (Sid, 2026-10-18): the sketch lettering, Architects Daughter uppercase, ink on paper with an ink border, the
  spoken word on the lime highlighter. `captions.style: inter` (the old Inter paper box) only rebuilds an old cut.
- Placement per beat from the plan: low (box bottom low_bottom_px above the frame bottom, 352 by default, so the
  tilted sketch box ends inside the safe box at y 1580), seam (box top y 880), none.
- Rendering: every word state is drawn in ONE headless Chrome session over the DevTools protocol (stdlib websocket),
  and each box's rectangle is measured there for qa_short_cut.py. `--renderer cli` falls back to one Chrome per state.

Usage: burn_captions.py --video joined.mp4 --plan short-edit-plan.json --out cut.mp4 [--work DIR] [--words-json w.json]
Writes <out stem>.captions.json next to the cut. The audio keeps its level: stream-copied when the output container
takes its codec, else re-encoded once with no filter (tools.shared.media.keep_audio_args); loudness is set upstream, once.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import base64
import difflib
import html
import json
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import tools.editing.vertical.short_edit_lib as L  # noqa: E402
from tools.shared.media import integrated_lufs, keep_audio_args  # noqa: E402

WEAK = {"a", "an", "the", "to", "and", "of", "my", "your", "is", "it", "in", "on", "for", "that", "but", "so", "i", "i'm",
        "you", "how", "by"}
TILT_DEG = 0.8  # the sketch caption box leans this far anticlockwise (css())
CHROME_CANDIDATES = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                     "/Applications/Chromium.app/Contents/MacOS/Chromium", "google-chrome", "chromium", "chromium-browser"]


def find_chrome() -> str:
    try:  # the shared lookup used by social-derivatives
        from tools.packaging.social.social_kit import find_chrome as fc
        return fc()
    except Exception:
        for c in CHROME_CANDIDATES:
            if os.path.isfile(c) or shutil.which(c):
                return c
    raise SystemExit("No Chrome or Chromium found for caption rendering.")


# ---------- words, timing, cues ----------

def expected_words(plan: dict) -> list[tuple[str, str, str | None]]:
    """[(word, beat id, label)] in spoken order."""
    out = []
    for b in plan["beats"]:
        out += [(w, b["id"], lab) for w, lab in L.beat_words(b)]
    return out


def align(exp, heard) -> list[tuple]:
    A, B = [L.norm(w) for w, _, _ in exp], [L.norm(t) for _, _, t in heard]
    times = [None] * len(exp)
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                times[i1 + k] = heard[j1 + k][:2]
        elif op == "replace" and j2 > j1:
            a, b, n = heard[j1][0], heard[j2 - 1][1], i2 - i1
            for k in range(n):
                times[i1 + k] = (a + (b - a) * k / n, a + (b - a) * (k + 1) / n)
    for i, t in enumerate(times):  # words whisper missed: interpolate between known neighbours
        if t is None:
            prev = next((times[j][1] for j in range(i - 1, -1, -1) if times[j]), 0.0)
            nxt_i = next((j for j in range(i + 1, len(times)) if times[j]), None)
            nxt = times[nxt_i][0] if nxt_i is not None else prev + 0.3
            gap = (nxt_i - i + 1) if nxt_i is not None else 2
            times[i] = (prev, prev + max((nxt - prev) / gap, 0.12))
    matched = sum(1 for op in difflib.SequenceMatcher(None, A, B, autojunk=False).get_matching_blocks() for _ in range(op.size))
    return [(times[i][0], times[i][1], w, bid, lab) for i, (w, bid, lab) in enumerate(exp)], matched / max(len(exp), 1)


def cues(words, cfg) -> list[list]:
    out, cur = [], []
    for k, w in enumerate(words):
        cur.append(w)
        text = " ".join(x[2] for x in cur)
        nxt = words[k + 1] if k + 1 < len(words) else None
        boundary = nxt is None or nxt[3] != w[3] or nxt[4] != w[4]
        punct = w[2][-1] in ".,?!:"
        # a sentence (or colon) end always closes the cue: "JOB. SOMEONE SHOWS..." read as one thought (cut review 2026-11-11)
        stop = w[2][-1] in ".?!:"
        weak = L.norm(w[2]) in WEAK
        too_long = len(text) >= 34 or (w[1] - cur[0][0]) > cfg["max_cue_s"]
        # never split a name ("Hugging / Face" read as two words, cut review v4-v5): capitalised pair, no punctuation
        name = nxt is not None and not punct and w[2][:1].isupper() and nxt[2][:1].isupper() and len(text) < 52
        # editor-chosen phrase breaks per beat (overrides captions.break_after: {"B10": ["eight", "internet"]}): the
        # greedy split read "THIS IS PART THREE OF EIGHT ON HOW AI / LEARNS, ..." on the series close (Short 3 v8, 2026-11-12)
        forced = L.norm(w[2]) in {L.norm(x) for x in (cfg.get("break_after") or {}).get(w[3], [])}
        if forced and not (boundary or stop):
            out.append(cur)
            cur = []
            continue
        if boundary or stop or (punct and len(text) >= 10) or (too_long and not weak and not name) or (len(text) >= 44 and not name):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    merged = []  # no one-word orphans; a short sentence tail ("in it.") joins the cue it finishes when that fits
    for c in out:
        same = merged and merged[-1][-1][3] == c[0][3] and merged[-1][-1][4] == c[0][4]
        tail = same and merged[-1][-1][2][-1] not in ".?!:" and len(" ".join(x[2] for x in c)) <= 10 \
            and len(" ".join(x[2] for x in merged[-1] + c)) <= 44
        fits = len(" ".join(x[2] for x in merged[-1] + c)) <= 44 if same else False
        if same and len(c) == 1 and not fits and len(merged[-1]) > 3:
            # a one-word orphan that would make an over-long cue ("...are a bit of a magic" + "trick.", 52 chars ran
            # past the seam safe box on How AI learns 1/8 rough-v10, 2026-11-12): move words from the cue before into
            # the tail instead, so both stay under 44 characters and the tail reads as a phrase ("of a magic trick.")
            prev = merged[-1]
            while len(prev) > 3 and len(" ".join(x[2] for x in c)) < 16 and prev[-1][2][-1] not in ",.?!:":
                c = [prev[-1]] + c
                prev = prev[:-1]
            merged[-1] = prev
            merged.append(c)
        elif same and (len(c) == 1 or tail):
            merged[-1] = merged[-1] + c
        elif same and merged[-1][-1][2][-1] not in ".?!:" and len(" ".join(x[2] for x in c)) <= 10:
            # too long to join: rebalance, moving words from the end of the cue before into the tail
            # ("IN IT." alone for 0.7 s, cut review v02); never leave either cue under 3 words
            prev = merged[-1]
            while len(prev) > 3 and len(" ".join(x[2] for x in c)) < 18 and prev[-1][2][-1] not in ",":
                c = [prev[-1]] + c
                prev = prev[:-1]
            merged[-1] = prev
            merged.append(c)
        else:
            merged.append(c)
    return merged


def lines_of(ws, max_chars):
    text = " ".join(w[2] for w in ws)
    if len(text) <= max_chars:
        return [ws]
    split_name = lambda i: ws[i - 1][2][:1].isupper() and ws[i][2][:1].isupper() and ws[i - 1][2][-1] not in ".,?!:;"
    # a line longer than max_chars wraps to a third line in the browser and leaves the safe box (How AI learns Short 1,
    # 2026-11-11: "Google DeepMind's Demis Hassabis said" kept the whole name on line 1), so overflow outweighs a name split
    over = lambda i: max(0, max(len(" ".join(x[2] for x in ws[:i])), len(" ".join(x[2] for x in ws[i:]))) - max_chars)
    best = min(range(1, len(ws)), key=lambda i: abs(len(" ".join(x[2] for x in ws[:i])) - len(text) / 2)
               + (6 if L.norm(ws[i - 1][2]) in WEAK else 0) + (40 if split_name(i) else 0) + 12 * over(i))
    return [ws[:best], ws[best:]]


def word_html(word: str, cfg) -> str:
    """A caption word as HTML; in the sketch style every digit 1 gets the flag (.n1) so it never reads as I."""
    t = html.escape(word)
    return t.replace("1", "<span class='n1'>1</span>") if cfg.get("style", "sketch") == "sketch" else t


def css(cfg) -> str:
    if cfg.get("style", "sketch") == "sketch":
        hl = cfg["highlight"]
        return (f"@font-face {{ font-family: CAP; src: url('{Path(cfg['font']).as_uri()}'); }}"
                "html,body{margin:0;background:transparent;width:1080px;height:1920px;overflow:hidden}"
                f".box{{position:absolute;left:0;right:0;margin:0 auto;width:max-content;bottom:{cfg['low_bottom_px']}px;"
                f"max-width:{cfg['max_width_px']}px;text-align:center;background:{cfg['bg']};color:{cfg['ink']};"
                f"font:400 {cfg['font_px']}px/1.12 CAP;text-transform:uppercase;letter-spacing:3px;"
                f"border:4px solid {cfg['ink']};border-radius:12px;padding:12px 28px 8px;transform:rotate(-{TILT_DEG}deg)}}"
                f".seam{{bottom:auto;top:{cfg['seam_top_px']}px}}"
                f".lab{{display:block;font:400 {cfg['label_px']}px/1 CAP;letter-spacing:.12em;color:{cfg['label_ink']};margin-bottom:8px}}"
                f".w{{padding:0 5px}}.on{{background:linear-gradient(transparent 30%,{hl} 30%,{hl} 92%,transparent 92%)}}"
                # flagged 1: Architects Daughter draws 1 as a bare stroke that reads as I ("CODEX-I", "GPT-5.I"); a short
                # ink flag on its top-left, as on the sketchnote pages (Short 4 review-v1 SET-2; Sid's OK 2026-11-13)
                ".n1{position:relative;display:inline-block}"
                ".n1::before{content:'';position:absolute;left:-0.16em;top:0.14em;width:0.26em;height:0.075em;"
                "background:currentColor;border-radius:0.04em;transform:rotate(-38deg);transform-origin:right center}")
    return (f"@font-face {{ font-family: CAP; src: url('{Path(cfg['font']).as_uri()}'); }}"
            "html,body{margin:0;background:transparent;width:1080px;height:1920px;overflow:hidden}"
            f".box{{position:absolute;left:0;right:0;margin:0 auto;width:max-content;bottom:{cfg['low_bottom_px']}px;"
            f"max-width:{cfg['max_width_px']}px;text-align:center;background:{cfg['bg']};color:{cfg['ink']};"
            f"font:600 {cfg['font_px']}px/1.18 CAP;padding:16px 26px 20px;border-radius:14px;box-shadow:0 4px 0 rgba(25,23,20,.18)}}"
            f".seam{{bottom:auto;top:{cfg['seam_top_px']}px}}"
            f".lab{{display:block;font:700 {cfg['label_px']}px/1 CAP;letter-spacing:.12em;color:{cfg['label_ink']};margin-bottom:10px}}"
            f".w{{padding:0 4px;border-radius:6px}}.on{{background:{cfg['highlight']}}}")


# ---------- rendering: one Chrome, DevTools protocol over a stdlib websocket ----------

class WS:
    def __init__(self, url: str):
        u = urllib.parse.urlparse(url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.s.recv(4096)
            if not chunk:
                raise RuntimeError("websocket handshake closed")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0] + b" ":
            raise RuntimeError(f"websocket handshake failed: {head[:80]!r}")
        self.buf, self.id = bytearray(rest), 0

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(1 << 20)
            if not chunk:
                raise RuntimeError("websocket closed")
            self.buf += chunk
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def _send(self, data: bytes, op=0x1):
        n, mask = len(data), os.urandom(4)
        hdr = bytearray([0x80 | op])
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
        key = (mask * (n // 4 + 1))[:n]
        body = (int.from_bytes(data, "big") ^ int.from_bytes(key, "big")).to_bytes(n, "big") if n else b""
        self.s.sendall(bytes(hdr) + mask + body)

    def _recv(self) -> bytes:
        data = b""
        while True:
            b0, b1 = self._read(2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b1 & 0x80 else None
            payload = self._read(n)
            if mask:
                payload = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
            if op == 0x9:
                self._send(payload, 0xA)
                continue
            if op == 0x8:
                raise RuntimeError("websocket closed by Chrome")
            data += payload
            if b0 & 0x80:
                return data

    def call(self, method, **params):
        self.id += 1
        mid = self.id
        self._send(json.dumps({"id": mid, "method": method, "params": params}).encode())
        while True:
            m = json.loads(self._recv())
            if m.get("id") == mid:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error']}")
                return m.get("result", {})


class ChromeRenderer:
    """One headless Chrome; each state = set the body, measure the box, capture a transparent 1080x1920 PNG."""

    def __init__(self, page_html: Path):
        self.profile = tempfile.mkdtemp(prefix="evs-chrome-")
        self.proc = subprocess.Popen([find_chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                                      "--no-default-browser-check", "--allow-file-access-from-files", "--remote-debugging-port=0",
                                      f"--user-data-dir={self.profile}", f"--window-size={L.W},{L.H}", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        portfile = Path(self.profile) / "DevToolsActivePort"
        for _ in range(300):
            if portfile.is_file() and portfile.read_text().strip():
                break
            time.sleep(0.05)
        port = int(portfile.read_text().splitlines()[0])
        targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=10).read())
        self.ws = WS(next(t for t in targets if t["type"] == "page")["webSocketDebuggerUrl"])
        self.ws.call("Emulation.setDeviceMetricsOverride", width=L.W, height=L.H, deviceScaleFactor=1, mobile=False)
        self.ws.call("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})
        self.ws.call("Page.navigate", url=page_html.as_uri())
        for _ in range(200):
            r = self.ws.call("Runtime.evaluate", expression="document.readyState + '|' + location.protocol", returnByValue=True)
            if r["result"].get("value") == "complete|file:":
                break
            time.sleep(0.05)
        self.ws.call("Runtime.evaluate", expression="document.fonts.load('600 62px CAP').then(() => document.fonts.ready).then(() => 1)",
                     awaitPromise=True, returnByValue=True)

    def render(self, body: str, png: Path):
        js = ("(() => { document.body.innerHTML = %s; const b = document.querySelector('.box');"
              " if (!b) return null; const r = b.getBoundingClientRect();"
              " return [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)]; })()") % json.dumps(body)
        box = self.ws.call("Runtime.evaluate", expression=js, returnByValue=True)["result"].get("value")
        shot = self.ws.call("Page.captureScreenshot", format="png", fromSurface=True)
        png.write_bytes(base64.b64decode(shot["data"]))
        return box

    def close(self):
        try:
            self.ws.call("Browser.close")
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)


class CliRenderer:
    """Fallback: one Chrome launch per state (the pilot's method, about 3 s each)."""

    def __init__(self, style: str):
        self.chrome, self.style = find_chrome(), style

    def render(self, body: str, png: Path):
        h = png.with_suffix(".html")
        h.write_text(f"<!doctype html><html><head><meta charset='utf-8'><style>{self.style}</style></head><body>{body}</body></html>")
        subprocess.run([self.chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        "--default-background-color=00000000", "--force-device-scale-factor=1", f"--window-size={L.W},{L.H}",
                        f"--screenshot={png}", h.as_uri()], capture_output=True, timeout=60)
        return None

    def close(self):
        pass


# ---------- main step ----------

def burn(video: Path, plan: dict, out: Path, work: Path, words_json: Path | None = None, renderer="cdp",
         beat_starts: dict | None = None) -> dict:
    cfg = L.caption_cfg(plan)
    place = {b["id"]: b.get("caption", "low") for b in plan["beats"]}
    work.mkdir(parents=True, exist_ok=True)
    total = L.dur(video)
    exp = expected_words(plan)
    if words_json:
        heard = [tuple(x) for x in json.loads(Path(words_json).read_text())]
    else:
        heard = L.whisper_words(video, work, "joined")
    words, match = align(exp, heard)
    groups = cues(words, cfg) if cfg["enabled"] else []
    capdir = work / "captions"
    shutil.rmtree(capdir, ignore_errors=True)
    capdir.mkdir()
    style = css(cfg)
    page = capdir / "page.html"
    page.write_text(f"<!doctype html><html><head><meta charset='utf-8'><style>{style}</style></head><body></body></html>")
    t0 = time.time()
    r = ChromeRenderer(page) if renderer == "cdp" else CliRenderer(style)
    n = 0
    log, concat, t = [], [], 0.0
    try:
        def shoot(body):
            nonlocal n
            n += 1
            p = capdir / f"c{n:04d}.png"
            return p, r.render(body, p)

        blank, _ = shoot("")
        for gi, g in enumerate(groups):
            bid, label = g[0][3], g[0][4]
            mode = place.get(bid, "low")
            if mode == "none":
                continue
            g_end = groups[gi + 1][0][0] if gi + 1 < len(groups) else total
            g_end = min(g_end, g[-1][1] + cfg["linger_s"])
            # a cue never shows before its own beat starts: whisper word starts run early, and B8's first cue sat on
            # B7's page for 7 frames (Short 3 cut review v04, 2026-11-12). The first word keeps its time for the highlight.
            g_start = max(g[0][0], (beat_starts or {}).get(bid, 0.0))
            if g_start > t + 0.01:
                concat += [f"file '{blank}'", f"duration {g_start - t:.3f}"]
                t = g_start
            cls = "box seam" if mode == "seam" else "box"
            lab = f"<span class='lab'>{html.escape(label)}</span>" if label else ""
            start, boxes = t, []
            for wi, w in enumerate(g):
                w_end = g[wi + 1][0] if wi + 1 < len(g) else g_end
                body_lines = "<br>".join(" ".join(f"<span class='w{' on' if x is w else ''}'>{word_html(x[2], cfg)}</span>" for x in ln)
                                         for ln in lines_of(g, cfg["max_line_chars"]))
                p, box = shoot(f"<div class='{cls}'>{lab}{body_lines}</div>")
                if box:
                    boxes.append(box)
                concat += [f"file '{p}'", f"duration {max(w_end - t, 0.034):.3f}"]
                t = max(w_end, t + 0.034)
            ub = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)] if boxes else None
            log.append({"start": round(start, 3), "end": round(t, 3), "beat": bid, "label": label, "mode": mode,
                        "lines": len(lines_of(g, cfg["max_line_chars"])), "text": " ".join(x[2] for x in g), "box": ub})
        if total > t:
            concat += [f"file '{blank}'", f"duration {total - t:.3f}"]
        concat += [f"file '{blank}'"]
    finally:
        r.close()
    render_s = time.time() - t0
    (capdir / "caps.txt").write_text("\n".join(concat) + "\n")
    # Captions don't touch sound: the picture is re-encoded under the caption overlay and the source audio keeps its
    # level (stream copy, or one plain AAC encode when the container can't take the source codec). The mix is levelled
    # once upstream (add_music_bed, mix_composition or assemble_short, all through tools.shared.media.normalize_audio);
    # a second one-pass loudnorm here missed on uneven reads (How Anthropic began Part 8 v06: -14.4 in, -15.4 out;
    # issue 87).
    out.parent.mkdir(parents=True, exist_ok=True)
    L.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-f", "concat", "-safe", "0", "-i", capdir / "caps.txt",
           "-filter_complex", "[1:v]format=rgba,fps=30[cap];[0:v][cap]overlay=0:0:shortest=1,format=yuv420p[v]",
           "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", "30",
           *keep_audio_args(video, out), "-movflags", "+faststart", out])
    # No -shortest: picture and audio are already the same length, and -shortest cut the last 3 frames of the
    # series close on Short 3 rough-v8 (2026-11-12), as it did in punch_in.py.
    rec = {"cues": log, "words": [{"start": round(a, 3), "end": round(b, 3), "word": w, "beat": bid, "label": lab}
                                  for a, b, w, bid, lab in words],
           "whisper_match_ratio": round(match, 3), "word_states": n, "render_seconds": round(render_s, 2), "renderer": renderer,
           "style": {k: cfg[k] for k in ("low_bottom_px", "seam_top_px", "linger_s", "max_cue_s", "max_line_chars", "font_px")}}
    out.with_suffix(".captions.json").write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def tilt_overhang(box) -> float:
    """How far the tilted sketch box's measured bounding box reaches past its CSS top and bottom edges, in px.

    Chrome measures the rotated box: a w x h box turned 0.8 degrees has a bounding box w*cos+h*sin wide and
    w*sin+h*cos tall, so its top and bottom sit (w*sin 0.8)/2 beyond the CSS edges (about 5 px on a 700 px box)."""
    s_, c_ = math.sin(math.radians(TILT_DEG)), math.cos(math.radians(TILT_DEG))
    bw, bh = box[2] - box[0], box[3] - box[1]
    h = (bh * c_ - bw * s_) / (c_ * c_ - s_ * s_)
    return (bh - h) / 2


def self_test() -> int:
    plan = {"beats": [
        {"id": "B1", "text": "This hook page carries its own labels.", "caption": "none"},
        {"id": "B2", "text": "Most were zero-shot clones. That basically means the AI hears about twenty seconds of you and guesses the rest.",
         "caption": "low"},
        {"id": "B3", "text": "Here's my real voice. Close, but not me.", "caption": "low",
         "audio": [{"kind": "narration", "text": "Here's my real voice."},
                   {"kind": "sample", "label": "REAL ME", "text": "You open a brand new chat"},
                   {"kind": "narration", "text": "Close, but not me."}]},
        {"id": "B4", "text": "And yes, this entire video is that clone. It's not perfect, and I think you pretty much guessed that.",
         "caption": "seam"}]}
    cfg = L.caption_cfg(plan)  # the defaults: a plan with no captions block must still land inside the safe box
    exp = expected_words(plan)
    heard = [(i * 0.3, i * 0.3 + 0.25, w) for i, (w, _, _) in enumerate(exp)]
    total = len(exp) * 0.3 + 0.5
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        wj = tmp / "words.json"
        wj.write_text(json.dumps(heard))
        vid = tmp / "joined.mp4"
        L.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0xFBF8F1:s=1080x1920:r=30:d={total:.2f}", "-f", "lavfi",
               "-i", f"sine=f=220:d={total:.2f}:sample_rate=48000", "-shortest", "-pix_fmt", "yuv420p",
               "-af", f"volume='1-0.85*t/{total:.2f}':eval=frame", "-c:a", "aac", vid])  # a fading read, -14 never forced
        rec = burn(vid, plan, tmp / "out.mp4", tmp / "work", wj)
        lufs_in, lufs_out = integrated_lufs(vid), integrated_lufs(tmp / "out.mp4")
        print(f"loudness in {lufs_in:.2f} LUFS, out {lufs_out:.2f} LUFS")
        # a source whose audio the MP4 muxer refuses on a copy (PCM mu-law in a MOV, as phone and screen recordings
        # carry): the burn re-encodes it once, with no filter, so the level still does not move
        mov = tmp / "mulaw.mov"
        L.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0xFBF8F1:s=1080x1920:r=30:d=2.4", "-f", "lavfi",
               "-i", "sine=f=220:d=2.4:sample_rate=8000", "-shortest", "-pix_fmt", "yuv420p",
               "-af", "volume='0.6-0.4*t/2.4':eval=frame", "-c:a", "pcm_mulaw", mov])
        mplan = {"beats": [{"id": "B1", "text": "Phone audio stays put.", "caption": "low"}]}
        mwj = tmp / "mulaw-words.json"
        mwj.write_text(json.dumps([(i * 0.5, i * 0.5 + 0.4, w) for i, (w, _, _) in enumerate(expected_words(mplan))]))
        burn(mov, mplan, tmp / "mulaw-out.mp4", tmp / "mulaw-work", mwj)
        m_in, m_out = integrated_lufs(mov), integrated_lufs(tmp / "mulaw-out.mp4")
        print(f"mu-law MOV to MP4: loudness in {m_in:.2f} LUFS, out {m_out:.2f} LUFS, codec {audio_codec(tmp / 'mulaw-out.mp4')}")
        cues_ = rec["cues"]
        x0, y0, x1, y1 = L.SAFE
        low_edge = L.H - cfg["low_bottom_px"]
        checks = {
            "output exists 1080x1920": (tmp / "out.mp4").is_file() and L.size(tmp / "out.mp4") == (1080, 1920),
            "audio untouched (loudness in = out +-0.1 LU)": abs(lufs_out - lufs_in) <= 0.1,
            "AAC source is stream-copied": audio_packets_md5(vid) == audio_packets_md5(tmp / "out.mp4"),
            "mu-law MOV burns to MP4 as AAC": audio_codec(tmp / "mulaw-out.mp4") == "aac",
            "mu-law MOV keeps its level (+-0.1 LU)": abs(m_out - m_in) <= 0.1,
            "no cue on a none beat": all(c["beat"] != "B1" for c in cues_),
            "at most 2 lines": all(c["lines"] <= 2 for c in cues_),
            "no one-word cues": all(len(c["text"].split()) > 1 for c in cues_),
            "sample label kept": any(c["label"] == "REAL ME" and c["text"].startswith("You open") for c in cues_),
            # The sketch box is tilted 0.8 degrees and Chrome measures the rotated bounding box, so the measured edge
            # sits tilt_overhang() past the CSS edge (5 to 6 px here). Take that out and the edge must be exact
            # (+-2 px: the box corners are rounded to whole pixels).
            "seam boxes: CSS top at y 880": all(abs(c["box"][1] + tilt_overhang(c["box"]) - cfg["seam_top_px"]) <= 2
                                                for c in cues_ if c["mode"] == "seam"),
            f"low boxes: CSS bottom at y {low_edge}": all(abs(c["box"][3] - tilt_overhang(c["box"]) - low_edge) <= 2
                                                          for c in cues_ if c["mode"] == "low"),
            "boxes in safe x": all(x0 <= c["box"][0] and c["box"][2] <= x1 for c in cues_),
            "boxes in safe y (tilt included)": all(y0 <= c["box"][1] and c["box"][3] <= y1 for c in cues_),
            "linger <= 0.25 s": all(c["end"] - max(w["end"] for w in rec["words"] if w["beat"] == c["beat"] and w["start"] < c["end"]) <= 0.26
                                    for c in cues_),
        }
        for k, v in checks.items():
            print(("PASS " if v else "FAIL ") + k)
            ok &= v
        print(f"rendered {rec['word_states']} word states in {rec['render_seconds']} s (one Chrome session)")
    return 0 if ok else 1


def audio_codec(path: Path) -> str:
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name", "-of",
                           "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()


def audio_packets_md5(path: Path) -> str:
    """MD5 of the first audio stream's packets, undecoded: equal before and after a burn means a true stream copy."""
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-c", "copy", "-f", "md5", "-"],
                          capture_output=True, text=True, check=True).stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", type=Path)
    ap.add_argument("--plan", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--words-json", type=Path, help="[[start, end, word], ...] instead of whisper (tests)")
    ap.add_argument("--renderer", choices=["cdp", "cli"], default="cdp")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not (a.video and a.plan and a.out):
        ap.error("--video, --plan and --out are required")
    plan, _ = L.load_plan(a.plan)
    work = a.work or a.out.parent / f"{a.out.stem}.work"
    rec = burn(a.video, plan, a.out, work, a.words_json, a.renderer)
    print(json.dumps({"out": str(a.out), "cues": len(rec["cues"]), "word_states": rec["word_states"],
                      "render_seconds": rec["render_seconds"], "whisper_match_ratio": rec["whisper_match_ratio"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
