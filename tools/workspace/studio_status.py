#!/usr/bin/env python3
"""Inspect local studio setup without network calls, credentials, or generation."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import creator_profile, resolve_layout


def _root() -> Path:
    return engine_root() / "studio-plugin"


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    raise AttributeError(name)

def classify(section):
    if section.get("skipped"):
        return "skipped"
    return "passed" if section.get("passed") is True else "failed"

WHISPER_MODELS = Path(os.environ.get("WHISPER_MODEL_DIR", "~/.local/share/whisper-cpp/models")).expanduser()
# Pieces outside git the pipeline needs. Editorial Intelligence, Remotion Starter, the motion lab, OpenMontage and the
# .migration receipts were never restored after the October move and were retired on 2026-10-26 (Sid); see
# docs/history-and-recovery.md.
EXTERNAL_DEPENDENCIES = (
    ("creator-intelligence ledger", ".state/creator-intelligence"),
)


def first_line(command):
    try:
        completed = subprocess.run(command, check=False, capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return completed.stdout.splitlines()[0].strip() if completed.stdout else None


def stale_reasons(environment, current):
    if not environment:
        return ["report predates toolchain recording"]
    return [f"{name} changed: {environment.get(name)} -> {current.get(name)}"
            for name in ("node", "ffmpeg") if environment.get(name) != current.get(name)]


def add_footage_bank(add):
    """Analysis venv and model cache (no imports run), plus bank coverage and people counts (no names)."""
    try:
        from tools.footage import footage_env as env

        stamp = json.loads(env.STAMP.read_text()) if env.STAMP.is_file() else {}
        env_ok = env.PY.is_file() and stamp.get("requirements_sha") == env.req_hash()
        models = env.models_status()
    except ImportError:
        add("Footage analysis environment", "needs_setup", "Optional Wave 2 footage package not installed.",
            "Install Wave 2 footage indexing to enable local footage bank analysis.")
        return
    except (OSError, ValueError) as exc:
        add("Footage analysis environment", "needs_setup", f"Could not read: {exc}", "Run footage_env.py check.")
        return
    try:
        from tools.footage.engine.footage_engine.registry import STAGES
    except ImportError:
        add("Footage analysis environment", "needs_setup", "Optional Wave 2 footage_engine registry not installed.",
            "Install Wave 2 footage indexing to enable local footage bank analysis.")
        return
    used = {m for spec in STAGES.values() for m in spec["models"]}
    missing = sorted(name for name, ok in models.items() if not ok and name in used)
    later = sorted(name for name, ok in models.items() if not ok and name not in used)
    add("Footage analysis environment", "configured" if env_ok and not missing else "needs_setup",
        f"venv {env.VENV}: {'matches requirements' if env_ok else 'missing or stale'}; models for current stages "
        + (f"missing {', '.join(missing)}" if missing else "cached")
        + (f"; not yet fetched for later stages: {', '.join(later)}" if later else "")
        + ". Imports are not run here (footage_env.py check runs them).",
        "python3 -m tools.footage.footage_env setup --yes / models fetch --yes <name> (downloads; Sid's OK).")
    try:
        from tools.footage import footage_bank as bank_mod

        bank = bank_mod.Bank(bank_mod.default_bank())
        st = bank_mod.fold(bank.load())
    except ImportError:
        add("Footage bank", "needs_setup", "Optional Wave 2 footage_bank module not installed.",
            "Install Wave 2 footage indexing to enable the footage bank.")
        return
    except (OSError, ValueError, SystemExit) as exc:
        add("Footage bank", "needs_execution_check", f"Bank unreadable: {exc}", "Check footage-bank/history.jsonl.")
        return
    parts = []
    for sid in sorted(st["shoots"]):
        shas = {s for s, a in st["assets"].items() if a.get("shoot") == sid}
        done = {}
        for (s, stage) in st["stages"]:
            if s in shas:
                done[stage] = done.get(stage, 0) + 1
        fails = sum(1 for k in st["failures"] if k[0] in shas)
        cover = ", ".join(f"{k} {v}" for k, v in sorted(done.items()))
        parts.append(f"{sid}: {len(shas)} assets ({cover or 'nothing analysed'}; {fails} failures)")
    people = len([p for p in st["people"].values() if str(p.get("person", "")).startswith("p-")])
    pets = len([p for p in st["people"].values() if str(p.get("person", "")).startswith("pet-")])
    add("Footage bank", "pilot_tested" if st["stages"] else "needs_execution_check",
        ("; ".join(parts) or "No shoots registered.") + f". People {people}, pets {pets}; "
        f"{len(st['decisions'])} decisions by Sid. Local only; history is not in git.",
        "footage_bank.py status --failures; back history.jsonl up to the SSD.")


RESOLVE_APP = Path("/Applications/DaVinci Resolve/DaVinci Resolve.app")
RESOLVE_SCRIPTING = Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/Modules")
BLENDER_APP = Path("/Applications/Blender.app")


def app_version(app):
    """CFBundleShortVersionString from an app's Info.plist (no launch)."""
    import plistlib
    try:
        with open(app / "Contents/Info.plist", "rb") as fh:
            return plistlib.load(fh).get("CFBundleShortVersionString")
    except (OSError, ValueError):
        return None


def process_running(name):
    try:
        return subprocess.run(["pgrep", "-x", name], check=False, capture_output=True).returncode == 0
    except FileNotFoundError:
        return None


def port_listening(port):
    """A loopback connect only (127.0.0.1); no network call leaves the machine."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def add_edit_tools(root, workspace, add):
    """DaVinci Resolve, Blender, Crate and the device sampler (2026-10-19): installed, version, running. Nothing is
    launched or rendered here."""
    version = app_version(RESOLVE_APP) if RESOLVE_APP.is_dir() else None
    running = process_running("Resolve")
    scripting = (RESOLVE_SCRIPTING / "DaVinciResolveScript.py").is_file()
    if RESOLVE_APP.is_dir():
        add("DaVinci Resolve", "configured" if scripting else "needs_setup",
            f"{RESOLVE_APP.name} {version or 'version unknown'} (from its Info.plist); running: {running}; scripting module "
            f"{'present' if scripting else 'missing'} at {RESOLVE_SCRIPTING}. Builds go through lib/resolve_build "
            "(resolve_turn, run_with_watchdog); not driven here.",
            "Launch Resolve (the official Resolve MCP launch_resolve, or open the app) before a device lab, recap or vlog build.")
    else:
        add("DaVinci Resolve", "needs_setup", f"{RESOLVE_APP} not found.",
            "Install DaVinci Resolve Studio; edit-vlog, grade-video and the device labs build in it.")
    blender = shutil.which("blender") or (str(BLENDER_APP / "Contents/MacOS/Blender") if BLENDER_APP.is_dir() else None)
    if blender:
        bversion = app_version(BLENDER_APP) if BLENDER_APP.is_dir() else None
        bversion = bversion or first_line([blender, "--version"])
        add("Blender", "configured",
            f"{blender}, version {bversion or 'unknown'}; make-3d-shots runs it headless through blender_run.py "
            "(blender_run.py --self-test runs a good and a bad script). No render here.",
            "Quality sample first (EEVEE toon chip is the bar) before any production shot.")
    else:
        add("Blender", "needs_setup", "No blender on PATH and no /Applications/Blender.app.",
            "Install Blender 5.2 (brew install --cask blender) for make-3d-shots.")
    # Manim (2026-11-27, #83): its own venv, version read without importing it into this process; no render here
    try:
        from tools.motion.manim import manim_run
    except ImportError:
        manim_run = None
    mversion = manim_run.installed_version() if manim_run is not None else None
    if manim_run is None:
        add("Manim", "needs_setup", "Optional tools.motion.manim package not installed.",
            "Install Wave 2 math animation tooling for make-math-animation.")
    elif mversion:
        add("Manim", "configured" if mversion == manim_run.MANIM_VERSION else "needs_setup",
            f"venv {manim_run.venv_dir()}, Manim {mversion} (pinned {manim_run.MANIM_VERSION}); make-math-animation runs it "
            "headless through manim_run.py (--self-test renders a good and a bad scene). LaTeX: "
            f"{'present' if shutil.which('latex') else 'not installed (MathTex, Tex and DecimalNumber fail; use look.text)'}. "
            "No render here.",
            "Quality sample first: no Manim look is approved yet (gradient-descent practice brief b15)."
            if mversion == manim_run.MANIM_VERSION else "python3 -m tools.motion.manim.manim_run setup")
    else:
        add("Manim", "needs_setup", f"No Manim venv at {manim_run.venv_dir()}.",
            "brew install pkgconf, then python3 -m tools.motion.manim.manim_run setup (free, local) for make-math-animation.")
    crate = workspace / "tools/assets/crate/app.py"
    add("Crate asset app", ("running" if port_listening(8780) else "configured") if crate.is_file() else "missing",
        f"{crate.relative_to(workspace)} {'present' if crate.is_file() else 'missing'}; http://127.0.0.1:8780/ "
        f"{'answering' if port_listening(8780) else 'not running'}. Read-only over the banks.",
        "python3 -m tools.assets.crate.app serve")
    sampler = workspace / "tools/editing/vlog/device_sampler.py"
    picks = sorted(resolve_layout().projects_dir.glob("*/edit/device-samples/picks.json"))
    add("Device sampler", ("running" if port_listening(8772) else "configured") if sampler.is_file() else "missing",
        f"{sampler.relative_to(workspace)} {'present' if sampler.is_file() else 'missing'}; http://127.0.0.1:8772/ "
        f"{'answering' if port_listening(8772) else 'not running'}; picks kept in {len(picks)} project(s) "
        "(local, git-ignored; only the page writes them).",
        "python3 -m tools.editing.vlog.device_sampler serve <VID project>")


def collect(root=None):
    if root is None:
        root = _root()
    workspace = root.parent
    layout = resolve_layout()
    who = str(creator_profile().get("name") or "creator")
    runtime = workspace / "tools/editing/legacy/remotion"
    records = []
    def add(name, status, evidence, next_step):
        records.append(dict(capability=name, status=status, evidence=evidence, next_step=next_step))
    available = {name: shutil.which(name) is not None for name in ("ffmpeg", "ffprobe", "node", "hyperframes", "whisper-cli")}
    current = {"node": first_line(["node", "--version"]), "ffmpeg": first_line(["ffmpeg", "-version"])}

    venv_python = workspace / ".venv/bin/python"
    venv_ok = venv_python.is_file() and subprocess.run([str(venv_python), "-c", "import yaml, jsonschema"],
                                                      check=False, capture_output=True).returncode == 0
    add("Python environment", "configured" if venv_ok else "needs_setup",
        f"{venv_python} with pyyaml and jsonschema: {venv_ok}",
        "Run `uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt` from the workspace root.")

    subtitles = available["ffmpeg"] and " subtitles " in (subprocess.run(["ffmpeg", "-hide_banner", "-filters"], check=False,
                                                                          capture_output=True, text=True).stdout or "")
    add("Local editing", "configured" if available["ffmpeg"] and available["ffprobe"] else "needs_setup",
        f"Executable discovery only: {current['ffmpeg']}; subtitles filter (caption burn-in): {subtitles}",
        "Run the editing fixture; review a real project cut before production approval.")

    models = sorted(path.name for path in WHISPER_MODELS.glob("ggml-*.bin")) if WHISPER_MODELS.is_dir() else []
    add("Local transcription", "configured" if available["whisper-cli"] and models else "needs_setup",
        f"whisper-cli: {available['whisper-cli']}; models in {WHISPER_MODELS}: {models or 'none'}. ElevenLabs is paid and not checked.",
        "Pass the model path to audit_source_fillers.py --model.")

    remotion_cli = (runtime / "node_modules/.bin/remotion").is_file() and available["node"]
    add("Remotion", "retired",
        f"Used only by the July 2026 Core Video Kit bookends (one verified render, the Codex video); the live sketchnote and "
        f"editorial looks render in HyperFrames. Runtime CLI present: {remotion_cli}. Kept for old receipts, not for new work.",
        "None. Don't start new work in Remotion; use HyperFrames.")

    import re as _re
    callers, pins = [], set()
    for script in sorted((root / "skills").glob("*/scripts/*.py")):
        text = script.read_text(encoding="utf-8", errors="replace")
        found = _re.findall(r"hyperframes@([0-9][0-9.]*)", text)
        if found or "npx hyperframes" in text:
            callers.append(script.relative_to(root / "skills").as_posix())
            pins.update(found)
    hf_ok = available["node"] and bool(callers)
    add("Hyperframes", "integrated" if hf_ok else ("cli_only" if available["hyperframes"] else "needs_setup"),
        f"{len(callers)} plugin scripts render or check through npx hyperframes (pinned {', '.join(sorted(pins)) or 'unpinned'}), "
        f"e.g. {', '.join(callers[:3])}; node found: {available['node']}; global CLI found: {available['hyperframes']}. This check does not render.",
        "Render one composition with its builder's --check before trusting a new machine.")

    # User-level skills from heygen-com/hyperframes (installed with `npx skills`); compose-editorial-short depends on them.
    skill_roots = {"~/.claude/skills": Path.home() / ".claude/skills", "~/.agents/skills": Path.home() / ".agents/skills"}
    wanted = ("hyperframes", "hyperframes-cli", "hyperframes-registry", "media-use")
    absent = {label: [name for name in wanted if not (base / name / "SKILL.md").is_file()] for label, base in skill_roots.items()}
    add("Hyperframes and media-use skills", "present" if not any(absent.values()) else "missing",
        "; ".join(f"{label}: " + (f"missing {', '.join(names)}" if names else "all present") for label, names in absent.items())
        + ". Presence only; the skills are not run here.",
        "Reinstall with `npx skills add heygen-com/hyperframes` (user level, recorded in ~/.agents/.skill-lock.json).")
    # Impeccable (pbakaus/impeccable, Apache 2.0): design critique, audit and polish for Studio and review pages (2026-10-18)
    imp = Path.home() / ".claude/skills/impeccable/SKILL.md"
    add("Impeccable design skill", "present" if imp.is_file() else "missing", f"{imp}. Presence only; its launcher binary is not run here.",
        "Reinstall with `npx skills add pbakaus/impeccable -g -s impeccable -a claude-code -y`.")
    ledger = layout.banks_dir / "thumbnail-studio/likeness/ledger.json"
    if ledger.exists():
        try:
            items = json.loads(ledger.read_text()).get("items", {}).values()
            yes = sum(1 for i in items if i.get("kind") == "generated" and i.get("label") == "yes")
            hist = ledger.parent.parent / "history.jsonl"
            events = [json.loads(l) for l in hist.read_text().splitlines() if l.strip()] if hist.exists() else []
            renders = sum(1 for e in events if e.get("event") == "render")
            results = sum(1 for e in events if e.get("event") == "ab-result")
            finals = [e for e in events if e.get("event") == "final"]
            videos = len({e.get("video") for e in finals if e.get("video")})
            add("Thumbnails", "pilot_tested",
                f"Likeness ledger: {yes} generated images rated 'yes' by Sid. {len(finals)} finals registered across {videos} videos "
                f"({renders} logged renders); automatic checks, options board, gated finals and guard hooks exist. "
                f"{results} Test & Compare result(s) recorded.",
                "Run design-video-thumbnail then review-video-thumbnails; every image of Sid still needs a ledger 'yes', "
                "and the A/B learning loop is unproven until a Test & Compare result is recorded.")
        except (OSError, ValueError):
            add("Thumbnails", "needs_execution_check", "Likeness ledger unreadable.", "Repair the ledger JSON.")
    else:
        add("Thumbnails", "needs_execution_check", "No likeness ledger yet.",
            "Run evaluate-presenter-likeness before using generated images of Sid.")
    add("Research and analytics", "needs_connection_check", "Collectors and local fixtures exist; no credentials or network checked.",
        "Check the selected connection and perform one authorized read.")
    heygen_cli = Path.home() / ".local/bin/heygen"
    heygen_oauth = (Path.home() / ".heygen/credentials").is_file()
    if heygen_cli.is_file():
        add("HeyGen", "pilot_tested" if heygen_oauth else "needs_setup",
            f"CLI at {heygen_cli}; stored login {'present' if heygen_oauth else 'missing'}; heygen-api wallet wrapper "
            f"{'present' if (Path.home() / '.local/bin/heygen-api').is_file() else 'missing'}. Twin renders verified 2026-10-12 via make-avatar-video.",
            "Disclose credits with render_avatar_lines.py --dry-run and get the creator's go-ahead before each batch."
            if heygen_oauth else "Run `heygen auth login --oauth` (Creator plan).")
    else:
        add("HeyGen", "needs_setup", "HeyGen CLI not installed.",
            "Install from the official heygen-com/heygen-cli install script, then log in with OAuth.")
    proj = layout.presenter_profile_path.parent
    presets = layout.voice_presets_path
    presenter_voice = workspace / "tools/presenter/voice/presenter_voice.py"
    voicestudio = Path("/Applications/VoiceStudio.app").is_dir()
    if presets.is_file() and presenter_voice.is_file():
        add("Creator AI voice", "pilot_tested",
            f"ElevenLabs PVC presets in {presets.name}; generator {presenter_voice.name}; key from ELEVENLABS_API_KEY "
            f"(configure via `cs connect elevenlabs` or workspace `.env`) or the Keychain fallback; not checked here. "
            f"VoiceStudio local fallback app {'installed' if voicestudio else 'missing'}.",
            "Check the active provider in voice-presets.yaml; `heygen auth status` verifies the HeyGen login without generating audio. "
            "presenter_voice.py --check generates audio before checking it, so use it only within authorized generation scope.")
    else:
        add("Creator AI voice", "needs_setup", "voice-presets.yaml or presenter_voice.py missing.",
            "Restore them from the presenter registry (manage-presenter-avatar).")
    posting = workspace / "tools/posting/post_content.py"
    add("Publishing", "needs_connection_check" if posting.is_file() else "needs_setup",
        "Direct posting adapter present (post_content.py: plan, stage, send); release registry and promotion scripts exist. "
        "This check does not test live account scopes, upload or publishing."
        if posting.is_file() else "Direct posting adapter post_content.py is missing.",
        "Run the selected platform's read-only connection check and inspect the post plan; "
        "stage/send only with the required authorization.")
    try:
        from tools.generation import registry as _generation
        _cfg = _generation.load_config()
        _ledgers = layout.ledgers_dir
        _passed = {r.get("model") for r in _generation.test_rows(_ledgers) if r.get("ok")}
        _by_job = {}
        for _id, _model in _cfg["models"].items():
            _slot = _by_job.setdefault(_model["job"], [0, 0])
            _slot[1] += 1
            _slot[0] += 1 if (_id in _passed or _model.get("route")) and _id not in _cfg.get("blocked", {}) else 0
        add("Generation providers", "pilot_tested" if _passed else "needs_connection_check",
            "One switchable layer (tools/generation, ADR 0002). Live-tested or already-working models per job: "
            + ", ".join(f"{job} {ok} of {total}" for job, (ok, total) in sorted(_by_job.items()))
            + f". Hosts: fal (FAL_KEY), ElevenLabs, HeyGen, Gemini (GEMINI_API_KEY, analysis), treg (TREG_TOKEN). "
            f"Blocked: {', '.join(sorted(_cfg.get('blocked', {}))) or 'none'}. Keys are not checked here.",
            "Run `python3 -m tools.generation.generate menu --job <job>` for what is "
            "usable now and `... generate keys` for which key names are set; every paid call still needs explicit OK.")
    except Exception as exc:  # the status report must not fail because one section did
        add("Generation providers", "needs_setup", f"tools/generation could not be read: {exc}", "Fix tools/generation/models.json.")
    add("OpenMontage", "reference_only", "Development audit/import skill; not a required production runtime.",
        "Inspect a concrete missing capability before choosing an integration.")

    add_footage_bank(add)
    add_edit_tools(root, workspace, add)

    missing = [label for label, relative in EXTERNAL_DEPENDENCIES if not (workspace / relative).exists()]
    add("External dependencies", "missing" if missing else "present",
        "Missing: " + ", ".join(missing) if missing else "All restored pieces are present.",
        "Recreate the missing piece (docs/history-and-recovery.md says where each lives).")

    report_path = root / "evals/readiness/local-evals.json"
    tests = None
    if report_path.is_file():
        report = json.loads(report_path.read_text())
        stale = stale_reasons(report.get("environment"), current)
        tests = {"report": str(report_path), "generated_at": report.get("generated_at"), "stale": bool(stale), "stale_reasons": stale,
                 "scope": "Stored local fixture evidence, not a live provider check",
                 "checks": {name: classify(section) for name, section in report.get("sections", {}).items()}}
    return {"checked_at": datetime.now(timezone.utc).isoformat(), "network_called": False,
            "credentials_read": False, "capabilities": records, "stored_evaluations": tests,
            "proof_directory": str(root / "evals/readiness/proofs")}

def main(*, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = collect()
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print("STUDIO SETUP — configured does not mean output-verified\n")
        for row in result["capabilities"]:
            print(f"{row['capability']}: {row['status']}\n  {row['evidence']}\n  Next: {row['next_step']}")
        tests = result["stored_evaluations"]
        if tests:
            print("\nStored local checks: " + json.dumps({state: list(tests['checks'].values()).count(state) for state in ('passed', 'failed', 'skipped')}))
            print(f"Generated: {tests['generated_at'] or 'unknown'}" + (f"  STALE: {'; '.join(tests['stale_reasons'])}" if tests["stale"] else ""))
            print("Report: " + tests['report'])
        print("\nThis diagnostic never marks a skipped test or a configured provider as working.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
