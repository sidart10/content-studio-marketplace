#!/usr/bin/env python3
"""Render Sid's avatar speaking a script: one HeyGen clip per line, joined with hard cuts.

  python3 render_avatar_lines.py --lines lines.txt --out-dir <episode>/assets/presenter/<scene-id> --dry-run
  tools/workspace/with-secrets.sh python3 render_avatar_lines.py --lines lines.txt --out-dir ... [--preset calm-steady]
  python3 render_avatar_lines.py --audio-dir sid-reads/ --out-dir ...        # Sid's own recordings, no TTS

Defaults come from the channel registry: voice preset `default_for_avatar` in voice-presets.yaml and the
primary look/engine in presenter-profile.yaml. Each line becomes:
  speech (presenter_voice.py preset, or a creator recording) -> heygen asset create -> heygen video create
  (audio_asset_id, engine) -> poll -> download -> local word check.
Then the clips are joined with hard cuts and a receipt.json records every ID, status, check and credit use.
Plain `heygen` bills the Creator subscription; --wallet uses ~/.local/bin/heygen-api (API wallet).
--dry-run prints the line count, characters and estimated credits and makes no calls.

The spend gate (tools/shared/spend_gate.py) checks before the first call: HeyGen credits under decision type
"twin_render" and the narration's characters under "narration", each needing a live approval of Sid's for the
video (from --video or --out-dir), such as the How AI learns series' standing OK, inside its budget (default 15
credits per Short). Each clip's credits are recorded against the video and run, and the measured total (credits
before minus after) is reconciled at the end. A refusal exits 3 with one ask; nothing is sent.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.generation.adapters._http import (
    AdapterError,
    guess_mime,
    http_request,
    resolve_url,
    same_origin,
    strip_url_query,
    validate_base_url,
    validate_media_url,
)
from tools.shared.creator_context import ConfigError
from tools.shared.workspace_layout import is_split_mode, resolve_layout

import argparse, hashlib, json, os, subprocess, sys, time, urllib.parse
from pathlib import Path
from typing import Any

HEYGEN = Path.home() / '.local/bin/heygen'
HEYGEN_WALLET = Path.home() / '.local/bin/heygen-api'
HEYGEN_DEFAULT_BASE = 'https://api.heygen.com'
_AUDIO_SUFFIXES = frozenset({'.wav', '.mp3', '.m4a', '.ogg', '.flac', '.aac', '.opus'})
CREDITS_PER_SECOND = 0.1  # Avatar III on Creator, observed 2026-10-12 (about 1 credit per 10 s)
# API wallet, USD per second of a 1080p digital twin, charged by actual seconds (HeyGen's API pricing article, read 2026-12-14)
WALLET_USD_PER_SECOND = {'avatar_iii': 0.60 / 60, 'avatar_iv': 4.83 / 60, 'avatar_v': 7.20 / 60}
MIN_CREDITS_PER_CLIP = 1  # each clip bills at least 1 credit: 10 short clips cost 10, not 5 (observed 2026-10-12)


from tools.shared.media import ffprobe_duration as duration  # noqa: E402


def config_paths() -> tuple[Path, Path]:
    layout = resolve_layout()
    return layout.voice_presets_path, layout.presenter_profile_path


def __getattr__(name: str):
    if name == 'PROJ':
        return resolve_layout().presenter_profile_path.parent
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')


def load_presenter_voice():
    from tools.presenter.voice import presenter_voice

    return presenter_voice


def load_presenter_configs(
    presets_path: Path | None = None,
    profile_path: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    default_presets, default_profile = config_paths()
    presets_file = Path(presets_path) if presets_path is not None else default_presets
    profile_file = Path(profile_path) if profile_path is not None else default_profile
    if is_split_mode():
        if not presets_file.is_file():
            raise ConfigError('missing_presenter_config', presets_file.name)
        if not profile_file.is_file():
            raise ConfigError('missing_presenter_config', profile_file.name)
    sv = load_presenter_voice()
    return sv.load_presets(presets_file), sv.load_presets(profile_file)


def heygen_mode(profile: dict[str, Any] | None = None) -> str:
    """Select 'rest' when HEYGEN_API_KEY is set or profile requests REST; preserve local 'cli' otherwise."""
    env_mode = os.environ.get('HEYGEN_MODE', '').strip().lower()
    if env_mode in ('rest', 'cli'):
        return env_mode
    if isinstance(profile, dict):
        presenter_cfg = profile.get('presenter') if isinstance(profile.get('presenter'), dict) else {}
        avatar_cfg = (
            profile.get('primary', {}).get('avatar', {})
            if isinstance(profile.get('primary'), dict) and isinstance(profile['primary'].get('avatar'), dict)
            else {}
        )
        for candidate in (presenter_cfg.get('heygen_mode'), profile.get('heygen_mode'), avatar_cfg.get('heygen_mode')):
            mode = str(candidate or '').strip().lower()
            if mode in ('rest', 'cli'):
                return mode
    if os.environ.get('HEYGEN_API_KEY', '').strip():
        return 'rest'
    return 'cli'


def _heygen_upload_audio_rest(base: str, auth_headers: dict[str, str], audio_path: Path, timeout: float) -> dict[str, str]:
    """Upload a local audio file via HeyGen v2 presigned upload endpoint."""
    mime = guess_mime(audio_path, default='audio/wav')
    meta_resp = http_request(
        'POST',
        f'{base}/v2/assets/upload',
        headers=auth_headers,
        json_body={'content_type': mime, 'file_name': audio_path.name},
        timeout=min(timeout, 60.0),
    )
    meta = meta_resp.json()
    data = meta.get('data') if isinstance(meta, dict) and isinstance(meta.get('data'), dict) else (meta if isinstance(meta, dict) else {})
    upload_url = data.get('upload_url')
    if not isinstance(upload_url, str) or not upload_url.strip():
        raise AdapterError('unexpected_response', 'heygen', hint='HeyGen /v2/assets/upload did not return upload_url.')
    safe_upload = validate_media_url(resolve_url(base, upload_url), base=base, field='upload_url')
    put_headers = {'Content-Type': mime}
    if same_origin(safe_upload, base):
        put_headers.update(auth_headers)
    http_request('PUT', safe_upload, headers=put_headers, data=audio_path.read_bytes(), timeout=timeout)
    asset_id = data.get('asset_id') or data.get('id')
    if isinstance(asset_id, str) and asset_id.strip():
        return {'type': 'audio', 'audio_asset_id': asset_id.strip()}
    file_url = data.get('url') or data.get('file_url')
    if isinstance(file_url, str) and file_url.strip():
        return {'type': 'audio', 'audio_url': file_url.strip()}
    raise AdapterError('unexpected_response', 'heygen', hint='HeyGen /v2/assets/upload returned neither asset_id nor file_url.')


def heygen_rest_render(
    text_or_audio: Path | str,
    avatar_id: str,
    out_path: Path,
    *,
    api_key: str,
    voice_id: str | None = None,
    audio_url: str | None = None,
    audio_asset_id: str | None = None,
    width: int | None = None,
    height: int | None = None,
    base_url: str | None = None,
    poll_interval: float = 10.0,
    max_polls: int = 120,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Render an avatar video via HeyGen REST v2, poll status, and download the MP4."""
    cleaned_key = (api_key or '').strip()
    if not cleaned_key:
        raise AdapterError('missing_credential', 'HEYGEN_API_KEY', hint='Set HEYGEN_API_KEY before calling heygen_rest_render.')
    resolved_avatar = (avatar_id or '').strip()
    if not resolved_avatar:
        raise AdapterError('invalid_argument', 'avatar_id', hint='avatar_id must be a non-empty string.')
    if (width is not None) != (height is not None):
        raise AdapterError('invalid_argument', 'dimension', hint='Pass both width and height together.')
    if width is not None and height is not None and (width <= 0 or height <= 0):
        raise AdapterError('invalid_argument', 'dimension', hint='width and height must be positive integers.')

    base = validate_base_url(base_url, default=HEYGEN_DEFAULT_BASE, field='heygen_base_url')
    auth_headers = {'X-Api-Key': cleaned_key}
    resolved_voice = (voice_id or os.environ.get('HEYGEN_VOICE_ID') or '').strip()

    if audio_asset_id and audio_asset_id.strip():
        voice_payload: dict[str, Any] = {'type': 'audio', 'audio_asset_id': audio_asset_id.strip()}
    elif audio_url and audio_url.strip():
        voice_payload = {'type': 'audio', 'audio_url': audio_url.strip()}
    elif isinstance(text_or_audio, Path) or (isinstance(text_or_audio, str) and Path(text_or_audio).is_file()):
        src_path = Path(text_or_audio).expanduser()
        if not src_path.is_file():
            raise AdapterError('file_not_found', 'text_or_audio', hint=f'Input file not found: {src_path}')
        if src_path.suffix.lower() in _AUDIO_SUFFIXES:
            voice_payload = _heygen_upload_audio_rest(base, auth_headers, src_path, timeout)
        else:
            script_text = src_path.read_text(encoding='utf-8').strip()
            if not script_text:
                raise AdapterError('invalid_argument', 'text_or_audio', hint='Script text file is empty.')
            if not resolved_voice:
                raise AdapterError('missing_credential', 'HEYGEN_VOICE_ID', hint='Pass voice_id or set HEYGEN_VOICE_ID for text renders.')
            voice_payload = {'type': 'text', 'input_text': script_text, 'voice_id': resolved_voice}
    else:
        script_text = str(text_or_audio or '').strip()
        if not script_text:
            raise AdapterError('invalid_argument', 'text_or_audio', hint='text_or_audio must be a file path or non-empty script text.')
        if not resolved_voice:
            raise AdapterError('missing_credential', 'HEYGEN_VOICE_ID', hint='Pass voice_id or set HEYGEN_VOICE_ID for text renders.')
        voice_payload = {'type': 'text', 'input_text': script_text, 'voice_id': resolved_voice}

    body: dict[str, Any] = {
        'video_inputs': [{
            'character': {'type': 'avatar', 'avatar_id': resolved_avatar},
            'voice': voice_payload,
        }],
    }
    if width is not None and height is not None:
        body['dimension'] = {'width': int(width), 'height': int(height)}

    submit_data = http_request('POST', f'{base}/v2/video/generate', headers=auth_headers, json_body=body, timeout=timeout).json()
    video_id: str | None = None
    if isinstance(submit_data, dict):
        inner = submit_data.get('data')
        if isinstance(inner, dict) and inner.get('video_id'):
            video_id = str(inner['video_id'])
        elif submit_data.get('video_id'):
            video_id = str(submit_data['video_id'])
    if not video_id:
        raise AdapterError('unexpected_response', 'heygen', hint='HeyGen /v2/video/generate did not return a video_id.')

    status_url = f'{base}/v1/video_status.get?{urllib.parse.urlencode({"video_id": video_id})}'
    video_url: str | None = None
    polls_taken = 0
    try:
        for attempt in range(max(1, int(max_polls))):
            polls_taken = attempt + 1
            st_data = http_request('GET', status_url, headers=auth_headers, timeout=60.0).json()
            info = st_data.get('data') if isinstance(st_data, dict) and isinstance(st_data.get('data'), dict) else st_data
            state = str(info.get('status') or '').lower() if isinstance(info, dict) else ''
            if state == 'completed':
                raw_vurl = info.get('video_url') if isinstance(info, dict) else None
                if isinstance(raw_vurl, str) and raw_vurl.strip():
                    video_url = validate_media_url(resolve_url(base, raw_vurl.strip()), base=base, field='video_url')
                break
            if state in ('failed', 'error'):
                err_msg = info.get('error') if isinstance(info, dict) else None
                err = AdapterError('provider_job_failed', 'heygen', hint=f'HeyGen render {video_id} failed: {err_msg or state}')
                err.video_id = video_id  # type: ignore[attr-defined]
                err.outcome = 'failed'  # type: ignore[attr-defined]
                raise err
            if attempt + 1 < max(1, int(max_polls)) and poll_interval > 0:
                time.sleep(poll_interval)

        if not video_url:
            err = AdapterError('provider_timeout', 'heygen', hint=f'HeyGen render {video_id} did not complete after {max_polls} polls; outcome unknown.')
            err.video_id = video_id  # type: ignore[attr-defined]
            err.outcome = 'unknown'  # type: ignore[attr-defined]
            raise err

        dl_headers = auth_headers if same_origin(video_url, base) else None
        dl_bytes = http_request('GET', video_url, headers=dl_headers, timeout=max(timeout, 180.0)).body
        written = Path(out_path).expanduser()
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_bytes(dl_bytes)
    except Exception as exc:
        if not getattr(exc, 'video_id', None):
            exc.video_id = video_id  # type: ignore[attr-defined]
        if not getattr(exc, 'outcome', None):
            exc.outcome = 'unknown'  # type: ignore[attr-defined]
        raise
    return {
        'ok': True,
        'provider': 'heygen',
        'mode': 'rest',
        'video_id': video_id,
        'avatar_id': resolved_avatar,
        'voice_type': voice_payload['type'],
        'video_url': strip_url_query(video_url),
        'output_path': str(written),
        'bytes': len(dl_bytes),
        'polls': polls_taken,
    }


def heygen(cli, *args):
    r = subprocess.run([str(cli), *args], capture_output=True, text=True)
    try:
        return json.loads(r.stdout or r.stderr)
    except json.JSONDecodeError:
        return {'error': {'message': (r.stdout + r.stderr)[:300]}}


def remaining_credits(cli):
    d = heygen(cli, 'auth', 'status').get('data', {})
    sub = (d.get('subscription') or {}).get('credits', {}).get('premium_credits', {})
    return sub.get('remaining', (d.get('wallet') or {}).get('remaining_balance'))


def blocked_looks(profile):
    """Look IDs Sid turned down: anything under `rejected`, plus any look whose test verdict is
    not_chosen_as_default or whose use_for says it is not for use. Returns {look_id: reason}."""
    out = {}
    def walk(node, under_rejected):
        if isinstance(node, dict):
            lid = node.get('look_id')
            if lid:
                verdict = (node.get('test') or {}).get('sid_verdict') if isinstance(node.get('test'), dict) else None
                if under_rejected:
                    out[lid] = 'rejected'
                elif verdict == 'not_chosen_as_default' or str(node.get('use_for', '')).lower().startswith('not for use'):
                    out[lid] = 'not chosen (Sid does not like it)'
            for k, v in node.items():
                walk(v, under_rejected or k == 'rejected')
        elif isinstance(node, list):
            for v in node:
                walk(v, under_rejected)
    walk(profile, False)
    return out


def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument('--lines', help='text file, one spoken line per clip (blank lines skipped)')
    src.add_argument('--audio-dir', help="folder of Sid's own recordings, one file per clip, in name order")
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--preset', help='voice preset (default: default_for_avatar)')
    ap.add_argument('--look', help='HeyGen look ID (default: primary look)')
    ap.add_argument('--engine', help='avatar_iii | avatar_iv | avatar_v (default: primary engine)')
    ap.add_argument('--motion-prompt', help='Avatar V only; keep "eyes on the camera lens" in it')
    ap.add_argument('--wallet', action='store_true', help='bill the API wallet via heygen-api')
    ap.add_argument('--force-look', action='store_true',
                    help='allow a look listed under rejected or marked not_chosen_as_default (only when Sid asks)')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--decision-type', default='twin_render',
                    help='spend-gate decision type: twin_render (default) or hinglish_twin for a language version (2026-11-23)')
    ap.add_argument('--video', help='video id the spend is recorded against (default: found in --out-dir)')
    a = ap.parse_args()

    sv = load_presenter_voice()
    presets, profile = load_presenter_configs()
    mode = heygen_mode(profile)
    preset = a.preset or presets['default_for_avatar']
    if a.lines and preset in presets['presets']:
        sv.refuse_retired(presets, preset)
    if a.lines and presets.get('active_voice') == 'heygen' and preset in presets['presets'] and preset not in presets['heygen_route']:
        sys.exit(f'preset {preset!r} has no HeyGen equivalent while active_voice is heygen')
    look = a.look or profile['primary']['avatar']['look_id']
    blocked = blocked_looks(profile)
    if look in blocked and not a.force_look:
        sys.exit(f'look {look} is {blocked[look]} in presenter-profile.yaml; pass --force-look only if Sid asked for it')
    engine = a.engine or profile['primary']['avatar']['engine']
    cli = HEYGEN_WALLET if a.wallet else HEYGEN
    out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)

    if a.lines:
        items = [l.strip() for l in Path(a.lines).read_text().splitlines() if l.strip()]
    else:
        items = sorted(p for p in Path(a.audio_dir).iterdir() if p.suffix.lower() in ('.wav', '.mp3', '.m4a'))
    chars = sum(len(i) for i in items if isinstance(i, str))
    secs = [len(i) / 15 for i in items] if a.lines else [duration(p) for p in items]  # ~15 chars per spoken second
    clip_credits = lambda s: max(MIN_CREDITS_PER_CLIP, round(s * CREDITS_PER_SECOND + 0.49))
    if a.dry_run:
        est_s = sum(secs)
        print(json.dumps({'clips': len(items), 'preset': preset if a.lines else 'real-narration', 'look': look,
                          'engine': engine, 'mode': mode, 'voice': presets.get('active_voice', 'elevenlabs'), 'voice_characters': chars, 'est_seconds': round(est_s, 1),
                          'est_heygen_credits': sum(clip_credits(x) for x in secs),
                          'billing': 'rest api' if mode == 'rest' else ('api wallet' if a.wallet else 'Creator subscription'),
                          **({'est_wallet_usd': round(est_s * WALLET_USD_PER_SECOND[engine], 3)}
                             if a.wallet and engine in WALLET_USD_PER_SECOND else {})}, indent=1))
        return

    if mode == 'rest':
        rest_key = os.environ.get('HEYGEN_API_KEY', '').strip()
        if not rest_key:
            sys.exit('HEYGEN_API_KEY is required when heygen_mode is rest.')
        before = None
    else:
        rest_key = ''
        before = remaining_credits(cli)
    from tools.shared import spend_gate
    video = a.video or spend_gate.infer_video(out)
    try:
        twin = spend_gate.authorize('twin', sum(clip_credits(x) for x in secs), caller='render_avatar_lines',
                                    video=video, decision_type=a.decision_type)
        speech = None
        if a.lines:
            speech = spend_gate.authorize('twin' if presets.get('active_voice') == 'heygen' else 'voice',
                                          chars * (sv.HEYGEN_TTS_CREDITS_PER_CHAR if presets.get('active_voice') == 'heygen' else 1),
                                          caller='render_avatar_lines', video=video, decision_type='narration')
    except spend_gate.GateRefused as exc:
        spend_gate.refuse_exit(exc)
    receipt = {'preset': preset if a.lines else 'real-narration', 'look': look, 'engine': engine, 'mode': mode,
               'billing': 'rest_api' if mode == 'rest' else ('api_wallet' if a.wallet else 'creator'),
               'credits_before': before, 'clips': []}
    clips = []
    for n, item in enumerate(items, 1):
        rec = {'n': n}
        audio = out / f'line{n:03d}.wav'
        if isinstance(item, str):
            rec['text'] = item
            mp3 = out / f'line{n:03d}.mp3'
            if presets.get('active_voice') == 'heygen':   # the HeyGen PVC renders while the ElevenLabs PVC is offline
                hp = presets['heygen_route'].get(preset, preset) if preset in presets['presets'] else preset
                hs = presets['heygen_presets'][hp]['settings']
                wav, _ = sv.heygen_tts(item, presets['heygen_voice']['voice_id'], hs, hs.get('seed', 7))
                speech.record(len(item) * sv.HEYGEN_TTS_CREDITS_PER_CHAR, estimated=True, characters=len(item), line=n)
                mp3.write_bytes(sv.to_mp3(wav))
                rec['voice'] = f'heygen-pvc:{hp}'
            else:
                p = presets['presets'][preset]
                data = sv.post(f"{sv.API}/text-to-speech/{presets['voice']['voice_id']}?output_format={presets['voice']['output_format']}",
                               sv.api_key(), {'text': item, 'model_id': p['model'], 'voice_settings': p['settings']})
                speech.record(len(item), line=n, preset=preset)
                mp3.write_bytes(data)
                rec['voice'] = f'elevenlabs-pvc:{preset}'
            rec['speech_check'] = sv.check(mp3, item)
            src_audio = mp3
        else:
            rec['source_audio'] = str(item); src_audio = item
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(src_audio), '-ar', '44100', '-ac', '1',
                        '-c:a', 'pcm_s16le', str(audio)], check=True)
        rec['seconds'] = round(duration(audio), 2)
        if rec['seconds'] > 11:
            rec['warning'] = 'over ~10 s: Avatar III may drift into footage where Sid looks down; split the line'
        if mode == 'rest':
            mp4 = out / f'line{n:03d}.mp4'
            try:
                res = heygen_rest_render(audio, look, mp4, api_key=rest_key)
                rec.update({'video_id': res['video_id'], 'status': 'completed', 'video_url': res['video_url']})
                twin.record(clip_credits(rec['seconds']), estimated=True, line=n, heygen_video_id=res['video_id'],
                            engine=engine, billing='rest_api')
                clips.append(mp4)
                if isinstance(item, str):
                    rec['video_check'] = sv.check(mp4, item)
            except Exception as exc:  # noqa: BLE001 - record failed clip and continue receipt
                vid = getattr(exc, 'video_id', None)
                outcome = getattr(exc, 'outcome', None)
                rec['status'] = 'unknown' if outcome == 'unknown' else 'failed'
                rec['error'] = str(exc)
                if vid:
                    rec['video_id'] = vid
                if outcome == 'unknown':
                    twin.record(clip_credits(rec['seconds']), estimated=True, line=n, heygen_video_id=vid,
                                engine=engine, billing='rest_api', outcome='unknown')
                    rec['warning'] = 'Render may have been accepted and billed; check HeyGen before retrying.'
            receipt['clips'].append(rec); print(json.dumps(rec), flush=True)
            continue
        asset = heygen(cli, 'asset', 'create', '--file', str(audio)).get('data', {}).get('asset_id')
        if not asset:
            rec['status'] = 'asset_upload_failed'; receipt['clips'].append(rec); print(rec); continue
        body = {'type': 'avatar', 'avatar_id': look, 'audio_asset_id': asset, 'engine': {'type': engine},
                'resolution': '1080p', 'title': f'{out.name}-line{n:03d}'}
        if a.motion_prompt:
            body['motion_prompt'] = a.motion_prompt
        key = hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:24]
        created = heygen(cli, 'video', 'create', '-d', json.dumps(body), '--idempotency-key', f'mav-{key}')
        vid = created.get('data', {}).get('video_id')
        rec.update({'asset_id': asset, 'video_id': vid})
        if vid:   # billed once the render is accepted; the measured total is reconciled after the last clip
            usd = rec['seconds'] * WALLET_USD_PER_SECOND[engine] if a.wallet and engine in WALLET_USD_PER_SECOND else None
            twin.record(clip_credits(rec['seconds']), cost_usd=usd, estimated=True, line=n, heygen_video_id=vid, engine=engine,
                        billing='api_wallet' if a.wallet else 'creator')
        if not vid:
            rec['status'] = 'create_failed'; rec['error'] = created.get('error'); receipt['clips'].append(rec); print(rec); continue
        status = 'unknown'
        for _ in range(80):  # up to ~20 min per clip
            d = heygen(cli, 'video', 'get', vid).get('data', {})
            status = d.get('status', 'unknown')
            if status in ('completed', 'failed'):
                rec['failure'] = d.get('failure_message'); break
            time.sleep(15)
        rec['status'] = status
        if status == 'completed':
            mp4 = out / f'line{n:03d}.mp4'
            subprocess.run([str(cli), 'video', 'download', vid, '--output-path', str(mp4), '--force'],
                           capture_output=True)
            if mp4.exists():
                clips.append(mp4)
                if isinstance(item, str):
                    rec['video_check'] = sv.check(mp4, item)
            else:
                rec['status'] = 'download_failed'
        receipt['clips'].append(rec); print(json.dumps(rec), flush=True)

    if clips:
        joined = out / f'{out.name}--joined.mp4'
        inputs, chains = [], []
        for i, c in enumerate(clips):
            inputs += ['-i', str(c)]
            chains.append(f'[{i}:v]fps=30,format=yuv420p[v{i}];[{i}:a]aresample=48000[a{i}];')
        concat = ''.join(chains) + ''.join(f'[v{i}][a{i}]' for i in range(len(clips))) + f'concat=n={len(clips)}:v=1:a=1[v][a]'
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', *inputs, '-filter_complex', concat, '-map', '[v]',
                        '-map', '[a]', '-c:v', 'libx264', '-crf', '18', '-c:a', 'aac', '-b:a', '192k', str(joined)], check=True)
        receipt['joined'] = str(joined); receipt['joined_seconds'] = round(duration(joined), 2)
    receipt['credits_after'] = None if mode == 'rest' else remaining_credits(cli)
    try:
        measured = float(before) - float(receipt['credits_after'])
        if speech and speech.provider == 'heygen':   # HeyGen speech credits are on their own rows
            measured -= speech.recorded
    except (TypeError, ValueError):
        measured = None
    if a.wallet:   # the wallet's balance is dollars (and auto-reload can raise it), so it never adjusts the credit count
        receipt['wallet_usd_measured'] = None if measured is None else round(measured, 4)
        measured = None
    if measured is not None and twin.recorded and abs(measured - twin.recorded) > 1e-9:
        twin.record(measured - twin.recorded, kind='adjustment', measured_total=measured, estimated_total=twin.recorded)
    receipt['all_ok'] = bool(clips) and all(c.get('status') == 'completed' for c in receipt['clips']) and \
        all(c.get('video_check', 'exact') == 'exact' and c.get('speech_check', 'exact') == 'exact' for c in receipt['clips'])
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=1))
    print(json.dumps({k: receipt[k] for k in ('joined', 'joined_seconds', 'credits_before', 'credits_after', 'all_ok') if k in receipt}, indent=1))


if __name__ == '__main__':
    main()
