#!/usr/bin/env python3
"""Research step for a repo-series episode: read the repo, try it in a sandbox, collect what people say.

    python3 -m tools.research.repos.repo_research run --repo owner/name --project VID-2026-11-repo-x
    python3 -m tools.research.repos.repo_research run --repo owner/name --out /path/to/scratch/dir [--no-run]
    python3 -m tools.research.repos.repo_research sandbox-check

Writes `evidence-brief.md`, `claim-ledger.json` and `repo-research.json` into the project's `research/` folder (or
--out). Refuses to overwrite an existing brief unless --overwrite. Read-only on GitHub (`gh api` GETs), free public
APIs only (Hacker News Algolia, Reddit public JSON); X is imported from a file (--x-posts) because search is paid.

Run outcomes: ran, could_not_run (with why), skipped (--no-run). Untrusted code runs only inside
tools.research.repos.sandbox; with no wired sandbox the outcome is could_not_run "no sandbox available".
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import tarfile
from pathlib import Path
from typing import Callable

from tools.research.repos import brief, conversation, runplan, sandbox, sources
from tools.shared.io import atomic_write_json
from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout


def extract(tar_bytes: bytes, dest: Path) -> int:
    """Unpack GitHub's tarball into dest, dropping its top folder. The data filter blocks paths and links that escape."""
    count = 0
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
        for m in tar.getmembers():
            parts = m.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            m.name = parts[1]
            try:
                tar.extract(m, dest, filter="data")
                count += 1
            except tarfile.FilterError:
                continue  # a path or link that escapes the folder is dropped, never written
    return count


def _first_output(step: sandbox.StepResult) -> str:
    for line in (step.stdout_head or step.stderr_tail).splitlines():
        if line.strip():
            return line.strip()[:240]
    return ""


def try_run(facts: sources.RepoFacts, *, enabled: bool, cap_seconds: int, steps_override: list[dict] | None,
            run_anyway: bool, backend: str | None, api: Callable = sources.gh_api,
            sandbox_factory: Callable = sandbox.Sandbox) -> dict:
    python = sandbox.pick_python()
    plan = runplan.plan_for(facts.tree, facts.readme, facts.files, python)
    if steps_override is not None:
        plan.steps = steps_override
    result = {"outcome": "skipped", "summary": "", "reasons": [], "steps": [], "notes": plan.notes,
              "kind": plan.kind, "entry_points": plan.entry_points, "planned": plan.steps, "blockers": plan.blockers}
    if not enabled:
        result["summary"] = "Not attempted (--no-run). Script from the docs."
        return result
    if plan.blockers and not run_anyway:
        result.update(outcome="could_not_run", summary="Not attempted: it does not fit a 20-minute, keyless, registry-only sandbox.",
                      reasons=[f"It {b}." for b in plan.blockers])
        return result
    if not plan.steps:
        result.update(outcome="could_not_run", summary="No install or run steps could be planned from the repo's files.")
        return result
    try:
        box = sandbox_factory(backend=backend, cap_seconds=cap_seconds, checkout=engine_root())
    except sandbox.SandboxUnavailable as exc:
        result.update(outcome="could_not_run", summary="No sandbox available on this machine.", reasons=[str(exc)])
        return result
    except sandbox.SandboxRefused as exc:
        result.update(outcome="could_not_run", summary="The sandbox refused to start.", reasons=[str(exc)])
        return result
    with box:
        try:
            box.verify()
        except sandbox.SandboxRefused as exc:
            result.update(outcome="could_not_run", summary="The sandbox failed its containment probe; nothing was run.",
                          reasons=[str(exc)])
            box.close()
            result["sandbox"] = box.report()
            return result
        try:
            tar = sources.download_tarball(facts.repo, facts.commit.get("sha") or facts.meta.get("default_branch", "main"),
                                           int(facts.meta.get("size") or 0), api=api)
            extract(tar, box.workdir / "repo")
        except (RuntimeError, tarfile.TarError, OSError) as exc:
            result.update(outcome="could_not_run", summary="The source could not be fetched into the sandbox.", reasons=[str(exc)[:300]])
            box.close()
            result["sandbox"] = box.report()
            return result
        install_failed = None
        for spec in plan.steps:
            step = box.run(spec["name"], spec["command"])
            row = {"name": spec["name"], "display": spec["command"].replace(f"'{python}'", "python3").replace(python, "python3"), "exit_code": step.exit_code,
                   "seconds": step.seconds, "ok": step.ok(), "first_output": _first_output(step) if step.ok() else "",
                   "note": step.killed_reason or ("" if step.ok() else _last_line(step)),
                   "stdout_bytes": step.stdout_bytes, "stdout_head": step.stdout_head[:1500],
                   "stdout_tail": step.stdout_tail[-1500:], "stderr_tail": step.stderr_tail[-1500:]}
            result["steps"].append(row)
            if step.killed_reason:
                result["reasons"].append(f"Stopped: {step.killed_reason} during {spec['name']}.")
                break
            if spec["name"] in ("venv", "install", "build") and not step.ok():
                install_failed = spec["name"]
                result["reasons"].append(f"{spec['name']} failed: {_last_line(step)}")
                break
    result["sandbox"] = box.report()
    used = [s for s in result["steps"] if s["ok"] and s["name"] not in ("venv", "install", "build")]
    blocked = [h for h in result["sandbox"]["network"].get("blocked", []) if h != "example.com"]
    if blocked:
        result["reasons"].append("Tried to reach " + ", ".join(blocked) + "; blocked (package registries only).")
    if used and not install_failed:
        result.update(outcome="ran", summary=f"Installed and ran {len(used)} command(s) inside the sandbox; see the run table for exactly what was seen.")
    else:
        result.update(outcome="could_not_run", summary=("Install did not finish." if install_failed else
                                                        "No command ran successfully inside the cap."))
    return result


def _last_line(step: sandbox.StepResult) -> str:
    lines = [l for l in (step.stderr_tail or step.stdout_tail).splitlines() if l.strip()]
    return lines[-1].strip()[:240] if lines else f"exit {step.exit_code}"


def collect_conversation(facts: sources.RepoFacts, *, fetch: Callable, x_rows: list[dict] | None) -> dict:
    results = [sources.hacker_news(facts.repo, fetch=fetch), sources.reddit(facts.repo, fetch=fetch),
               sources.github_issues(facts)]
    if x_rows is not None:
        results.append(sources.x_from_file(x_rows))
    else:
        results.append(sources.SourceResult("x", "not_checked",
                                            note="X search is a paid treg call (anyapi.x.search.posts); pass --x-posts with posts collected on Sid's OK"))
    items = [i for r in results for i in r.items]
    maintainers = {(c.get("login") or "").lower() for c in facts.contributors[:5]} | {facts.repo.split("/")[0].lower()}
    for item in items:
        item["maintainer"] = (item.get("author") or "").lower() in maintainers
    summary = conversation.classify(items, (facts.meta.get("description") or "") + " " + brief.tagline(facts.readme))
    return {"sources": [{"source": r.source, "status": r.status, "items": len(r.items), "note": r.note, "calls": r.calls}
                        for r in results], "items": items, "summary": summary}


def research(repo: str, out_dir: Path, *, run: bool = True, cap_seconds: int = sandbox.CAP_SECONDS,
             steps_override: list[dict] | None = None, run_anyway: bool = False, x_rows: list[dict] | None = None,
             overwrite: bool = False, api: Callable = sources.gh_api, fetch: Callable = sources.http_json,
             backend: str | None = "auto", sandbox_factory: Callable = sandbox.Sandbox, checked_at: str | None = None) -> dict:
    target = out_dir / "evidence-brief.md"
    if target.exists() and not overwrite:
        raise FileExistsError(f"{target} exists; pass --overwrite or another --out")
    if backend == "auto":
        backend = sandbox.detect_backends()["wired"]
    facts = sources.read_github(repo, api=api)
    if not facts.meta:
        raise RuntimeError(f"could not read {repo} from GitHub: {facts.errors[:1]}")
    data = {"repo": repo, "checked_at": checked_at or brief.now_z(),
            "github": {"meta": facts.meta, "readme": facts.readme, "licence": facts.licence, "releases": facts.releases,
                       "contributors": facts.contributors, "commit": facts.commit, "tree": facts.tree,
                       "advisories": facts.advisories, "errors": facts.errors, "calls": facts.calls,
                       "manifests": sorted(facts.files)},
            "run": try_run(facts, enabled=run, cap_seconds=cap_seconds, steps_override=steps_override,
                           run_anyway=run_anyway, backend=backend, api=api, sandbox_factory=sandbox_factory),
            "conversation": collect_conversation(facts, fetch=fetch, x_rows=x_rows)}
    claims = brief.build_claims(data)
    out_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(brief.render_brief(data, claims), encoding="utf-8")
    atomic_write_json(out_dir / "claim-ledger.json", brief.ledger(data, claims), ensure_ascii=False)
    raw = dict(data)
    raw["github"] = {k: v for k, v in data["github"].items() if k not in ("readme", "tree")}
    atomic_write_json(out_dir / "repo-research.json", raw, ensure_ascii=False)
    return {"ok": True, "repo": repo, "outcome": data["run"]["outcome"], "claims": len(claims),
            "waves": len(data["conversation"]["summary"]["waves"]), "out": str(out_dir)}


def project_research_dir(project: str) -> Path:
    folder = resolve_layout().projects_dir / project
    if not folder.is_dir():
        raise SystemExit(f"no project folder {folder}")
    return folder / "research"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="research one repo")
    r.add_argument("--repo", required=True, help="owner/name")
    where = r.add_mutually_exclusive_group(required=True)
    where.add_argument("--project", help="VID project id; writes into its research/ folder")
    where.add_argument("--out", type=Path, help="any folder (scratch dry runs)")
    r.add_argument("--no-run", action="store_true", help="skip the sandbox run (outcome: skipped)")
    r.add_argument("--cap-minutes", type=float, default=sandbox.CAP_SECONDS / 60)
    r.add_argument("--steps", type=Path, help="JSON list of {name, command} to run instead of the planned steps")
    r.add_argument("--run-anyway", action="store_true", help="run despite planner blockers (still sandboxed)")
    r.add_argument("--x-posts", type=Path, help="JSON list of X posts collected elsewhere with Sid's OK")
    r.add_argument("--overwrite", action="store_true")
    sub.add_parser("sandbox-check", help="report the isolation this machine offers and run the containment probe")
    args = parser.parse_args(argv)
    if args.cmd == "sandbox-check":
        found = sandbox.detect_backends()
        report = {"backends": found}
        if found["wired"]:
            with sandbox.Sandbox(backend=found["wired"], cap_seconds=120, checkout=engine_root()) as box:
                try:
                    box.verify()
                    report["probe"] = "passed"
                except sandbox.SandboxRefused as exc:
                    report["probe"] = f"failed: {exc}"
            report["sandbox"] = box.report()
        print(json.dumps(report, indent=2))
        return 0 if found["wired"] and report.get("probe") == "passed" else 1
    out = args.out.resolve() if args.out else project_research_dir(args.project)
    steps = json.loads(args.steps.read_text()) if args.steps else None
    x_rows = json.loads(args.x_posts.read_text()) if args.x_posts else None
    try:
        summary = research(args.repo, out, run=not args.no_run, cap_seconds=int(args.cap_minutes * 60),
                           steps_override=steps, run_anyway=args.run_anyway, x_rows=x_rows, overwrite=args.overwrite)
    except (FileExistsError, RuntimeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
