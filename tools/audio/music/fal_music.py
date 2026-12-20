#!/usr/bin/env python3
"""Generate instrumental music beds in the cloud with ACE-Step (open source) on fal.ai. Nothing runs locally.

    tools/workspace/with-secrets.sh python3 fal_music.py --out-dir <VID>/assets/audio/music --duration 240 \
        --prompt "dark ambient underscore, ..." [--prompt "..."] [--seed 7]

One take per --prompt, written as music-bed--<n>--t01.wav plus a .json recipe (prompt, seed, endpoint, cost).
fal's ACE-Step endpoint caps a take at 240 s; extend a longer bed with extend_music_bed.py. Cost is about
$0.0002 per second of audio (about 5 cents for 4 minutes), billed to the fal account: tell Sid the total first.
Why cloud: local ACE-Step hung Sid's laptop (memory: no heavy local models). Why not popular Reels audio: it is
licensed only inside Instagram's and TikTok's own pickers, so baking it into a file for X or YouTube risks muting.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse, json, subprocess, sys
from pathlib import Path

from tools.thumbnails.generation import fal_api  # noqa: E402

from tools.generation.registry import wrapped as _wrapped  # noqa: E402

# Endpoint and price: tools/generation/models.json (wrapped_tools, ADR 0002).
ENDPOINT = _wrapped("audio.fal_music")["endpoint"]
PER_SECOND = _wrapped("audio.fal_music")["usd_per_second"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--prompt", action="append", required=True)
    ap.add_argument("--duration", type=float, default=240)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--video", help="video id for the spend gate (default: from --out-dir)")
    a = ap.parse_args()
    from tools.shared.spend_gate import infer_video
    a.video = a.video or infer_video(a.out_dir)
    cost = len(a.prompt) * a.duration * PER_SECOND
    print(f"{len(a.prompt)} take(s) x {a.duration:.0f} s, about ${cost:.2f}")
    if a.dry_run:
        return
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for n, prompt in enumerate(a.prompt, 1):
        args = {"prompt": prompt, "instrumental": True, "duration": a.duration}
        if a.seed is not None:
            args["seed"] = a.seed
        res = fal_api.run(ENDPOINT, args, timeout=900, cost_usd=a.duration * PER_SECOND, provider="music",
                          video=a.video, decision_type="music", caller="fal_music")
        url = (res.get("audio") or {}).get("url")
        if not url:
            sys.exit(f"take {n}: no audio in the response: {json.dumps(res)[:300]}")
        raw = a.out_dir / f"music-bed--{n}--t01{Path(url.split('?')[0]).suffix or '.wav'}"
        fal_api.download(url, str(raw))
        wav = raw.with_suffix(".wav")
        if raw.suffix != ".wav":
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-ar", "48000", "-c:a", "pcm_s24le", str(wav)], check=True)
        rec = {"endpoint": ENDPOINT, "prompt": prompt, "duration": a.duration, "seed": res.get("seed"), "tags": res.get("tags"),
               "cost_usd_est": round(a.duration * PER_SECOND, 3), "file": wav.name}
        wav.with_suffix(".json").write_text(json.dumps(rec, indent=1))
        print(json.dumps(rec))


if __name__ == "__main__":
    main()
