#!/usr/bin/env python3
"""Manage the training samples of Sid's ElevenLabs professional voice clone and retrain it.

    tools/workspace/with-secrets.sh python3 elevenlabs_pvc.py samples                     list the samples on the voice
    tools/workspace/with-secrets.sh python3 elevenlabs_pvc.py add <wav or dir> --receipt <r.json>
    tools/workspace/with-secrets.sh python3 elevenlabs_pvc.py remove <sample_id> [...] --receipt <r.json>
    tools/workspace/with-secrets.sh python3 elevenlabs_pvc.py train --receipt <r.json> [--model eleven_multilingual_v2]
    tools/workspace/with-secrets.sh python3 elevenlabs_pvc.py status [--receipt <r.json>]
    tools/workspace/with-secrets.sh python3 elevenlabs_pvc.py captcha --out line.png               the line Sid must read
    tools/workspace/with-secrets.sh python3 elevenlabs_pvc.py verify <take.wav> --receipt <r.json> one verification attempt

The voice is the one in voice-presets.yaml (`voice.voice_id`) unless --voice-id is given. Retraining changes the
voice every preset renders with and cannot be rolled back to the exact previous model, so it runs only on Sid's say-so.
WARNING (2026-11-14): adding even one sample to a trained PVC resets it at once: renders fail with
"voice_not_fine_tuned" until it is retrained, and retraining waits for Sid to verify the voice again in the ElevenLabs
dashboard (is_allowed_to_fine_tune stays false until he does). Plan the whole swap, add and remove in one sitting, and
have Sid ready to verify
(2026-11-14: "Retrain, drop echoey 01-05"). Before removing a sample, keep a local copy of it (download it from the
voice: GET /voices/{id}/samples/{sample_id}/audio). Every call is logged in the receipt.
"""
from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import repo_root


import argparse
import json
import sys
import time
from pathlib import Path

import requests
import yaml

from tools.presenter.voice.presenter_voice import api_key  # noqa: E402

API = 'https://api.elevenlabs.io/v1'
PRESETS = repo_root() / 'workspace/4-Resources/presenter/voice-presets.yaml'


def voice_id(a) -> str:
    return a.voice_id or yaml.safe_load(PRESETS.read_text())['voice']['voice_id']


def call(method: str, path: str, **kw) -> dict:
    r = requests.request(method, API + path, headers={'xi-api-key': api_key()}, timeout=900, **kw)
    if r.status_code >= 300:
        sys.exit(f'{method} {path}: {r.status_code} {r.text[:500]}')
    return r.json() if r.content else {}


def log(a, entry: dict) -> None:
    if not getattr(a, 'receipt', None):
        return
    p = a.receipt
    r = json.loads(p.read_text()) if p.exists() else {'voice_id': voice_id(a), 'events': []}
    r['events'].append({'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), **entry})
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(r, indent=1) + '\n')


def samples(a) -> int:
    v = call('GET', f'/voices/{voice_id(a)}')
    for s in v.get('samples') or []:
        print(f"{s['sample_id']}  {s.get('file_name')}  {round((s.get('duration_secs') or 0) / 60, 1)} min")
    ft = v.get('fine_tuning') or {}
    print(f"{len(v.get('samples') or [])} samples; multilingual_v2: {(ft.get('state') or {}).get('eleven_multilingual_v2')}")
    return 0


def add(a) -> int:
    files = [f for p in a.paths for f in (sorted(p.glob('*.wav')) if p.is_dir() else [p])]
    for f in files:
        with open(f, 'rb') as fh:
            d = call('POST', f'/voices/pvc/{voice_id(a)}/samples',
                     files=[('files', (f.name, fh, 'audio/mpeg' if f.suffix.lower() == '.mp3' else 'audio/wav'))], data={'remove_background_noise': 'false'})
        ids = [s.get('sample_id') for s in (d if isinstance(d, list) else d.get('samples', [d]))]
        log(a, {'action': 'add', 'file': f.name, 'response_ids': ids})
        print(f'{f.name}: added {ids}', flush=True)
    return 0


def remove(a) -> int:
    for sid in a.sample_ids:
        d = call('DELETE', f'/voices/pvc/{voice_id(a)}/samples/{sid}')
        log(a, {'action': 'remove', 'sample_id': sid, 'response': d})
        print(f'{sid}: removed', flush=True)
    return 0


def train(a) -> int:
    d = call('POST', f'/voices/pvc/{voice_id(a)}/train', json={'model_id': a.model})
    log(a, {'action': 'train', 'model_id': a.model, 'response': d})
    print(json.dumps(d))
    return 0


def status(a) -> int:
    v = call('GET', f'/voices/{voice_id(a)}')
    ft = v.get('fine_tuning') or {}
    out = {k: (ft.get(k) or {}).get('eleven_multilingual_v2') if isinstance(ft.get(k), dict) else ft.get(k)
           for k in ('state', 'progress', 'message')}
    out['samples'] = len(v.get('samples') or [])
    out['verification'] = (v.get('voice_verification') or {}).get('requires_verification')
    log(a, {'action': 'status', **out})
    print(json.dumps(out))
    return 0


def captcha(a) -> int:
    r = requests.get(f'{API}/voices/pvc/{voice_id(a)}/captcha', headers={'xi-api-key': api_key()}, timeout=60)
    if r.status_code >= 300:
        sys.exit(f'captcha: {r.status_code} {r.text[:300]}')
    a.out.write_bytes(r.content)
    print(f'verification line image: {a.out}')
    return 0


def verify(a) -> int:
    # one verification attempt (ElevenLabs allows 5 a day): send only a take whose transcript matches the line exactly
    with open(a.recording, 'rb') as fh:
        r = requests.post(f'{API}/voices/pvc/{voice_id(a)}/captcha', headers={'xi-api-key': api_key()},
                          files=[('recording', (a.recording.name, fh, 'audio/wav'))], timeout=300)
    log(a, {'action': 'verify', 'file': a.recording.name, 'status_code': r.status_code, 'response': r.text[:500]})
    print(r.status_code, r.text[:500])
    return 0 if r.status_code < 300 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--voice-id')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('samples')
    p = sub.add_parser('add')
    p.add_argument('paths', nargs='+', type=Path)
    p.add_argument('--receipt', type=Path, required=True)
    p = sub.add_parser('remove')
    p.add_argument('sample_ids', nargs='+')
    p.add_argument('--receipt', type=Path, required=True)
    p = sub.add_parser('train')
    p.add_argument('--model', default='eleven_multilingual_v2')
    p.add_argument('--receipt', type=Path, required=True)
    p = sub.add_parser('status')
    p.add_argument('--receipt', type=Path)
    p = sub.add_parser('captcha')
    p.add_argument('--out', type=Path, required=True)
    p = sub.add_parser('verify')
    p.add_argument('recording', type=Path)
    p.add_argument('--receipt', type=Path, required=True)
    a = ap.parse_args()
    return {'samples': samples, 'add': add, 'remove': remove, 'train': train, 'status': status, 'captcha': captcha, 'verify': verify}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main())
