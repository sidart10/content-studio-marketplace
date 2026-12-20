#!/usr/bin/env python3
"""Seed video-specific files after the generic project scaffold exists."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path
import sys


if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.paths import engine_root
import sys


MEDIA_BLOCK = """# BEGIN new-video-project managed media
/a-roll/
/screen/
/b-roll/
/audio/raw/
# release receipts (#54): exports/master/releases/*.json are records, kept in git
/exports/*
!/exports/master/
/exports/master/*
!/exports/master/releases/
/exports/master/releases/*
!/exports/master/releases/*.json
/edit/proxies/
/edit/segments/
/assets/generated/video/
/assets/thumbnail/refs/
# language versions (tools/localize/scaffold.py): build scratch and review cuts stay out of git
/hinglish/**/edit/work/
/hinglish/**/exports/review/
/hinglish/**/*-work/
# END new-video-project managed media
"""

CHANNEL_REFERENCE_BLOCK = """## Channel system reference

Before thumbnail, diagram, motion, generated-image, A-roll framing, or packaging work, read [`../../2-Areas/content-creation/AGENTS.md`](../../2-Areas/content-creation/AGENTS.md) and follow its active channel-brand and shared-media-library pointers. When producing episode media, load the installed `produce-video-assets` skill's `references/episode-asset-ontology.md`; it owns scene IDs, binary filenames, lifecycle state, primary selection, aliases, and recoverable cleanup. Record only deliberate video-specific exceptions here or in `visual-plan.md`. The manifest must hold the library-search receipt and every shared asset's immutable library ID and version.
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-path", required=True, type=Path)
    parser.add_argument("--title", required=True)
    parser.add_argument(
        "--format",
        required=True,
        choices=("youtube-longform", "youtube-short"),
    )
    parser.add_argument("--target-duration", default="TBD")
    parser.add_argument("--media-library-root", required=True)
    parser.add_argument(
        "--design-system-source",
        required=True,
        type=Path,
        help="Repository-local design-system.json selected by the active channel pointer",
    )
    parser.add_argument(
        "--idea-handoff",
        type=Path,
        help="Approved handoff produced by research-creator-content",
    )
    parser.add_argument(
        "--hinglish",
        choices=("auto", "yes", "no"),
        default="auto",
        help="record a planned Hinglish language version (Sid 2026-11-23: every voice-clone explainer gets one). "
             "auto = yes for youtube-short (voice-clone explainers by default), no for youtube-longform; "
             "use no for a Short where Sid is on camera in his real voice",
    )
    for flag, noun in (("--topic", "topics"), ("--person", "people"), ("--company", "companies")):
        parser.add_argument(flag, nargs="*", default=[], metavar="SLUG",
                            help=f"content graph: file names of the {noun} notes this video is about "
                                 f"(<content-area>/{noun}/); python3 -m tools.workspace.graph find lists them")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def wants_hinglish(choice: str, fmt: str) -> bool:
    return choice == "yes" or (choice == "auto" and fmt == "youtube-short")


def read_frontmatter(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError(f"missing YAML frontmatter: {path}")
    end = text.find("\n---", 3)
    if end == -1:
        raise ValueError(f"unterminated YAML frontmatter: {path}")
    return text[3:end]


def yaml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render(template: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    if "{{" in template or "}}" in template:
        raise ValueError("template contains unresolved placeholders")
    return template


def main() -> int:
    args = parse_args()
    project_path = args.project_path.expanduser().resolve()
    agents_path = project_path / "AGENTS.md"
    memory_path = project_path / "memory.md"

    if not project_path.is_dir():
        raise ValueError(f"project directory does not exist: {project_path}")
    if not re.fullmatch(
        r"VID-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*", project_path.name
    ):
        raise ValueError(
            "video project folder must match VID-YYYY-MM-lowercase-kebab"
        )
    if not agents_path.is_file() or not memory_path.is_file():
        raise ValueError("run the generic new-project scaffold first")

    repository_root = next(
        (
            parent
            for parent in (project_path, *project_path.parents)
            if (parent / "creator.json").is_file()
            or ((parent / "AGENTS.md").is_file() and any((parent / name).is_dir() for name in ("workspace", "beru-workspace")))
        ),
        None,
    )
    if repository_root is None:
        raise ValueError("could not locate the workspace repository root")

    design_source = args.design_system_source.expanduser()
    if not design_source.is_absolute():
        design_source = repository_root / design_source
    design_source = design_source.resolve()
    try:
        design_source_relative = design_source.relative_to(repository_root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError("design system source must live inside the workspace repository") from exc
    try:
        design_profile = json.loads(design_source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read design system source: {design_source}") from exc
    if not isinstance(design_profile, dict) or design_profile.get("schema_version") != 1:
        raise ValueError("design system source must be a schema-version-1 JSON object")
    design_profile_id = design_profile.get("profile_id")
    design_release = design_profile.get("release")
    if not isinstance(design_profile_id, str) or not design_profile_id:
        raise ValueError("design system source must declare profile_id")
    if not isinstance(design_release, str) or not design_release:
        raise ValueError("design system source must declare release")
    design_sha256 = hashlib.sha256(design_source.read_bytes()).hexdigest()

    frontmatter = read_frontmatter(agents_path)
    if "project-type: content" not in frontmatter:
        raise ValueError("project must declare project-type: content")
    if "parent_hq: content-creation" not in frontmatter:
        raise ValueError("project must declare parent_hq: content-creation")

    skill_dir = engine_root() / "studio-plugin/skills/new-video-project"
    assets_dir = skill_dir / "assets"
    today = date.today().isoformat()
    handoff = None
    if args.idea_handoff:
        try:
            handoff = json.loads(args.idea_handoff.expanduser().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read idea handoff: {args.idea_handoff}") from exc
        if not isinstance(handoff, dict) or not isinstance(handoff.get("idea"), dict):
            raise ValueError("idea handoff must contain an idea object")
        if handoff.get("project_slug") != project_path.name:
            raise ValueError("idea handoff project_slug does not match the target project")
        if handoff["idea"].get("status") != "approved":
            raise ValueError("idea handoff must be approved")
        if handoff["idea"].get("evidence_ready") is not True:
            raise ValueError("idea handoff must be evidence-ready")
    idea = handoff.get("idea", {}) if handoff else {}
    values = {
        "TITLE": args.title,
        "PROJECT_SLUG": project_path.name,
        "FORMAT": args.format,
        "TARGET_DURATION": args.target_duration,
        "DATE": today,
        "TITLE_YAML": yaml_string(args.title),
        "DESCRIPTION_YAML": yaml_string(f"Initial editorial brief for {args.title}."),
        "PROJECT_SLUG_YAML": yaml_string(project_path.name),
        "FORMAT_YAML": yaml_string(args.format),
        "TARGET_DURATION_YAML": yaml_string(args.target_duration),
        "DATE_YAML": yaml_string(today),
        "MEDIA_LIBRARY_ROOT_YAML": yaml_string(args.media_library_root),
        "DESIGN_SYSTEM_PROFILE_YAML": yaml_string(design_profile_id),
        "DESIGN_SYSTEM_RELEASE_YAML": yaml_string(design_release),
        "DESIGN_SYSTEM_SOURCE_YAML": yaml_string(design_source_relative),
        "DESIGN_SYSTEM_SHA256_YAML": yaml_string(design_sha256),
        "TOPICS_YAML": "[" + ", ".join(args.topic) + "]",
        "PEOPLE_YAML": "[" + ", ".join(args.person) + "]",
        "COMPANIES_YAML": "[" + ", ".join(args.company) + "]",
        "EDITORIAL_STATUS": "approved_handoff" if handoff else "not_linked",
        "EDITORIAL_HANDOFF_PATH_YAML": yaml_string("editorial-brief.json") if handoff else "null",
        "EDITORIAL_IDEA_ID_YAML": yaml_string(str(idea.get("idea_id"))) if handoff else "null",
        "EDITORIAL_CATEGORY_YAML": yaml_string(str(idea.get("video_category"))) if handoff else "null",
    }

    outputs = {
        project_path / "content-brief.md": render(
            (assets_dir / "content-brief.md.template").read_text(encoding="utf-8"),
            values,
        ),
        project_path / "content-manifest.yaml": render(
            (assets_dir / "content-manifest.yaml.template").read_text(encoding="utf-8"),
            values,
        ),
    }
    if handoff:
        outputs[project_path / "editorial-brief.json"] = json.dumps(
            handoff,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ) + "\n"
    conflicts = [path for path in outputs if path.exists()]
    if conflicts:
        joined = ", ".join(str(path) for path in conflicts)
        raise FileExistsError(f"refusing to overwrite existing files: {joined}")

    gitignore_path = project_path / ".gitignore"
    existing_gitignore = gitignore_path.read_text(encoding="utf-8") if gitignore_path.exists() else ""
    gitignore_needed = "# BEGIN new-video-project managed media" not in existing_gitignore
    existing_claude = agents_path.read_text(encoding="utf-8")
    channel_reference_needed = "## Channel system reference" not in existing_claude

    hinglish = wants_hinglish(args.hinglish, args.format)
    if args.dry_run:
        for path in outputs:
            print(f"would-create\t{path}")
        if hinglish:
            print(f"would-record\tlanguages.hinglish (planned) in {project_path / 'content-manifest.yaml'}")
        if gitignore_needed:
            print(f"would-update\t{gitignore_path}")
        if channel_reference_needed:
            print(f"would-update\t{agents_path}")
        return 0

    for path, content in outputs.items():
        path.write_text(content.rstrip() + "\n", encoding="utf-8")
        print(f"created\t{path}")

    if hinglish:
        # one writer for the languages block (tools/pipeline/language_version.py); planned has no folder yet
        import subprocess
        subprocess.run([sys.executable, "-m", "tools.pipeline.language_version", "init", str(project_path),
                        "--lang", "hinglish", "--status", "planned", "--by", "new-video-project"],
                       check=True, cwd=Path(__file__).resolve().parents[2])

    if gitignore_needed:
        separator = "" if not existing_gitignore or existing_gitignore.endswith("\n") else "\n"
        prefix = "" if not existing_gitignore else "\n"
        gitignore_path.write_text(
            existing_gitignore + separator + prefix + MEDIA_BLOCK,
            encoding="utf-8",
        )
        print(f"updated\t{gitignore_path}")
    else:
        print(f"unchanged\t{gitignore_path}")

    if channel_reference_needed:
        separator = "" if existing_claude.endswith("\n") else "\n"
        agents_path.write_text(
            existing_claude + separator + "\n" + CHANNEL_REFERENCE_BLOCK,
            encoding="utf-8",
        )
        print(f"updated\t{agents_path}")
    else:
        print(f"unchanged\t{agents_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileExistsError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
