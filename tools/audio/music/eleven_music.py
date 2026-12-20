#!/usr/bin/env python3
"""Generate an instrumental music bed with ElevenLabs Music (cloud; nothing runs locally).

    tools/workspace/with-secrets.sh python3 eleven_music.py --out-dir DIR --seconds 75 --prompt "..." [--prompt "..."] [--name leg]

One take per --prompt: DIR/<name>--eleven--<n>.mp3 plus a .json recipe (prompt, length, model, request id). Billed in
ElevenLabs credits on Sid's plan; music made this way is cleared for his videos under the paid plan's terms. Say how
many takes and seconds before running. The spend gate (tools/shared/spend_gate.py, decision type "music") needs a
live approval of Sid's for the video (--video or the --out-dir path) first; each take is logged against video and run. Why cloud: local music models hung Sid's laptop (memory: no heavy local models).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.elevenlabs.io/v1/music"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--prompt", action="append", required=True)
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--name", default="bed")
    ap.add_argument("--model", help="default: the model in tools/generation/models.json (wrapped_tools)")
    ap.add_argument("--video", help="video id the spend is recorded against (default: found in --out-dir)")
    a = ap.parse_args()
    if not __package__:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from tools.shared import spend_gate
    from tools.generation.registry import wrapped
    a.model = a.model or wrapped("audio.eleven_music")["model"]
    try:
        ticket = spend_gate.authorize("voice", 0, caller="eleven_music", decision_type="music",
                                      video=a.video or spend_gate.infer_video(a.out_dir))
    except spend_gate.GateRefused as exc:
        spend_gate.refuse_exit(exc)
    key = os.environ.get("ELEVENLABS_API_KEY") or os.environ.get("ELEVENLABS_KEY")
    if not key:
        sys.exit("ELEVENLABS_API_KEY not set: configure it with `cs connect elevenlabs` or in your workspace `.env`")
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for n, prompt in enumerate(a.prompt, 1):
        body = {"prompt": prompt, "music_length_ms": int(a.seconds * 1000), "model_id": a.model,
                "force_instrumental": True}
        req = urllib.request.Request(API + "?output_format=mp3_44100_192", data=json.dumps(body).encode(),
                                     headers={"xi-api-key": key, "Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                audio, rid = r.read(), r.headers.get("request-id")
        except urllib.error.HTTPError as e:
            sys.exit(f"take {n}: HTTP {e.code}: {e.read()[:400]!r}")
        ticket.record(0, seconds=a.seconds, request_id=rid, note="ElevenLabs credits within the subscription")
        out = a.out_dir / f"{a.name}--eleven--{n}.mp3"
        out.write_bytes(audio)
        rec = {"provider": "elevenlabs", "endpoint": API, "model": a.model, "prompt": prompt, "seconds": a.seconds,
               "request_id": rid, "file": out.name, "rights": "generated for Sid's channel under his ElevenLabs plan"}
        out.with_suffix(".json").write_text(json.dumps(rec, indent=1))
        print(json.dumps(rec))


if __name__ == "__main__":
    sys.exit(main())
