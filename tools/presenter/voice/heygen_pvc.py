#!/usr/bin/env python3
"""Upload a voice training set to HeyGen and train (or retrain) a HeyGen Voice 1 professional voice clone.

    heygen_pvc.py upload <set-dir> --receipt <receipt.json>          direct-upload every WAV (lossless, 1.5 GB cap)
    heygen_pvc.py train --receipt <receipt.json> --name "<name>"      create the voice from the uploaded assets
    heygen_pvc.py train --receipt <receipt.json> --voice-id <id>      retrain an existing voice (keeps id, name, slot)
    heygen_pvc.py status --receipt <receipt.json>                     poll once: PENDING, ACTIVE or FAILED
    heygen_pvc.py speak --receipt <r.json> --lines <txt> --out-dir <dir> [--seed N] [--speed X]   test lines

Uses the local `heygen` CLI (Sid's Creator workspace, the one his twin is in). Uploading is free; `train` uses the
workspace's professional-voice slot (one of its five trainings a month; failed trainings don't count), so it runs only
when Sid has said to train. The receipt records each file's sha256, size and asset_id, the voice_id and every status,
so a re-run skips files already uploaded and nothing is trained twice by accident. `speak` goes through the spend
gate (tools/shared/spend_gate.py, decision type "narration", video from --video or --out-dir).
"""
from __future__ import annotations

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import hashlib
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HEYGEN = Path.home() / '.local/bin/heygen'


def cli(*args: str) -> dict:
    r = subprocess.run([str(HEYGEN), *args], capture_output=True, text=True)
    try:
        d = json.loads(r.stdout or r.stderr)
    except json.JSONDecodeError:
        sys.exit(f'heygen {" ".join(args[:3])}: {r.stdout or r.stderr}')
    if r.returncode or 'error' in d:
        sys.exit(f'heygen {" ".join(args[:3])}: {json.dumps(d.get("error", d))}')
    return d.get('data', d)


def load(p: Path) -> dict:
    return json.loads(p.read_text()) if p.exists() else {'files': {}, 'events': []}


def save(p: Path, r: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(r, indent=1) + '\n')


def now() -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%S%z')


def upload(a) -> int:
    r = load(a.receipt)
    for f in sorted(a.dir.glob('*.wav')):
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        old = r['files'].get(f.name)
        if old and old.get('sha256') == sha and old.get('status') == 'complete':
            print(f'{f.name}: already uploaded ({old["asset_id"]})')
            continue
        size = f.stat().st_size
        up = cli('asset', 'direct-uploads', 'create', '--filename', f.name, '--content-type', 'audio/wav',
                 '--size-bytes', str(size), '--checksum-sha-256', sha, '--idempotency-key', f'pvc-{sha[:40]}')
        req = urllib.request.Request(up['upload_url'], data=f.read_bytes(), method='PUT',
                                     headers={**up.get('upload_headers', {}), 'Content-Length': str(size)})
        with urllib.request.urlopen(req, timeout=600) as resp:
            if resp.status not in (200, 201):
                sys.exit(f'{f.name}: upload PUT returned {resp.status}')
        done = cli('asset', 'complete', 'create', up['asset_id'], '--checksum-sha-256', sha)
        r['files'][f.name] = dict(asset_id=up['asset_id'], sha256=sha, size_bytes=size, status='complete',
                                  uploaded=now(), asset=done)
        save(a.receipt, r)
        print(f'{f.name}: {up["asset_id"]} ({size / 1e6:.1f} MB)', flush=True)
    print(f'{len(r["files"])} files in {a.receipt}')
    return 0


def train(a) -> int:
    r = load(a.receipt)
    if r.get('voice_id') and not a.voice_id:
        sys.exit(f'{a.receipt} already trained voice {r["voice_id"]}; pass --voice-id to retrain it')
    assets = [{'type': 'asset_id', 'asset_id': v['asset_id']} for _, v in sorted(r['files'].items())]
    if not 1 <= len(assets) <= 10:
        sys.exit(f'{len(assets)} assets: HeyGen takes 1 to 10 recordings')
    body = {'mode': 'professional', 'audio': assets}
    if a.voice_id:
        body['voice_id'] = a.voice_id
    else:
        body.update(name=a.name, language='en')
    key = 'pvc-train-' + hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:40]
    d = cli('model', 'audio', 'voices', 'create', '-d', json.dumps(body), '--idempotency-key', key)
    r['voice_id'] = d.get('voice_id') or a.voice_id
    r.setdefault('events', []).append(dict(at=now(), action='retrain' if a.voice_id else 'train', response=d))
    save(a.receipt, r)
    print(json.dumps(d, indent=1))
    return 0


def status(a) -> int:
    r = load(a.receipt)
    if not r.get('voice_id'):
        sys.exit('no voice_id in the receipt yet')
    d = cli('model', 'audio', 'voices', 'get', r['voice_id'])
    r['status'] = d.get('status')
    r.setdefault('events', []).append(dict(at=now(), action='status', status=d.get('status'),
                                           failure_reason=d.get('failure_reason')))
    save(a.receipt, r)
    print(json.dumps({k: d.get(k) for k in ('voice_id', 'name', 'mode', 'status', 'failure_reason', 'language')}))
    return 0


def speak(a) -> int:
    # one WAV per line of --lines on the trained professional voice (heygen-voice-1; billed per character)
    r = load(a.receipt)
    vid = a.voice_id or r.get('voice_id')
    a.out_dir.mkdir(parents=True, exist_ok=True)
    lines = [x.strip() for x in a.lines.read_text().splitlines() if x.strip()]
    from tools.presenter.voice.presenter_voice import gate_ticket, HEYGEN_TTS_CREDITS_PER_CHAR
    ticket = gate_ticket('heygen', sum(map(len, lines)) * HEYGEN_TTS_CREDITS_PER_CHAR, (a.out_dir, a.lines),
                         caller='heygen_pvc.speak', video=getattr(a, 'video', None))
    chars = 0
    for i, text in enumerate(lines, 1):
        body = {'voice_id': vid, 'text': text, 'model': 'heygen-voice-1', 'language': 'en'}
        if a.seed is not None:
            body['seed'] = a.seed
        if a.speed:
            body['speed'] = a.speed
        d = cli('model', 'audio', 'tts', 'create', '-d', json.dumps(body))
        ticket.record(len(text) * HEYGEN_TTS_CREDITS_PER_CHAR, estimated=True, characters=len(text), line=i)
        url = d.get('audio_url') or d.get('url')
        if not url:
            sys.exit(f'line {i}: no audio url in {json.dumps(d)[:300]}')
        dst = a.out_dir / f'{i:03d}-heygen.wav'
        (a.out_dir / f'{i:03d}-heygen.url').write_text(url + '\n')   # rendered (and billed) even if the download fails
        for attempt in range(6):
            try:
                with urllib.request.urlopen(url, timeout=120) as resp:
                    dst.write_bytes(resp.read())
                break
            except OSError as e:
                if attempt == 5:
                    sys.exit(f'line {i}: rendered but not downloaded ({e}); the audio link is in {dst.with_suffix(".url")}')
                time.sleep(5 * (attempt + 1))
        chars += len(text)
        print(f'{dst.name}: {text[:60]}', flush=True)
    r.setdefault('events', []).append(dict(at=now(), action='speak', lines=len(lines), characters=chars,
                                           out_dir=str(a.out_dir), seed=a.seed, speed=a.speed))
    save(a.receipt, r)
    print(f'{len(lines)} lines, {chars} characters')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    u = sub.add_parser('upload')
    u.add_argument('dir', type=Path)
    t = sub.add_parser('train')
    t.add_argument('--name')
    t.add_argument('--voice-id')
    s = sub.add_parser('status')
    k = sub.add_parser('speak')
    k.add_argument('--lines', type=Path, required=True)
    k.add_argument('--out-dir', type=Path, required=True)
    k.add_argument('--seed', type=int)
    k.add_argument('--speed', type=float)
    k.add_argument('--voice-id')
    k.add_argument('--video', help='video id the spend is recorded against (default: found in --out-dir)')
    for p in (u, t, s, k):
        p.add_argument('--receipt', type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == 'train' and not (a.name or a.voice_id):
        sys.exit('train needs --name (new voice) or --voice-id (retrain)')
    return {'upload': upload, 'train': train, 'status': status, 'speak': speak}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main())
