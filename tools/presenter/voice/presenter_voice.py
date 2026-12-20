"""Generate speech in the creator's professional voice clone using a named preset (ElevenLabs PVC or HeyGen PVC).

voice-presets.yaml `active_voice` selects the clone. When it is `heygen`, every ElevenLabs preset name is rendered
on the HeyGen PVC through `heygen_route` (for example natural-brisk -> heygen-brisk) and the script reports that;
heygen-* presets can also be named directly. A HeyGen --stitch read sends one request for the whole text and slices
it back into per-chunk audio files plus .alignment.json timing files. Never use a quick or instant clone on either
service.

  python3 -m tools.presenter.voice.presenter_voice --list
  python3 -m tools.presenter.voice.presenter_voice --preset natural --text "Line to say" --out line.mp3
  python3 -m tools.presenter.voice.presenter_voice --preset calm-steady --text-file lines.txt --out-dir out/
  python3 -m tools.presenter.voice.presenter_voice --preset calm-steady --text-file chunks.txt --out-dir out/ --stitch
  python3 -m tools.presenter.voice.presenter_voice --preset performance-sts --audio rough-read.m4a --out line.mp3

Presets live in the channel's voice-presets.yaml. Pass ELEVENLABS_API_KEY through your configured secret backend
(e.g. `cs keys` or your local secret wrapper); the macOS Keychain service "elevenlabs-api-key" is checked as a
fallback. The key is never printed or written anywhere. Add --check to transcribe each output and compare it with
the input text.

Every render goes through the spend gate (tools/shared/spend_gate.py, decision type "narration"): an active approval
must cover the video (from --video or the output path), and each request's characters are recorded against the video
and run. A refusal exits 3 with a single prompt; nothing is sent.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.creator_context import ConfigError
from tools.shared.paths import repo_root
from tools.shared.workspace_layout import is_split_mode, resolve_layout

import argparse, json, os, re, subprocess, sys, urllib.request
from pathlib import Path

WHISPER_PY = Path.home() / 'Library/Application Support/VoiceStudio/runtime/project/.venv/bin/python3'
API = 'https://api.elevenlabs.io/v1'


def default_presets_path() -> Path:
    return resolve_layout().voice_presets_path


def __getattr__(name: str):
    if name == 'WORKSPACE':
        return resolve_layout().workspace_root
    if name == 'PRESETS':
        return resolve_layout().voice_presets_path
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')


def load_presets(path=None):
    target = Path(path) if path is not None else default_presets_path()
    if not target.is_file():
        if is_split_mode():
            raise ConfigError('missing_presenter_config', target.name)
        raise FileNotFoundError(target)
    try:
        import yaml
    except ImportError:  # rerun under the workspace venv, which has PyYAML
        venv = repo_root() / '.venv/bin/python'
        if venv.exists() and Path(sys.executable) != venv:
            sys.exit(subprocess.call([str(venv), *sys.argv]))
        raise
    return yaml.safe_load(target.read_text(encoding='utf-8'))


def refuse_retired(cfg, name):
    """Exit if a preset is unknown or marked status: retired (kept in voice-presets.yaml only as a record)."""
    p = cfg['presets'].get(name)
    if p is None:
        sys.exit(f'unknown preset {name!r}; run --list')
    if p.get('status') == 'retired':
        sys.exit(f'preset {name!r} is retired: {p.get("use_for", "")}')
    from tools.generation import registry   # shared block list (tools/generation/models.json)
    why = registry.blocked_engine(p.get('model'))
    if why:
        sys.exit(f'preset {name!r} runs on {p.get("model")}, which is blocked: {why}')
    return p


def api_key():
    """ELEVENLABS_API_KEY from the environment, else the macOS Keychain fallback."""
    if os.environ.get('ELEVENLABS_API_KEY'):
        return os.environ['ELEVENLABS_API_KEY']
    r = subprocess.run(['security', 'find-generic-password', '-s', 'elevenlabs-api-key', '-a',
                        os.environ.get('USER', ''), '-w'], capture_output=True, text=True)
    if r.returncode:
        sys.exit('No ElevenLabs key. Set ELEVENLABS_API_KEY (from the workspace that owns the PVC) in\n'
                 'your secret store / environment before running this command.')
    print('note: using the Keychain fallback key; store it in your secret manager instead', file=sys.stderr)
    return r.stdout.strip()


def post(url, key, body=None, files=None):
    if files:  # speech-to-speech multipart upload via curl
        cmd = ['curl', '-s', '-f', '-m', '300', '-X', 'POST', url, '-H', f'xi-api-key: {key}']
        for k, v in files.items():
            cmd += ['-F', f'{k}={v}']
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode:
            sys.exit(f'ElevenLabs request failed ({r.returncode}).')
        return r.stdout
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method='POST',
                                 headers={'xi-api-key': key, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=300) as resp:
        return resp.read()


WHISPER_CPP_MODEL = Path.home() / '.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin'


def heard_whisper_cpp(path):
    """whisper.cpp fallback: 16 kHz wav, then whisper-cli text."""
    import shutil, tempfile
    exe = shutil.which('whisper-cli')
    if not exe or not WHISPER_CPP_MODEL.exists():
        return None
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / 'a.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(path), '-ac', '1', '-ar', '16000', str(wav)], check=True)
        out = subprocess.run([exe, '-m', str(WHISPER_CPP_MODEL), '-f', str(wav), '-l', 'en', '-nt', '-np'],
                             capture_output=True, text=True).stdout
    return ' '.join(out.split())


def check(path, text):
    norm = lambda s: re.sub(r"[^a-z0-9' ]", '', s.lower().replace(',', '')).split()
    if not WHISPER_PY.exists():
        heard = heard_whisper_cpp(path)
        if heard is None:
            return 'unchecked (no local whisper)'
        return 'exact' if norm(heard) == norm(text) else f'DIFF, heard: {heard}'
    out = subprocess.run([str(WHISPER_PY), '-c', 'import mlx_whisper,sys;print(mlx_whisper.transcribe(sys.argv[1],'
                          'path_or_hf_repo="mlx-community/whisper-large-v3-turbo")["text"].strip())', str(path)],
                         capture_output=True, text=True).stdout.strip().splitlines()[-1:]
    heard = out[0] if out else ''
    return 'exact' if norm(heard) == norm(text) else f'DIFF, heard: {heard}'


# HeyGen Voice 1 credits per character: estimated placeholder until measured against account billing.
HEYGEN_TTS_CREDITS_PER_CHAR = 0.001


def gate_ticket(provider, estimate, hints, caller='presenter_voice', decision_type='narration', video=None):
    """Spend-gate check for one render; exits 3 with a single prompt when refused."""
    from tools.shared import spend_gate
    try:
        return spend_gate.authorize(provider, estimate, caller=caller, decision_type=decision_type,
                                    video=video or spend_gate.infer_video(*hints))
    except spend_gate.GateRefused as exc:
        spend_gate.refuse_exit(exc)


def names_gate(text):
    """Before spending characters, refuse rejected name spellings from the channel name lexicon."""
    from tools.review.corrections import names
    found = names(text)
    for f in found:
        print(f"{'REFUSED' if f['level'] == 'fail' else 'listen'}: {f['message']}", file=sys.stderr)
    bad = [f for f in found if f['level'] == 'fail']
    if bad:
        sys.exit(f"names: {len(bad)} rejected spelling(s) in the voice text; fix them before rendering ({bad[0]['sid_said']})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--presets', default=None)
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--preset')
    ap.add_argument('--text')
    ap.add_argument('--text-file', help='one line per output file; blank lines skipped')
    ap.add_argument('--audio', help='creator recording, for speech-to-speech presets')
    ap.add_argument('--out', help='output file for a single line')
    ap.add_argument('--out-dir', help='output folder for --text-file')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--stitch', action='store_true',
                    help='with --text-file: request stitching + timestamps, so the chunks read as one continuous take')
    ap.add_argument('--seed', type=int, help='fixed seed for --stitch (ElevenLabs default 4242; HeyGen: the preset seed)')
    ap.add_argument('--best-of', type=int, default=2,
                    help='with --stitch: render each chunk on this many seeds and keep the cleanest (lowest echo tail, '
                         'voice_qa.py; a candidate that fades over 8 dB loses first), all in the same run and settings; '
                         '1 = single-seed behaviour')
    ap.add_argument('--video', help='video id the spend is recorded against (default: found in the output path)')
    ap.add_argument('--decision-type', default='narration',
                    help='spend-gate decision type: narration (default) or hinglish_narration for a language version')
    ap.add_argument('--format', help='ElevenLabs output_format override (default: voice-presets.yaml voice.output_format, '
                                     'mp3_44100_192). pcm_44100 is lossless: raw samples are wrapped as 16-bit mono WAV '
                                     'and --text-file chunks are named NNN-<preset>.wav')
    ap.add_argument('--only', type=lambda s: {int(x) for x in s.split(',')},
                    help='with --stitch: re-voice only these chunk numbers (1-based), stitched to the existing ones')
    a = ap.parse_args()

    cfg = load_presets(a.presets)
    if a.list or not a.preset:
        print(f"default for avatar: {cfg.get('default_for_avatar')}")
        print(f"active voice: {cfg.get('active_voice', 'elevenlabs')}")
        for name, p in cfg['presets'].items():
            tag = ' [retired]' if p.get('status') == 'retired' else ''
            print(f"{name + tag:24s} {p.get('model'):28s} {p['use_for']}")
        for name, p in (cfg.get('heygen_presets') or {}).items():
            print(f"{name:24s} {p.get('model'):28s} {p['use_for']}")
        return
    name = a.preset
    heygen_rejected = (cfg.get('heygen_voice') or {}).get('status') == 'rejected'
    if heygen_rejected and (cfg.get('active_voice') == 'heygen' or name in (cfg.get('heygen_presets') or {})):
        sys.exit('the HeyGen PVC is marked rejected in voice-presets.yaml; '
                 'render on the ElevenLabs PVC (active_voice: elevenlabs)')
    if cfg.get('active_voice') == 'heygen' and name in cfg['presets']:
        routed = (cfg.get('heygen_route') or {}).get(name)
        if not routed:
            sys.exit(f'preset {name!r} has no HeyGen equivalent (active_voice: heygen); see voice-presets.yaml heygen_route')
        print(f'note: active_voice is heygen, so {name!r} renders on the HeyGen PVC as {routed!r}', file=sys.stderr)
        name = routed
    if name in (cfg.get('heygen_presets') or {}):
        return heygen_main(cfg, name, a)
    p = refuse_retired(cfg, a.preset)
    if p.get('mode') != 'speech_to_speech' and (a.text or a.text_file):
        names_gate(a.text if a.text else Path(a.text_file).read_text())   # before the key, before any spend
    if a.seed is None:
        a.seed = 4242
    hints = (a.out, a.out_dir, a.text_file, a.audio)
    if p.get('mode') == 'speech_to_speech':
        if not (a.audio and a.out):
            sys.exit('performance-sts needs --audio and --out')
        ticket = gate_ticket('voice', 0, hints, decision_type=a.decision_type, video=a.video)
    voice, fmt, key = cfg['voice']['voice_id'], a.format or cfg['voice']['output_format'], api_key()
    ext = '.wav' if fmt.startswith('pcm_') else '.mp3'

    if p.get('mode') == 'speech_to_speech':
        data = post(f'{API}/speech-to-speech/{voice}?output_format={fmt}', key,
                    files={'audio': f'@{a.audio}', 'model_id': p['model'],
                           'voice_settings': json.dumps(p['settings']), 'remove_background_noise': 'false'})
        Path(a.out).write_bytes(data)
        ticket.record(0, kind='spend', mode='speech_to_speech', note='billed by audio length, within the subscription')
        print(a.out)
        return

    if a.text_file:
        lines = [l.strip() for l in Path(a.text_file).read_text().splitlines() if l.strip()]
        out_dir = Path(a.out_dir or '.'); out_dir.mkdir(parents=True, exist_ok=True)
        jobs = [(t, out_dir / f'{i:03d}-{a.preset}{ext}') for i, t in enumerate(lines, 1)]
    elif a.text and a.out:
        jobs = [(a.text, Path(a.out))]
    else:
        sys.exit('give --text with --out, or --text-file')
    todo = [t for i, (t, _) in enumerate(jobs, 1) if not (a.stitch and a.only and i not in a.only)]
    ticket = gate_ticket('voice', sum(map(len, todo)) * (max(1, a.best_of) if a.stitch else 1), hints,
                         decision_type=a.decision_type, video=a.video)
    if a.stitch:
        stitch(jobs, voice, fmt, key, p, a, ticket)
        return
    for text, out in jobs:
        data = post(f'{API}/text-to-speech/{voice}?output_format={fmt}', key,
                    {'text': text, 'model_id': p['model'], 'voice_settings': p['settings']})
        ticket.record(len(text), preset=a.preset, file=str(out))
        out.write_bytes(as_file(data, fmt))
        print(out, check(out, text) if a.check else '')


HEYGEN = Path.home() / '.local/bin/heygen'


def heygen_tts(text, voice_id, settings, seed, timestamps=False):
    """One HeyGen Voice 1 request on the professional clone; returns (wav bytes, response data)."""
    import time
    body = {'voice_id': voice_id, 'text': text, 'model': 'heygen-voice-1', 'language': 'en', 'seed': seed,
            'speed': settings.get('speed', 1.0)}
    for k in ('pitch_shift', 'pitch_variance'):
        if k in settings:
            body[k] = settings[k]
    if timestamps:
        body['with_timestamps'] = True
    r = subprocess.run([str(HEYGEN), 'model', 'audio', 'tts', 'create', '-d', json.dumps(body)],
                       capture_output=True, text=True)
    d = json.loads(r.stdout or r.stderr or '{}')
    if r.returncode or 'error' in d:
        sys.exit(f'HeyGen speech failed: {json.dumps(d.get("error", d))[:400]}')
    d = d.get('data', d)
    for attempt in range(6):   # the audio is rendered (and billed); a network blip must not lose it
        try:
            with urllib.request.urlopen(d['audio_url'], timeout=120) as resp:
                return resp.read(), d
        except OSError as e:
            if attempt == 5:
                sys.exit(f'HeyGen audio rendered but not downloaded ({e}): {d["audio_url"]}')
            time.sleep(5 * (attempt + 1))


def to_mp3(wav: bytes, start=None, end=None) -> bytes:
    cut = (['-ss', f'{start:.3f}'] if start is not None else []) + (['-to', f'{end:.3f}'] if end is not None else [])
    return subprocess.run(['ffmpeg', '-v', 'error', '-i', '-', *cut, '-ac', '1', '-ar', '44100', '-b:a', '192k',
                           '-f', 'mp3', '-'], input=wav, capture_output=True, check=True).stdout


def heygen_main(cfg, name, a):
    p = cfg['heygen_presets'][name]
    vid = cfg['heygen_voice']['voice_id']
    s = dict(p['settings'])
    seed = a.seed if a.seed is not None else s.get('seed', 7)
    if a.audio:
        sys.exit('speech-to-speech needs the ElevenLabs PVC; HeyGen speech-to-speech only takes instant voices')
    if a.text_file:
        lines = [l.strip() for l in Path(a.text_file).read_text().splitlines() if l.strip()]
        out_dir = Path(a.out_dir or '.'); out_dir.mkdir(parents=True, exist_ok=True)
        jobs = [(t, out_dir / f'{i:03d}-{a.preset}.mp3') for i, t in enumerate(lines, 1)]
    elif a.text and a.out:
        jobs = [(a.text, Path(a.out))]
    else:
        sys.exit('give --text with --out, or --text-file')
    chars = sum(len(t) for t, _ in jobs) + max(0, len(jobs) - 1)
    ticket = gate_ticket('twin', chars * HEYGEN_TTS_CREDITS_PER_CHAR, (a.out, a.out_dir, a.text_file),
                         decision_type=a.decision_type, video=a.video)
    if not a.stitch:
        for text, out in jobs:
            wav, _ = heygen_tts(text, vid, s, seed)
            ticket.record(len(text) * HEYGEN_TTS_CREDITS_PER_CHAR, estimated=True, characters=len(text), preset=name)
            out.write_bytes(to_mp3(wav))
            print(out, check(out, text) if a.check else '')
        return
    if a.only:
        sys.exit('a HeyGen read is one request for the whole text; re-render the whole narration as a single take')
    # one continuous read of every chunk, then cut back into chunks at the midpoints of the pauses between them
    whole, spans, pos = '', [], 0
    for i, (text, _) in enumerate(jobs):
        if i:
            whole += ' '; pos += 1
        spans.append((pos, pos + len(text))); whole += text; pos += len(text)
    wav, d = heygen_tts(whole, vid, s, seed, timestamps=True)
    ticket.record(len(whole) * HEYGEN_TTS_CREDITS_PER_CHAR, estimated=True, characters=len(whole), preset=name)
    chars = d.get('original_characters') or []
    if len(chars) != len(whole):
        sys.exit(f'HeyGen timings cover {len(chars)} characters, text has {len(whole)}; cannot cut into chunks')
    dur = float(d.get('duration') or 0) or None
    voiced = lambda i0, i1: [c for c in chars[i0:i1] if c['end_time'] > c['start_time']] or chars[i0:i1]
    bounds = []
    for k, (i0, i1) in enumerate(spans):
        start = 0.0 if k == 0 else (voiced(*spans[k - 1])[-1]['end_time'] + voiced(i0, i1)[0]['start_time']) / 2
        end = dur if k == len(spans) - 1 else (voiced(i0, i1)[-1]['end_time'] + voiced(*spans[k + 1])[0]['start_time']) / 2
        bounds.append((start, end))
    for k, ((text, out), (i0, i1), (start, end)) in enumerate(zip(jobs, spans, bounds)):
        out.write_bytes(to_mp3(wav, start, end))
        al = {'characters': [c['text'] for c in chars[i0:i1]],
              'character_start_times_seconds': [round(c['start_time'] - start, 3) for c in chars[i0:i1]],
              'character_end_times_seconds': [round(c['end_time'] - start, 3) for c in chars[i0:i1]]}
        out.with_suffix('.alignment.json').write_text(json.dumps(
            {'text': text, 'provider': 'heygen', 'voice_id': vid, 'preset': name, 'seed': seed,
             'speed': s.get('speed'), 'request_id': None, 'alignment': al, 'normalized_alignment': al}))
        print(out, check(out, text) if a.check else '')
    print(f'HeyGen read: {len(whole)} characters, {len(jobs)} chunks, seed {seed}, speed {s.get("speed")}',
          file=sys.stderr)


def as_file(audio: bytes, fmt: str) -> bytes:
    """ElevenLabs pcm_<rate> is headerless 16-bit little-endian mono; wrap it as a WAV. Other formats pass through."""
    if not fmt.startswith('pcm_'):
        return audio
    import io, wave
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(int(fmt.split('_')[1])); w.writeframes(audio)
    return buf.getvalue()


def frame_db(mp3: bytes) -> list:
    """10 ms frame levels in dB at 16 kHz mono, stdlib only (presenter_voice runs on system python)."""
    import array, math
    pcm = subprocess.run(['ffmpeg', '-v', 'error', '-i', '-', '-ac', '1', '-ar', '16000', '-f', 's16le', '-'],
                         input=mp3, capture_output=True, check=True).stdout
    x = array.array('h'); x.frombytes(pcm[: len(pcm) // 2 * 2])
    return [10 * math.log10(sum((v / 32768) ** 2 for v in x[j:j + 160]) / 160 + 1e-12) for j in range(0, len(x) - 159, 160)]


def pct(v: list, q: float) -> float:
    s = sorted(v)
    return s[min(len(s) - 1, int(q * (len(s) - 1) + 0.5))]


def pct_lin(v: list, q: float) -> float:
    """numpy's default percentile (linear between ranks), so level_drift here and in voice_qa give the same number."""
    s = sorted(v)
    k = q * (len(s) - 1)
    lo = int(k)
    return s[lo] + (s[min(lo + 1, len(s) - 1)] - s[lo]) * (k - lo)


def echo_tail(mp3: bytes, e=None) -> float:
    """voice_qa.py's tail_band for one chunk (share of frames 20-45 dB under the loud speech): lower is cleaner."""
    e = frame_db(mp3) if e is None else e
    if not e:
        return 1.0
    pk = pct(e, 0.95)
    return sum(1 for v in e if pk - 45 < v < pk - 20) / len(e)


def level_drift(mp3: bytes, e=None) -> float:
    """voice_qa.py's level_drift for one chunk: p90 dB of the first third of speech frames minus the last third.
    Over 8 indicates the read fades."""
    e = frame_db(mp3) if e is None else e
    if not e:
        return 0.0
    pk = pct_lin(e, 0.95)
    sp = [v for v in e if v > pk - 40]
    if not sp:
        return 0.0
    n = len(sp) // 3   # the same thirds as voice_qa's numpy.array_split: the first takes the remainder
    return pct_lin(sp[:n + (1 if len(sp) % 3 else 0)], 0.9) - pct_lin(sp[len(sp) - n:] or sp, 0.9)


def stitch(jobs, voice, fmt, key, p, a, ticket=None):
    """One continuous read: each chunk sends the neighbouring text and the previous request IDs (ElevenLabs request
    stitching) with a fixed seed, so delivery and pitch carry across chunks instead of resetting. Uses the
    with-timestamps endpoint and writes <out>.alignment.json (character start/end times) next to each file."""
    import base64
    prev_ids = []
    for i, (text, out) in enumerate(jobs):
        if a.only and i + 1 not in a.only:  # re-voice only some chunks; keep the others' request IDs for stitching
            meta = out.with_suffix('.alignment.json')
            if meta.exists() and json.loads(meta.read_text()).get('request_id'):
                prev_ids.append(json.loads(meta.read_text())['request_id'])
            continue
        best = None
        for k in range(max(1, a.best_of)):
            seed = a.seed + 101 * k
            body = {'text': text, 'model_id': p['model'], 'voice_settings': p['settings'], 'seed': seed,
                    'previous_text': ' '.join(t for t, _ in jobs[max(0, i - 2):i]) or None,
                    'next_text': jobs[i + 1][0] if i + 1 < len(jobs) else None,
                    'previous_request_ids': prev_ids[-3:]}
            body = {k2: v for k2, v in body.items() if v not in (None, [])}
            req = urllib.request.Request(f'{API}/text-to-speech/{voice}/with-timestamps?output_format={fmt}',
                                         data=json.dumps(body).encode(), method='POST',
                                         headers={'xi-api-key': key, 'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=300) as resp:
                rid = resp.headers.get('request-id')
                d = json.loads(resp.read())
            if ticket:
                ticket.record(len(text), preset=a.preset, seed=seed, request_id=rid)
            audio = as_file(base64.b64decode(d['audio_base64']), fmt)
            e = frame_db(audio) if a.best_of > 1 else None
            tail, fades = (echo_tail(audio, e), level_drift(audio, e) > 8) if e is not None else (0.0, False)
            if best is None or (fades, tail) < (best[0], best[1]):   # a fading take loses before tail_band counts
                best = (fades, tail, seed, rid, d, audio)
        _, tail, seed, rid, d, audio = best
        out.write_bytes(audio)
        out.with_suffix('.alignment.json').write_text(json.dumps(
            {'text': text, 'provider': 'elevenlabs', 'voice_id': voice, 'model': p['model'], 'preset': a.preset,
             'request_id': rid, 'seed': seed, 'echo_tail': round(tail, 3), 'alignment': d.get('alignment'),
             'normalized_alignment': d.get('normalized_alignment')}))
        if rid:
            prev_ids.append(rid)
        print(out, check(out, text) if a.check else '')


if __name__ == '__main__':
    main()
