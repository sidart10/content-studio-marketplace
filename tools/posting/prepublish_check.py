#!/usr/bin/env python3
"""Per-video pre-publish checklist: everything YouTube Studio asks, plus the checks before it.

  init   <VID>                       copy the template to <VID>/publish/prepublish-checklist.yaml
  set    <VID> <item> [--status ..] [--value ..] [--evidence ..] [--note ..] [--sid-said ..]
  status <VID>                       table of every item
  check  <VID>                       exit 1 unless every item is done or na (the publish gate)

A done item owned by Sid needs --sid-said with his exact words. An na item needs a note.
The validator at the publish stage (run-content-pipeline/scripts/validate_episode.py) runs check().
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from tools.shared.paths import plugin_root


from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")

import yaml  # noqa: E402

TEMPLATE = (plugin_root() / "skills/publish-video") / "assets/prepublish-checklist.yaml"
REL = Path("publish/prepublish-checklist.yaml")
STATUSES = ("todo", "drafted", "done", "na")


def path_for(project: Path) -> Path:
    return project / REL


def load(project: Path) -> dict:
    return yaml.safe_load(path_for(project).read_text(encoding="utf-8"))


def save(project: Path, data: dict) -> None:
    header = "# Pre-publish checklist. Written by tools.posting.prepublish_check\n"
    text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=110)
    path_for(project).write_text(header + text, encoding="utf-8")


def items(data: dict):
    for section, entries in (data.get("sections") or {}).items():
        for item in entries or []:
            yield section, item


def problems(data: dict, project: Path | None = None) -> list[str]:
    out = []
    for section, item in items(data):
        where = f"{section}.{item.get('id')}"
        status = item.get("status")
        if status not in STATUSES:
            out.append(f"{where}: unknown status {status!r}")
        elif status in {"todo", "drafted"}:
            out.append(f"{where}: {status}")
        elif status == "done" and item.get("owner") == "sid" and not item.get("sid_said"):
            out.append(f"{where}: done without Sid's words (sid_said)")
        elif status == "na" and not item.get("note"):
            out.append(f"{where}: na without a note")
    if project is not None and data.get("master") and data.get("master_sha256"):
        try:
            from tools.workspace.offload import locate
        except ImportError:
            def locate(_project: Path, path: Path) -> Path:
                return path
        master = locate(project, project / data["master"])
        if not master.is_file():
            out.append(f"master: {data['master']} is missing")
        elif sha256(master) != data["master_sha256"]:
            out.append(f"master: {data['master']} no longer matches master_sha256")
    return out


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def cmd_init(project: Path) -> int:
    target = path_for(project)
    if target.exists():
        print(json.dumps({"ok": False, "message": f"{REL} already exists"}))
        return 1
    data = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))
    data["video"] = project.name
    manifest = project / "content-manifest.yaml"
    if manifest.is_file():
        final = ((yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}).get("editing") or {}).get("final_master") or {}
        data["master"] = final.get("path")
        data["master_sha256"] = final.get("sha256")
    target.parent.mkdir(parents=True, exist_ok=True)
    save(project, data)
    print(json.dumps({"ok": True, "path": str(target)}))
    return 0


def cmd_set(project: Path, args: argparse.Namespace) -> int:
    data = load(project)
    match = [item for _, item in items(data) if item.get("id") == args.item]
    if not match:
        print(json.dumps({"ok": False, "message": f"no item {args.item!r}"}))
        return 1
    item = match[0]
    if args.status == "done" and item.get("owner") == "sid" and not (args.sid_said or item.get("sid_said")):
        print(json.dumps({"ok": False, "message": f"{args.item} is Sid's call: pass --sid-said with his exact words"}))
        return 1
    for field in ("status", "value", "evidence", "note", "sid_said"):
        value = getattr(args, field)
        if value is not None:
            item[field] = value
    save(project, data)
    print(json.dumps({"ok": True, "item": item}, ensure_ascii=False))
    return 0


def cmd_status(project: Path) -> int:
    data = load(project)
    counts: dict[str, int] = {}
    for section, item in items(data):
        counts[item["status"]] = counts.get(item["status"], 0) + 1
        value = str(item.get("value") or "").replace("\n", " ")
        print(f"{item['status']:<8} {item.get('owner', ''):<6} {section}.{item['id']:<26} {value[:70]}")
    print(json.dumps(counts))
    return 0


def cmd_check(project: Path) -> int:
    found = problems(load(project), project)
    print(json.dumps({"ok": not found, "open": found}, ensure_ascii=False))
    return 0 if not found else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "status", "check"):
        sub.add_parser(name).add_argument("project", type=Path)
    s = sub.add_parser("set")
    s.add_argument("project", type=Path)
    s.add_argument("item")
    s.add_argument("--status", choices=STATUSES)
    s.add_argument("--value")
    s.add_argument("--evidence")
    s.add_argument("--note")
    s.add_argument("--sid-said", dest="sid_said")
    args = parser.parse_args()
    project = args.project.expanduser().resolve()
    if args.command == "init":
        return cmd_init(project)
    if args.command == "set":
        return cmd_set(project, args)
    if args.command == "status":
        return cmd_status(project)
    return cmd_check(project)


if __name__ == "__main__":
    raise SystemExit(main())
