"""Decide whether a repo can be tried in the 20-minute sandbox, and with which steps.

Everything here reads the repo's text (tree, README, manifests) fetched through the GitHub API; nothing executes.
A blocker means the run is recorded as could_not_run with the reason, and the episode is scripted from the docs.
"""
from __future__ import annotations

import json
import re
import shlex
import tomllib
from dataclasses import dataclass, field

GB = re.compile(r"\b(\d+(?:\.\d+)?)\s?GB\b", re.I)
BLOCKER_TEXT = (
    ("needs microphone or system-audio access", re.compile(
        r"\b(microphone|system audio|loopback audio|audio capture|core audio tap|screen recording permission|"
        r"record (?:your )?(?:screen|calls?|meetings?))\b", re.I)),
    ("needs macOS privacy permissions (Accessibility, screen recording or camera)", re.compile(
        r"\b(accessibility permission|grant accessibility|screen recording|camera access|input monitoring)\b", re.I)),
    ("is a desktop app installed from a DMG, EXE or AppImage", re.compile(
        r"\.(dmg|exe|msi|appimage)\b|\bbrew install --cask\b|\bmenu ?bar app\b", re.I)),
    ("needs an NVIDIA GPU or CUDA", re.compile(r"\b(cuda|nvidia gpu|requires? (?:a )?gpu|vram)\b", re.I)),
    ("needs Docker services to run", re.compile(r"\bdocker(?:-| )compose up\b", re.I)),
)
GUI_DEPS = {"electron": "is an Electron desktop app", "@tauri-apps/api": "is a Tauri desktop app",
            "@tauri-apps/cli": "is a Tauri desktop app", "react-native": "is a mobile app"}
NEEDS_KEY = re.compile(r"\b([A-Z][A-Z0-9_]*_API_KEY|API[_ ]key|OPENAI_API_KEY|ANTHROPIC_API_KEY)\b")
FENCE = re.compile(r"```(?:bash|sh|shell|console|zsh)?\n(.*?)```", re.S)
SHELL_META = re.compile(r"[|;&<>`$(){}]")


@dataclass
class Plan:
    kind: str                      # python, node, unknown
    steps: list[dict] = field(default_factory=list)  # {"name", "command", "purpose"}
    blockers: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    entry_points: list[str] = field(default_factory=list)


def _json(text: str | None) -> dict:
    try:
        value = json.loads(text or "")
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


def _toml(text: str | None) -> dict:
    try:
        return tomllib.loads(text or "")
    except tomllib.TOMLDecodeError:
        return {}


def large_downloads(readme: str) -> list[float]:
    sizes = []
    for match in GB.finditer(readme):
        window = readme[max(0, match.start() - 120): match.end() + 60].lower()
        if any(word in window for word in ("model", "download", "weights", "checkpoint", "gguf")):
            sizes.append(float(match.group(1)))
    return sizes


def blockers_for(tree: list[str], readme: str, files: dict[str, str]) -> list[str]:
    found: list[str] = []
    package = _json(files.get("package.json"))
    deps = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    for dep, reason in GUI_DEPS.items():
        if dep in deps and reason not in found:
            found.append(reason)
    lower = [p.lower() for p in tree]
    if any(p.endswith(".xcodeproj/project.pbxproj") for p in lower) or any("src-tauri/" in p for p in lower):
        found.append("is a native desktop app (Xcode or Tauri project)")
    for reason, pattern in BLOCKER_TEXT:
        if pattern.search(readme) and reason not in found:
            found.append(reason)
    big = [s for s in large_downloads(readme) if s >= 2]
    if big:
        found.append(f"downloads models of up to {max(big):g} GB on first run")
    has_python = any(name in files for name in ("pyproject.toml", "setup.py", "requirements.txt"))
    has_node = "package.json" in files
    if not (has_python or has_node):
        for manifest, lang in (("Cargo.toml", "Rust"), ("go.mod", "Go"), ("Package.swift", "Swift"),
                               ("pom.xml", "Java"), ("build.gradle", "Java/Kotlin")):
            if manifest in tree:
                found.append(f"is a {lang} project; the sandbox has no {lang} toolchain")
                break
        else:
            found.append("has no Python or Node manifest to install from")
    return found


def readme_commands(readme: str, names: list[str], limit: int = 3) -> list[str]:
    """Usage lines from the README that call one of the repo's own commands with plain arguments."""
    out: list[str] = []
    for block in FENCE.findall(readme):
        for raw in block.splitlines():
            line = raw.strip().removeprefix("$ ").strip()
            if not line or line.startswith("#") or SHELL_META.search(line):
                continue
            try:
                words = shlex.split(line)
            except ValueError:
                continue
            if any(w.startswith(("<", "[")) or "..." in w for w in words):
                continue  # placeholder syntax, not a runnable example
            words = ["." if w.startswith(("path/to/", "/path/to/")) else w for w in words]
            line = shlex.join(words)
            if words and words[0] in names and len(words) > 1 and line not in out:
                if any(w in ("install", "login", "auth", "serve", "server", "start", "watch", "dev") for w in words[1:2]):
                    continue  # long-running or account-touching subcommands
                out.append(line)
            if len(out) >= limit:
                return out
    return out


def plan_for(tree: list[str], readme: str, files: dict[str, str], python: str) -> Plan:
    blockers = blockers_for(tree, readme, files)
    notes = []
    if NEEDS_KEY.search(readme):
        notes.append("the README asks for an API key; the sandbox has none, so only key-free commands can be seen")
    package = _json(files.get("package.json"))
    pyproject = _toml(files.get("pyproject.toml"))
    if any(name in files for name in ("pyproject.toml", "setup.py", "requirements.txt")):
        plan = Plan("python", blockers=blockers, notes=notes)
        plan.steps.append({"name": "venv", "command": f"'{python}' -m venv .venv", "purpose": "make a throwaway venv"})
        if "pyproject.toml" in files or "setup.py" in files:
            plan.steps.append({"name": "install", "command": ".venv/bin/python -m pip install -q .",
                               "purpose": "install the package as the README's users would"})
        else:
            plan.steps.append({"name": "install", "command": ".venv/bin/python -m pip install -q -r requirements.txt",
                               "purpose": "install the requirements"})
        project = pyproject.get("project", {})
        scripts = list((project.get("scripts") or {}).keys())
        scripts += list(((project.get("entry-points") or {}).get("console_scripts") or {}).keys())
        scripts += list((pyproject.get("tool", {}).get("poetry", {}).get("scripts") or {}).keys())
        plan.entry_points = scripts[:3]
        for name in plan.entry_points:
            plan.steps.append({"name": f"help:{name}", "command": f".venv/bin/{shlex.quote(name)} --help",
                               "purpose": "see the command start and print its usage"})
        if not plan.entry_points:
            module = (pyproject.get("project", {}).get("name") or "").replace("-", "_")
            if module and any(p.endswith(f"{module}/__main__.py") for p in tree):
                plan.entry_points = [module]
                plan.steps.append({"name": f"help:{module}", "command": f".venv/bin/python -m {module} --help",
                                   "purpose": "see the module start and print its usage"})
            elif module:
                plan.steps.append({"name": f"import:{module}", "command": f".venv/bin/python -c 'import {module}'",
                                   "purpose": "check the package imports"})
        for line in readme_commands(readme, plan.entry_points):
            plan.steps.append({"name": "readme", "command": f".venv/bin/{line}", "purpose": "a usage line from the README"})
        return plan
    if package:
        plan = Plan("node", blockers=blockers, notes=notes)
        lock = "npm ci" if "package-lock.json" in tree else "npm install"
        plan.steps.append({"name": "install", "command": f"{lock} --no-audit --no-fund",
                           "purpose": "install dependencies (install scripts run inside the sandbox)"})
        if "build" in (package.get("scripts") or {}):
            plan.steps.append({"name": "build", "command": "npm run build", "purpose": "build as the README's users would"})
        bins = package.get("bin")
        bins = {package.get("name", "cli").split("/")[-1]: bins} if isinstance(bins, str) else (bins or {})
        plan.entry_points = list(bins)[:3]
        for name in plan.entry_points:
            plan.steps.append({"name": f"help:{name}", "command": f"node {shlex.quote(bins[name])} --help",
                               "purpose": "see the command start and print its usage"})
        for line in readme_commands(readme, plan.entry_points):
            words = shlex.split(line)
            plan.steps.append({"name": "readme", "command": f"node {shlex.quote(bins[words[0]])} {shlex.join(words[1:])}",
                               "purpose": "a usage line from the README"})
        if not plan.entry_points and "test" in (package.get("scripts") or {}):
            plan.steps.append({"name": "test", "command": "npm test", "purpose": "run the repo's own tests"})
        return plan
    return Plan("unknown", blockers=blockers, notes=notes)
