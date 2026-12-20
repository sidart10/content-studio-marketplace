#!/usr/bin/env python3
"""Mix a rendered motion Short: narration lines at their timeline offsets, a music bed with its drop on a chosen
frame, sound effects placed by their peak, music ducked under the voice, normalised to -14 LUFS.

    mix_composition.py --config mix.json
    mix_composition.py --cut CUT --voice-stem VOICE --voice-timing TIMING [--sfx-stem SFX]

mix.json:
  {"picture": "renders/short-picture.mp4", "out": "exports/review/<slug>--rough-vN.mp4", "total_s": 41.75,
   "timing": "timing.json",                      # from narration_timing.py (line files + start_s); or "narration": [[file, start_s], ...]
   "music": {"file": "bed.wav", "drop_in_file_s": 3.70, "drop_at_s": 3.70, "gain_db": -15},   # omit drop_in_file_s to auto-detect; null = clean cut
                                                  # optional "duck": {"ratio": 6, "release_ms": 250, "threshold": 0.03} (defaults shown)
   "sfx_dir": "assets/sfx", "sfx": [["pop", 3.50, -13, "the 23 h number lands"], ["click", 15.85, -9]],   # 4th value: why (optional)
   "lufs": -14,
   "loop": true}                                 # a loop Short (the loop-shorts experiment): the bed holds its level to
                                                 # the last sample instead of the 0.8 s fade, so the replay carries on
Paths are relative to the config file; narration files listed in timing.json are workspace-relative (narration_timing.py writes them so). SFX peaks come from edit-youtube-video/scripts/sfx_peaks.py (placing by file start
lands 8 frames late). Run with the workspace .venv (numpy).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.shared.hashing import sha256_file
from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout
from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("numpy")

import numpy as np

PEAKS = engine_root() / "tools/editing/longform/sfx_peaks.py"


def _ws_root() -> Path:
    layout = resolve_layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def __getattr__(name: str):
    if name == "ROOT":
        return _ws_root()
    raise AttributeError(name)
SAMPLE_RATE = 48000
BAND = (300, 4000)
MIN_VOICE_DB = 8.0


def wav(path, sr=48000):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"])
    return np.frombuffer(raw, dtype=np.float32)


def read_audio(path: Path, start: float | None = None, end: float | None = None) -> np.ndarray:
    """Decode stereo for the band-energy and full-band sample peak measurements."""
    trim = ["-ss", str(start)] if start is not None else []
    if end is not None:
        trim += ["-to", str(end)]
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", *trim, "-i", str(path), "-map", "0:a:0",
                                   "-ac", "2", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"])
    samples = np.frombuffer(raw, dtype="<f4").reshape(-1, 2)
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError(f"no finite audio samples in {path}")
    return samples


def _voice_band(samples: np.ndarray) -> np.ndarray:
    n = len(samples)
    frequencies = np.fft.rfftfreq(n, 1 / SAMPLE_RATE)
    spectrum = np.fft.rfft(samples, axis=0)
    spectrum[(frequencies < BAND[0]) | (frequencies > BAND[1])] = 0
    return np.fft.irfft(spectrum, n=n, axis=0)[::3]


def _line_margin(voice: np.ndarray, mix: np.ndarray, start: int) -> tuple[float | None, float]:
    search = round(0.15 * SAMPLE_RATE)
    # Snap the search limits to the 16 kHz grid used after band limiting.
    first = max(0, start - search)
    first -= (first - start) % 3
    first = max(0, first)
    # Allow the normal mux-delay search at EOF too. Previously the final line
    # could only shift backwards, making a few ms of delay look like buried voice.
    last = min(start + search, len(mix) - len(voice) + search)
    if first > last:
        return None, 0.0
    reference = _voice_band(voice)
    window = mix[first:last + len(voice)]
    missing = last + len(voice) - len(mix)
    if missing > 0:
        window = np.pad(window, ((0, missing), (0, 0)))
    observed = _voice_band(window)
    energy = np.sum(reference ** 2, axis=0, dtype=np.float64)
    if not np.any(energy):
        return None, 0.0
    n = 1 << (len(observed) + len(reference) - 2).bit_length()
    corr = np.fft.irfft(np.fft.rfft(observed, n=n, axis=0) *
                        np.fft.rfft(reference, n=n, axis=0).conj(), n=n, axis=0)
    lag = int(np.argmax(np.sum(corr[:(last - first) // 3 + 1], axis=1)))
    paired = observed[lag:lag + len(reference)]
    # Padding is for alignment only; measure the actual overlapping samples.
    overlap = min(len(reference), (len(mix) - first - 3 * lag) // 3)
    if overlap <= 0:
        return None, 0.0
    reference, paired = reference[:overlap], paired[:overlap]
    energy = np.sum(reference ** 2, axis=0, dtype=np.float64)
    # Project the aligned mix onto the dry voice, then measure the residual.
    # Least-squares voice/background estimate adapted from lemo-opuscar styles/dark-keynote/demo/tools/final_asr.py (MIT).
    gain = np.maximum(0, np.sum(paired * reference, axis=0, dtype=np.float64) / np.maximum(energy, 1e-12))
    vocal = gain * reference
    rest = paired - vocal
    voice_power = np.mean(vocal ** 2)
    rest_power = np.mean(rest ** 2)
    return float(10 * np.log10(max(voice_power, 1e-12) / max(rest_power, 1e-12))), (first + 3 * lag - start) / SAMPLE_RATE


def measure_voice_over_mix(cut: Path, lines, sfx: np.ndarray | None = None) -> dict:
    """Measure (line ID, cut start, dry PCM) rows. SFX PCM is on the dry stem's clock and gain."""
    mix = read_audio(cut)
    rows = []
    highest_voice_peak = 0.0
    for label, start, voice in lines:
        at = round(start * SAMPLE_RATE)
        if at < 0 or not len(voice):
            raise ValueError(f"invalid narration window for {label}")
        margin, lag = _line_margin(voice, mix, at)
        voice_peak = float(np.max(np.abs(voice)))
        highest_voice_peak = max(highest_voice_peak, voice_peak)
        effect_peak = None if sfx is None else float(np.max(np.abs(sfx[at:at + len(voice)]), initial=0))
        peak_db = None if not effect_peak or not voice_peak else 20 * np.log10(effect_peak / voice_peak)
        rows.append({"line": label, "start_s": round(start, 3), "end_s": round(start + len(voice) / SAMPLE_RATE, 3),
                     "voice_over_mix_db": None if margin is None else round(margin, 2),
                     "offset_ms": round(lag * 1000, 2),
                     "sfx_vs_voice_peak_db": None if peak_db is None else round(float(peak_db), 2)})
    if not rows:
        raise ValueError("no narration lines to measure")
    below = [row["line"] for row in rows if row["voice_over_mix_db"] is not None and row["voice_over_mix_db"] < MIN_VOICE_DB]
    missing = [row["line"] for row in rows if row["voice_over_mix_db"] is None]
    status = "fail" if below else "warn" if missing else "pass"
    detail = f"{len(rows) - len(missing) - len(below)}/{len(rows)} lines at or above {MIN_VOICE_DB:+g} dB"
    if below:
        detail += f", below target: {', '.join(map(str, below))}"
    if missing:
        detail += f", unavailable: {', '.join(map(str, missing))}"
    highest_sfx_peak = float(np.max(np.abs(sfx), initial=0)) if sfx is not None else 0.0
    overall_peak_db = (round(float(20 * np.log10(highest_sfx_peak / highest_voice_peak)), 2)
                       if highest_sfx_peak and highest_voice_peak else None)
    return {"status": status, "detail": detail, "speech_band_hz": list(BAND), "minimum_db": MIN_VOICE_DB,
            "sfx_vs_voice_peak_db": overall_peak_db,
            "sfx_peak_basis": "dry stems before final normalization" if sfx is not None else "SFX stem unavailable",
            "lines": rows}


def report_from_stems(cut: Path, voice_stem: Path, voice_timing: Path, sfx_stem: Path | None = None) -> dict:
    """Read aligned narration-master windows, as written by tools.localize.align_master."""
    voice = read_audio(voice_stem)
    timing = json.loads(voice_timing.read_text())
    lines = []
    for i, row in enumerate(timing.get("lines") or timing.get("chunks") or [], 1):
        start = float(row.get("start", row.get("start_s")))
        end = float(row.get("end", row.get("end_s")))
        if not (0 <= start < end <= len(voice) / SAMPLE_RATE + 0.005):
            raise ValueError(f"narration timing lies outside the stem in {voice_timing}, line {i}")
        lines.append((row.get("n", i), start, voice[round(start * SAMPLE_RATE):round(end * SAMPLE_RATE)]))
    sfx = read_audio(sfx_stem) if sfx_stem is not None else None
    return measure_voice_over_mix(cut, lines, sfx)


def read_mix_report(cut: Path) -> dict | None:
    report_path = cut.with_suffix(".mix.json")
    if report_path.is_file():
        record = json.loads(report_path.read_text())
        if not isinstance(record, dict):
            raise ValueError(f"invalid mix report {report_path}")
        if record.get("cut_sha256") == sha256_file(cut):
            report = record.get("voice_over_mix")
            if (not isinstance(report, dict) or report.get("status") not in ("pass", "warn", "fail")
                    or not isinstance(report.get("detail"), str)):
                raise ValueError(f"invalid voice measurement in {report_path}")
            return report
    return None


def add_stem_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--voice-stem", type=Path, help="the dry narration stem on the cut clock")
    parser.add_argument("--voice-timing", type=Path, help="aligned narration timeline JSON with line start/end times")
    parser.add_argument("--sfx-stem", type=Path, help="optional placed effects stem on the dry narration's clock and gain")


def check_stem_arguments(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if any((args.voice_stem, args.voice_timing, args.sfx_stem)) and not (args.voice_stem and args.voice_timing):
        parser.error("stem measurements need both --voice-stem and --voice-timing")


def detect_drop(path, sr=48000, lo_s=2.0, hi_s=12.0):
    x = wav(path, sr); hop = sr // 20
    rms = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2)) for i in range(0, len(x) - hop, hop)])
    jump = np.diff(np.convolve(rms, np.ones(4) / 4, mode="same"))
    lo, hi = int(lo_s * 20), int(min(len(jump), hi_s * 20))
    return (lo + int(np.argmax(jump[lo:hi])) + 1) / 20


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--config", type=Path)
    source.add_argument("--cut", type=Path)
    add_stem_arguments(ap)
    a = ap.parse_args()
    check_stem_arguments(ap, a)
    if a.cut:
        if not a.voice_stem or not a.voice_timing:
            ap.error("--cut needs --voice-stem and --voice-timing")
        report = report_from_stems(a.cut, a.voice_stem, a.voice_timing, a.sfx_stem)
        print(json.dumps(report, indent=2))
        sys.exit(1 if report["status"] == "fail" else 0)
    if a.voice_stem or a.voice_timing or a.sfx_stem:
        ap.error("stem options require --cut")
    base = a.config.resolve().parent
    c = json.loads(a.config.read_text())
    P = lambda p: (base / p).resolve()
    total = float(c["total_s"])
    if "timing" in c:
        t = json.loads(P(c["timing"]).read_text())
        tdir = P(c["timing"]).parent
        def find(f):
            f = Path(f)
            for cand in ([f] if f.is_absolute() else [_ws_root() / f, tdir / f, tdir / f.name]):
                if cand.exists():
                    return cand
            sys.exit(f"narration file not found: {f} (looked under the workspace root and beside {c['timing']})")
        narr = [(find(l["file"]), l["start_s"]) for l in t["lines"]]
    else:
        narr = [(P(f), s) for f, s in c["narration"]]
    if not narr:
        sys.exit("no narration lines in the config")
    m = c.get("music")  # null or absent: the clean cut (voice and SFX) for platforms that add in-app music
    if m:
        mfile = P(m["file"])
        drop = m.get("drop_in_file_s"); drop = detect_drop(mfile) if drop is None else drop
        shift = m["drop_at_s"] - drop
    else:
        drop = shift = 0.0
    sfx = c.get("sfx", []); sdir = P(c.get("sfx_dir", "."))
    names = sorted({s[0] for s in sfx})
    pk = {}
    if names:
        rows = json.loads(subprocess.check_output([sys.executable, str(PEAKS), "--json", *[str(sdir / f"{n}.mp3") for n in names]]))
        # keyed by the name as given ("ui-pop/<file>" works too), so a folder in the name keeps its peak placement
        by_path = {Path(r["file"]).resolve(): r["peak_s"] for r in rows}
        pk = {n: by_path.get((sdir / f"{n}.mp3").resolve(), 0.0) for n in names}
    ins, fc = ["-i", str(P(c["picture"]))], []
    for i, (f, s) in enumerate(narr, 1):
        ins += ["-i", str(f)]; fc.append(f"[{i}:a]aresample=48000,adelay={int(s * 1000)}:all=1[n{i}]")
    k = len(narr) + 1
    fc.append("".join(f"[n{i}]" for i in range(1, k)) + f"amix=inputs={len(narr)}:normalize=0,apad,atrim=0:{total}[narr]")
    if m:
        ins += ["-i", str(mfile)]
        pre = f"atrim=start={-shift:.3f}," if shift < 0 else ""
        dly = f"adelay={int(shift * 1000)}:all=1," if shift > 0 else ""
        # a loop Short never fades: its last frame plays straight into its first (lib/motion/seam.py audio_fades_out)
        tail = "" if c.get("loop") else f",afade=t=out:st={total - 0.8}:d=0.8"
        fc.append(f"[{k}:a]aresample=48000,{pre}asetpts=PTS-STARTPTS,{dly}volume={m.get('gain_db', -15)}dB,apad,atrim=0:{total}"
                  f"{tail}[mus]")
        fc.append("[narr]asplit=2[narr1][key]")
        dk = m.get("duck") or {}  # optional {"threshold", "ratio", "release_ms"}: a lighter duck keeps the bed steady between phrases
        fc.append(f"[mus][key]sidechaincompress=threshold={dk.get('threshold', 0.03)}:ratio={dk.get('ratio', 6)}:attack=20:release={dk.get('release_ms', 250)}[musd]")
        j, mixn, beds = k + 1, [], "[narr1][musd]"
    else:
        j, mixn, beds = k, [], "[narr]"
    for name, t0, db in (x[:3] for x in sfx):  # an optional fourth value is the cue's reason (video editor shows it)
        ins += ["-i", str(sdir / f"{name}.mp3")]
        lead = t0 - pk.get(name, 0.0)  # negative: the peak comes later than t0 allows, so trim the head instead
        place = f"adelay={int(lead * 1000)}:all=1" if lead >= 0 else f"atrim=start={-lead:.3f},asetpts=PTS-STARTPTS"
        fc.append(f"[{j}:a]aresample=48000,{place},volume={db}dB[s{j}]")
        mixn.append(f"[s{j}]"); j += 1
    if mixn:
        fc.append("".join(mixn) + f"amix=inputs={len(mixn)}:normalize=0,asplit[sfx_mix][sfx_report]")
        beds += "[sfx_mix]"
    fc.append(beds + f"amix=inputs={beds.count('[')}:normalize=0,atrim=0:{total},"
              f"loudnorm=I={c.get('lufs', -14)}:TP=-1.5:LRA=11[a]")
    out = P(c["out"]); out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        sfx_path = Path(tmp) / "sfx.wav"
        sfx_output = ["-map", "[sfx_report]", "-c:a", "pcm_f32le", "-t", str(total), str(sfx_path)] if mixn else []
        subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(fc), "-map", "0:v", "-map", "[a]",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", str(total),
                        "-movflags", "+faststart", str(out), *sfx_output], check=True)
        placed_sfx = read_audio(sfx_path) if mixn else np.empty((0, 2))
        # The mixer rounds the placement down to whole milliseconds, just as adelay does.
        lines = ((i, int(start * 1000) / 1000, read_audio(path)) for i, (path, start) in enumerate(narr, 1))
        voice_report = measure_voice_over_mix(out, lines, placed_sfx)
    report_path = out.with_suffix(".mix.json")
    report_path.write_text(json.dumps({"cut_sha256": sha256_file(out), "voice_over_mix": voice_report}, indent=2) + "\n")
    print(json.dumps({"out": str(out), "drop_in_file_s": round(drop, 2), "music_shift_s": round(shift, 2),
                      "sfx": len(sfx), "mix_report": str(report_path), "voice_over_mix": voice_report["status"]}))


if __name__ == "__main__":
    main()
