"""Canvas-form gates. Lint the shipped engine and measure the actual host pixels."""

import json
import os
import subprocess
from html.parser import HTMLParser
from pathlib import Path

from . import determinism, probe

ENGINE_RULES = {"Math.random", "Date", "performance.now", "setTimeout", "setInterval", "requestAnimationFrame"}


class InlineScripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_script = False
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            kind = (dict(attrs).get("type") or "").strip().lower()
            self.in_script = kind in ("", "module", "application/javascript", "text/javascript")

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False

    def handle_data(self, data):
        if self.in_script:
            self.scripts.append(data)


def engine_lint(build):
    engine = build / "assets/engine"
    if not engine.is_dir():
        return [{"error": "missing built assets/engine directory"}]
    findings = []
    for file in sorted(engine.rglob("*")):
        ext = file.suffix.lower()
        if not file.is_file() or ext not in (".html", ".htm", ".js", ".mjs", ".cjs"):
            continue
        name = file.relative_to(engine).as_posix()
        try:
            source = file.read_text(encoding="utf-8-sig")
        except (UnicodeError, OSError) as exc:
            findings.append({"file": name, "error": str(exc)})
            continue
        if ext in (".html", ".htm"):
            parser = InlineScripts()
            parser.feed(source)
            source = "\n".join(parser.scripts)
        for finding in determinism.lint(source):
            if finding["name"] in ENGINE_RULES:
                findings.append({"file": name, **finding})
    return findings


def measures_static_host(spec, finding):
    """0.8.150 names the composition root in its stationary-iframe sweep warning."""
    return (spec.get("form") == "canvas" and not spec.get("build", {}).get("builder")
            and finding.get("code") == "sweep_static" and finding.get("severity") == "warning"
            and finding.get("selector") == "[data-composition-id]" and finding.get("sourceFile") == "index.html")


def pixel_check(build):
    try:
        chrome = probe.chromes()[0]["path"]
        result = subprocess.run(
            ["node", str(Path(__file__).with_name("canvas_check.js")), chrome, str(build.resolve())],
            env={**os.environ, "NODE_PATH": probe.node_path()}, capture_output=True, text=True, timeout=900, check=True)
        report = json.loads(result.stdout)
    except (probe.ProbeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        message = getattr(exc, "stderr", None) or str(exc)
        if isinstance(message, bytes):
            message = message.decode(errors="replace")
        return {"passed": False, "error": message[-1000:]}
    return {"passed": not report["mismatches"] and report["changes"] > 0 and not report["frozen"], **report}
