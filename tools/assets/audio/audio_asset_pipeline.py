#!/usr/bin/env python3
"""Create and verify governed audio assets without hosted provider calls."""

from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import engine_root


import argparse
import json
import math
import random
import re
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path


SAMPLE_RATE = 48_000
BIT_DEPTH = 24
CHANNELS = 2
VARIANTS = ("paper-settle", "felt-registration", "graphite-brush", "quiet-index")
SOOTHING_PAPER_VARIANTS = ("soft-paper-settle", "felt-paper-rest", "hushed-page-close")


from tools.shared.hashing import sha256_file as sha256  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    synthesize = commands.add_parser("synthesize-sonic-logo")
    synthesize.add_argument("--output-dir", type=Path, required=True)
    synthesize.add_argument("--duration", type=float, default=0.8)
    synthesize.add_argument("--seed", type=int, default=20260720)
    synthesize.add_argument("--design-system", type=Path)

    soothing = commands.add_parser("synthesize-soothing-paper")
    soothing.add_argument("--output-dir", type=Path, required=True)
    soothing.add_argument("--duration", type=float, default=0.8)
    soothing.add_argument("--seed", type=int, default=20260721)
    soothing.add_argument("--design-system", type=Path)

    verify = commands.add_parser("verify")
    verify.add_argument("--manifest", type=Path, required=True)
    verify.add_argument("--report", type=Path, required=True)

    audit = commands.add_parser("audit-library")
    audit.add_argument("--library-dir", type=Path, required=True)
    audit.add_argument("--report", type=Path, required=True)
    return parser.parse_args()


def load_design_system(path: Path | None) -> dict:
    default = engine_root() / "tools/editing/legacy/remotion/public/active-design-system.json"
    resolved = (path or default).expanduser().resolve()
    profile = json.loads(resolved.read_text(encoding="utf-8"))
    creator = profile.get("identity", {}).get("creator_name")
    if not profile.get("profile_id") or not profile.get("release") or not creator:
        raise ValueError(f"invalid design-system identity: {resolved}")
    return profile


def envelope(time_s: float, start: float, attack: float, hold: float, release: float) -> float:
    local = time_s - start
    if local < 0 or local >= attack + hold + release:
        return 0.0
    if local < attack:
        return local / max(attack, 1e-9)
    if local < attack + hold:
        return 1.0
    return 1.0 - (local - attack - hold) / max(release, 1e-9)


def one_pole_lowpass(values: list[float], cutoff: float) -> list[float]:
    alpha = 1.0 - math.exp(-2.0 * math.pi * cutoff / SAMPLE_RATE)
    output: list[float] = []
    state = 0.0
    for value in values:
        state += alpha * (value - state)
        output.append(state)
    return output


def one_pole_highpass(values: list[float], cutoff: float) -> list[float]:
    low = one_pole_lowpass(values, cutoff)
    return [value - base for value, base in zip(values, low)]


def layer_paper(
    count: int,
    rng: random.Random,
    strength: float = 1.0,
    start: float = 0.02,
    hold: float = 0.18,
    release: float = 0.16,
) -> list[float]:
    raw = [rng.uniform(-1.0, 1.0) for _ in range(count)]
    textured = one_pole_highpass(one_pole_lowpass(raw, 5_800), 650)
    values: list[float] = []
    for index, value in enumerate(textured):
        time_s = index / SAMPLE_RATE
        body = envelope(time_s, start, 0.04, hold, release)
        grain = 0.76 + 0.24 * math.sin(2 * math.pi * 17.0 * time_s + 0.4)
        values.append(value * body * grain * 0.20 * strength)
    return values


def layer_registration(count: int, rng: random.Random, style: str) -> list[float]:
    values = [0.0] * count
    settings = {
        "paper-settle": (0.365, (310.0, 610.0), (0.18, 0.08), 76.0, 0.10, 0.06),
        "felt-registration": (0.380, (520.0, 980.0), (0.17, 0.07), 92.0, 0.07, 0.07),
        "graphite-brush": (0.350, (720.0, 1_440.0), (0.08, 0.03), 110.0, 0.04, 0.05),
        "quiet-index": (0.385, (430.0, 840.0), (0.11, 0.04), 105.0, 0.035, 0.045),
    }
    start, frequencies, weights, decay, noise_amount, output_gain = settings[style]
    for index in range(count):
        time_s = index / SAMPLE_RATE - start
        if 0.0 <= time_s <= 0.08:
            tone = sum(weight * math.sin(2 * math.pi * frequency * time_s) for frequency, weight in zip(frequencies, weights))
            transient = rng.uniform(-1.0, 1.0) * math.exp(-135.0 * time_s) * noise_amount
            values[index] = (tone * math.exp(-decay * time_s) + transient) * output_gain
    return values


def layer_air_release(count: int, rng: random.Random, style: str) -> list[float]:
    """Return an unpitched material tail; never a logo-tone resolve."""
    if style in {"paper-settle", "quiet-index"}:
        return [0.0] * count
    raw = [rng.uniform(-1.0, 1.0) for _ in range(count)]
    textured = one_pole_highpass(one_pole_lowpass(raw, 2_600), 900)
    start, strength = (0.37, 0.018) if style == "felt-registration" else (0.30, 0.014)
    return [
        value * envelope(index / SAMPLE_RATE, start, 0.025, 0.02, 0.16) * strength
        for index, value in enumerate(textured)
    ]


def layer_soothing_paper(count: int, rng: random.Random, style: str) -> list[float]:
    """A softer paper body with less brittle high-frequency grain."""
    settings = {
        "soft-paper-settle": (0.025, 0.19, 0.20, 2_900.0, 210.0, 0.105),
        "felt-paper-rest": (0.035, 0.17, 0.22, 2_450.0, 170.0, 0.095),
        "hushed-page-close": (0.018, 0.23, 0.18, 2_150.0, 150.0, 0.086),
    }
    start, hold, release, low_cut, high_cut, gain = settings[style]
    raw = [rng.uniform(-1.0, 1.0) for _ in range(count)]
    textured = one_pole_highpass(one_pole_lowpass(raw, low_cut), high_cut)
    values: list[float] = []
    for index, value in enumerate(textured):
        time_s = index / SAMPLE_RATE
        body = envelope(time_s, start, 0.07, hold, release)
        slow_grain = 0.88 + 0.12 * math.sin(2 * math.pi * 8.0 * time_s + 0.2)
        values.append(value * body * slow_grain * gain)
    return values


def layer_felt_contact(count: int, rng: random.Random, style: str) -> list[float]:
    """A muted material contact, intentionally not a click, chime, or tonal bump."""
    settings = {
        "soft-paper-settle": (0.335, 0.050, 1_450.0, 240.0, 0.030),
        "felt-paper-rest": (0.350, 0.060, 1_100.0, 190.0, 0.027),
        "hushed-page-close": (0.315, 0.072, 900.0, 140.0, 0.022),
    }
    start, release, low_cut, high_cut, gain = settings[style]
    raw = [rng.uniform(-1.0, 1.0) for _ in range(count)]
    contact = one_pole_highpass(one_pole_lowpass(raw, low_cut), high_cut)
    return [
        value * envelope(index / SAMPLE_RATE, start, 0.018, 0.0, release) * gain
        for index, value in enumerate(contact)
    ]


def peak_normalize(stems: dict[str, list[float]], peak: float = 0.28) -> dict[str, list[float]]:
    mixed = [sum(stem[index] for stem in stems.values()) for index in range(len(next(iter(stems.values()))))]
    maximum = max(max(abs(value) for value in mixed), 1e-9)
    gain = min(1.0, peak / maximum)
    normalized = {name: [math.tanh(value * gain * 1.12) / math.tanh(1.12) for value in values] for name, values in stems.items()}
    normalized["full-mix"] = [sum(normalized[name][index] for name in stems) for index in range(len(mixed))]
    final_max = max(max(abs(value) for value in normalized["full-mix"]), 1e-9)
    trim = min(1.0, peak / final_max)
    return {name: [value * trim for value in values] for name, values in normalized.items()}


def write_pcm24(path: Path, mono: list[float], stereo_offset: int = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    maximum = (1 << 23) - 1
    frames = bytearray()
    for index, left in enumerate(mono):
        right_index = max(0, min(len(mono) - 1, index - stereo_offset))
        right = mono[right_index]
        for sample in (left, right):
            integer = max(-maximum, min(maximum, int(round(sample * maximum))))
            if integer < 0:
                integer += 1 << 24
            frames.extend(struct.pack("<I", integer)[:3])
    with wave.open(str(path), "wb") as output:
        output.setnchannels(CHANNELS)
        output.setsampwidth(3)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(bytes(frames))


def pcm24_metrics(path: Path) -> dict:
    with wave.open(str(path), "rb") as source:
        if source.getsampwidth() != 3:
            raise ValueError(f"expected 24-bit PCM WAV: {path}")
        frame_rate = source.getframerate()
        channels = source.getnchannels()
        frames = source.readframes(source.getnframes())
    samples: list[float] = []
    step = 3 * channels
    maximum = float((1 << 23) - 1)
    for offset in range(0, len(frames), step):
        channel_values = []
        for channel in range(channels):
            raw = frames[offset + channel * 3 : offset + channel * 3 + 3]
            integer = int.from_bytes(raw, byteorder="little", signed=False)
            if integer & (1 << 23):
                integer -= 1 << 24
            channel_values.append(integer / maximum)
        samples.append(sum(channel_values) / len(channel_values))
    if not samples:
        return {"energy_peak_time_s": 0.0, "last_100ms_peak_dbfs": -120.0}
    window = max(1, int(round(frame_rate * 0.01)))
    rms_windows = []
    for start in range(0, len(samples), window):
        values = samples[start : start + window]
        rms = math.sqrt(sum(value * value for value in values) / len(values))
        rms_windows.append(rms)
    peak_window = max(range(len(rms_windows)), key=rms_windows.__getitem__)
    tail = samples[-min(len(samples), int(round(frame_rate * 0.1))) :]
    tail_peak = max(abs(value) for value in tail)
    return {
        "energy_peak_time_s": round(peak_window * window / frame_rate, 4),
        "last_100ms_peak_dbfs": round(20.0 * math.log10(max(tail_peak, 1e-6)), 2),
    }


def synthesize(output_dir: Path, duration: float, seed: int, design_system: dict) -> dict:
    if duration < 0.6 or duration > 0.8:
        raise ValueError("sonic-logo duration must be between 0.6 and 0.8 seconds")
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    count = int(round(duration * SAMPLE_RATE))
    manifest: dict = {
        "schema_version": 1,
        "asset_id": "AV-002",
        "status": "proofing",
        "title": f"{design_system['display_name']} soft sonic identity auditions",
        "sample_rate_hz": SAMPLE_RATE,
        "bit_depth": BIT_DEPTH,
        "channels": CHANNELS,
        "duration_s": duration,
        "provider": "local-deterministic",
        "model": None,
        "seed": seed,
        "cost_usd": 0.0,
        "design_system": {"profile_id": design_system["profile_id"], "release": design_system["release"]},
        "provenance": {"owner": design_system["identity"]["creator_name"], "source": "Original procedural synthesis", "source_url": None},
        "rights": {"status": "owned", "note": "Original local synthesis for the profile owner; no donor audio samples used."},
        "variants": [],
    }
    for variant_index, variant in enumerate(VARIANTS):
        rng = random.Random(seed + variant_index * 101)
        paper_settings = {
            "paper-settle": (0.70, 0.02, 0.16, 0.17),
            "felt-registration": (0.58, 0.03, 0.15, 0.17),
            "graphite-brush": (0.50, 0.01, 0.22, 0.18),
            "quiet-index": (0.36, 0.05, 0.12, 0.13),
        }[variant]
        stems = {
            "paper": layer_paper(count, rng, *paper_settings),
            "registration": layer_registration(count, rng, variant),
            "resolve": layer_air_release(count, rng, variant),
        }
        rendered = peak_normalize(stems)
        files = []
        for stem_name, samples in rendered.items():
            filename = f"{variant}--{stem_name}.wav"
            path = output_dir / filename
            write_pcm24(path, samples, stereo_offset=7 if stem_name == "paper" else 0)
            files.append({"role": stem_name, "filename": filename, "sha256": sha256(path)})
        manifest["variants"].append(
            {
                "variant": variant,
                "creative_note": {
                    "paper-settle": "Paper movement ending in a damped card settle; no pitched tail.",
                    "felt-registration": "Soft paper, a felted registration tick, and a faint unpitched air release.",
                    "graphite-brush": "Longer dry texture with a brush-like punctuation; no impact or tone.",
                    "quiet-index": "Minimal paper and one restrained index tick; silence immediately after.",
                }[variant],
                "files": files,
            }
        )
    manifest_path = output_dir / "sonic-identity-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {"manifest": str(manifest_path), "variants": len(VARIANTS), "files": len(VARIANTS) * 4}


def synthesize_soothing_paper(output_dir: Path, duration: float, seed: int, design_system: dict) -> dict:
    if duration < 0.6 or duration > 0.8:
        raise ValueError("sonic-logo duration must be between 0.6 and 0.8 seconds")
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    count = int(round(duration * SAMPLE_RATE))
    manifest: dict = {
        "schema_version": 1,
        "asset_id": "AV-002",
        "revision": "v0.3-soothing-paper",
        "status": "proofing",
        "title": f"{design_system['display_name']} soothing paper-settle refinements",
        "review_basis": "The selected paper-settle direction requested a softer, more soothing replacement.",
        "sample_rate_hz": SAMPLE_RATE,
        "bit_depth": BIT_DEPTH,
        "channels": CHANNELS,
        "duration_s": duration,
        "provider": "local-deterministic",
        "model": None,
        "seed": seed,
        "cost_usd": 0.0,
        "design_system": {"profile_id": design_system["profile_id"], "release": design_system["release"]},
        "provenance": {"owner": design_system["identity"]["creator_name"], "source": "Original procedural synthesis", "source_url": None},
        "rights": {"status": "owned", "note": "Original local synthesis for the profile owner; no donor audio samples used."},
        "variants": [],
    }
    notes = {
        "soft-paper-settle": "Recommended: warm paper movement, a muted felt contact, and immediate silence.",
        "felt-paper-rest": "Softer and darker: restrained paper with an even more cushioned landing.",
        "hushed-page-close": "Most minimal: a quiet page movement with a barely perceptible material close.",
    }
    for variant_index, variant in enumerate(SOOTHING_PAPER_VARIANTS):
        rng = random.Random(seed + variant_index * 131)
        stems = {
            "paper": layer_soothing_paper(count, rng, variant),
            "registration": layer_felt_contact(count, rng, variant),
            "resolve": [0.0] * count,
        }
        rendered = peak_normalize(stems, peak=0.16)
        files = []
        for stem_name, samples in rendered.items():
            filename = f"{variant}--{stem_name}.wav"
            path = output_dir / filename
            write_pcm24(path, samples, stereo_offset=5 if stem_name == "paper" else 0)
            files.append({"role": stem_name, "filename": filename, "sha256": sha256(path)})
        manifest["variants"].append({"variant": variant, "creative_note": notes[variant], "files": files})
    manifest_path = output_dir / "sonic-identity-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {
        "manifest": str(manifest_path),
        "variants": len(SOOTHING_PAPER_VARIANTS),
        "files": len(SOOTHING_PAPER_VARIANTS) * 4,
    }


def probe(path: Path) -> dict:
    ffprobe = shutil.which("ffprobe")
    ffmpeg = shutil.which("ffmpeg")
    if not ffprobe or not ffmpeg:
        raise RuntimeError("ffmpeg and ffprobe are required")
    inspected = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_name,sample_rate,channels,bits_per_raw_sample:format=duration", "-of", "json", str(path)],
        check=False,
        capture_output=True,
        text=True,
    )
    if inspected.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path.name}: {inspected.stderr.strip()}")
    payload = json.loads(inspected.stdout)
    measured = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(path), "-af", "loudnorm=I=-14:TP=-1:LRA=7:print_format=json", "-f", "null", "-"],
        check=False,
        capture_output=True,
        text=True,
    )
    block = re.search(r"\{\s*\"input_i\".*?\}", measured.stderr, re.DOTALL)
    loudness = json.loads(block.group(0)) if block else {}
    stream = payload.get("streams", [{}])[0]
    return {
        "duration_s": float(payload.get("format", {}).get("duration", 0.0)),
        "codec": stream.get("codec_name"),
        "sample_rate_hz": int(stream.get("sample_rate", 0)),
        "channels": stream.get("channels"),
        "bit_depth": int(stream.get("bits_per_raw_sample") or 0),
        "integrated_lufs": float(loudness["input_i"]) if loudness.get("input_i") not in (None, "-inf") else None,
        "true_peak_dbtp": float(loudness["input_tp"]) if loudness.get("input_tp") not in (None, "-inf") else None,
        **pcm24_metrics(path),
    }


def verify(manifest_path: Path, report_path: Path) -> dict:
    manifest_path = manifest_path.expanduser().resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[dict] = []
    files: list[dict] = []
    for variant in manifest.get("variants", []):
        roles = {item.get("role") for item in variant.get("files", [])}
        if roles != {"paper", "registration", "resolve", "full-mix"}:
            errors.append({"code": "missing_stems", "variant": variant.get("variant"), "roles": sorted(role for role in roles if role)})
        for item in variant.get("files", []):
            path = manifest_path.parent / item.get("filename", "")
            if not path.is_file():
                errors.append({"code": "missing_file", "path": str(path)})
                continue
            metadata = probe(path)
            actual_hash = sha256(path)
            checks = {
                "sha256": actual_hash == item.get("sha256"),
                "sample_rate": metadata["sample_rate_hz"] == SAMPLE_RATE,
                "channels": metadata["channels"] == CHANNELS,
                "bit_depth": metadata["bit_depth"] == BIT_DEPTH,
                "duration": abs(metadata["duration_s"] - float(manifest.get("duration_s", 0.0))) <= 0.002,
                "true_peak": metadata["true_peak_dbtp"] is None or metadata["true_peak_dbtp"] <= -1.0,
                "no_late_energy_peak": metadata["energy_peak_time_s"] <= 0.55,
                "quiet_final_100ms": metadata["last_100ms_peak_dbfs"] <= -30.0,
            }
            if not all(checks.values()):
                errors.append({"code": "technical_gate_failed", "path": path.name, "checks": checks})
            files.append({"variant": variant.get("variant"), "role": item.get("role"), "path": path.name, "sha256": actual_hash, "metadata": metadata, "checks": checks})
    report = {
        "schema_version": 1,
        "manifest": str(manifest_path),
        "valid": not errors,
        "measurement_boundary": "Short identity cues are not mastered by isolated integrated LUFS; true peak and full-sequence listening remain required.",
        "files": files,
        "errors": errors,
        "human_checks_pending": ["complete cold-open playback", "ten-repeat fatigue", "phone", "laptop", "headphones", "mono", "speech intelligibility"],
    }
    report_path = report_path.expanduser().resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return {"valid": not errors, "files": len(files), "errors": len(errors), "report": str(report_path)}


def audit_library(library_dir: Path, report_path: Path) -> dict:
    library_dir = library_dir.expanduser().resolve()
    manifest_path = library_dir / "manifest.json"
    credits_path = library_dir / "CREDITS.md"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    missing: list[dict] = []
    files: list[dict] = []
    for path in sorted(library_dir.glob("*")):
        if path.suffix.lower() not in {".wav", ".mp3", ".flac", ".aif", ".aiff", ".m4a", ".ogg"}:
            continue
        records = [value for value in manifest.values() if isinstance(value, dict) and value.get("file") == path.name]
        record = records[0] if records else {}
        required = {"source_url": record.get("source_url"), "creator": record.get("creator"), "license": record.get("license"), "license_url": record.get("license_url")}
        absent = sorted(key for key, value in required.items() if not value)
        if absent:
            missing.append({"file": path.name, "missing": absent})
        files.append({"file": path.name, "sha256": sha256(path), "manifest_record": bool(record), "intake_ready": not absent})
    report = {
        "schema_version": 1,
        "library": str(library_dir),
        "copy_allowed": bool(files) and not missing and credits_path.is_file(),
        "decision": "copy" if bool(files) and not missing and credits_path.is_file() else "do-not-copy",
        "reason": "Per-file provenance and license fields are required before binary intake.",
        "collection_credits_present": credits_path.is_file(),
        "files": files,
        "missing_provenance": missing,
    }
    report_path = report_path.expanduser().resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return {"copy_allowed": report["copy_allowed"], "files": len(files), "blocked": len(missing), "report": str(report_path)}


def main() -> int:
    args = parse_args()
    if args.command == "synthesize-sonic-logo":
        result = synthesize(args.output_dir, args.duration, args.seed, load_design_system(args.design_system))
    elif args.command == "synthesize-soothing-paper":
        result = synthesize_soothing_paper(args.output_dir, args.duration, args.seed, load_design_system(args.design_system))
    elif args.command == "verify":
        result = verify(args.manifest, args.report)
    else:
        result = audit_library(args.library_dir, args.report)
    print(json.dumps(result))
    if args.command == "verify" and not result["valid"]:
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, json.JSONDecodeError, OSError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
