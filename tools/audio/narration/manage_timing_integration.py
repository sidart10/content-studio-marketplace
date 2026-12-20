#!/usr/bin/env python3
"""Record timing authority, the integration pass, and dependency lineage for a VID project.

Subcommands:
  timing       transcribe Sid's scratch narration locally, verify it against the locked script, record timing_authority
  review-form  write an unfilled integration-pass review receipt for Sid's verdicts
  integration  verify the representative render and Sid's review receipt, record integration_pass
  lineage      report every dependency edge and whether its recorded hashes still match the files (read-only)

Writes replace only the manifest blocks this skill owns (timing_authority, integration_pass, dependencies,
production_profile, approvals.integration_pass) so the rest of the hand-maintained manifest is preserved.
"""

from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import engine_root


import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


from tools.shared.venv import reexec_in_workspace_venv as _reexec_in_workspace_venv  # noqa: E402
from tools.shared.hashing import sha256_file as sha256  # noqa: E402
from tools.shared.io import now_utc_z as now  # noqa: E402


_reexec_in_workspace_venv("yaml")

import yaml

def _plugin() -> Path:
    return engine_root() / "studio-plugin"


def _skills() -> Path:
    return _plugin() / "skills"


def _compare() -> Path:
    return _skills() / "edit-youtube-video/scripts/compare_transcripts.py"


def _review_validator() -> Path:
    return _skills() / "run-content-pipeline/scripts/validate_human_review.py"


def _rubrics() -> Path:
    return _plugin() / "evals/human-rubrics.json"


def __getattr__(name: str):
    loaders = {
        "SKILLS": _skills,
        "PLUGIN": _plugin,
        "COMPARE": _compare,
        "REVIEW_VALIDATOR": _review_validator,
        "RUBRICS": _rubrics,
    }
    if name in loaders:
        return loaders[name]()
    raise AttributeError(name)
PRODUCTION_PROFILES = {"lean": (45, 90), "standard": (90, 150), "flagship": (180, 300)}
TOP_LEVEL_KEY = re.compile(r"^[A-Za-z_][\w-]*:")
TIMEBASE_MS = {"numerator": 1, "denominator": 1000}


class ManifestError(RuntimeError):
    pass


class IndentedDumper(yaml.SafeDumper):
    """Indent sequences under their key, matching the hand-written manifests."""

    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def relative(project: Path, path: Path) -> str:
    resolved = path.expanduser().resolve()
    try:
        return resolved.relative_to(project).as_posix()
    except ValueError as exc:
        raise ManifestError(f"{path} must live inside the project folder {project}") from exc


def emit(payload: dict) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


# --- manifest text editing -------------------------------------------------------------------

def load_manifest(project: Path) -> tuple[Path, str, dict]:
    path = project / "content-manifest.yaml"
    if not path.is_file():
        raise ManifestError(f"{path} does not exist")
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise ManifestError("content-manifest.yaml must be a mapping")
    return path, text, data


def block_span(lines: list[str], key: str) -> tuple[int, int] | None:
    start = next((index for index, line in enumerate(lines) if line.startswith(f"{key}:")), None)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and not (TOP_LEVEL_KEY.match(lines[end]) or lines[end].startswith("#")):
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return start, end


def set_top_level(text: str, key: str, value: object, *, after: str | None = None) -> str:
    rendered = yaml.dump({key: value}, Dumper=IndentedDumper, sort_keys=False, allow_unicode=True, width=1000).rstrip("\n")
    lines = text.split("\n")
    span = block_span(lines, key)
    if span:
        start, end = span
        lines[start:end] = rendered.split("\n")
    else:
        anchor = block_span(lines, after) if after else None
        insert_at = anchor[1] if anchor else len(lines)
        lines[insert_at:insert_at] = ["", *rendered.split("\n")]
    return "\n".join(lines)


def set_approval(text: str, name: str, value: str) -> str:
    lines = text.split("\n")
    span = block_span(lines, "approvals")
    if not span:
        raise ManifestError("manifest has no approvals block")
    start, end = span
    for index in range(start + 1, end):
        if re.match(rf"^\s+{re.escape(name)}:", lines[index]):
            indent = lines[index][: len(lines[index]) - len(lines[index].lstrip())]
            lines[index] = f"{indent}{name}: {value}"
            return "\n".join(lines)
    lines.insert(end, f"  {name}: {value}")
    return "\n".join(lines)


def upsert_dependencies(data: dict, edges: list[dict]) -> list[dict]:
    current = [edge for edge in (data.get("dependencies") or []) if isinstance(edge, dict)]
    by_id = {edge.get("id"): index for index, edge in enumerate(current)}
    for edge in edges:
        if edge["id"] in by_id:
            current[by_id[edge["id"]]] = edge
        else:
            by_id[edge["id"]] = len(current)
            current.append(edge)
    return current


def write_manifest(path: Path, text: str) -> None:
    yaml.safe_load(text)  # refuse to write a manifest that no longer parses
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")


# --- shared checks ---------------------------------------------------------------------------

def locked_script(project: Path, data: dict) -> tuple[Path, str]:
    script = data.get("script") or {}
    if script.get("locked") is not True:
        raise ManifestError("the script must be locked (script.locked: true) before timing")
    if not str((data.get("approvals") or {}).get("script", "")).startswith("approved"):
        raise ManifestError("approvals.script must record Sid's approval before timing")
    path = project / str(script.get("path") or "script.md")
    if not path.is_file():
        raise ManifestError(f"locked script {path} is missing")
    actual = sha256(path)
    if script.get("sha256") != actual:
        raise ManifestError("script.sha256 does not match script.md; the locked wording changed after lock")
    return path, actual


def script_version_id(script_sha: str) -> str:
    return f"script-version-{script_sha[:12]}"


BOLD_LABEL = re.compile(r"^\*\*([^*]*[^*:\s][^*]*?)\*\*$")
NOTES_HEADING = re.compile(r"^(fact[- ]?notes?|notes|sources?|source notes|references|citations)\b", re.IGNORECASE)


def section_heading(stripped: str) -> str | None:
    """A section starts at `## Heading` or at a line that is only a bold label (`**1. Hook**`, not `**Sid VO:**`)."""
    if stripped.startswith("## "):
        return stripped[3:].strip()
    m = BOLD_LABEL.match(stripped)
    if m and not m.group(1).rstrip().endswith(":"):
        return m.group(1).strip()
    return None


def spoken_text(script_path: Path) -> str:
    """Narration is prose under sections (`## Heading` or a bold-only label like `**1. Hook**`); headings,
    [bracketed notes], comments, **Label:** lines and Fact notes / Sources sections are not. Zero spoken sections is an
    error, never an empty narration."""
    text = script_path.read_text(encoding="utf-8")
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    spoken: list[str] = []
    in_section = False
    sections: list[str] = []
    spoken_sections = 0
    section_has_words = False
    for line in text.split("\n"):
        stripped = line.strip()
        heading = section_heading(stripped)
        if heading is not None:
            sections.append(heading)
            in_section = not NOTES_HEADING.match(heading)
            section_has_words = False
            continue
        if not in_section or not stripped or stripped.startswith("#") or re.match(r"^\*\*[^*]+:\*\*", stripped):
            continue
        stripped = re.sub(r"\[[^\]]*\]", "", stripped)
        stripped = re.sub(r"^([-*+]|\d+\.)\s+", "", stripped).replace("*", "").replace("`", "").strip()
        if stripped:
            spoken.append(stripped)
            if not section_has_words:
                spoken_sections += 1
                section_has_words = True
    if not spoken_sections:
        found = ", ".join(repr(h) for h in sections) or "none"
        raise ManifestError(
            f"{script_path}: no spoken sections found (sections: {found}). Sections start at a '## Heading' line or a "
            "line that is only a bold label like '**1. Hook**'; Fact notes / Sources sections don't count as spoken")
    return " ".join(spoken)


_VO_LINE_RE = re.compile(
    r'\*\*(?:VO|Voiceover|Narrator|Host|Creator VO|Sid VO|[A-Z][A-Za-z0-9._ -]{0,24}\s+VO):\*\*\s*"([^"]+)"'
)


def vo_lines_text(script_path: Path) -> str:
    """Footage-led scripts: the narration is only the quoted VO lines (e.g. **VO:**, **Narrator:**, **<Name> VO:**)."""
    text = script_path.read_text(encoding="utf-8")
    lines = _VO_LINE_RE.findall(text)
    if not lines:
        raise ManifestError(
            '--narration-source vo-lines found no quoted **VO:** / **Voiceover:** / **Narrator:** / '
            '**Host:** / **<Name> VO:** "..." lines in the locked script'
        )
    return " ".join(lines)


def require_tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise ManifestError(f"{name} is required; run python3 -m tools.workspace.studio_status")
    return found


def media_seconds(path: Path) -> float:
    completed = subprocess.run(
        [require_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=False, capture_output=True, text=True,
    )
    try:
        return float(completed.stdout.strip())
    except ValueError as exc:
        raise ManifestError(f"ffprobe could not read the duration of {path}") from exc


# --- timing ----------------------------------------------------------------------------------

def transcribe_words(narration: Path, model: Path) -> list[dict]:
    ffmpeg, whisper = require_tool("ffmpeg"), require_tool("whisper-cli")
    with tempfile.TemporaryDirectory(prefix="scratch-narration-") as temp:
        wav = Path(temp) / "narration.wav"
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(narration), "-ar", "16000", "-ac", "1", str(wav)], check=True)
        stem = Path(temp) / "whisper"
        completed = subprocess.run(
            [whisper, "-m", str(model), "-f", str(wav), "-l", "en", "-ml", "1", "-sow", "-oj", "-of", str(stem), "-np"],
            check=False, capture_output=True, text=True,
        )
        if completed.returncode != 0:
            raise ManifestError("whisper-cli failed: " + (completed.stderr.strip() or completed.stdout.strip())[-800:])
        payload = json.loads((stem.with_suffix(".json")).read_text(encoding="utf-8"))
    words = []
    for segment in payload.get("transcription", []):
        text = str(segment.get("text", "")).strip()
        offsets = segment.get("offsets") or {}
        if not text or re.fullmatch(r"\[.*\]", text):
            continue
        start, end = int(offsets.get("from", 0)), int(offsets.get("to", offsets.get("from", 0)))
        words.append({
            "id": f"w{len(words) + 1:06d}",
            "text": text,
            "start": start,
            "end": end,
            "start_s": round(start / 1000, 3),
            "end_s": round(end / 1000, 3),
        })
    return words


def command_timing(args: argparse.Namespace) -> int:
    project = args.project.expanduser().resolve()
    manifest_path, text, data = load_manifest(project)
    script_path, script_sha = locked_script(project, data)
    # Read the expected words first: a script with no spoken sections fails here, before any transcription.
    expected_text = vo_lines_text(script_path) if args.narration_source == "vo-lines" else spoken_text(script_path)
    narration = args.narration.expanduser().resolve()
    narration_rel = relative(project, narration)
    if not narration.is_file():
        raise ManifestError(f"narration {narration} does not exist")
    model = args.model.expanduser().resolve()
    if not model.is_file():
        raise ManifestError(f"whisper model {model} does not exist")

    narration_sha = sha256(narration)
    out_dir = project / "edit/timing"
    out_dir.mkdir(parents=True, exist_ok=True)
    words_path = out_dir / f"{narration.stem}.words.json"
    expected_path = out_dir / f"{narration.stem}.expected.json"
    report_path = out_dir / f"{narration.stem}.comparison.json"
    if words_path.exists() and not args.force:
        raise ManifestError(f"{words_path} exists; pass --force to re-transcribe this exact narration file")

    words = transcribe_words(narration, model)
    if not words:
        raise ManifestError("whisper-cli returned no words; check the narration audio")
    transcript = {
        "schema_version": 1,
        "provider": "local-whisper-cpp",
        "model": model.name,
        "narration": {"path": narration_rel, "sha256": narration_sha},
        "script_sha256": script_sha,
        "timebase": TIMEBASE_MS,
        "text": " ".join(word["text"] for word in words),
        "words": words,
    }
    words_path.write_text(json.dumps(transcript, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    expected_path.write_text(json.dumps({"schema_version": 1, "source": relative(project, script_path),
                                         "script_sha256": script_sha, "narration_source": args.narration_source,
                                         "text": expected_text},
                                        indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    compared = subprocess.run(
        [sys.executable, str(_compare()), str(expected_path), str(words_path), "--report", str(report_path),
         "--max-missing-ratio", str(args.max_missing_ratio), "--max-unexpected-ratio", str(args.max_unexpected_ratio),
         "--max-gap-s", str(args.max_gap_s)],
        check=False, capture_output=True, text=True,
    )
    if compared.returncode not in {0, 1}:
        raise ManifestError("compare_transcripts.py failed: " + compared.stderr.strip()[-800:])
    comparison = json.loads(report_path.read_text(encoding="utf-8"))
    verified = compared.returncode == 0

    timing = {
        "schema_version": 1,
        "status": "verified" if verified else "failed",
        "source": "sid-recording" if not args.synthetic_voice else "synthetic-voice",
        "narration_source": args.narration_source,
        "script_sha256": script_sha,
        "narration": {"path": narration_rel, "sha256": narration_sha},
        "transcript": {
            "path": relative(project, words_path),
            "sha256": sha256(words_path),
            "word_timestamps": "verified" if verified else "failed",
        },
        "comparison_report": {"path": relative(project, report_path), "sha256": sha256(report_path)},
        "duration_seconds": round(media_seconds(narration), 3),
        "recorded_at": now(),
    }
    text = set_top_level(text, "timing_authority", timing, after="script")
    edges = [{
        "id": "dep-script-to-scratch-narration",
        "source_id": script_version_id(script_sha),
        "source_path": relative(project, script_path),
        "source_sha256": script_sha,
        "target_id": "scratch-narration",
        "target_path": narration_rel,
        "target_sha256": narration_sha,
        "status": "resolved" if verified else "unresolved",
    }]
    text = set_top_level(text, "dependencies", upsert_dependencies(data, edges), after="timing_authority")
    write_manifest(manifest_path, text)
    emit({
        "passed": verified,
        "timing_authority": timing["status"],
        "failures": comparison.get("failures", []),
        "missing_ratio": comparison.get("missing_ratio"),
        "unexpected_ratio": comparison.get("unexpected_ratio"),
        "suspicious_gaps": len(comparison.get("suspicious_gaps", [])),
        "comparison_report": str(report_path),
        "next": "Request the script_locked -> timing_ready transition" if verified
        else "Re-record the mismatched passages (see the comparison report) or fix script.md through write-video-script; do not loosen thresholds to pass",
    })
    return 0 if verified else 1


# --- integration -----------------------------------------------------------------------------

def command_review_form(args: argparse.Namespace) -> int:
    project = args.project.expanduser().resolve()
    render = args.render.expanduser().resolve()
    relative(project, render)
    out = args.output.expanduser().resolve()
    relative(project, out)
    if out.exists() and not args.force:
        raise ManifestError(f"{out} exists; pass --force to replace an unfilled form")
    rubrics_path = _rubrics()
    rubrics = json.loads(rubrics_path.read_text(encoding="utf-8"))
    criteria = rubrics["rubrics"]["integration-pass"]
    form = {
        "schema_version": 1,
        "review_id": f"review-{args.artifact_id}-{datetime.now(timezone.utc):%Y%m%d}",
        "rubric": "integration-pass",
        "applies_to_phase": "integration_approved",
        "rubric_sha256": sha256(rubrics_path),
        "artifact_id": args.artifact_id,
        "artifact_sha256": sha256(render),
        "reviewer": {"type": "human", "name": "Sid"},
        "reviewed_at": None,
        "decision": None,
        "criteria": [
            {"id": row["id"], "pass_means": row["pass"], "fail_means": row["fail"], "verdict": None, "evidence": None}
            for row in criteria
        ],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(form, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    emit({"form": str(out), "criteria": [row["id"] for row in criteria],
          "next": "Fill each verdict and timecoded evidence from Sid's own review, then set decision and reviewed_at"})
    return 0


def parse_asset(value: str) -> tuple[str, Path]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("--asset must be ASSET_ID=PATH")
    asset_id, path = value.split("=", 1)
    return asset_id.strip(), Path(path)


def command_integration(args: argparse.Namespace) -> int:
    project = args.project.expanduser().resolve()
    manifest_path, text, data = load_manifest(project)
    script_path, script_sha = locked_script(project, data)

    timing = data.get("timing_authority") or {}
    if timing.get("status") != "verified":
        raise ManifestError("timing_authority must be verified before the integration pass; run the timing subcommand")
    narration_rel = (timing.get("narration") or {}).get("path")
    narration_sha = sha256(project / narration_rel) if narration_rel and (project / narration_rel).is_file() else None
    if not narration_sha or narration_sha != (timing.get("narration") or {}).get("sha256"):
        raise ManifestError("the timing-authority narration changed or is missing; re-run timing before integrating")

    profile = (args.profile or data.get("production_profile") or "standard").lower()
    if profile not in PRODUCTION_PROFILES:
        raise ManifestError(f"production profile must be one of {sorted(PRODUCTION_PROFILES)}")
    render = args.render.expanduser().resolve()
    render_rel = relative(project, render)
    if render_rel.startswith("_archive/"):
        raise ManifestError("the current integration render cannot live in _archive/")
    if not render.is_file():
        raise ManifestError(f"render {render} does not exist")
    render_sha = sha256(render)
    seconds = media_seconds(render)
    minimum, maximum = PRODUCTION_PROFILES[profile]
    if not minimum <= seconds <= maximum:
        raise ManifestError(f"{profile} integration passes run {minimum}-{maximum}s; this render is {seconds:.1f}s")

    receipt = args.receipt.expanduser().resolve()
    receipt_rel = relative(project, receipt)
    checked = subprocess.run([sys.executable, str(_review_validator()), "--rubrics", str(_rubrics()), "--review", str(receipt)],
                             check=False, capture_output=True, text=True)
    result = json.loads(checked.stdout or "{}")
    if checked.returncode == 2:
        raise ManifestError("the review receipt is invalid and cannot be evidence: " + ", ".join(result.get("errors", [])))
    if result.get("rubric") != "integration-pass":
        raise ManifestError("the receipt must use the integration-pass rubric")
    if result.get("artifact_sha256") != render_sha:
        raise ManifestError("the receipt reviews different bytes than this render; review the exact render")
    approved = checked.returncode == 0
    if args.record_sid_approval and not approved:
        raise ManifestError("Sid's approval cannot be recorded on a changes_requested review")

    artifact_id = result["artifact_id"]
    assets = [parse_asset(value) for value in args.asset]
    integration = {
        "schema_version": 1,
        "id": artifact_id,
        "status": "approved" if approved else "changes_requested",
        "production_profile": profile,
        "window": args.window,
        "duration": {"units": round(seconds * 1000), "timebase": TIMEBASE_MS},
        "script_sha256": script_sha,
        "narration_sha256": narration_sha,
        "render": {"path": render_rel, "sha256": render_sha},
        "review_receipt": {"path": receipt_rel, "sha256": sha256(receipt)},
        "failed_criteria": result.get("failed_criteria", []),
        "recorded_at": now(),
    }
    edges = [
        {"id": f"dep-script-to-{artifact_id}", "source_id": script_version_id(script_sha),
         "source_path": relative(project, script_path), "source_sha256": script_sha, "target_id": artifact_id, "target_path": render_rel, "target_sha256": render_sha, "status": "resolved"},
        {"id": f"dep-scratch-narration-to-{artifact_id}", "source_id": "scratch-narration", "source_path": narration_rel,
         "source_sha256": narration_sha, "target_id": artifact_id, "target_path": render_rel, "target_sha256": render_sha,
         "status": "resolved"},
    ]
    for asset_id, path in assets:
        resolved = path.expanduser().resolve() if path.is_absolute() else (project / path).resolve()
        if not resolved.is_file():
            raise ManifestError(f"asset {asset_id} at {path} does not exist")
        edges.append({"id": f"dep-{asset_id}-to-{artifact_id}", "source_id": asset_id,
                      "source_path": relative(project, resolved), "source_sha256": sha256(resolved),
                      "target_id": artifact_id, "target_path": render_rel, "target_sha256": render_sha, "status": "resolved"})

    text = set_top_level(text, "production_profile", profile, after="phase")
    text = set_top_level(text, "integration_pass", integration, after="timing_authority")
    text = set_top_level(text, "dependencies", upsert_dependencies(data, edges), after="integration_pass")
    if args.record_sid_approval:
        text = set_approval(text, "integration_pass", "approved")
    write_manifest(manifest_path, text)
    emit({
        "passed": approved,
        "integration_pass": integration["status"],
        "failed_criteria": integration["failed_criteria"],
        "approval_recorded": bool(args.record_sid_approval),
        "dependency_edges": len(edges),
        "next": ("Run validate_episode.py --stage production" if args.record_sid_approval
                 else "Ask Sid to approve, then re-run with --record-sid-approval" if approved
                 else "Route the failed criteria back to their owning skills, re-render, and review again"),
    })
    return 0 if approved else 1


def command_lineage(args: argparse.Namespace) -> int:
    project = args.project.expanduser().resolve()
    _, _, data = load_manifest(project)
    rows = []
    stale = 0
    for edge in data.get("dependencies") or []:
        row = {"id": edge.get("id"), "status": edge.get("status"), "drift": []}
        for side in ("source", "target"):
            path = edge.get(f"{side}_path")
            if path:
                actual = sha256(project / path) if (project / path).is_file() else None
                if actual != edge.get(f"{side}_sha256"):
                    row["drift"].append(f"{side} {'missing' if actual is None else 'changed'}: {path}")
        stale += bool(row["drift"])
        rows.append(row)
    emit({"edges": rows, "stale_edges": stale, "unresolved_edges": sum(row["status"] != "resolved" for row in rows)})
    return 0 if not stale else 1


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = root.add_subparsers(dest="command", required=True)

    timing = commands.add_parser("timing", help="transcribe and verify scratch narration; record timing_authority")
    timing.add_argument("project", type=Path)
    timing.add_argument("--narration", type=Path, required=True, help="Sid's full read of the locked script, inside the project")
    timing.add_argument("--model", type=Path, required=True, help="whisper.cpp ggml model file")
    timing.add_argument("--synthetic-voice", action="store_true", help="the narration is approved paid TTS, not Sid's recording")
    timing.add_argument("--narration-source", choices=("prose", "vo-lines"), default="prose",
                        help="prose: narration is the script's prose (talking-head videos). vo-lines: footage-led "
                             "scripts whose only narration is the quoted **Sid VO:** lines; the narration file holds those lines in order")
    timing.add_argument("--max-missing-ratio", type=float, default=0.03)
    timing.add_argument("--max-unexpected-ratio", type=float, default=0.03)
    timing.add_argument("--max-gap-s", type=float, default=4.0, help="longest silence between words before it is flagged")
    timing.add_argument("--force", action="store_true")
    timing.set_defaults(handler=command_timing)

    form = commands.add_parser("review-form", help="write an unfilled integration-pass review receipt")
    form.add_argument("project", type=Path)
    form.add_argument("--render", type=Path, required=True)
    form.add_argument("--artifact-id", required=True, help="for example integration-pass-r001")
    form.add_argument("--output", type=Path, required=True)
    form.add_argument("--force", action="store_true")
    form.set_defaults(handler=command_review_form)

    integration = commands.add_parser("integration", help="record the reviewed integration pass and its lineage")
    integration.add_argument("project", type=Path)
    integration.add_argument("--render", type=Path, required=True)
    integration.add_argument("--receipt", type=Path, required=True)
    integration.add_argument("--window", required=True, help="the script span covered, for example 'section 2 through section 3 opening'")
    integration.add_argument("--profile", choices=sorted(PRODUCTION_PROFILES))
    integration.add_argument("--asset", action="append", default=[], metavar="ASSET_ID=PATH",
                             help="each asset used in the render; repeat for every asset")
    integration.add_argument("--record-sid-approval", action="store_true",
                             help="Sid explicitly approved this exact render in conversation; sets approvals.integration_pass")
    integration.set_defaults(handler=command_integration)

    lineage = commands.add_parser("lineage", help="report dependency edges and hash drift (read-only)")
    lineage.add_argument("project", type=Path)
    lineage.set_defaults(handler=command_lineage)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        return args.handler(args)
    except (ManifestError, subprocess.CalledProcessError) as exc:
        emit({"passed": False, "error": str(exc)})
        return 2


if __name__ == "__main__":
    sys.exit(main())
