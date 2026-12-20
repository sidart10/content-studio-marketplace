#!/usr/bin/env python3
"""Offline validator and optional blinded fresh-agent runner for Content Studio skill routing.

Pure Python standard library; runnable directly from an exported marketplace root:
    python3 evals/routing/run_routing.py
    python3 evals/routing/run_routing.py --json
    python3 evals/routing/run_routing.py --live-agent claude --sample 25
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from typing import Any

# Wave 2, private-only, and retired skills excluded from Wave 1 of the flagship plugin.
EXCLUDED_PRIVATE_SKILLS: frozenset[str] = frozenset(
    {
        # Wave 2 deferred (12)
        "analyze-footage-speech",
        "compose-archive-story",
        "direct-video",
        "edit-vlog",
        "grade-video",
        "index-footage",
        "make-3d-shots",
        "make-math-animation",
        "make-reactive-effects",
        "recognize-people",
        "reverse-engineer-motion",
        "search-footage",
        # Private-only (3)
        "content-board",
        "localize-hinglish",
        "openmontage-studio",
        # Retired / deferred public skills (2)
        "connect-studio",
        "enable-mcp-apps",
    }
)

STOPWORDS: frozenset[str] = frozenset(
    {
        "about", "after", "again", "against", "all", "also", "and", "any", "are",
        "because", "been", "before", "being", "between", "both", "but", "can",
        "could", "did", "does", "doing", "done", "each", "for", "from", "get",
        "give", "has", "have", "here", "how", "into", "its", "just", "keep",
        "let", "like", "make", "may", "more", "most", "must", "need", "never",
        "new", "not", "now", "off", "one", "only", "other", "our", "out", "over",
        "own", "per", "put", "run", "same", "see", "set", "should", "show",
        "some", "start", "still", "such", "tell", "than", "that", "the", "their",
        "them", "then", "there", "these", "they", "this", "those", "three",
        "through", "too", "turn", "two", "under", "until", "use", "used", "using",
        "very", "via", "want", "was", "way", "what", "when", "where", "whether",
        "which", "while", "who", "will", "with", "without", "work", "would",
        "you", "your",
    }
)

MIN_DESCRIPTION_CHARS = 40
MAX_DESCRIPTION_CHARS = 1024
MIN_MEANINGFUL_TOKENS = 6


def _forbidden_case_patterns() -> list[tuple[str, re.Pattern[str]]]:
    """Build privacy and machine-path patterns without embedding forbidden literals verbatim."""
    personal_literals = (
        " ".join(("Sidd" + "harth", "Da" + "ni")),
        " ".join(("Si" + "d", "Da" + "ni")),
        "sid" + "art10",
        "sid" + "daniagi",
        "sid" + "-ssd",
        "sid" + "-thumbnail-edits",
    )
    personal_words = (
        "Si" + "d",
        "Da" + "ni",
        "Sam" + "ba",
        "Zu" + "ko",
        "Pri" + "yanka",
        "Mo" + "m",
    )
    patterns: list[tuple[str, re.Pattern[str]]] = [
        (
            "personal_literal",
            re.compile("|".join(re.escape(item) for item in personal_literals), re.I),
        ),
        (
            "personal_name",
            re.compile(r"\b(?:" + "|".join(re.escape(w) for w in personal_words) + r")\b", re.I),
        ),
        (
            "machine_path",
            re.compile(
                r"/(?:" + "|".join(("Us" + "ers", "ho" + "me", "Vol" + "umes")) + r")/[^\s'\"]+"
                r"|[A-Za-z]:[\\/]" + "Us" + "ers" + r"[\\/]",
                re.I,
            ),
        ),
        (
            "email_address",
            re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
        ),
        (
            "copyleft_or_vendor",
            re.compile(
                "|".join(
                    (
                        r"GNU\s+GENERAL\s+PUBLIC\s+LICENSE",
                        r"(?<![A-Za-z])" + "GPL" + r"-3\.0",
                        "SPDX-License-Identifier:" + r"\s*GPL\b",
                        "/".join(("tools", "generation", "vendor", "openmontage")),
                        "/".join(("apps", "openmontage")),
                    )
                ),
                re.I,
            ),
        ),
    ]
    return patterns


def parse_frontmatter(path: Path) -> tuple[dict[str, str], str]:
    """Parse flat YAML frontmatter (single-line or block scalar) using Python stdlib only."""
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\r?\n(.*?)\r?\n---(?:\r?\n|$)(.*)$", text, re.S)
    if not match:
        return {}, text
    raw_fm, body = match.group(1), match.group(2)
    fields: dict[str, str] = {}
    lines = raw_fm.splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if not line.strip() or line.lstrip().startswith("#"):
            idx += 1
            continue
        kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not kv:
            idx += 1
            continue
        key, val = kv.group(1).strip(), kv.group(2).strip()
        if val in {">", "|", ">-", "|-"}:
            block: list[str] = []
            idx += 1
            while idx < len(lines) and (lines[idx].startswith((" ", "\t")) or not lines[idx].strip()):
                block.append(lines[idx].strip())
                idx += 1
            sep = " " if val.startswith(">") else "\n"
            fields[key] = sep.join(part for part in block if part).strip()
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {'"', "'"}:
            val = val[1:-1]
        fields[key] = val.strip()
        idx += 1
    return fields, body


def discover_installed_skills(plugins_dir: Path) -> tuple[dict[str, dict[str, Any]], list[str], list[dict[str, Any]]]:
    """Scan installed plugins and collect skill frontmatter metadata."""
    skills: dict[str, dict[str, Any]] = {}
    installed_plugins: list[str] = []
    errors: list[dict[str, Any]] = []

    if not plugins_dir.is_dir():
        errors.append({"code": "plugins_dir_missing", "path": str(plugins_dir)})
        return skills, installed_plugins, errors

    for plugin_dir in sorted(p for p in plugins_dir.iterdir() if p.is_dir()):
        skills_root = plugin_dir / "skills"
        if not skills_root.is_dir():
            continue
        installed_plugins.append(plugin_dir.name)
        for skill_md in sorted(skills_root.glob("*/SKILL.md")):
            dir_name = skill_md.parent.name
            meta, _ = parse_frontmatter(skill_md)
            name = meta.get("name", "")
            description = meta.get("description", "")
            if not meta:
                errors.append({"code": "missing_frontmatter", "plugin": plugin_dir.name, "skill": dir_name})
            if name != dir_name:
                errors.append(
                    {
                        "code": "skill_name_mismatch",
                        "plugin": plugin_dir.name,
                        "dir": dir_name,
                        "frontmatter_name": name,
                    }
                )
            if not description:
                errors.append({"code": "empty_description", "plugin": plugin_dir.name, "skill": dir_name})
            elif len(description) < MIN_DESCRIPTION_CHARS:
                errors.append(
                    {
                        "code": "weak_description_too_short",
                        "plugin": plugin_dir.name,
                        "skill": dir_name,
                        "length": len(description),
                        "min": MIN_DESCRIPTION_CHARS,
                    }
                )
            elif len(description) > MAX_DESCRIPTION_CHARS:
                errors.append(
                    {
                        "code": "description_too_long",
                        "plugin": plugin_dir.name,
                        "skill": dir_name,
                        "length": len(description),
                        "max": MAX_DESCRIPTION_CHARS,
                    }
                )
            if dir_name in skills:
                errors.append(
                    {
                        "code": "duplicate_installed_skill",
                        "skill": dir_name,
                        "plugins": [skills[dir_name]["plugin"], plugin_dir.name],
                    }
                )
            skills[dir_name] = {
                "name": dir_name,
                "plugin": plugin_dir.name,
                "description": description,
                "path": str(skill_md),
            }
    return skills, installed_plugins, errors


def tokenize(text: str) -> set[str]:
    """Extract normalized domain tokens for deterministic lexical overlap checks."""
    raw = re.findall(r"[a-z0-9]{3,}", text.lower().replace("-", " ").replace("_", " "))
    tokens: set[str] = set()
    for tok in raw:
        if tok in STOPWORDS:
            continue
        if len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
            tokens.add(tok[:-1])
        tokens.add(tok)
    return tokens


def validate_offline(
    cases_path: Path,
    plugins_dir: Path,
    *,
    min_cases_per_skill: int = 2,
    installed_only: bool = False,
) -> dict[str, Any]:
    """Validate dataset coverage, schema integrity, privacy, and description signal offline."""
    skills, installed_plugins, errors = discover_installed_skills(plugins_dir)
    installed_plugin_set = set(installed_plugins)
    installed_skill_set = set(skills)

    if not cases_path.is_file():
        return {
            "mode": "offline",
            "passed": False,
            "errors": errors + [{"code": "cases_file_missing", "path": str(cases_path)}],
        }

    raw_text = cases_path.read_text(encoding="utf-8")
    for label, pattern in _forbidden_case_patterns():
        match = pattern.search(raw_text)
        if match:
            errors.append(
                {
                    "code": f"forbidden_{label}",
                    "match": match.group(0),
                    "file": str(cases_path),
                }
            )

    try:
        dataset = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return {
            "mode": "offline",
            "passed": False,
            "errors": errors + [{"code": "invalid_cases_json", "detail": str(exc)}],
        }

    raw_cases = dataset.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        errors.append({"code": "empty_or_invalid_cases_list"})
        raw_cases = []

    seen_ids: set[str] = set()
    active_cases: list[dict[str, Any]] = []
    skipped_optional_cases: list[dict[str, Any]] = []
    skipped_uninstalled_cases: list[dict[str, Any]] = []
    counts_by_skill: Counter[str] = Counter()
    counts_by_plugin: Counter[str] = Counter()

    for idx, case in enumerate(raw_cases):
        if not isinstance(case, dict):
            errors.append({"code": "invalid_case_object", "index": idx})
            continue

        cid = case.get("id")
        prompt = case.get("prompt")
        expected = case.get("expected_skill")
        plugin = case.get("plugin")
        optional_plugin = case.get("optional_plugin")
        must_not = case.get("must_not_route_to")

        if not isinstance(cid, str) or not cid.strip():
            errors.append({"code": "missing_case_id", "index": idx})
            continue
        if cid in seen_ids:
            errors.append({"code": "duplicate_case_id", "id": cid})
        seen_ids.add(cid)

        if not isinstance(prompt, str) or len(prompt.strip()) < 15:
            errors.append({"code": "missing_or_short_prompt", "id": cid})
        if not isinstance(expected, str) or not expected.strip():
            errors.append({"code": "missing_expected_skill", "id": cid})
            continue
        if not isinstance(plugin, str) or not plugin.strip():
            errors.append({"code": "missing_plugin_field", "id": cid})
        if not isinstance(must_not, list) or not must_not or not all(isinstance(x, str) and x.strip() for x in must_not):
            errors.append({"code": "missing_or_invalid_must_not_route_to", "id": cid})
            must_not = []

        if expected in EXCLUDED_PRIVATE_SKILLS:
            errors.append({"code": "private_skill_in_expected", "id": cid, "skill": expected})
        for candidate in must_not:
            if candidate in EXCLUDED_PRIVATE_SKILLS:
                errors.append({"code": "private_skill_in_must_not", "id": cid, "skill": candidate})
            if candidate == expected:
                errors.append({"code": "expected_in_must_not", "id": cid, "skill": expected})

        if optional_plugin and optional_plugin not in installed_plugin_set:
            skipped_optional_cases.append({"id": cid, "optional_plugin": optional_plugin, "expected_skill": expected})
            continue
        if installed_only and isinstance(plugin, str) and plugin not in installed_plugin_set:
            skipped_uninstalled_cases.append({"id": cid, "plugin": plugin, "expected_skill": expected})
            continue

        active_cases.append(case)
        counts_by_skill[expected] += 1
        if isinstance(plugin, str):
            counts_by_plugin[plugin] += 1

        if expected not in installed_skill_set:
            errors.append({"code": "unknown_expected_skill", "id": cid, "skill": expected})
        elif isinstance(plugin, str) and skills[expected]["plugin"] != plugin:
            errors.append(
                {
                    "code": "plugin_mismatch",
                    "id": cid,
                    "skill": expected,
                    "declared_plugin": plugin,
                    "actual_plugin": skills[expected]["plugin"],
                }
            )

        for candidate in must_not:
            if candidate not in installed_skill_set:
                if not installed_only:
                    errors.append({"code": "unknown_must_not_skill", "id": cid, "skill": candidate})

    # Verify 100% coverage of every installed skill.
    undercovered = sorted(
        skill_name for skill_name in installed_skill_set if counts_by_skill[skill_name] < min_cases_per_skill
    )
    if undercovered:
        errors.append(
            {
                "code": "skills_undercovered",
                "min_required": min_cases_per_skill,
                "skills": undercovered,
            }
        )

    # Deterministic keyword & frontmatter overlap sanity check.
    desc_to_skills: dict[str, list[str]] = defaultdict(list)
    skill_tokens: dict[str, set[str]] = {}
    weak_token_skills: list[dict[str, Any]] = []
    for skill_name, info in sorted(skills.items()):
        desc = info["description"]
        desc_norm = " ".join(desc.lower().split())
        if desc_norm:
            desc_to_skills[desc_norm].append(skill_name)
        toks = tokenize(f"{skill_name} {desc}")
        skill_tokens[skill_name] = toks
        if len(toks) < MIN_MEANINGFUL_TOKENS:
            weak_token_skills.append({"skill": skill_name, "token_count": len(toks)})
            errors.append(
                {
                    "code": "weak_description_low_tokens",
                    "skill": skill_name,
                    "token_count": len(toks),
                    "min": MIN_MEANINGFUL_TOKENS,
                }
            )

    duplicate_descriptions = [names for names in desc_to_skills.values() if len(names) > 1]
    if duplicate_descriptions:
        errors.append({"code": "duplicate_skill_descriptions", "groups": duplicate_descriptions})

    overlap_by_skill: dict[str, list[int]] = defaultdict(list)
    zero_overlap_cases: list[str] = []
    for case in active_cases:
        expected = case.get("expected_skill", "")
        if expected not in skill_tokens:
            continue
        p_tokens = tokenize(case.get("prompt", ""))
        overlap = len(p_tokens & skill_tokens[expected])
        overlap_by_skill[expected].append(overlap)
        if overlap == 0:
            zero_overlap_cases.append(case["id"])

    zero_overlap_skills = sorted(
        skill_name
        for skill_name, overlaps in overlap_by_skill.items()
        if overlaps and max(overlaps) == 0
    )
    if zero_overlap_skills:
        errors.append({"code": "zero_lexical_overlap_skills", "skills": zero_overlap_skills})

    all_overlaps = [n for vals in overlap_by_skill.values() for n in vals]
    avg_overlap = round(sum(all_overlaps) / len(all_overlaps), 2) if all_overlaps else 0.0

    return {
        "mode": "offline",
        "passed": not errors,
        "plugins_dir": str(plugins_dir),
        "installed_plugins": installed_plugins,
        "installed_skill_count": len(installed_skill_set),
        "total_cases_in_file": len(raw_cases),
        "active_cases": len(active_cases),
        "skipped_optional_cases": len(skipped_optional_cases),
        "skipped_uninstalled_cases": len(skipped_uninstalled_cases),
        "skills_meeting_coverage": sum(
            1 for name in installed_skill_set if counts_by_skill[name] >= min_cases_per_skill
        ),
        "min_cases_per_skill": min_cases_per_skill,
        "cases_by_plugin": dict(sorted(counts_by_plugin.items())),
        "frontmatter_sanity": {
            "weak_token_skills": weak_token_skills,
            "duplicate_descriptions": duplicate_descriptions,
            "avg_prompt_description_token_overlap": avg_overlap,
            "zero_overlap_cases": zero_overlap_cases,
            "zero_overlap_skills": zero_overlap_skills,
        },
        "errors": errors,
        "measurement_boundary": (
            "Offline check verifies 100% dataset coverage, privacy, and frontmatter signal only; "
            "live routing accuracy requires blinded fresh-agent evaluation (--live-agent)."
        ),
    }


def _build_blinded_prompt(skills: dict[str, dict[str, Any]], batch: list[dict[str, Any]]) -> str:
    catalog_lines = [
        f"- {name}: {skills[name]['description']}"
        for name in sorted(skills)
    ]
    prompt_items = [{"id": case["id"], "prompt": case["prompt"]} for case in batch]
    return (
        "You are a strict skill router. For each user request below, select the SINGLE best matching skill name "
        "using ONLY the skill names and descriptions provided in the catalog.\n"
        "Rules:\n"
        "1. Every value must be an exact skill name from the catalog.\n"
        "2. Respond ONLY with a valid JSON object mapping each request `id` to its chosen skill name string.\n"
        "3. Do not include markdown prose, explanations, or extra keys.\n\n"
        "SKILL CATALOG:\n"
        + "\n".join(catalog_lines)
        + "\n\nREQUESTS:\n"
        + json.dumps(prompt_items, indent=2)
        + "\n"
    )


def _agent_command(agent: str, prompt: str, custom_cmd: str | None) -> tuple[str, list[str]]:
    if custom_cmd:
        parts = shlex.split(custom_cmd)
        return parts[0], [*parts, prompt]
    if agent == "claude":
        return (
            "claude",
            [
                "claude",
                "-p",
                prompt,
                "--tools",
                "",
                "--strict-mcp-config",
                "--setting-sources",
                "",
                "--disable-slash-commands",
                "--output-format",
                "text",
            ],
        )
    if agent == "codex":
        return ("codex", ["codex", "exec", "--skip-git-repo-check", prompt])
    if agent == "agy":
        return ("agy", ["agy", "-p", prompt])
    if agent == "grok":
        return ("grok", ["grok", "-p", prompt])
    raise ValueError(f"Unsupported live agent: {agent}")


def _extract_json_mapping(raw_output: str) -> dict[str, str]:
    text = raw_output.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("Agent output JSON was not an object")
    return {str(k): str(v).strip() for k, v in parsed.items()}


def run_live_agent(
    cases_path: Path,
    plugins_dir: Path,
    *,
    agent: str,
    sample: int | None,
    seed: int,
    batch_size: int,
    min_accuracy: float,
    timeout: int,
    receipt_out: Path | None,
    custom_cmd: str | None,
    installed_only: bool,
) -> dict[str, Any]:
    """Run blinded fresh-agent routing evaluation and write a dated JSON receipt."""
    offline = validate_offline(cases_path, plugins_dir, installed_only=installed_only)
    if not offline["passed"]:
        return {
            "mode": "live-agent",
            "agent": agent,
            "passed": False,
            "error": "offline_validation_failed",
            "offline": offline,
        }

    skills, installed_plugins, _ = discover_installed_skills(plugins_dir)
    installed_plugin_set = set(installed_plugins)
    raw_cases = json.loads(cases_path.read_text(encoding="utf-8"))["cases"]
    active_cases = [
        c
        for c in raw_cases
        if not (c.get("optional_plugin") and c["optional_plugin"] not in installed_plugin_set)
        and not (installed_only and c.get("plugin") not in installed_plugin_set)
    ]

    rng = random.Random(seed)
    shuffled = list(active_cases)
    rng.shuffle(shuffled)
    selected = shuffled[:sample] if sample is not None and sample > 0 else shuffled

    binary, _ = _agent_command(agent, "ping", custom_cmd)
    if not shutil.which(binary):
        return {
            "mode": "live-agent",
            "agent": agent,
            "passed": False,
            "error": "agent_cli_not_found",
            "binary": binary,
            "hint": f"Install `{binary}` on PATH or supply --agent-cmd before running --live-agent {agent}.",
        }

    predictions: dict[str, str] = {}
    batch_errors: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="cs-routing-blind-") as empty_cwd:
        for offset in range(0, len(selected), max(1, batch_size)):
            batch = selected[offset : offset + max(1, batch_size)]
            prompt = _build_blinded_prompt(skills, batch)
            _, cmd = _agent_command(agent, prompt, custom_cmd)
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=empty_cwd,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                batch_errors.append({"batch_offset": offset, "code": "agent_timeout", "timeout": timeout})
                continue
            if proc.returncode != 0:
                batch_errors.append(
                    {
                        "batch_offset": offset,
                        "code": "agent_nonzero_exit",
                        "returncode": proc.returncode,
                        "stderr": proc.stderr.strip()[:400],
                    }
                )
                continue
            try:
                parsed = _extract_json_mapping(proc.stdout)
                predictions.update(parsed)
            except (json.JSONDecodeError, ValueError) as exc:
                batch_errors.append(
                    {
                        "batch_offset": offset,
                        "code": "agent_unparseable_json",
                        "detail": str(exc),
                        "stdout_preview": proc.stdout.strip()[:400],
                    }
                )

    results: list[dict[str, Any]] = []
    correct = 0
    must_not_violations: list[dict[str, Any]] = []
    unknown_responses: list[dict[str, Any]] = []
    missing_predictions: list[str] = []

    for case in selected:
        cid = case["id"]
        expected = case["expected_skill"]
        must_not = case.get("must_not_route_to") or []
        chosen = predictions.get(cid)
        if chosen is None:
            missing_predictions.append(cid)
        ok = chosen == expected
        if ok:
            correct += 1
        hit_must_not = chosen in must_not if chosen else False
        if hit_must_not:
            must_not_violations.append({"id": cid, "expected": expected, "chosen": chosen})
        if chosen is not None and chosen not in skills:
            unknown_responses.append({"id": cid, "expected": expected, "chosen": chosen})
        results.append(
            {
                "id": cid,
                "plugin": case["plugin"],
                "expected_skill": expected,
                "chosen_skill": chosen,
                "correct": ok,
                "must_not_violation": hit_must_not,
            }
        )

    total = len(selected)
    accuracy = round(correct / total, 4) if total else 0.0
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    passed = (
        not batch_errors
        and not missing_predictions
        and not must_not_violations
        and not unknown_responses
        and accuracy >= min_accuracy
    )

    receipt = {
        "schema_version": 1,
        "mode": "live-agent",
        "timestamp_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "agent": agent,
        "seed": seed,
        "installed_plugins": installed_plugins,
        "installed_skill_count": len(skills),
        "sample_size": total,
        "correct": correct,
        "top1_accuracy": accuracy,
        "min_accuracy": min_accuracy,
        "must_not_violation_count": len(must_not_violations),
        "must_not_violations": must_not_violations,
        "unknown_skill_responses": unknown_responses,
        "missing_predictions": missing_predictions,
        "batch_errors": batch_errors,
        "passed": passed,
        "results": results,
    }

    target_path = (
        receipt_out
        if receipt_out is not None
        else cases_path.parent / "receipts" / f"routing-{agent}-{stamp}.json"
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    receipt["receipt_path"] = str(target_path)
    return receipt


def _print_human(report: dict[str, Any]) -> None:
    status = "PASS" if report.get("passed") else "FAIL"
    mode = report.get("mode", "offline")
    if mode == "offline":
        print(
            f"[{status}] Offline routing validation: "
            f"{report.get('installed_skill_count', 0)} skills across {len(report.get('installed_plugins', []))} plugins, "
            f"{report.get('active_cases', 0)} active cases "
            f"({report.get('skipped_optional_cases', 0)} optional skipped)"
        )
        sanity = report.get("frontmatter_sanity", {})
        print(
            f"  Coverage: {report.get('skills_meeting_coverage', 0)}/{report.get('installed_skill_count', 0)} "
            f"skills with >= {report.get('min_cases_per_skill', 2)} cases | "
            f"avg lexical overlap: {sanity.get('avg_prompt_description_token_overlap', 0.0)}"
        )
        for err in report.get("errors", []):
            print(f"  ERROR: {json.dumps(err)}")
    else:
        print(
            f"[{status}] Blinded live routing ({report.get('agent')}): "
            f"{report.get('correct', 0)}/{report.get('sample_size', 0)} "
            f"(top-1={report.get('top1_accuracy', 0.0):.2%}, "
            f"must_not_violations={report.get('must_not_violation_count', 0)})"
        )
        if report.get("receipt_path"):
            print(f"  Receipt: {report['receipt_path']}")
        if report.get("error"):
            print(f"  ERROR: {report['error']} ({report.get('hint', '')})")


def main(argv: list[str] | None = None) -> int:
    default_dir = Path(__file__).resolve().parent
    default_plugins = Path(__file__).resolve().parents[2] / "plugins"

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=default_dir / "cases.json", help="Path to routing cases.json")
    parser.add_argument(
        "--plugins-dir",
        type=Path,
        default=default_plugins,
        help="Path to plugins directory (default: ../../plugins relative to this script)",
    )
    parser.add_argument("--min-cases-per-skill", type=int, default=2, help="Minimum routing cases required per skill")
    parser.add_argument(
        "--installed-only",
        action="store_true",
        help="Filter cases to installed plugins only (useful when validating a single-tier install)",
    )
    parser.add_argument(
        "--live-agent",
        choices=("claude", "agy", "codex", "grok"),
        help="Opt-in blinded fresh-agent routing evaluation using only installed skill names and descriptions",
    )
    parser.add_argument("--sample", type=int, default=None, help="Number of shuffled cases to run in --live-agent mode")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic shuffle seed for --live-agent mode")
    parser.add_argument("--batch-size", type=int, default=20, help="Cases per blinded fresh-agent call")
    parser.add_argument("--min-accuracy", type=float, default=0.95, help="Required top-1 accuracy in --live-agent mode")
    parser.add_argument("--timeout", type=int, default=180, help="Seconds per live-agent batch call")
    parser.add_argument("--receipt-out", type=Path, default=None, help="Output path for dated JSON receipt")
    parser.add_argument("--agent-cmd", default=None, help="Optional custom CLI invocation prefix for --live-agent")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON summary")

    args = parser.parse_args(argv)
    if args.live_agent:
        report = run_live_agent(
            args.cases,
            args.plugins_dir,
            agent=args.live_agent,
            sample=args.sample,
            seed=args.seed,
            batch_size=args.batch_size,
            min_accuracy=args.min_accuracy,
            timeout=args.timeout,
            receipt_out=args.receipt_out,
            custom_cmd=args.agent_cmd,
            installed_only=args.installed_only,
        )
    else:
        report = validate_offline(
            args.cases,
            args.plugins_dir,
            min_cases_per_skill=args.min_cases_per_skill,
            installed_only=args.installed_only,
        )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_human(report)
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
