#!/usr/bin/env python3
"""Index Sid's own music and sound-effect folders so edits can search and pick from them with measurements.

    index_audio_folder.py [--root "/path/to/audio-assets"] \
        [--verdicts workspace/4-Resources/media-library/sid-audio-verdicts.json] \
        [--out workspace/4-Resources/media-library/ssd-audio-index]

Scans `my music/` and `sound effects/` (macOS ._ shadow files skipped) and writes <out>.json and <out>.md:
- every file: duration, integrated loudness (LUFS) and true-ish peak, sample rate, channels;
- music: Sid's verdict where he gave one (a duplicate like "track (1).mp3" inherits its original's verdict);
- sound effects: onset, envelope peak and tail end inside the file (place a sound by its peak, not its start), and a
  kind guessed from the name (woosh, hit, riser, ui, ambience...);
- a rights note per file from its name or folder: what the source probably is and what to check before publishing.
This is an INDEX of Sid's folder, not the governed media library: nothing here is approved or rights-cleared by being
listed. Promote a file into the library (manage_media_library.py) only with Sid's approval and file-specific rights.
Standard library + numpy; needs ffmpeg/ffprobe. Re-run after adding files; it rewrites both outputs.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
from pathlib import Path

import numpy as np

EXT = {".wav", ".mp3", ".m4a", ".aif", ".aiff", ".flac", ".ogg"}
YTAL = ["half.cool", "jimena contreras", "tracktribe", "otis mcdonald", "dyalla"]


def probe(path: Path) -> dict:
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=sample_rate,channels,codec_name", "-of", "json", str(path)], capture_output=True, text=True).stdout or "{}")
    st = (j.get("streams") or [{}])[0]
    return dict(duration_s=round(float(j.get("format", {}).get("duration", 0) or 0), 2), sample_rate=int(st.get("sample_rate", 0) or 0), channels=st.get("channels"), codec=st.get("codec_name"))


def loudness(path: Path) -> dict:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=sample", "-f", "null", "-"], capture_output=True, text=True).stderr
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", r); P = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r)
    return dict(lufs=float(I[-1]) if I else None, peak_dbfs=float(P[-1]) if P else None)


def pcm(path: Path, sr: int, secs: float | None = None) -> np.ndarray:
    args = ["ffmpeg", "-v", "error", "-i", str(path)] + (["-t", str(secs)] if secs else []) + ["-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(args, capture_output=True).stdout, np.float32)


def sfx_shape(path: Path) -> dict:
    sr = 48000; x = pcm(path, sr, 20)
    if not len(x): return {}
    w = sr // 100; e = np.sqrt(np.convolve(x ** 2, np.ones(w) / w, "same")); pk = float(e.max()) or 1e-9
    return dict(onset_s=round(int(np.argmax(e > pk * 0.1)) / sr, 3), peak_s=round(int(np.argmax(e)) / sr, 3), end_s=round((len(e) - int(np.argmax(e[::-1] > pk * 0.05))) / sr, 3))


def sfx_kind(name: str) -> str:
    n = name.lower()
    for k, words in [("woosh", ["woosh", "whoosh", "whsh", "swish"]), ("riser", ["riser", "rise"]), ("hit", ["hit", "impact", "boom", "laser"]),
                     ("ui", ["beep", "click", "pop", "success", "notification", "slide", "projector", "typewriter"]), ("ambience", ["ambience", "ambient", "park", "idling", "engine"]),
                     ("transition", ["transition", "puff", "door", "timelapse"]), ("musical", ["bass", "glow", "victory", "heist", "laugh", "countdown"])]:
        if any(w in n for w in words): return k
    return "other"


def rights(rel: str) -> str:
    n = rel.lower()
    if "es_" in Path(n).name: return "Epidemic Sound (ES_ prefix): usable only under an active Epidemic subscription on the publishing channel; check the account before publishing"
    if any(a in n for a in YTAL): return "YouTube Audio Library artist: confirm the track in YouTube Studio's Audio Library and whether it needs a credit line"
    if "neffex" in n: return "NEFFEX: released as free to use with credit under the artist's terms; confirm current terms and add the credit"
    if "flutey jazz" in n: return "Kevin MacLeod (incompetech): CC BY 4.0, needs the attribution line in the description"
    if "-utc" in n: return "Envato Elements download (folder name pattern): licence must be registered to this project in Envato before use"
    if "reelaudio" in n or "officialmusicvideo" in n or "mimmi" in n: return "Unknown or commercial source (social reel audio or a released song): do not use"
    return "Source not recorded: find where this file came from and its licence before publishing; the edit may use it for review only"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.environ.get("CONTENT_STUDIO_AUDIO_ROOT", ""))
    from tools.shared.workspace_layout import resolve_layout

    media_lib = resolve_layout().banks_dir / "media-library"
    default_verdicts = str(media_lib / "audio-verdicts.json")
    if not Path(default_verdicts).is_file():
        legacy = media_lib / "sid-audio-verdicts.json"
        if legacy.is_file():
            default_verdicts = str(legacy)
    ap.add_argument("--verdicts", default=default_verdicts)
    ap.add_argument("--out", default=str(media_lib / "ssd-audio-index"))
    a = ap.parse_args()
    root = Path(a.root); V = json.load(open(a.verdicts)) if Path(a.verdicts).exists() else {}
    vm = V.get("music", {}); kit = V.get("sfx_kit_in_use", {})
    used_sfx = {n.lower(): f"in use: {kit.get('where', '')}" for n in kit.get("files", [])}
    rows = []
    for kind, folder in (("music", "my music"), ("sfx", "sound effects")):
        for p in sorted((root / folder).rglob("*")):
            if not p.is_file() or p.name.startswith("._") or p.suffix.lower() not in EXT: continue
            rel = str(p.relative_to(root))
            row = dict(kind=kind, file=rel, name=p.name, **probe(p), **loudness(p), rights=rights(rel))
            if kind == "music":
                v = vm.get(p.name) or vm.get(re.sub(r" \(\d+\)(?=\.\w+$)", "", p.name))
                if v: row.update(verdict=v.get("verdict"), mood=v.get("mood"), sid_said=v.get("sid_said"))
                else: row["verdict"] = "unrated"
            else:
                row.update(sfx_kind=sfx_kind(p.name), **sfx_shape(p))
                note = used_sfx.get(p.name.lower())
                if note:
                    row["used"] = note
                    if kit.get("verdict"): row["rights"] = f"Sid: {kit['verdict']} ({kit.get('rights_status', '')})"
            rows.append(row)
    out = Path(a.out)
    json.dump(dict(generated=datetime.datetime.now().isoformat(timespec="seconds"), root=str(root), note="Index of Sid's folders, not approved library assets.", files=rows), open(out.with_suffix(".json"), "w"), indent=1)
    md = ["---", "type: reference", "description: Generated index of local music and sound-effect folders with measured loudness, SFX peak timing, verdicts and a rights note per file. Not approved library assets. Regenerate with produce-video-assets/scripts/index_audio_folder.py.", "---", "",
          "# SSD audio index (generated)", "", f"Root: `{root}`. {sum(r['kind'] == 'music' for r in rows)} music files, {sum(r['kind'] == 'sfx' for r in rows)} sound effects. Generated {datetime.date.today()}; do not edit by hand.", "",
          "Listed is not approved: a file is cleared for a published video only when its rights note is resolved. Sid's verdicts come from `sid-audio-verdicts.json`.", "",
          "## Music", "", "| File | Verdict | Duration | LUFS | Rights |", "|---|---|---|---|---|"]
    for r in rows:
        if r["kind"] == "music":
            md.append(f"| {r['name']} | {r.get('verdict', '')}{(' (' + r['mood'] + ')') if r.get('mood') else ''} | {r['duration_s']:.0f} s | {r['lufs']} | {r['rights']} |")
    md += ["", "## Sound effects", "", "Peak = where the sound is loudest inside the file: place the cue at (event frame - peak x fps).", "",
           "| File | Kind | Duration | Onset | Peak | End | LUFS | Used | Rights |", "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted((r for r in rows if r["kind"] == "sfx"), key=lambda r: (r["sfx_kind"], r["name"])):
        md.append(f"| {r['name']} | {r['sfx_kind']} | {r['duration_s']:.2f} s | {r.get('onset_s', '')} | {r.get('peak_s', '')} | {r.get('end_s', '')} | {r['lufs']} | {r.get('used', '')} | {r['rights']} |")
    out.with_suffix(".md").write_text("\n".join(md) + "\n")
    print(f"{len(rows)} files -> {out.with_suffix('.json')} and .md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
