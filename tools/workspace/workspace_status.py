#!/usr/bin/env python3
"""Read-only status and migration-aware path lookup for a content workspace."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout
try:
    from tools.workspace.moved_paths import current
except ImportError:  # clean public export without private archive move history
    def current(path: str | Path, root: Path) -> Path:
        p = Path(path)
        return p if p.is_absolute() else root / p


def _engine_and_plugin() -> tuple[Path, Path]:
    eng = engine_root()
    return eng, eng / "studio-plugin"


def _root() -> Path:
    layout = resolve_layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def _plugin() -> Path:
    return engine_root() / "studio-plugin"


def _old_roots() -> tuple[tuple[Path, Path], ...]:
    root = _root()
    plugin = _plugin()
    layout = resolve_layout()
    if layout.mode == "embedded":
        emb_path = layout.brand_dir / "creator-embedded.json"
        if emb_path.is_file():
            try:
                data = json.loads(emb_path.read_text(encoding="utf-8"))
                pairs = data.get("legacy_roots")
                if isinstance(pairs, list) and pairs:
                    return tuple(
                        (Path(str(src)), plugin if tgt == "plugin" else root)
                        for src, tgt in pairs
                        if isinstance(src, str) and src
                    )
            except (OSError, ValueError):
                pass
    return ()


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    if name == "PLUGIN":
        return _plugin()
    if name == "OLD_ROOTS":
        return _old_roots()
    if name == "BRAND":
        return resolve_layout().brand_dir
    if name == "STAGING":
        return resolve_layout().inbox_dir / "generated-media"
    raise AttributeError(name)


def resolve(value):
    root = _root()
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = root / path
    candidate = path
    for old, new in _old_roots():
        try:
            candidate = new / path.relative_to(old)
            break
        except ValueError:
            continue
    try:
        relative = candidate.relative_to(root)
        if relative.parts and relative.parts[0] == 'beru-workspace':
            candidate = root / 'workspace' / Path(*relative.parts[1:])
    except ValueError:
        pass
    if not candidate.exists():
        candidate = current(candidate, root)
    if candidate.exists():
        return {'path': str(candidate), 'exists': True, 'migrated': candidate != path}
    return {'path': str(path), 'exists': path.exists(), 'migrated': False,
            'note': 'No migrated target found; do not invent a replacement.'}


def layout_status():
    """One canonical copy in studio-plugin; shared and host discovery folders link to it."""
    eng, _ = _engine_and_plugin()
    checker = eng / 'tools/workspace/check_layout.py'
    if not checker.is_file():
        return {'checked': False, 'error': 'layout_checker_missing', 'path': str(checker)}
    completed = subprocess.run([sys.executable, '-m', 'tools.workspace.check_layout', '--root', str(eng)], cwd=eng,
                               capture_output=True, text=True, timeout=60)
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {'checked': False, 'error': 'layout_checker_failed', 'detail': completed.stderr[-1000:]}
    return {'checked': True, 'passed': result['passed'], 'problems': result['problems']}


def instruction_status():
    """All project kinds, Areas, Resources, Archive, and remaining legacy instruction files."""
    try:
        from tools.workspace.check_instructions import check
    except ImportError:
        return {'checked': False, 'reason': 'check_instructions_unavailable'}

    return check(_root())


def index_status():
    """Report stale, missing or orphaned generated index.md files across the whole workspace (the scope /reindex
    rebuilds: bucket roots plus every child of 1-Projects, 2-Areas, 4-Resources, 5-Archive). Read-only."""
    eng, _ = _engine_and_plugin()
    index_generator = eng / 'tools/workspace/okf-index.mjs'
    workspace = resolve_layout().workspace_root
    if not index_generator.is_file():
        return {'checked': False, 'error': 'index_generator_missing', 'path': str(index_generator)}
    try:
        completed = subprocess.run(['node', str(index_generator), '--check', '--workspace', '.'], cwd=workspace,
                                   capture_output=True, text=True, timeout=120)
        report = json.loads(completed.stdout.strip().splitlines()[-1])
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as exc:
        return {'checked': False, 'error': 'index_check_failed', 'detail': str(exc)[-500:]}
    fresh = not report['stale'] and not report['missing'] and not report['orphaned']
    report.update(checked=True, fresh=fresh, paths_relative_to=str(workspace),
                  fix=None if fresh else 'run bash tools/workspace/reindex.sh (never hand-edit index.md)',
                  note='orphaned = generated index.md in a folder that no longer gets one; /reindex deletes it. '
                       'hand_written = index.md without the generated header; /reindex leaves these alone')
    return report


STAGING_KEEP = {'README.md', '.gitignore', '2026-10-13-legacy-generated-media'}
STAGING_MAX_AGE_DAYS = 2
IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp'}
GENERATION_LOGS = ('generation-log.json', 'receipt.json')
SKIP_DIRS = {'node_modules', '__pycache__'}
LIST_CAP = 40


def _strings(value, out):
    if isinstance(value, str):
        out.add(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            out.add(str(key))
            _strings(item, out)
    elif isinstance(value, list):
        for item in value:
            _strings(item, out)
    return out


def _log_strings(folder, cache):
    """Every key and string value in the folder's generation-log.json / receipt.json (cached per folder)."""
    if folder not in cache:
        found = set()
        for name in GENERATION_LOGS:
            path = folder / name
            if path.is_file():
                try:
                    _strings(json.loads(path.read_text(encoding='utf-8')), found)
                except (OSError, ValueError):
                    pass
        cache[folder] = found
    return cache[folder]


def generated_media_status():
    """WC-23, report-only: staged generator output older than 2 days, and project images under assets/**/src/
    with no generation-log.json / receipt.json entry (by file name, stem or sha256) in the same or a parent folder."""
    root = _root()
    layout = resolve_layout()
    staging = layout.inbox_dir / 'generated-media'
    now = time.time()
    stale = []
    if staging.is_dir():
        for dirpath, dirnames, filenames in os.walk(staging):
            here = Path(dirpath)
            if here == staging:
                dirnames[:] = [d for d in dirnames if d not in STAGING_KEEP]
            dirnames[:] = [d for d in dirnames if not d.startswith('.')]
            for name in filenames:
                if name.startswith('.') or (here == staging and name in STAGING_KEEP):
                    continue
                path = here / name
                age = (now - path.stat().st_mtime) / 86400
                if age > STAGING_MAX_AGE_DAYS:
                    stale.append({'path': str(path.relative_to(root)), 'age_days': round(age, 1)})
    unlogged = []
    cache = {}
    for project in sorted(layout.projects_dir.glob('*/')):
        assets = project / 'assets'
        if not assets.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(assets):
            dirnames[:] = [d for d in dirnames if not d.startswith('.') and d not in SKIP_DIRS]
            here = Path(dirpath)
            rel_parts = here.relative_to(assets).parts
            if 'src' not in rel_parts:
                continue
            for name in filenames:
                path = here / name
                if path.suffix.lower() not in IMAGE_SUFFIXES:
                    continue
                strings = set()
                folder = here
                while True:
                    strings |= _log_strings(folder, cache)
                    if folder == project:
                        break
                    folder = folder.parent
                if any(name in text for text in strings) or path.stem in strings:
                    continue
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if any(digest in text for text in strings):
                    continue
                unlogged.append(str(path.relative_to(root)))
    return {
        'checked': True, 'report_only': True,
        'staging_older_than_2_days': {'count': len(stale), 'files': stale[:LIST_CAP]},
        'unlogged_src_images': {'count': len(unlogged), 'files': sorted(unlogged)[:LIST_CAP]},
        'fix': None if not (stale or unlogged) else (
            'file staged outputs into the owning project or Resources and append provider, model, prompt, cost and '
            'source_copy to that folder\'s generation-log.json or receipt.json (naming standard C12)'),
    }


SKIP_DIRS = {'node_modules', '_archive', '__pycache__', 'fixtures', 'assets', 'runtime', '.git'}


def memory_drift():
    """Heuristic, read-only: Claude memory notes that are newer than the rule files they name in backticks."""
    root = _root()
    plugin = _plugin()
    layout = resolve_layout()
    memory_dir = Path.home() / '.claude/projects' / str(root).replace('/', '-') / 'memory'
    if not memory_dir.is_dir():
        return {'checked': False, 'reason': f'no memory folder at {memory_dir}'}
    rule_dirs = (plugin / 'skills', plugin / 'references', plugin / 'agents', plugin / 'hooks',
                 layout.banks_dir / 'design-systems', layout.banks_dir / 'reference',
                 layout.workspace_root / '2-Areas/content-creation',
                 layout.projects_dir / 'PROJ-2026-07-youtube-content-system',
                 layout.presenter_profile_path.parent)
    by_name = {}
    for base in rule_dirs:
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                if name.endswith(('.md', '.yaml', '.json')):  # rule files, not code
                    by_name.setdefault(name, []).append(Path(dirpath) / name)
    import re
    folded = set()
    learnings = layout.banks_dir / 'learnings/history.jsonl'
    if learnings.is_file():
        for line in learnings.read_text(encoding='utf-8').splitlines():
            ev = json.loads(line) if line.strip() else {}
            note = memory_dir / str(ev.get('note', ''))
            if ev.get('event') == 'fold' and note.is_file() and \
                    hashlib.sha256(note.read_bytes()).hexdigest() == ev.get('note_sha256'):
                folded.update((ev['note'], f['file']) for f in ev.get('files', []))
    drift = []
    for note in sorted(memory_dir.glob('*.md')):
        if note.name == 'MEMORY.md':
            continue
        text = note.read_text(encoding='utf-8', errors='replace')
        older = []
        for ref in sorted(set(re.findall(r'`([^`\s]+\.(?:md|yaml|json))`', text))):
            candidates = [c for c in (root / ref, plugin / ref, plugin / 'skills' / ref, layout.workspace_root / ref,
                                      layout.banks_dir / ref) if c.is_file()]
            if not candidates:
                named = by_name.get(Path(ref).name, [])
                candidates = named if len(named) == 1 else []
            for path in candidates[:1]:
                rel_p = str(path.relative_to(root)) if path.is_relative_to(root) else str(path)
                if (note.name, rel_p) in folded:
                    continue
                if path.stat().st_mtime + 60 < note.stat().st_mtime:
                    older.append(rel_p)
        if older:
            drift.append({'note': note.name, 'newer_than': older})
    return {'checked': True, 'notes': len(list(memory_dir.glob('*.md'))) - 1, 'drift': drift,
            'meaning': 'each listed note was written after the files it names; fold its rule into them or confirm '
                       'they already say it, then touch nothing else'}


def director_drift():
    """Read-only: DIRECTOR.md points to the files that own each rule and holds no values of its own (AGENTS.md tier 3)."""
    import re
    root = _root()
    plugin = _plugin()
    brand = resolve_layout().brand_dir
    director = root / 'DIRECTOR.md'
    if not director.is_file():
        return {'checked': False, 'reason': 'no DIRECTOR.md at the repo root'}
    text = director.read_text(encoding='utf-8')
    names = {}
    for base in (plugin, brand):
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                names.setdefault(name, 0)
                names[name] += 1
    missing = []
    brand_prefix = brand.name + '/'
    for ref in sorted(set(re.findall(r'`([^`\s]+/[^`\s]*|[^`\s/]+\.(?:md|json|yaml|py))`', text))):
        if ref.startswith(brand_prefix):
            cand = brand / ref[len(brand_prefix):]
            ref = str(cand.relative_to(root)) if cand.is_relative_to(root) else str(cand)
        ref = ref.rstrip('/')
        if (root / ref).exists() or ('/' not in ref and names.get(ref)):
            continue
        missing.append(ref)
    fonts = set()
    for path in [brand / 'design-system.json', *brand.glob('styles/*/*.json')]:
        try:
            fonts.update(re.findall(r'"family":\s*"([^"]+)"', path.read_text(encoding='utf-8')))
        except OSError:
            pass
    values = sorted(set(re.findall(r'(?<![\w/])#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\b', text)
                        + re.findall(r'\b\d+(?:\.\d+)?px\b', text)
                        + [f for f in fonts if f in text]))
    return {'checked': True, 'missing_paths': missing, 'values': values, 'drift': bool(missing or values)}


def pitch_status(days=3):
    """Read-only: graphics gap-scan pitches and library candidates still waiting on Approve or Pass after `days` days."""
    from datetime import datetime, timedelta
    hist = resolve_layout().banks_dir / 'graphics-bank' / 'history.jsonl'
    if not hist.is_file():
        return {'checked': False, 'reason': 'no graphics bank'}
    pitches, decided = {}, set()
    for line in hist.read_text(encoding='utf-8').splitlines():
        ev = json.loads(line) if line.strip() else {}
        if ev.get('event') == 'pitch':
            pitches[ev['pitch']] = ev
        elif ev.get('event') == 'pitch-decision' and ev.get('verdict') in ('approve', 'pass'):
            decided.add(ev.get('pitch'))
    cutoff = datetime.now() - timedelta(days=days)
    waiting = [p for k, p in pitches.items() if k not in decided]
    stale = [{'pitch': p['pitch'], 'name': p.get('name'), 'video': p.get('video'), 'since': p['at'][:10]}
             for p in waiting if datetime.fromisoformat(p['at'][:19]) < cutoff]
    return {'checked': True, 'waiting': len(waiting), 'stale': stale,
            'meaning': f'pitches with no Approve or Pass after {days} days; open the library page '
                       '(make-motion-graphics/scripts/library_page.py serve) and ask Sid'}


def routines_status():
    """Scheduled routines against their prompts in studio-plugin/routines (#53): missing, changed or not in the repo."""
    try:
        from tools.workspace.routines import health
    except (ImportError, ModuleNotFoundError) as exc:  # noqa: BLE001 - report, never break the status check
        return {'passed': False, 'error': str(exc)}
    try:
        return health()
    except Exception as exc:  # noqa: BLE001 - report, never break the status check
        return {'passed': False, 'error': str(exc)}


def trial_cards_status():
    """Open trial-reel records waiting on Sid (#46; Studio's Inbox reads them once it exists)."""
    try:
        from tools.analytics.checkpoints.trial_loop import cards
        open_ = cards(open_only=True)
    except Exception as exc:  # noqa: BLE001 - report, never break the status check
        return {'checked': False, 'error': str(exc)}
    return {'checked': True, 'open': len(open_),
            'cards': [{'card': c['card'], 'kind': c['kind'], 'vid': c.get('vid'), 'title': c.get('title'),
                       'since': c['logged_at'][:10]} for c in open_],
            'meaning': 'share-trial: Sid shares the reel to followers in the Instagram app; reedit-hook-pick: Sid picks a '
                       'hook line; post-winner: Sid says send it for the other platforms. '
                       'python3 -m tools.analytics.checkpoints.trial_loop cards --open'}


def progress_status():
    """Per-project progress files (#51): fresh, stale (manifest changed since written) or missing. Read-only."""
    try:
        from tools.workspace.session_brief import progress_records
    except (ImportError, ModuleNotFoundError) as exc:  # noqa: BLE001 - report, never break the status check
        return {'checked': False, 'error': str(exc)}
    try:
        out = {'fresh': [], 'stale': [], 'missing': []}
        for name, _rec, state in progress_records():
            out[state].append(name)
        out['fix'] = None if not (out['stale'] or out['missing']) else \
            'python3 -m tools.pipeline.progress write <project> (or --all); the Stop hook refreshes changed projects'
        return out
    except Exception as exc:  # noqa: BLE001 - report, never break the status check
        return {'checked': False, 'error': str(exc)}


def content_graph_status():
    """Report-only: untagged projects and ideas, unknown topic, person or company names, and the stray and
    not-reused counts, from a fresh build of the content graph (tools/workspace/graph.py, ADR 0003)."""
    eng, _ = _engine_and_plugin()
    try:
        done = subprocess.run([sys.executable, '-m', 'tools.workspace.graph', 'status', '--fresh'], cwd=eng,
                              capture_output=True, text=True, timeout=90)
        return json.loads(done.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError) as error:
        return {'checked': False, 'report_only': True, 'reason': str(error)[:200]}


def main(*, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument('--resolve')
    parser.add_argument('--instructions-only', action='store_true', help='Audit shared instruction coverage without production checks')
    parser.add_argument('--progress', metavar='PROJECT',
                        help="Print a project's tool-written progress.md (the resume file) and say if it is stale")
    parser.add_argument('--brief', action='store_true',
                        help='Print the short live-state brief (projects by phase, waiting on Sid, checkpoints) and exit')
    args = parser.parse_args()
    if args.brief:
        try:
            from tools.workspace.session_brief import brief
        except ImportError:
            print(json.dumps(workspace_summary(resolve_layout().workspace_root), indent=2))
            return 0

        print(brief())
        return 0
    root = _root()
    eng, plugin = _engine_and_plugin()
    layout_cfg = resolve_layout()
    if args.progress:
        path = layout_cfg.projects_dir / args.progress / 'progress.md'
        if not path.is_file():
            print(f'No progress file yet; run python3 -m tools.pipeline.progress write {args.progress}')
            return 1
        print(path.read_text(encoding='utf-8'), end='')
        if args.progress in progress_status().get('stale', []):
            print(f'\n(stale: the manifest changed since this was written; run python3 -m tools.pipeline.progress '
                  f'write {args.progress})')
        return 0
    if args.resolve:
        result = resolve(args.resolve)
        print(json.dumps(result, indent=2))
        return 0 if result['exists'] else 1
    if args.instructions_only:
        result = instruction_status()
        print(json.dumps(result, indent=2))
        return 0 if result['passed'] else 1
    projects = layout_cfg.projects_dir
    results = []
    validator = eng / 'tools/pipeline/validate_episode.py'
    if not validator.is_file():
        print(json.dumps({'workspace': str(root), 'error': 'plugin_validator_missing'}))
        return 2
    for project in sorted(projects.glob('VID-*')):
        completed = subprocess.run([sys.executable, str(validator), str(project), '--stage', 'auto'],
                                   cwd=eng, capture_output=True, text=True, timeout=60)
        try:
            result = json.loads(completed.stdout)
        except json.JSONDecodeError:
            result = {'project': project.name, 'valid': False,
                      'error': 'validator_execution_failed', 'detail': completed.stderr[-1000:]}
        # `phase` is hand-edited; name the evidence that shows the project got further (reconciling needs Sid).
        result['phase_behind_evidence'] = [w['message'] for w in result.get('warnings', [])
                                           if w.get('code') == 'phase_behind_evidence']
        results.append(result)
    layout = layout_status()
    instructions = instruction_status()
    print(json.dumps({'workspace': str(root), 'plugin_source': str(plugin),
                      'projects': results, 'project_validation_scope': 'VID-* production gates only; all bundle instruction coverage is under instructions',
                      'layout': layout, 'instructions': instructions, 'index_status': index_status(),
                      'generated_media': generated_media_status(), 'memory_drift': memory_drift(),
                      'director_drift': director_drift(), 'content_graph': content_graph_status(),
                      'graphics_pitches': pitch_status(), 'routines': routines_status(), 'trial_cards': trial_cards_status(), 'progress': progress_status(), 'read_only': True,
                      'provider_auth_checked': False}, indent=2))
    return 0 if all(row.get('valid') for row in results) and layout.get('passed') and instructions['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())


def _layout_dirs(ws: Path) -> tuple[Path, Path, Path, Path]:
    """Return (projects_dir, banks_dir, ledgers_dir, state_dir) for split, embedded, or temp workspaces."""
    resolved = Path(ws).expanduser().resolve()
    if (resolved / "creator.json").is_file():
        layout = resolve_layout(resolved)
        return layout.projects_dir, layout.banks_dir, layout.ledgers_dir, layout.state_dir
    if (resolved / "workspace" / "1-Projects").is_dir() or (resolved / "workspace" / "4-Resources").is_dir():
        try:
            layout = resolve_layout(resolved)
            if layout.mode == "embedded" and layout.workspace_root.resolve() == (resolved / "workspace").resolve():
                return layout.projects_dir, layout.banks_dir, layout.ledgers_dir, layout.state_dir
        except Exception:
            pass
        emb = resolved / "workspace"
        return emb / "1-Projects", emb / "4-Resources", emb / "2-Areas" / "content-creation" / "ledgers", resolved / ".state"
    if (resolved / "1-Projects").is_dir() or (resolved / "4-Resources").is_dir():
        return resolved / "1-Projects", resolved / "4-Resources", resolved / "2-Areas" / "content-creation" / "ledgers", resolved / ".state"
    return resolved / "projects", resolved / "banks", resolved / "ledgers", resolved / ".state"


def _load_manifest_dict(project_dir: Path) -> dict | None:
    manifest = project_dir / "content-manifest.yaml"
    if not manifest.is_file():
        return None
    try:
        import yaml

        raw = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else None
    except Exception:
        return None


def _count_releases_in(state_dir: Path) -> int:
    rel_json = state_dir / "releases.json"
    if rel_json.is_file():
        try:
            raw = json.loads(rel_json.read_text(encoding="utf-8"))
            items = raw.get("releases") if isinstance(raw, dict) else None
            if isinstance(items, list):
                return len(items)
        except (OSError, json.JSONDecodeError):
            pass
    return 0


def _spend_summary_in(state_dir: Path, ledgers_dir: Path) -> tuple[int, float]:
    ledger = state_dir / "spend-ledger.jsonl"
    if not ledger.is_file():
        ledger = ledgers_dir / "spend.jsonl"
    if not ledger.is_file():
        return 0, 0.0
    count = 0
    total = 0.0
    try:
        lines = ledger.read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0, 0.0
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        count += 1
        usd = obj.get("estimated_usd")
        if not isinstance(usd, (int, float)):
            usd = obj.get("cost_usd")
        if isinstance(usd, (int, float)):
            total += float(usd)
    return count, round(total, 4)


def workspace_summary(workspace: Path) -> dict:
    """Summarize a workspace's projects, pending approvals, banks, releases, and logged spend."""
    ws = Path(workspace).expanduser().resolve()
    p_root, banks_root, ledgers_dir, state_dir = _layout_dirs(ws)
    projects: list[dict] = []
    by_phase: dict[str, list[str]] = {}
    waiting_on_creator: list[dict] = []

    if p_root.is_dir():
        for child in sorted(p_root.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            mf = _load_manifest_dict(child)
            if mf is None:
                continue
            pid = str(mf.get("project_id") or child.name)
            phase = str(mf.get("phase") or "unknown")
            approvals = mf.get("approvals") if isinstance(mf.get("approvals"), dict) else {}
            pending = [k for k, v in approvals.items() if not v]
            projects.append({
                "project_id": pid,
                "title": str(mf.get("working_title") or pid),
                "format": str(mf.get("format") or "unknown"),
                "phase": phase,
                "path": child.relative_to(ws).as_posix(),
                "pending_approvals": pending,
            })
            by_phase.setdefault(phase, []).append(pid)
            if pending and phase not in ("published", "archived", "killed"):
                waiting_on_creator.append({
                    "project_id": pid,
                    "phase": phase,
                    "next_approval": pending[0],
                })

    banks: dict[str, int] = {}
    if banks_root.is_dir():
        for bdir in sorted(banks_root.iterdir()):
            if not bdir.is_dir() or bdir.name.startswith("."):
                continue
            cat = bdir / "catalog.json"
            count = 0
            if cat.is_file():
                try:
                    data = json.loads(cat.read_text(encoding="utf-8"))
                    if isinstance(data, dict) and isinstance(data.get("items"), list):
                        count = len(data["items"])
                except Exception:
                    count = 0
            banks[bdir.name] = count

    spend_entries, total_usd = _spend_summary_in(state_dir, ledgers_dir)
    return {
        "ok": True,
        "workspace": str(ws),
        "config_present": (ws / "creator.json").is_file(),
        "project_count": len(projects),
        "by_phase": by_phase,
        "projects": projects,
        "waiting_on_creator": waiting_on_creator,
        "banks": banks,
        "release_count": _count_releases_in(state_dir),
        "spend_entries": spend_entries,
        "estimated_spend_usd": total_usd,
    }


def format_status_text(report: dict) -> str:
    lines = [
        f"Content Studio Workspace: {report['workspace']}",
        f"Projects: {report['project_count']} | Releases: {report['release_count']} | Logged spend: ${report['estimated_spend_usd']:.2f} ({report['spend_entries']} entries)",
    ]
    if report["by_phase"]:
        lines.append("\nBy phase:")
        for phase, pids in sorted(report["by_phase"].items()):
            lines.append(f"  - {phase}: {', '.join(pids)}")
    if report["waiting_on_creator"]:
        lines.append("\nWaiting on creator:")
        for item in report["waiting_on_creator"][:10]:
            lines.append(f"  - {item['project_id']} ({item['phase']}): needs {item['next_approval']} approval")
    if report["banks"]:
        summary = ", ".join(f"{k}={v}" for k, v in sorted(report["banks"].items()))
        lines.append(f"\nBanks: {summary}")
    return "\n".join(lines)
