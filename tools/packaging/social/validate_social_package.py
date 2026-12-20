#!/usr/bin/env python3
"""Validate a video's social package against the folder layout and the manifest.

  python3 validate_social_package.py <VID-project>

Checks (errors):
  - publish/social/social-package.md exists and carries the DO NOT POST guard
  - every copy/*.md draft carries the DO NOT POST guard and platform frontmatter
  - every manifest packaging.social entry has id, platform, format, path and a known status
  - every entry path resolves inside the project; file entries match their recorded sha256
  - scheduled or published entries name a release receipt that exists (publishing stays with publish-video)
Warnings: em dashes in copy (channel voice rule), entries with no sha256, files in publish/social not listed in the manifest.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.venv import reexec_in_workspace_venv as _reexec_in_workspace_venv  # noqa: E402
from tools.shared.hashing import sha256_file as sha256  # noqa: E402


_reexec_in_workspace_venv("yaml")

import yaml  # noqa: E402

STATUSES = {"draft", "approved", "scheduled", "published", "rejected"}
GUARD = re.compile(r"DO NOT POST", re.I)
MEDIA = {".png", ".jpg", ".jpeg", ".pdf", ".mp4", ".mov", ".webm", ".gif"}


def frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    return yaml.safe_load(text[3:end]) or {} if end > 0 else {}


def validate(project: Path) -> dict:
    errors, warnings = [], []
    add = lambda bucket, code, where, msg: bucket.append({"code": code, "where": where, "message": msg})  # noqa: E731
    social = project / "publish/social"
    if not social.is_dir():
        add(errors, "social_folder_missing", "publish/social", "no social package for this video")
        return {"passed": False, "errors": errors, "warnings": warnings}

    index = social / "social-package.md"
    if not index.is_file():
        add(errors, "social_index_missing", "publish/social/social-package.md", "the package index is required")
    elif not GUARD.search(index.read_text(encoding="utf-8")):
        add(errors, "post_guard_missing", "publish/social/social-package.md", "must say DO NOT POST without Sid's send it")

    for draft in sorted(p for p in (social / "copy").glob("*.md") if p.name != "index.md") if (social / "copy").is_dir() else []:
        text = draft.read_text(encoding="utf-8")
        rel = str(draft.relative_to(project))
        if not GUARD.search(text):
            add(errors, "post_guard_missing", rel, "every copy draft must say DO NOT POST")
        if not frontmatter(text).get("platform"):
            add(errors, "platform_missing", rel, "frontmatter needs platform")
        body = text.split("\n---", 1)[-1]
        if "—" in body:
            add(warnings, "em_dash_in_copy", rel, "VOICE.md: no em dashes in copy")

    manifest_path = project / "content-manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    entries = ((manifest or {}).get("packaging") or {}).get("social") or []
    if not isinstance(entries, list):
        add(errors, "social_entries_invalid", "packaging.social", "must be a list")
        entries = []
    listed = set()
    for i, e in enumerate(entries):
        where = f"packaging.social[{i}]"
        if not isinstance(e, dict):
            add(errors, "social_entry_invalid", where, "must be an object"); continue
        for field in ("id", "platform", "format", "path", "status"):
            if not e.get(field):
                add(errors, "social_entry_incomplete", f"{where}.{field}", "required")
        if e.get("status") and e["status"] not in STATUSES:
            add(errors, "social_status_unknown", f"{where}.status", f"one of {sorted(STATUSES)}")
        if e.get("status") in {"scheduled", "published"}:
            receipt = e.get("release_receipt")
            if not receipt or not (project / receipt).is_file():
                add(errors, "social_publish_without_receipt", where, "scheduled or published needs a release receipt from publish-video")
        if not e.get("path"):
            continue
        target = (project / e["path"]).resolve()
        if project.resolve() not in target.parents and target != project.resolve():
            add(errors, "social_path_outside_project", f"{where}.path", "must stay inside the project"); continue
        if not target.exists():
            add(errors, "social_file_missing", f"{where}.path", f"{e['path']} does not exist"); continue
        listed.add(target)
        if target.is_file():
            if e.get("sha256"):
                if sha256(target) != e["sha256"]:
                    add(errors, "social_hash_mismatch", f"{where}.sha256", "file changed since it was recorded")
            else:
                add(warnings, "social_hash_missing", f"{where}.sha256", "record the sha256 so later changes are caught")

    for f in social.rglob("*"):
        if f.is_file() and f.suffix.lower() in MEDIA and "_archive" not in f.parts and "source" not in f.parts and "png" not in f.parts:
            if f.name == "contact-sheet.png":
                continue
            if f.resolve() not in listed and not any(p in listed for p in f.resolve().parents):
                add(warnings, "social_file_unlisted", str(f.relative_to(project)), "not referenced by packaging.social")

    return {"passed": not errors, "entries": len(entries), "errors": errors, "warnings": warnings}


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__); return 2
    result = validate(Path(sys.argv[1]))
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
