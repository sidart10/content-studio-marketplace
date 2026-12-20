#!/usr/bin/env python3
"""Check that a video file carries the Rec.709 colour tags (1-1-1) so players do not show it washed out.

A file is fine when its first video stream says color_primaries=bt709, color_transfer=bt709 and color_space=bt709
(QuickTime shows 1-1-1). A Gamma 2.4 export from Resolve carries 1-2-1 (transfer unspecified) and macOS lifts it;
an ffmpeg re-encode with no flags carries no tags at all. Both fail here. Source: the theqazman study, section 2
(workspace/4-Resources/research/creator-studies/2026-10-theqazman/analysis.md).

    check_tags.py FILE [FILE ...] [--json] [--out REPORT.json]   -> exit 0 when every file is 1-1-1, else exit 1
    check_tags.py --self-test                                    -> builds two tiny clips with ffmpeg and checks both

Import API: probe(path) -> dict of the three tags; check(path) -> (ok, message); check_many(paths) -> report dict.
Standard library only (plus the ffprobe and ffmpeg command line tools), Python 3.9+.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import json
import os
import subprocess
import sys
import tempfile

WANT = {"color_primaries": "bt709", "color_transfer": "bt709", "color_space": "bt709"}
# How to tag an ffmpeg re-encode. On ffmpeg 9 (tested 2026-10-20) the output flags alone tag only the matrix (2-2-1):
# the encoder takes primaries and transfer from the frames, so add SETPARAMS at the end of the -vf chain as well.
FLAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
SETPARAMS = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"
# H.264/HEVC code points, for the QuickTime-style "1-1-1" label
CODE = {"bt709": 1, "unknown": 2, "unspecified": 2, None: 2, "bt470bg": 5, "smpte170m": 6, "bt2020": 9,
        "bt2020nc": 9, "iec61966-2-1": 13, "smpte2084": 16, "arib-std-b67": 18, "gbr": 0, "bt470m": 4}


def probe(path: str) -> dict:
    """Read the colour tags of the first video stream. Missing tags come back as None."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=color_primaries,color_transfer,color_space,color_range", "-of", "json", path],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe could not read {path}: {r.stderr.strip()[:200]}")
    streams = json.loads(r.stdout or "{}").get("streams") or []
    if not streams:
        raise RuntimeError(f"{path} has no video stream")
    s = streams[0]
    return {k: s.get(k) for k in ("color_primaries", "color_transfer", "color_space", "color_range")}


def label(tags: dict) -> str:
    """The QuickTime-style triple, primaries-transfer-matrix, e.g. 1-1-1 or 1-2-1."""
    return "-".join(str(CODE.get(tags.get(k), "?")) for k in ("color_primaries", "color_transfer", "color_space"))


def check(path: str) -> tuple[bool, str]:
    """True when the file is tagged bt709/bt709/bt709, with a one-line reason either way."""
    try:
        tags = probe(path)
    except RuntimeError as e:
        return False, str(e)
    bad = [f"{k}={tags.get(k) or 'missing'}" for k, v in WANT.items() if tags.get(k) != v]
    name = os.path.basename(path)
    if bad:
        return False, (f"{name} is tagged {label(tags)}, not 1-1-1 ({', '.join(bad)}): players will show it washed out. "
                       "Render with ColorSpaceTag/GammaTag Rec.709 (see lib/resolve_build/render.py) or re-encode with "
                       "-colorspace bt709 -color_primaries bt709 -color_trc bt709 plus "
                       "the -vf filter " + SETPARAMS + ".")
    return True, f"{name} is tagged 1-1-1 (bt709)"


def check_many(paths: list[str]) -> dict:
    rows = []
    for p in paths:
        ok, msg = check(p)
        try:
            tags = probe(p)
        except RuntimeError:
            tags = {}
        rows.append({"file": p, "ok": ok, "label": label(tags) if tags else None, "tags": tags, "message": msg})
    return {"ok": all(r["ok"] for r in rows) and bool(rows), "files": rows}


def _make(path: str, tagged: bool) -> None:
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=64x36:rate=10:duration=0.3",
           "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if tagged:   # ffmpeg 9 takes the tags from the frames, so setparams is needed; the flags alone set only the matrix
        cmd += ["-vf", SETPARAMS] + FLAGS
    subprocess.run(cmd + [path], check=True)


def self_test() -> int:
    with tempfile.TemporaryDirectory() as d:
        good, bad = os.path.join(d, "tagged.mp4"), os.path.join(d, "untagged.mp4")
        _make(good, True); _make(bad, False)
        ok_g, msg_g = check(good); ok_b, msg_b = check(bad)
        assert ok_g, msg_g
        assert not ok_b, msg_b
        assert label(probe(good)) == "1-1-1", probe(good)
        rep = check_many([good, bad])
        assert rep["ok"] is False and [r["ok"] for r in rep["files"]] == [True, False]
        assert check(os.path.join(d, "missing.mp4"))[0] is False
        # the master gate (qa_gate.tags_check) reads cut-qa-vNN/tags.json
        sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
        from tools.editing.longform.qa_gate import tags_check
        proj = os.path.join(d, "proj"); qd = os.path.join(proj, "edit", "verification", "cut-qa-v01")
        os.makedirs(qd)
        assert tags_check(proj, "v01")[0] is True                      # older version: noted, not blocked
        json.dump(check_many([bad]), open(os.path.join(qd, "tags.json"), "w"))
        assert tags_check(proj, "v01")[0] is False
        json.dump(check_many([good]), open(os.path.join(qd, "tags.json"), "w"))
        assert tags_check(proj, "v01") == (True, "colour tags 1-1-1")
    print("check_tags self-test: ok (tagged clip passes 1-1-1, untagged clip fails, missing file fails, master gate reads tags.json)")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    out = None
    if "--out" in argv:
        i = argv.index("--out"); out = argv[i + 1]; argv = argv[:i] + argv[i + 2:]
    files = [a for a in argv if not a.startswith("--")]
    if not files:
        print(__doc__); return 2
    rep = check_many(files)
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        json.dump(rep, open(out, "w"), indent=1)
    if "--json" in argv:
        print(json.dumps(rep, indent=1))
    else:
        for r in rep["files"]:
            print(("ok   " if r["ok"] else "FAIL ") + r["message"])
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
