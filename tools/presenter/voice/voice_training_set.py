#!/usr/bin/env python3
"""Audit and build the training set for a professional voice clone (HeyGen Voice 1 PVC; also fits ElevenLabs).

    voice_training_set.py audit <file-or-dir> [...] [--transcribe] [--terms terms.yaml] [--json]
    voice_training_set.py build <file-or-dir> [...] --out <dir>

audit measures every file against HeyGen's professional-clone rules (1-10 files of one speaker, 20+ minutes in
total and 30-120 recommended, at most 200 MB per uploaded asset, silence counts toward the minutes so trim it)
and against what made Sid's clones sound wrong before:

    integrated loudness and true peak     (ffmpeg ebur128; the October set was levelled to -20 LUFS)
    clip_share                            samples at or above full scale
    silence_share, longest_gap_s          ffmpeg silencedetect at -45 dB for 0.7 s
    tail_band, hiband                     the same room-tail and 4 kHz+ hiss measures as voice_qa.py

--transcribe runs local whisper-cli (free) on each file and saves <file>.txt next to it; with --terms it reports
which listed names, brands and phrases the set already says and which it is missing. Whisper hears names badly,
so a "missing" term is a prompt to check by ear, not proof.

build writes one 44.1 kHz 16-bit mono WAV per input (or per a+b join) into --out, high-passed at 70 Hz, levelled with plain gain to
-20 LUFS (true peak under -1 dBFS), with every silence longer than 0.7 s cut down to 0.35 s, and checks the HeyGen limits on the result. It never touches the inputs. It cannot tell a second speaker
or a synthetic voice from Sid: only Sid's own real speech goes in (never ElevenLabs or HeyGen output).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

AUDIO = {'.wav', '.mp3', '.m4a', '.flac', '.aac', '.ogg'}
MAX_FILES, MIN_MIN, REC_MIN, REC_MAX, MAX_MB = 10, 20, 30, 120, 200
TAIL_MAX, HIBAND_MAX = 0.255, 0.007   # voice_qa.py thresholds; raw human speech normally sits well under them
WHISPER_MODEL = Path.home() / '.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin'


def files_from(paths: list[Path]) -> list[Path]:
    out = []
    for p in paths:
        # a folder's earlier takes (<name>.takeN.wav, kept by voice_recorder.py) are skipped; name them to use them
        out += sorted(f for f in p.iterdir() if f.suffix.lower() in AUDIO and not re.search(r'\.take\d+$', f.stem)) if p.is_dir() else [p]
    return out


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(f: Path) -> dict:
    r = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_name,sample_rate,channels',
             '-of', 'json', str(f)])
    d = json.loads(r.stdout)
    s = (d.get('streams') or [{}])[0]
    return dict(codec=s.get('codec_name'), sample_rate=int(s.get('sample_rate', 0)), channels=s.get('channels'),
                duration_s=round(float(d['format']['duration']), 1), size_mb=round(f.stat().st_size / 1e6, 1))


def loudness(f: Path) -> dict:
    err = run(['ffmpeg', '-nostats', '-i', str(f), '-af', 'ebur128=peak=true', '-f', 'null', '-']).stderr
    tail = err[err.rfind('Summary:'):]
    i = re.search(r'I:\s+(-?[\d.]+) LUFS', tail)
    tp = re.search(r'Peak:\s+(-?[\d.]+) dBFS', tail)
    return dict(lufs=float(i.group(1)) if i else None, true_peak_db=float(tp.group(1)) if tp else None)


def silences(f: Path, db: int = -45, dur: float = 0.7) -> list[float]:
    err = run(['ffmpeg', '-nostats', '-i', str(f), '-af', f'silencedetect=n={db}dB:d={dur}', '-f', 'null', '-']).stderr
    return [float(x) for x in re.findall(r'silence_duration: ([\d.]+)', err)]


def pcm(f: Path, sr: int = 16000) -> np.ndarray:
    b = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(f), '-ac', '1', '-ar', str(sr), '-f', 's16le', '-'],
                       capture_output=True, check=True).stdout
    return np.frombuffer(b, np.int16).astype(float) / 32768


def room(f: Path) -> dict:
    x = pcm(f)
    clip = float((np.abs(x) >= 0.999).mean())
    fr = x[: len(x) // 160 * 160].reshape(-1, 160)
    e = 10 * np.log10((fr ** 2).mean(1) + 1e-12)
    pk = np.percentile(e, 95)
    tail = float(((e < pk - 20) & (e > pk - 45)).mean())
    spec = np.abs(np.fft.rfft(fr * np.hanning(160), axis=1)) ** 2
    return dict(tail_band=round(tail, 3), hiband=round(float(spec[:, 40:].sum() / spec.sum()), 4),
                clip_share=round(clip, 6))


def transcribe(f: Path) -> str:
    txt = f.with_suffix(f.suffix + '.txt')
    if txt.exists():
        return txt.read_text()
    wav = Path('/tmp') / f'vts-{f.stem}.wav'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(f), '-ac', '1', '-ar', '16000', str(wav)], check=True)
    subprocess.run(['whisper-cli', '-m', str(WHISPER_MODEL), '-f', str(wav), '-l', 'en', '-otxt',
                    '-of', str(txt.with_suffix('')), '-np'], check=True, capture_output=True)
    wav.unlink(missing_ok=True)
    return txt.read_text()


def load_terms(p: Path) -> dict[str, list[str]]:
    import yaml  # noqa: PLC0415
    d = yaml.safe_load(p.read_text()) or {}
    return {k: [str(t) for t in v] for k, v in (d.get('terms') or {}).items()}


def coverage(text: str, terms: dict[str, list[str]]) -> dict:
    low = text.lower()
    out = {}
    for group, items in terms.items():
        said = [t for t in items if re.search(r'(?<![a-z0-9])' + re.escape(t.lower()) + r'(?![a-z0-9])', low)]
        out[group] = dict(said=said, missing=[t for t in items if t not in said])
    return out


def flags(r: dict) -> list[str]:
    w = []
    if r['size_mb'] > MAX_MB:
        w.append(f"over {MAX_MB} MB")
    if r['channels'] and r['channels'] > 1:
        w.append('stereo (one speaker: fold to mono)')
    if r['sample_rate'] and r['sample_rate'] < 44100:
        w.append(f"{r['sample_rate']} Hz (44.1 kHz or more preferred)")
    if r['codec'] in ('mp3', 'aac', 'opus', 'vorbis'):
        w.append(f"lossy {r['codec']} (a lossless original is better if one exists)")
    if r['lufs'] is not None and not -23 <= r['lufs'] <= -16:
        w.append(f"loudness {r['lufs']} LUFS (aim -20 +/- 3)")
    if r['true_peak_db'] is not None and r['true_peak_db'] > -1:
        w.append(f"true peak {r['true_peak_db']} dBFS (keep under -1)")
    if r['clip_share'] > 1e-5:
        w.append('clipping')
    if r['silence_share'] > 0.15:
        w.append(f"{round(r['silence_share'] * 100)}% silence (trim: it counts toward the minutes)")
    if r['tail_band'] > TAIL_MAX:
        w.append(f"room tail {r['tail_band']} (> {TAIL_MAX}: echo the clone will copy)")
    if r['hiband'] > HIBAND_MAX:
        w.append(f"hiss {r['hiband']} (> {HIBAND_MAX})")
    return w


def audit(a) -> int:
    fs = files_from(a.paths)
    rows = []
    for f in fs:
        r = dict(file=str(f), **probe(f), **loudness(f), **room(f))
        gaps = silences(f)
        r['silence_share'] = round(sum(gaps) / r['duration_s'], 3) if r['duration_s'] else 0
        r['longest_gap_s'] = round(max(gaps), 1) if gaps else 0
        r['flags'] = flags(r)
        rows.append(r)
        print(f"  measured {f.name}", file=sys.stderr, flush=True)
    total = sum(r['duration_s'] for r in rows) / 60
    speech = sum(r['duration_s'] * (1 - r['silence_share']) for r in rows) / 60
    setw = []
    if len(rows) > MAX_FILES:
        setw.append(f'{len(rows)} files: HeyGen takes at most {MAX_FILES} per voice (merge some)')
    if speech < MIN_MIN:
        setw.append(f'{speech:.1f} min of speech: HeyGen needs {MIN_MIN}+')
    elif speech < REC_MIN:
        setw.append(f'{speech:.1f} min of speech: HeyGen recommends {REC_MIN}-{REC_MAX}')
    elif speech > REC_MAX:
        setw.append(f'{speech:.1f} min of speech: more than the {REC_MAX} HeyGen recommends')
    out = dict(files=rows, total_min=round(total, 1), speech_min=round(speech, 1), set_flags=setw)
    if a.transcribe:
        text = '\n'.join(transcribe(Path(r['file'])) for r in rows)
        out['words'] = len(text.split())
        if a.terms:
            out['coverage'] = coverage(text, load_terms(a.terms))
    if a.json:
        print(json.dumps(out, indent=1))
        return 0
    for r in rows:
        print(f"{Path(r['file']).name:28} {r['duration_s'] / 60:5.1f} min  {r['size_mb']:6.1f} MB  {r['codec']} "
              f"{r['sample_rate']} Hz  {r['lufs']} LUFS  tp {r['true_peak_db']}  silence {r['silence_share']:.0%}"
              f"  tail {r['tail_band']}  hiss {r['hiband']}")
        for w in r['flags']:
            print(f"    - {w}")
    print(f"\nSet: {len(rows)} files, {out['total_min']} min total, {out['speech_min']} min of speech")
    for w in setw:
        print(f"  - {w}")
    for g, c in (out.get('coverage') or {}).items():
        print(f"  {g}: says {len(c['said'])}/{len(c['said']) + len(c['missing'])}; missing: {', '.join(c['missing']) or '-'}")
    return 0


def build(a) -> int:
    # an argument "a.wav+b.wav" joins those files into one upload file (HeyGen takes at most 10)
    groups = [[Path(x) for x in str(p).split('+')] if '+' in str(p) else [p] for p in a.paths]
    fs = [g for p in groups for g in ([[f] for f in files_from(p)] if len(p) == 1 else [p])]
    if len(fs) > MAX_FILES:
        sys.exit(f'{len(fs)} inputs: HeyGen takes at most {MAX_FILES}; join some with "a.wav+b.wav"')
    a.out.mkdir(parents=True, exist_ok=True)
    total = 0.0
    trim = 'silenceremove=stop_periods=-1:stop_duration=0.7:stop_threshold=-45dB:stop_silence=0.35'
    for i, g in enumerate(fs, 1):
        dst = a.out / f'{i:02d}-{"+".join(f.stem for f in g)}.wav'
        raw = dst.with_suffix('.raw.wav')
        ins = [x for f in g for x in ('-i', str(f))]
        # a 70 Hz high-pass takes out room rumble (AC, traffic, stand thumps) below the voice; Sid's 2026-11 top-up
        # room tone was almost all under 100 Hz, and filtering it lifted the floor from ~34 to ~41 dB under speech
        hp = 'highpass=f=70:poles=2'
        join = (['-filter_complex', ''.join(f'[{k}:a]' for k in range(len(g))) + f'concat=n={len(g)}:v=0:a=1,{hp}']
                if len(g) > 1 else ['-af', hp])
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *ins, *join, '-ac', '1', '-ar', '44100', '-c:a', 'pcm_s24le',
                        str(raw)], check=True)
        # level first (plain gain to the October set's -20 LUFS, true peak kept under --peak: -1 dBFS for HeyGen, -3 for ElevenLabs), then trim the pauses,
        # so a quietly recorded take isn't cut at the -45 dB silence threshold
        lv = loudness(raw)
        gain = 0.0
        if lv['lufs'] is not None and lv['true_peak_db'] is not None:
            gain = min(-20 - lv['lufs'], a.peak - lv['true_peak_db'] + a.limit)
        # --denoise: light spectral noise reduction plus a soft gate in the pauses. On Sid's 2026-11 top-up it took the
        # 4-10 kHz hiss in pauses from ~29 to ~50 dB under speech while speech changed by <= 0.1 dB in every band.
        dn = 'afftdn=nr=10:nf=-60:tn=1,agate=threshold=0.01:range=0.1:ratio=2:attack=5:release=150,' if a.denoise else ''
        # --limit N: a soft limiter may take up to N dB off the loudest peaks, so quiet takes can reach the level
        # ElevenLabs asks for (-23 to -18 dB RMS) without breaking the peak ceiling
        lim = f'alimiter=limit={10 ** ((a.peak - 0.6) / 20):.4f}:attack=5:release=80:level=disabled,' if a.limit > 0 else ''
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(raw), '-af', f'volume={gain:.2f}dB,{lim}{dn}{trim}',
                        '-c:a', 'pcm_s16le', str(dst)], check=True)
        raw.unlink()
        p = probe(dst)
        total += p['duration_s']
        ok = 'ok' if p['size_mb'] <= MAX_MB else f'OVER {MAX_MB} MB'
        print(f"{dst.name:32} {p['duration_s'] / 60:5.1f} min  {p['size_mb']:6.1f} MB  gain {gain:+.1f} dB  {ok}")
    print(f"\n{len(fs)} files, {total / 60:.1f} min after silence trim -> {a.out}")
    if total / 60 < MIN_MIN:
        print(f'  - under {MIN_MIN} min: HeyGen will reject it')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('audit')
    p.add_argument('paths', nargs='+', type=Path)
    p.add_argument('--transcribe', action='store_true')
    p.add_argument('--terms', type=Path)
    p.add_argument('--json', action='store_true')
    b = sub.add_parser('build')
    b.add_argument('paths', nargs='+', type=Path)
    b.add_argument('--out', type=Path, required=True)
    b.add_argument('--peak', type=float, default=-1.0, help='true-peak ceiling in dBFS (HeyGen -1; ElevenLabs asks for -3)')
    b.add_argument('--limit', type=float, default=0.0, help='dB of peak limiting allowed to reach -20 LUFS (0 = plain gain only)')
    b.add_argument('--denoise', action='store_true', help='light noise reduction and a soft gate in the pauses')
    a = ap.parse_args()
    return audit(a) if a.cmd == 'audit' else build(a)


if __name__ == '__main__':
    sys.exit(main())
