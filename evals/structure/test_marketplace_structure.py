"""Standalone structural, AST closure, license, asset, honesty, and privacy suite.

Pure Python standard library with zero dependency on private repositories.
Run directly from an exported marketplace root:
    python3 -m unittest evals/structure/test_marketplace_structure.py -v
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
from typing import Any

MARKETPLACE_ROOT = Path(
    os.environ.get("CONTENT_STUDIO_MARKETPLACE_ROOT")
    or Path(__file__).resolve().parents[2]
).resolve()

FLAGSHIP_PLUGIN = "content-studio"
EXPECTED_SKILL_COUNT = 52
EXPECTED_ALL_AGENTS: frozenset[str] = frozenset(
    {
        "content-researcher",
        "content-scriptwriter",
        "editorial-reviewer",
        "writing-critic",
        "motion-critic",
        "cut-reviewer",
        "thumbnail-critic",
    }
)

ALLOWED_PUBLIC_SLUGS: tuple[str, ...] = (
    "sid" + "art10/content-studio-marketplace",
    "sid" + "art10/content-studio-cloudflare",
    "sid" + "art10/comment-to-dm-cloudflare",
)

_MIT_VENDOR_JS_SHA256: dict[str, str] = {
    "tools/motion/runtime/vendor/pixi-8.22.0.min.js": "06d9ef9823e743518793083c296d801e752db128cb1f519fbabe37e1259567ea",
    "tools/motion/runtime/vendor/pixi-filters-6.1.5.js": "3bb1830fe730687c9aa24b331b51f8f2263023ac7c91885e50cf9f339cff36ef",
    "tools/motion/runtime/vendor/thinking-orbs-0.3.2.engine.js": "59de7bbeec8ea9902f892addcd85e123923be4b4aa680fd88fc069fab7507310",
}

BINARY_SUFFIXES: frozenset[str] = frozenset(
    {".png", ".gif", ".webp", ".jpg", ".jpeg", ".ico", ".pdf", ".mp4", ".mov", ".wav", ".mp3", ".pyc", ".ttf", ".otf", ".woff2"}
)
SKIP_DIRS: frozenset[str] = frozenset({".git", "__pycache__", ".venv", "node_modules", ".pytest_cache", "build", "dist"})
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$")
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
TODO_FIXME_RE = re.compile(r"\b(?:TODO|FIXME)\b")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_NON_AFFERO_GPL_TEXT_RE = re.compile(r"GNU\s+GENERAL\s+PUBLIC\s+LICENSE", re.I)

_EXCLUDED_WAVE2_PREFIXES: tuple[str, ...] = (
    "tools.footage",
    "tools.localize",
    "tools.motion.blender",
    "tools.motion.manim",
    "tools.motion.reactive",
    "tools.motion.reverse",
    "tools.editing.vlog",
    "tools.editing.grading",
    "tools.editing.resolve",
    "tools.editing.archive",
    "tools.editing.legacy",
    "tools.research.openmontage",
    "tools.workspace.public_release",
    "tools.workspace.board_sync",
    "tools.workspace.board_log",
)

_IMPORT_TO_DIST: dict[str, tuple[str, ...]] = {
    "pil": ("pillow",),
    "yaml": ("pyyaml",),
    "fonttools": ("fonttools",),
    "jsonschema": ("jsonschema",),
    "numpy": ("numpy",),
    "soundfile": ("soundfile",),
    "keyring": ("keyring",),
    "pytest": ("pytest",),
    "requests": ("requests",),
    "httpx": ("httpx",),
    "cv2": ("opencv-python", "opencv-python-headless"),
    "scipy": ("scipy",),
    "librosa": ("librosa",),
    "google": ("google-auth", "google-api-python-client", "google-genai"),
    "vision": ("pyobjc-framework-vision",),
    "quartz": ("pyobjc-framework-quartz",),
    "foundation": ("pyobjc-framework-cocoa", "pyobjc-core"),
    "appkit": ("pyobjc-framework-cocoa",),
    "corefoundation": ("pyobjc-framework-cocoa", "pyobjc-core"),
    "objc": ("pyobjc-core",),
    "tzdata": ("tzdata",),
    "pygments": ("pygments",),
    "torch": ("torch",),
    "diffusers": ("diffusers",),
    "open_clip": ("open-clip-torch",),
    "sklearn": ("scikit-learn",),
}

_DEP_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _parse_frontmatter(path: Path) -> tuple[dict[str, str], str, str]:
    """Parse flat YAML frontmatter without third-party dependencies."""
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\r?\n(.*?)\r?\n---(?:\r?\n|$)(.*)$", text, re.S)
    if not match:
        return {}, "", text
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
    return fields, raw_fm, body


def _resolve_dotted_field(path: Path, field: str) -> str:
    if path.suffix.lower() in {".yaml", ".yml"}:
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(rf"^{re.escape(field)}:\s*['\"]?([^'\"\s#]+)['\"]?", line.strip())
            if m:
                return m.group(1)
        raise KeyError(f"YAML field {field!r} missing in {path}")
    data: Any = json.loads(path.read_text(encoding="utf-8"))
    for part in field.split("."):
        if isinstance(data, list):
            data = data[int(part)]
        elif isinstance(data, dict):
            data = data[part]
        else:
            raise KeyError(f"Cannot traverse {part!r} in {path}")
    if not isinstance(data, str):
        raise TypeError(f"Expected string at {field!r} in {path}, got {type(data).__name__}")
    return data


def _is_first_party_agpl_license_file(rel: str, text: str) -> bool:
    return Path(rel).name in {"LICENSE", "LICENSE.md"} and text.lstrip().startswith(
        "GNU AFFERO GENERAL PUBLIC LICENSE"
    )


def _normalize_dist(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _declared_dists_split(root: Path) -> tuple[set[str], set[str]]:
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return set(), set()
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    project = data.get("project") or {}
    core: set[str] = set()
    for spec in project.get("dependencies") or []:
        if isinstance(spec, str):
            m = _DEP_NAME_RE.match(spec)
            if m:
                core.add(_normalize_dist(m.group(1)))
    optional: set[str] = set()
    for group in (project.get("optional-dependencies") or {}).values():
        if isinstance(group, list):
            for spec in group:
                if isinstance(spec, str):
                    m = _DEP_NAME_RE.match(spec)
                    if m:
                        optional.add(_normalize_dist(m.group(1)))
    optional -= core
    return core, optional


def _is_guarded_try(node: ast.Try) -> bool:
    for h in node.handlers:
        exc = h.type
        if isinstance(exc, ast.Name) and exc.id in {"ImportError", "ModuleNotFoundError"}:
            return True
        if isinstance(exc, ast.Tuple) and any(
            isinstance(e, ast.Name) and e.id in {"ImportError", "ModuleNotFoundError"} for e in exc.elts
        ):
            return True
    return False


def _is_type_checking_if(test: ast.expr) -> bool:
    return (
        (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING")
        or (isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING")
    )


def _tools_target(root: Path, dotted: str) -> Path | None:
    parts = [p for p in dotted.split(".") if p]
    if not parts or parts[0] != "tools":
        return None
    base = root.joinpath(*parts)
    if base.with_suffix(".py").is_file():
        return base.with_suffix(".py")
    if (base / "__init__.py").is_file():
        return base / "__init__.py"
    return None


def _resolve_rel(py_file: Path, root: Path, level: int, module: str | None) -> str | None:
    try:
        rel_parts = list(py_file.relative_to(root).parts)
    except ValueError:
        return None
    if not rel_parts or rel_parts[0] != "tools":
        return None
    pkg_parts = rel_parts[:-1]
    ascend = level - 1
    if ascend >= len(pkg_parts):
        return None
    base = pkg_parts[: len(pkg_parts) - ascend]
    if module:
        base.extend(module.split("."))
    return ".".join(base) if base else None


def _forbidden_text_patterns() -> list[tuple[str, re.Pattern[str]]]:
    """Build privacy, machine-path, credential, and non-Affero-GPL regexes without literal self-matches."""
    owner = "sid" + "art10"
    personal_literals = (
        " ".join(("Sidd" + "harth", "Da" + "ni")),
        " ".join(("Si" + "d", "Da" + "ni")),
        owner,
        "sid" + "dani",
        "sid" + "dani09",
        "sid" + "daniagi",
        "the.sid." + "dani",
        "the-sid-" + "dani",
        "sid" + "-ssd",
        "sid" + "-thumbnail-edits",
        f"{owner}/content-" + "agent",
        f"{owner}/content-" + "board",
    )
    personal_words_ci = ("Da" + "ni", "Sam" + "ba", "Zu" + "ko", "Pri" + "yanka")
    return [
        (
            "personal_literal",
            re.compile("|".join(re.escape(v) for v in personal_literals), re.I),
        ),
        (
            "personal_name",
            re.compile(r"\b(?:" + "|".join(re.escape(w) for w in personal_words_ci) + r")\b", re.I),
        ),
        (
            "private_workspace_area",
            re.compile("workspace/" + "2-Areas", re.I),
        ),
        (
            "private_vendor",
            re.compile("/".join(("apps", "openmontage")), re.I),
        ),
        (
            "machine_path",
            re.compile(
                r"(?<!/2)(?<!/v\d)(?<!/v\d\d)(?<!/api)/(?:"
                + "|".join(("us" + "ers", "ho" + "me", "vol" + "umes"))
                + r")/(?!me(?=$|[\s'\"?#),]))[^\s'\"]+"
                r"|[A-Za-z]:[\\/]" + "us" + "ers" + r"[\\/]",
                re.I,
            ),
        ),
        (
            "credential_prefix",
            re.compile(
                "|".join(
                    (
                        r"\bsk-(?:proj-|ant-)?[A-Za-z0-9]{16,}",
                        r"\bgh[pousr]_[A-Za-z0-9]{12,}",
                        r"\bxox[baprs]-[A-Za-z0-9-]+",
                        r"\bAKIA[0-9A-Z]{16}",
                        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
                    )
                )
            ),
        ),
        (
            "email_address",
            re.compile(r"[A-Za-z0-9._%+-]+@(?!\d+[hd]\.json\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
        ),
    ]


class MarketplaceStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = MARKETPLACE_ROOT
        cls.plugins_dir = cls.root / "plugins"
        if not cls.plugins_dir.is_dir():
            raise AssertionError(f"Expected plugins directory at {cls.plugins_dir}")
        cls.plugin_dirs = sorted(p for p in cls.plugins_dir.iterdir() if p.is_dir())
        cls.plugin_names = [p.name for p in cls.plugin_dirs]

    def test_single_flagship_plugin_and_52_skills_frontmatter(self) -> None:
        self.assertEqual(
            self.plugin_names,
            [FLAGSHIP_PLUGIN],
            f"Expected single flagship plugin [{FLAGSHIP_PLUGIN!r}], found {self.plugin_names}",
        )
        plugin_dir = self.plugin_dirs[0]
        skills_root = plugin_dir / "skills"
        self.assertTrue(skills_root.is_dir(), "Missing skills/ directory in flagship plugin")
        skill_files = sorted(skills_root.glob("*/SKILL.md"))
        self.assertEqual(
            len(skill_files),
            EXPECTED_SKILL_COUNT,
            f"Expected {EXPECTED_SKILL_COUNT} Wave 1 skills (49 canonical + 3 public), found {len(skill_files)}",
        )
        for skill_md in skill_files:
            dir_name = skill_md.parent.name
            meta, raw_fm, body = _parse_frontmatter(skill_md)
            rel = skill_md.relative_to(self.root).as_posix()
            self.assertTrue(meta, f"Missing YAML frontmatter in {rel}")
            self.assertEqual(meta.get("name"), dir_name, f"Frontmatter name != dir in {rel}")
            desc = meta.get("description", "")
            self.assertTrue(desc, f"Empty description in {rel}")
            self.assertLessEqual(len(desc), 1024, f"Description > 1024 chars ({len(desc)}) in {rel}")
            self.assertIsNone(TODO_FIXME_RE.search(raw_fm), f"TODO/FIXME in frontmatter of {rel}")
            prose = INLINE_CODE_RE.sub("", body)
            non_lint_prose = "\n".join(
                line for line in prose.splitlines()
                if "PLACEHOLDER" not in line and "placeholder_visible" not in line
            )
            self.assertIsNone(TODO_FIXME_RE.search(non_lint_prose), f"TODO/FIXME in body of {rel}")

    def test_all_seven_agents_have_valid_frontmatter(self) -> None:
        agent_files = sorted((self.plugins_dir / FLAGSHIP_PLUGIN / "agents").glob("*.md"))
        agent_defs = [p for p in agent_files if p.name != "README.md"]
        self.assertEqual(len(agent_defs), 7, f"Expected 7 agents, found {[p.stem for p in agent_defs]}")

        found_names: set[str] = set()
        for agent_md in agent_defs:
            meta, raw_fm, body = _parse_frontmatter(agent_md)
            rel = agent_md.relative_to(self.root).as_posix()
            self.assertTrue(meta, f"Missing YAML frontmatter in {rel}")
            self.assertEqual(meta.get("name"), agent_md.stem, f"Agent name != stem in {rel}")
            desc = meta.get("description", "")
            self.assertTrue(desc, f"Empty agent description in {rel}")
            self.assertLessEqual(len(desc), 1024, f"Agent description > 1024 chars in {rel}")
            self.assertIsNone(TODO_FIXME_RE.search(raw_fm), f"TODO/FIXME in frontmatter of {rel}")
            prose = INLINE_CODE_RE.sub("", body)
            non_lint_prose = "\n".join(
                line for line in prose.splitlines()
                if "PLACEHOLDER" not in line and "placeholder_visible" not in line
            )
            self.assertIsNone(TODO_FIXME_RE.search(non_lint_prose), f"TODO/FIXME in body of {rel}")
            found_names.add(agent_md.stem)

        self.assertEqual(found_names, EXPECTED_ALL_AGENTS)

    def test_all_harness_manifests_adapters_and_version_bump_lockstep(self) -> None:
        self.assertFalse(
            (self.root / "gemini-extension.json").exists(),
            "Root gemini-extension.json must not be emitted without root skills/",
        )
        for mkt_rel in (
            ".claude-plugin/marketplace.json",
            ".muse-plugin/marketplace.json",
            ".agents/plugins/marketplace.json",
            ".antigravity-plugin/marketplace.json",
            ".cursor-plugin/marketplace.json",
        ):
            mkt_path = self.root / mkt_rel
            self.assertTrue(mkt_path.is_file(), f"Missing marketplace catalog: {mkt_rel}")
            mkt = json.loads(mkt_path.read_text(encoding="utf-8"))
            names = [p["name"] for p in mkt.get("plugins", [])]
            self.assertEqual(names, [FLAGSHIP_PLUGIN], f"Unexpected plugins in {mkt_rel}: {names}")

        agy_registry = json.loads((self.root / ".agents/plugins.json").read_text(encoding="utf-8"))
        self.assertTrue(agy_registry.get("entries"))

        plugin_dir = self.plugins_dir / FLAGSHIP_PLUGIN
        expected_skills = sorted(p.parent.name for p in (plugin_dir / "skills").glob("*/SKILL.md"))

        manifests = {
            "claude": json.loads((plugin_dir / ".claude-plugin/plugin.json").read_text(encoding="utf-8")),
            "codex": json.loads((plugin_dir / ".codex-plugin/plugin.json").read_text(encoding="utf-8")),
            "cursor": json.loads((plugin_dir / ".cursor-plugin/plugin.json").read_text(encoding="utf-8")),
            "antigravity": json.loads((plugin_dir / ".antigravity-plugin/plugin.json").read_text(encoding="utf-8")),
            "muse": json.loads((plugin_dir / ".muse-plugin/plugin.json").read_text(encoding="utf-8")),
            "devin": json.loads((plugin_dir / ".devin-plugin/plugin.json").read_text(encoding="utf-8")),
            "kimi": json.loads((plugin_dir / ".kimi-plugin/plugin.json").read_text(encoding="utf-8")),
            "gemini": json.loads((plugin_dir / "gemini-extension.json").read_text(encoding="utf-8")),
        }
        versions = set()
        for harness, data in manifests.items():
            self.assertEqual(data.get("name"), FLAGSHIP_PLUGIN, f"{harness} manifest name mismatch")
            ver = data.get("version", "")
            self.assertRegex(ver, SEMVER_RE, f"{harness} invalid version {ver!r}")
            versions.add(ver)
        self.assertEqual(len(versions), 1, f"Manifest versions out of lockstep: {versions}")
        plugin_version = next(iter(versions))

        self.assertEqual(manifests["claude"].get("license"), "AGPL-3.0-only")
        self.assertEqual(manifests["codex"].get("license"), "AGPL-3.0-only")
        self.assertEqual(manifests["codex"].get("skills"), "./skills/")
        self.assertEqual(manifests["codex"].get("hooks"), {})
        self.assertEqual(manifests["cursor"].get("skills"), "./skills/")
        cursor_hooks = (plugin_dir / manifests["cursor"]["hooks"]).resolve()
        self.assertTrue(cursor_hooks.is_file(), "Missing Cursor hooks file")
        json.loads(cursor_hooks.read_text(encoding="utf-8"))

        agy_desc = manifests["antigravity"].get("description", "")
        self.assertTrue(agy_desc)
        self.assertLessEqual(len(agy_desc), 160, f"Antigravity description > 160 chars ({len(agy_desc)})")
        self.assertEqual(manifests["antigravity"].get("logo"), "assets/icon.png")
        icon_file = plugin_dir / "assets/icon.png"
        self.assertTrue(icon_file.is_file())
        self.assertTrue(icon_file.read_bytes().startswith(PNG_MAGIC))

        self.assertEqual(manifests["muse"].get("schemaVersion"), 1)
        muse_skill_ids = sorted(s["id"] for s in manifests["muse"].get("capabilities", {}).get("skills", []))
        self.assertEqual(muse_skill_ids, expected_skills, "Muse skill list drift")

        self.assertEqual(manifests["devin"].get("license"), "AGPL-3.0-only")
        self.assertEqual(manifests["kimi"].get("license"), "AGPL-3.0-only")
        self.assertEqual(manifests["kimi"].get("skills"), "./skills/")
        ctx_file = plugin_dir / manifests["gemini"].get("contextFileName", "")
        self.assertTrue(ctx_file.is_file(), f"Missing Gemini context file {ctx_file}")

        # Root multi-harness adapters
        for adapter_rel in (
            "package.json",
            "index.js",
            ".opencode/plugins/content-studio.js",
            ".pi/extensions/content-studio.ts",
            ".hermes-plugin/plugin.yaml",
            ".hermes-plugin/__init__.py",
        ):
            self.assertTrue((self.root / adapter_rel).is_file(), f"Missing root adapter: {adapter_rel}")

        # .version-bump.json lockstep
        vb = json.loads((self.root / ".version-bump.json").read_text(encoding="utf-8"))
        entries = vb.get("files", [])
        self.assertGreater(len(entries), 0)
        for entry in entries:
            target = self.root / entry["path"]
            self.assertTrue(target.is_file(), f".version-bump.json missing file: {entry['path']}")
            val = _resolve_dotted_field(target, entry["field"])
            self.assertEqual(val, plugin_version, f"Version mismatch at {entry['path']}#{entry['field']}: {val}")

    def test_polyglot_hooks_executable_silent_outside_and_active_inside_workspace(self) -> None:
        hooks_dir = self.plugins_dir / FLAGSHIP_PLUGIN / "hooks"
        run_hook = hooks_dir / "run-hook.cmd"
        session_start = hooks_dir / "session-start"
        for hook_file in (run_hook, session_start):
            self.assertTrue(hook_file.is_file(), f"Missing hook file: {hook_file}")
            self.assertNotIn(b"\r\n", hook_file.read_bytes(), f"Hook must use LF endings: {hook_file}")
            if os.name == "posix":
                mode = stat.S_IMODE(hook_file.stat().st_mode)
                self.assertEqual(mode, 0o755, f"Expected mode 0755 on {hook_file}, got {oct(mode)}")

        if os.name == "nt":
            clean_env = {
                k: v
                for k, v in os.environ.items()
                if k.upper()
                not in {
                    "CLAUDE_PLUGIN_ROOT",
                    "CURSOR_PLUGIN_ROOT",
                    "MUSE_PLUGIN_ROOT",
                    "COPILOT_CLI",
                    "CONTENT_STUDIO_WORKSPACE",
                }
            }
            hook_cmds = [["cmd", "/c", str(run_hook), "session-start"]]
            agy_cmd = ["cmd", "/c", str(run_hook), "session-start", "--antigravity"]
            agy_env = dict(clean_env)
        else:
            clean_env = {"PATH": "/usr/bin:/bin"}
            hook_cmds = [["/bin/sh", str(session_start)], ["/bin/sh", str(run_hook), "session-start"]]
            agy_cmd = ["/bin/sh", str(session_start), "--antigravity"]
            agy_env = {k: v for k, v in os.environ.items() if k.upper() != "CONTENT_STUDIO_WORKSPACE"}

        with tempfile.TemporaryDirectory(prefix="cs-hook-test-") as tmp:
            base = Path(tmp).resolve()
            non_ws = base / "plain-repo"
            non_ws.mkdir()
            ws = base / "creator-ws"
            ws.mkdir()
            (ws / "creator.json").write_text('{"version": 2}\n', encoding="utf-8")

            for cmd in hook_cmds:
                proc = subprocess.run(cmd, cwd=non_ws, env=clean_env, capture_output=True, text=True, check=False)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout, "", f"Hook must stay silent outside workspace: {cmd}")

            agy_out = subprocess.run(
                agy_cmd,
                cwd=hooks_dir.parent,
                env=agy_env,
                input=json.dumps({"cwd": str(non_ws), "workspacePaths": [str(non_ws)]}),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(agy_out.returncode, 0, agy_out.stderr)
            self.assertEqual(json.loads(agy_out.stdout), {})

            for cmd in hook_cmds:
                proc_generic = subprocess.run(
                    cmd, cwd=ws, env=clean_env, capture_output=True, text=True, check=False
                )
                self.assertEqual(proc_generic.returncode, 0, proc_generic.stderr)
                ctx = json.loads(proc_generic.stdout).get("additionalContext", "")
                self.assertIn("using-content-studio", ctx)
                self.assertIn("creator.json", ctx)

                proc_claude = subprocess.run(
                    cmd,
                    cwd=ws,
                    env={**clean_env, "CLAUDE_PLUGIN_ROOT": str(hooks_dir.parent)},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc_claude.returncode, 0, proc_claude.stderr)
                payload = json.loads(proc_claude.stdout)
                self.assertEqual(payload["hookSpecificOutput"]["hookEventName"], "SessionStart")
                self.assertIn("using-content-studio", payload["hookSpecificOutput"]["additionalContext"])

            agy_in = subprocess.run(
                agy_cmd,
                cwd=hooks_dir.parent,
                env=agy_env,
                input=json.dumps({"cwd": str(ws), "workspacePaths": [str(ws)]}),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(agy_in.returncode, 0, agy_in.stderr)
            msg = json.loads(agy_in.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("using-content-studio", msg)
            self.assertIn("creator.json", msg)

    def test_root_agpl_license_and_third_party_notices(self) -> None:
        for name in ("LICENSE", "LICENSE.md"):
            lic_path = self.root / name
            self.assertTrue(lic_path.is_file(), f"Missing root license file: {name}")
            text = lic_path.read_text(encoding="utf-8")
            self.assertIn("GNU AFFERO GENERAL PUBLIC LICENSE", text)
            self.assertIn("Version 3, 19 November 2007", text)

        notices = (self.root / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        for needle in ("AGPL-3.0-only", "OpenMontage", "OFL-1.1", "PixiJS", "thinking-orbs", "CC0-1.0"):
            self.assertIn(needle, notices, f"THIRD_PARTY_NOTICES.md missing {needle!r}")

        self.assertTrue((self.root / "tools/generation/vendor/openmontage/LICENSE").is_file())
        self.assertTrue((self.root / "tools/generation/vendor/openmontage/NOTICE.md").is_file())

    def test_zero_forbidden_assets_remotion_and_retired_board_refs(self) -> None:
        gsap_re = re.compile(r"^" + "gs" + r"ap-[0-9].*\.min\.js$", re.I)
        retired_board_re = re.compile(
            r"content-" + r"board-vercel|export_" + r"board|board-" + r"dir",
            re.I,
        )
        remotion_code_re = re.compile(
            r"@remotion/|\bfrom\s+['\"]remotion['\"]|\bimport\s+['\"]remotion['\"]|require\(['\"]remotion['\"]\)",
            re.I,
        )
        pixabay_re = re.compile(r"pixa" + r"bay", re.I)
        findings: list[str] = []
        for current_root, dirs, files in os.walk(self.root):
            dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS and not d.endswith(".egg-info")]
            for dname in dirs:
                if dname.lower() == ("remo" + "tion"):
                    drel = (Path(current_root) / dname).relative_to(self.root).as_posix()
                    findings.append(f"{drel}: forbidden_remotion_dir")
            for filename in sorted(files):
                path = Path(current_root) / filename
                rel = path.relative_to(self.root).as_posix()
                if gsap_re.match(filename):
                    findings.append(f"{rel}: vendored_gsap_script")
                if path.suffix.lower() == ".mp3":
                    findings.append(f"{rel}: forbidden_mp3_asset")
                if pixabay_re.search(filename):
                    findings.append(f"{rel}: forbidden_pixabay_asset")
                if path.suffix.lower() in BINARY_SUFFIXES:
                    continue
                if rel == "evals/structure/test_marketplace_structure.py":
                    continue
                try:
                    txt = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
                if retired_board_re.search(txt):
                    findings.append(f"{rel}: retired_board_reference")
                if remotion_code_re.search(txt):
                    findings.append(f"{rel}: forbidden_remotion_import")
                if pixabay_re.search(txt) and rel not in {"THIRD_PARTY_NOTICES.md", "evals/README.md"}:
                    findings.append(f"{rel}: forbidden_pixabay_reference")
                if path.name == "package.json":
                    try:
                        pkg = json.loads(txt)
                    except json.JSONDecodeError:
                        pkg = {}
                    for dep_key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                        deps = pkg.get(dep_key) or {}
                        if isinstance(deps, dict) and any("remo" + "tion" in k.lower() for k in deps):
                            findings.append(f"{rel}: forbidden_remotion_package_dep")

        self.assertFalse((self.root / "deploy/content-board-vercel").exists(), "Retired board deploy template leaked")
        self.assertEqual(findings, [], "Forbidden assets or retired references found:\n" + "\n".join(findings))

    def test_honest_byok_readme_and_zero_no_key_claims(self) -> None:
        readme = (self.root / "README.md").read_text(encoding="utf-8")
        self.assertIn("What Runs Locally vs. What Needs Your Own API Keys (BYOK)", readme)

        bad_re = re.compile(
            r"zero\s+(?:API|paid)\s+keys?\s+required|no\s+API\s+keys?\s+required",
            re.I,
        )
        hits: list[str] = []
        targets: list[Path] = [self.root / "README.md"]
        targets.extend(self.root.glob("plugins/*/*.md"))
        targets.extend(self.root.glob("plugins/*/agents/*.md"))
        targets.extend(self.root.glob("plugins/*/references/**/*.md"))
        targets.extend(self.root.glob("plugins/*/skills/**/*.md"))
        targets.extend(self.root.glob("plugins/*/*/*.json"))
        targets.extend(self.root.glob("evals/**/*.md"))
        targets.extend(self.root.glob("evals/**/*.json"))
        for target in sorted(set(targets)):
            if not target.is_file():
                continue
            txt = target.read_text(encoding="utf-8")
            m = bad_re.search(txt)
            if m:
                hits.append(f"{target.relative_to(self.root).as_posix()}: {m.group(0)!r}")
        self.assertEqual(hits, [], "Misleading no-key claims found:\n" + "\n".join(hits))

    def test_ast_import_closure_for_exported_python_files(self) -> None:
        core_dists, optional_dists = _declared_dists_split(self.root)
        stdlib = sys.stdlib_module_names
        errors: list[str] = []

        for py_file in sorted(self.root.rglob("*.py")):
            rel_parts = py_file.relative_to(self.root).parts
            if any(part in SKIP_DIRS or part.endswith(".egg-info") for part in rel_parts):
                continue
            rel = py_file.relative_to(self.root).as_posix()
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel)

            local_candidates = [py_file.parent]
            if rel.startswith("evals/"):
                evals_dir = self.root / "evals"
                local_candidates.extend(p for p in evals_dir.iterdir() if p.is_dir())
            for n in ast.walk(tree):
                if (
                    isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Attribute)
                    and n.func.attr in {"insert", "append"}
                    and isinstance(n.func.value, ast.Attribute)
                    and n.func.value.attr == "path"
                ):
                    arg = n.args[1] if n.func.attr == "insert" and len(n.args) >= 2 else (n.args[0] if n.args else None)
                    if arg is not None and isinstance(arg, ast.Call) and len(arg.args) == 1:
                        inner = arg.args[0]
                        if isinstance(inner, ast.BinOp) and isinstance(inner.op, ast.Div) and isinstance(inner.right, ast.Constant) and isinstance(inner.right.value, str):
                            cand = (py_file.parent / inner.right.value).resolve()
                            if cand.is_dir() and cand.is_relative_to(self.root):
                                local_candidates.append(cand)

            def visit(node: ast.AST, in_func: bool = False) -> None:
                if isinstance(node, ast.Try) and _is_guarded_try(node):
                    for h in node.handlers:
                        for s in h.body:
                            visit(s, in_func)
                    for s in node.orelse + node.finalbody:
                        visit(s, in_func)
                    return
                if isinstance(node, ast.If) and _is_type_checking_if(node.test):
                    for s in node.orelse:
                        visit(s, in_func)
                    return
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for s in node.body:
                        visit(s, True)
                    return
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        mod = alias.name
                        top = mod.split(".", 1)[0]
                        if top == "tools":
                            if any(mod == p or mod.startswith(p + ".") for p in _EXCLUDED_WAVE2_PREFIXES):
                                errors.append(f"{rel}:{node.lineno}: forbidden Wave 2/private import {mod}")
                            elif _tools_target(self.root, mod) is None:
                                errors.append(f"{rel}:{node.lineno}: unresolved import {mod}")
                        elif top not in stdlib and top != "__future__":
                            cands = {_normalize_dist(top)} | {_normalize_dist(d) for d in _IMPORT_TO_DIST.get(top.lower(), ())}
                            local_ok = any(
                                (c / f"{top}.py").is_file() or (c / top / "__init__.py").is_file()
                                for c in local_candidates
                            )
                            if local_ok or (cands & core_dists):
                                continue
                            if cands & optional_dists:
                                if not in_func:
                                    errors.append(f"{rel}:{node.lineno}: unguarded module-level optional import {top}")
                                continue
                            errors.append(f"{rel}:{node.lineno}: undeclared import {top}")
                    return
                if isinstance(node, ast.ImportFrom):
                    if node.level > 0:
                        resolved = _resolve_rel(py_file, self.root, node.level, node.module)
                        if resolved and resolved.startswith("tools"):
                            if _tools_target(self.root, resolved) is None:
                                names = [a.name for a in node.names]
                                if not (names and all(_tools_target(self.root, f"{resolved}.{n}") for n in names)):
                                    errors.append(f"{rel}:{node.lineno}: unresolved relative import {resolved}")
                    elif node.module:
                        mod = node.module
                        top = mod.split(".", 1)[0]
                        if top == "tools":
                            if any(mod == p or mod.startswith(p + ".") for p in _EXCLUDED_WAVE2_PREFIXES):
                                errors.append(f"{rel}:{node.lineno}: forbidden Wave 2/private import {mod}")
                            elif _tools_target(self.root, mod) is None:
                                names = [a.name for a in node.names]
                                if not (names and all(_tools_target(self.root, f"{mod}.{n}") for n in names)):
                                    errors.append(f"{rel}:{node.lineno}: unresolved import {mod}")
                        elif top not in stdlib and top != "__future__":
                            cands = {_normalize_dist(top)} | {_normalize_dist(d) for d in _IMPORT_TO_DIST.get(top.lower(), ())}
                            local_ok = any(
                                (c / f"{top}.py").is_file() or (c / top / "__init__.py").is_file()
                                for c in local_candidates
                            )
                            if local_ok or (cands & core_dists):
                                return
                            if cands & optional_dists:
                                if not in_func:
                                    errors.append(f"{rel}:{node.lineno}: unguarded module-level optional import {top}")
                                return
                            errors.append(f"{rel}:{node.lineno}: undeclared import {top}")
                    return
                for child in ast.iter_child_nodes(node):
                    visit(child, in_func)

            visit(tree, False)

        self.assertEqual(errors, [], "AST import closure errors:\n" + "\n".join(sorted(set(errors))[:40]))

    def test_zero_forbidden_personal_and_license_literals(self) -> None:
        patterns = _forbidden_text_patterns()
        slug_re = re.compile(
            r"(?<![A-Za-z0-9_.-])(?:"
            + "|".join(re.escape(s) for s in ALLOWED_PUBLIC_SLUGS)
            + r")(?:\.git)?(?=$|[/?#\"'`\s)\],;>:&]|\.(?![A-Za-z0-9_-]))",
            re.I,
        )
        findings: list[str] = []

        for current_root, dirs, files in os.walk(self.root):
            dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS and not d.endswith(".egg-info")]
            for filename in sorted(files):
                path = Path(current_root) / filename
                if path.suffix.lower() in BINARY_SUFFIXES:
                    continue
                try:
                    text = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
                rel = path.relative_to(self.root).as_posix()
                if rel == "evals/structure/test_marketplace_structure.py":
                    continue
                scrubbed = slug_re.sub("<public-repo>", text)
                expected_sha = _MIT_VENDOR_JS_SHA256.get(rel)
                if expected_sha is not None:
                    self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(), expected_sha)
                    scrubbed = re.sub(r"<[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}>", "<mit-author>", scrubbed)
                for label, pattern in patterns:
                    match = pattern.search(scrubbed)
                    if match:
                        detail = "<redacted-credential>" if label == "credential_prefix" else repr(match.group(0))
                        findings.append(f"{rel}: {label} ({detail})")
                if not _is_first_party_agpl_license_file(rel, text) and not rel.startswith(
                    "tools/generation/vendor/openmontage/"
                ):
                    gpl_match = _NON_AFFERO_GPL_TEXT_RE.search(scrubbed)
                    if gpl_match:
                        findings.append(f"{rel}: non_affero_gpl ({gpl_match.group(0)!r})")

        self.assertEqual(findings, [], "Forbidden literals detected:\n" + "\n".join(findings))

    def test_eval_contracts_integrity_when_present(self) -> None:
        contracts_dir = self.root / "evals/contracts"
        if not contracts_dir.is_dir():
            return

        wf = json.loads((contracts_dir / "workflow-cases.json").read_text(encoding="utf-8"))
        self.assertEqual(len(wf.get("cases", [])), 12)

        tax = json.loads((contracts_dir / "error-taxonomy.json").read_text(encoding="utf-8"))
        modes = tax.get("failure_modes", [])
        self.assertEqual(len(modes), 28)
        for mode in modes:
            ref_path = str(mode.get("evaluator_ref", "")).split("#", 1)[0]
            self.assertTrue(ref_path, f"Missing evaluator_ref on {mode.get('id')}")
            self.assertTrue(
                (self.root / ref_path).is_file(),
                f"Broken evaluator_ref for {mode.get('id')}: {ref_path}",
            )

        rubrics = json.loads((contracts_dir / "human-rubrics.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(rubrics.get("rubrics", {})), 5)


if __name__ == "__main__":
    unittest.main()
