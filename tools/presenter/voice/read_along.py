"""Free read-along audio of a script in Sid's local VoiceStudio clone, so he can listen while he reads.

  python3 read_along.py <project>/script.md                 # writes <project>/scratch/read-along/
  python3 read_along.py <project>/script.md --no-check      # skip the whisper word check
  python3 read_along.py <project>/script.md --profile <id> --seed 11

Reads the spoken words only: everything from the first `##` heading on, minus headings, [visual notes],
markdown and comments. One VoiceStudio request per paragraph (cached by text hash, so after an edit only
the changed paragraphs are re-read), then stitched with short gaps (longer between sections) and
loudness-normalised to -16 LUFS. Writes read-along-<sha8>.mp3 plus read-along-<sha8>.md (each paragraph
with its start time). Free and on-device: VoiceStudio (OmniVoice) must be installed; the script opens it
when its API at 127.0.0.1:3900 isn't up. This is a scratch read for Sid's ears, never narration for a cut
(cuts use the ElevenLabs PVC, presenter_voice.py). Profile, seed and effect come from presenter-profile.yaml
local_fallback.read_along.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import repo_root

import argparse, hashlib, json, re, shutil, subprocess, sys, tempfile, time, urllib.request
from difflib import SequenceMatcher
from pathlib import Path

WORKSPACE = repo_root() / 'workspace'
PROFILE_YAML = WORKSPACE / '4-Resources/presenter/presenter-profile.yaml'
API = 'http://127.0.0.1:3900'
WHISPER_CPP_MODEL = Path.home() / '.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin'
RETRY_SEEDS = (11, 23)  # worked as retakes in the October tests (voice-clone-runbook.md)
PARA_GAP, SECTION_GAP = 0.45, 1.0


def settings():
    try:
        import yaml
    except ImportError:  # rerun under the workspace venv, which has PyYAML
        venv = WORKSPACE.parent / '.venv/bin/python'
        if venv.exists() and Path(sys.executable) != venv:
            sys.exit(subprocess.call([str(venv), *sys.argv]))
        raise
    cfg = yaml.safe_load(PROFILE_YAML.read_text()) or {}
    ra = (cfg.get('local_fallback') or {}).get('read_along') or {}
    if not ra.get('profile_id'):
        sys.exit(f'No local_fallback.read_along.profile_id in {PROFILE_YAML}; build a VoiceStudio profile first.')
    return ra


# ---------- script -> spoken paragraphs ----------

def spoken_sections(md: str):
    """[[paragraph, ...], ...] per section. Skips frontmatter, the preamble before the first ##, headings,
    bracketed visual notes, HTML comments and fenced code."""
    md = re.sub(r'\A---\n.*?\n---\n', '', md, flags=re.S)
    md = re.sub(r'<!--.*?-->', '', md, flags=re.S)
    md = re.sub(r'```.*?```', '', md, flags=re.S)
    start = re.search(r'^## ', md, flags=re.M)
    if start:
        md = md[start.start():]
    sections, cur = [], []
    for block in re.split(r'\n\s*\n', md):
        block = block.strip()
        if not block:
            continue
        if block.startswith('#'):
            lines = block.split('\n')
            if cur:
                sections.append(cur)
                cur = []
            block = '\n'.join(lines[1:]).strip()  # a heading may sit directly on its first line
            if not block:
                continue
        text = for_the_ear(block)
        if text:
            cur.append(text)
    if cur:
        sections.append(cur)
    return sections


def for_the_ear(block: str) -> str:
    t = re.sub(r'\[[^\]]*\]\([^)]*\)', lambda m: m.group(0)[1:m.group(0).index(']')], block)  # [text](url) -> text
    t = re.sub(r'\[[^\]]*\]', ' ', t)                       # [visual notes]
    t = re.sub(r'^\s*(>|[-*+]|\d+\.)\s+', '', t, flags=re.M)  # quote and list markers
    t = re.sub(r'[*_`~]+', '', t)
    t = re.sub(r'\b([\w-]+)\.md\b', r'\1 dot M D', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t if re.search(r'[A-Za-z0-9]', t) else ''


# ---------- VoiceStudio ----------

def api_ready() -> bool:
    try:
        with urllib.request.urlopen(f'{API}/model/status', timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def ensure_app():
    if api_ready():
        return
    if not Path('/Applications/VoiceStudio.app').exists():
        sys.exit('VoiceStudio is not installed (/Applications/VoiceStudio.app). See voice-clone-runbook.md.')
    subprocess.run(['open', '-g', '-a', 'VoiceStudio'])
    for _ in range(90):
        time.sleep(2)
        if api_ready():
            return
    sys.exit('VoiceStudio did not come up on 127.0.0.1:3900 within 3 minutes.')


LOCK = Path.home() / '.cache' / 'voicestudio-read-along.lock'


def generate(text: str, ra: dict, seed: int, out: Path):
    """One paragraph at a time across every session: several sessions reading scripts at once made OmniVoice
    grow to 21 GB and swap, about 3 min per line (2026-11-14). The lock makes them take turns."""
    import fcntl
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, 'w') as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('  waiting: another read-along is using VoiceStudio', file=sys.stderr)
            fcntl.flock(lk, fcntl.LOCK_EX)
        _generate(text, ra, seed, out)


def _generate(text: str, ra: dict, seed: int, out: Path):
    cmd =['curl', '-s', '-m', '900', '-o', str(out), '-w', '%{http_code}', f'{API}/generate',
           '-F', f'text={text}', '-F', f'profile_id={ra["profile_id"]}', '-F', f'seed={seed}',
           '-F', f'effect_preset={ra.get("effect_preset", "raw")}', '-F', 'language=English']
    if ra.get('engine'):
        cmd += ['-F', f'engine={ra["engine"]}']
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or r.stdout.strip() != '200' or out.stat().st_size < 2000:
        body = out.read_text(errors='ignore')[:400] if out.exists() else ''
        out.unlink(missing_ok=True)
        if 'model_licence_required' in body:
            sys.exit('VoiceStudio needs the OmniVoice model licence accepted (Model Catalogue in the app). '
                     'That is Sid\'s click; ask him, never accept it for him.')
        sys.exit(f'VoiceStudio /generate failed (curl {r.returncode}, HTTP {r.stdout.strip()}) for: {text[:60]}… {body}')


def heard(path: Path) -> str | None:
    exe = shutil.which('whisper-cli')
    if not exe or not WHISPER_CPP_MODEL.exists():
        return None
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / 'a.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(path), '-ar', '16000', '-ac', '1', str(wav)], check=True)
        out = subprocess.run([exe, '-m', str(WHISPER_CPP_MODEL), '-f', str(wav), '-l', 'en', '-nt', '-np'],
                             capture_output=True, text=True)
    return out.stdout.strip()


def words(s: str):
    s = re.sub(r'\.md\b', ' dot m d', s.lower())  # whisper writes "dot M D" back as ".md"
    return re.sub(r'[^a-z0-9 ]', ' ', s).split()


def match(text: str, got: str) -> float:
    return SequenceMatcher(None, words(text), words(got)).ratio()


def duration(path: Path) -> float:
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('script', type=Path)
    ap.add_argument('--out-dir', type=Path, help='default: <script folder>/scratch/read-along')
    ap.add_argument('--profile')
    ap.add_argument('--seed', type=int)
    ap.add_argument('--no-check', action='store_true', help='skip the whisper word check and retakes')
    ap.add_argument('--force', action='store_true', help='re-read every paragraph, ignoring the cache')
    a = ap.parse_args()

    ra = settings()
    if a.profile:
        ra['profile_id'] = a.profile
    seed = a.seed if a.seed is not None else int(ra.get('seed', 7))
    md = a.script.read_text()
    sections = spoken_sections(md)
    if not sections:
        sys.exit(f'No spoken text found in {a.script} (expects ## sections).')
    sha = hashlib.sha256(md.encode()).hexdigest()
    out_dir = a.out_dir or a.script.parent / 'scratch' / 'read-along'
    parts_dir = out_dir / 'parts'
    parts_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / f'read-along-{sha[:8]}'
    if stem.with_suffix('.mp3').exists() and not a.force:
        print(f'up to date: {stem.with_suffix(".mp3")}')
        return

    ensure_app()
    n = sum(len(s) for s in sections)
    print(f'{n} paragraphs in {len(sections)} sections, profile {ra["profile_id"]}, seed {seed}', file=sys.stderr)
    plan, i = [], 0
    for si, sec in enumerate(sections):
        for pi, text in enumerate(sec):
            i += 1
            key = hashlib.sha256(f'{ra["profile_id"]}|{seed}|{ra.get("effect_preset", "raw")}|{text}'.encode()).hexdigest()[:16]
            wav = parts_dir / f'{key}.wav'
            meta = parts_dir / f'{key}.json'
            if a.force or not wav.exists():
                score, used, best = None, seed, None
                t0 = time.time()
                for s in (seed, *([] if a.no_check else RETRY_SEEDS)):
                    generate(text, ra, s, wav)
                    if a.no_check:
                        break
                    got = heard(wav)
                    score, used = (None if got is None else round(match(text, got), 3)), s
                    if score is None or score >= 0.9:
                        break
                    if best is None or score > best[0]:
                        best = (score, s, wav.read_bytes())
                    print(f'  retake {i} (match {score}, seed {s})', file=sys.stderr)
                else:
                    if best and best[0] > (score or 0):  # every take was low: keep the best one, not the last
                        score, used = best[0], best[1]
                        wav.write_bytes(best[2])
                meta.write_text(json.dumps({'text': text, 'seed': used, 'match': score}))
                print(f'  {i}/{n} read in {time.time() - t0:.0f}s', file=sys.stderr)
            info = json.loads(meta.read_text()) if meta.exists() else {'match': None}
            plan.append({'section': si, 'text': text, 'wav': wav, 'match': info.get('match'),
                         'gap': SECTION_GAP if (pi == 0 and si > 0) else PARA_GAP})

    # stitch: trim edge silence per part, add gaps, normalise
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        lst, t, rows = [], 0.0, []
        for k, p in enumerate(plan):
            if k:
                gap = d / f'gap{k}.wav'
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'anullsrc=r=24000:cl=mono',
                                '-t', str(p['gap']), str(gap)], check=True)
                lst.append(gap)
                t += p['gap']
            trimmed = d / f'p{k}.wav'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(p['wav']), '-ar', '24000', '-ac', '1', '-af',
                            'silenceremove=start_periods=1:start_threshold=-45dB,areverse,'
                            'silenceremove=start_periods=1:start_threshold=-45dB,areverse', str(trimmed)], check=True)
            rows.append((t, p))
            lst.append(trimmed)
            t += duration(trimmed)
        concat = d / 'list.txt'
        concat.write_text(''.join(f"file '{x}'\n" for x in lst))
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(concat),
                        '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11', '-ac', '1', '-ar', '44100', '-b:a', '128k',
                        str(stem.with_suffix('.mp3'))], check=True)

    flagged = [k + 1 for k, (_, p) in enumerate(rows) if p['match'] is not None and p['match'] < 0.9]
    lines = [f'# Read-along: {a.script.parent.name}', '',
             f'Audio: `{stem.with_suffix(".mp3").name}` ({t / 60:.1f} min). Local VoiceStudio clone, profile '
             f'`{ra["profile_id"]}`, seed {seed}; a scratch read for listening, not narration. '
             f'Script sha256 `{sha[:12]}`.', '']
    if flagged:
        lines += [f'Word check below 90% on paragraph(s) {", ".join(map(str, flagged))}: listen there for a dropped or changed word.', '']
    last = -1
    for k, (start, p) in enumerate(rows):
        if p['section'] != last:
            lines.append(f'## Section {p["section"] + 1}')
            last = p['section']
        lines.append(f'**[{int(start // 60)}:{int(start % 60):02d}]** {p["text"]}')
        lines.append('')
    stem.with_suffix('.md').write_text('\n'.join(lines))
    print(stem.with_suffix('.mp3'))
    print(stem.with_suffix('.md'))


if __name__ == '__main__':
    main()
