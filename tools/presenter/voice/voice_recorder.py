#!/usr/bin/env python3
"""Local recording page for voice-clone training: the script on screen, raw mic capture, WAVs saved into the set.

    voice_recorder.py serve [--port 8792] [--script <recording-script.md>] [--out <takes dir>]

Opens at http://127.0.0.1:8792/ (use Chrome: localhost may use the microphone). The page reads the recording
script's "## Session N" sections, records one channel of the chosen input (the Scarlett's mic input by default) at
48 kHz with the browser's echo cancellation, noise suppression and auto gain turned off, and posts a 24-bit mono WAV
to /api/save. The server writes it to --out as <session file name>; an earlier take of the same name is kept as
<name>.takeN.wav, never overwritten. Each saved take is measured with voice_training_set.py (length, loudness, true
peak, clipping, room tail, hiss) so a bad level or a noisy room shows up before the next session.
Stdlib only server, 127.0.0.1 only. Recordings of Sid's voice stay local (the out dir is git-ignored).
"""
from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import plugin_root


import argparse
import html
import http.server
import json
import re
import sys
import tempfile
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = plugin_root()
ROOT = PLUGIN.parent
from tools.review import review_page  # noqa: E402
from tools.presenter.voice import voice_training_set as vts  # noqa: E402

PAGE = HERE.parent / "resources/voice-recorder.html"
SCRIPT = ROOT / "workspace/4-Resources/presenter/voice-recording-script-2026-11.md"
OUT = ROOT / "workspace/4-Resources/presenter/voice-training-audio/topup-2026-11"
SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")


def inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*([A-G])\*\*", r'<span class="tag accent reg">\1</span>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\(([^()]*)\)\s*$", r'<span class="hint">(\1)</span>', s)
    return s


def md_html(md: str) -> str:
    out, table, para = [], [], []

    def flush():
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()
        if table:
            rows = [r for r in table if not re.match(r"^\|[\s:|-]+\|$", r)]
            cells = [[inline(c.strip()) for c in r.strip("|").split("|")] for r in rows]
            head = "".join(f"<th>{c}</th>" for c in cells[0])
            body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in cells[1:])
            out.append(f'<div class="scroll-x"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
            table.clear()

    for ln in md.split("\n"):
        s = ln.rstrip()
        if s.startswith("|"):
            if para:
                flush()
            table.append(s)
            continue
        if table:
            flush()
        m = re.match(r"^(\d+)\.\s+(.*)", s)
        if not s.strip() or s.strip() == "---":
            flush()
        elif m:
            flush()
            out.append(f'<div class="line"><span class="n num">{m.group(1)}</span><span>{inline(m.group(2))}</span></div>')
        elif s.startswith("- "):
            flush()
            out.append(f'<div class="bullet">{inline(s[2:])}</div>')
        elif re.match(r"^\*\*[^*]+\*\*(\s*\(.*\))?$", s) and not re.match(r"^\*\*[A-G]\*\*", s):
            flush()
            out.append(f'<h3>{inline(s)}</h3>')
        else:
            para.append(s.strip())
    flush()
    return "\n".join(out)


def sections(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)
    parts = re.split(r"^## ", text, flags=re.M)
    setup, sessions = [], []
    for p in parts[1:]:
        title, _, body = p.partition("\n")
        body = body.split("\n---\n")[0] if title.startswith("Session") else body
        if title.startswith("Session"):
            fm = re.search(r"`([^`]+\.wav)`", title)
            name = fm.group(1) if fm else re.sub(r"\W+", "-", title)[:30] + ".wav"
            clean = re.sub(r"\s*·\s*`[^`]+`", "", title)
            sessions.append(dict(id=name[:-4], file=name, title=clean, html=md_html(body)))
        elif title.startswith(("Before you start", "The registers")):
            setup.append(f"<h2>{inline(title)}</h2>" + md_html(body))
    return dict(setup="\n".join(setup), sessions=sessions)


def takes(out: Path) -> list:
    rows = []
    for f in sorted(out.glob("*.wav")):
        meta = f.with_suffix(".json")
        m = json.loads(meta.read_text()) if meta.exists() else {}
        rows.append({**m, "file": f.name, "size_mb": round(f.stat().st_size / 1e6, 1)})
    return rows


def measure(f: Path) -> dict:
    r = dict(**vts.probe(f), **vts.loudness(f), **vts.room(f))
    gaps = vts.silences(f)
    r["silence_share"] = round(sum(gaps) / r["duration_s"], 3) if r["duration_s"] else 0
    # a raw take is levelled to -20 LUFS at build time, so only a level that hurts the recording is flagged here;
    # pauses are trimmed at build time too
    r["flags"] = [w for w in vts.flags(r) if "silence" not in w and not w.startswith("loudness")]
    if r.get("lufs") is not None and r["lufs"] < -34:
        r["flags"].append(f"quiet ({r['lufs']} LUFS): turn the Scarlett gain up a little and record this session again")
    return r


def page_html() -> str:
    with tempfile.TemporaryDirectory() as tmp:
        return review_page.build(PAGE, Path(tmp) / "page.html").read_text(encoding="utf-8")


def serve(port: int, script: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def send(self, code, body, ctype="application/json"):
            raw = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path == "/":
                return self.send(200, page_html(), "text/html; charset=utf-8")
            if u.path == "/api/script":
                return self.send(200, sections(script))
            if u.path == "/api/takes":
                shown = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
                return self.send(200, dict(out=str(shown), takes=takes(out)))
            self.send(404, {"error": "not found"})

        def do_POST(self):
            u = urllib.parse.urlparse(self.path)
            if u.path != "/api/save":
                return self.send(404, {"error": "not found"})
            name = (urllib.parse.parse_qs(u.query).get("name") or [""])[0]
            if not SAFE.match(name) or not name.endswith(".wav"):
                return self.send(400, {"error": f"bad name {name!r}"})
            n = int(self.headers.get("Content-Length", 0))
            data = self.rfile.read(n)
            if len(data) < 44 or data[:4] != b"RIFF":
                return self.send(400, {"error": "not a WAV"})
            dst = out / name
            kept = None
            if dst.exists():
                k = 1
                while (out / f"{dst.stem}.take{k}.wav").exists():
                    k += 1
                kept = out / f"{dst.stem}.take{k}.wav"
                dst.rename(kept)
                if dst.with_suffix(".json").exists():
                    dst.with_suffix(".json").rename(kept.with_suffix(".json"))
            dst.write_bytes(data)
            try:
                m = measure(dst)
            except Exception as e:  # noqa: BLE001 - the WAV is saved either way; report the measuring error
                m = dict(error=str(e))
            dst.with_suffix(".json").write_text(json.dumps(m, indent=1))
            self.send(200, dict(ok=True, file=name, kept_previous=kept.name if kept else None, **m))

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"voice recorder: http://127.0.0.1:{port}/  saving to {out}", flush=True)
    srv.serve_forever()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8792)
    s.add_argument("--script", type=Path, default=SCRIPT)
    s.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    serve(a.port, a.script.resolve(), a.out.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
