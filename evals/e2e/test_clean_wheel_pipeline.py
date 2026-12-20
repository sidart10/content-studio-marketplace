"""Clean-wheel stranger end-to-end suite across all Wave 1 canonical engines.

Builds a fresh wheel from the exported marketplace `pyproject.toml`, installs it
into a disposable virtual environment, asserts the source checkout is never on
`sys.path`, and executes every Wave 1 canonical engine in an isolated temp
workspace (`CONTENT_STUDIO_WORKSPACE`) from an unrelated working directory.

Run directly from an exported marketplace root:
    python3 -m unittest evals/e2e/test_clean_wheel_pipeline.py -v
"""
from __future__ import annotations

import email.parser
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

DEMO_SCRIPT = """---
status: draft
---
# Local AI Stack Demo

## Hook
Start with the result before explaining the stack.

## Body
[B-roll: local terminal check]
Scripts, validation, and renders run locally; optional paid APIs use your own keys.
"""

DEMO_SCENES = {
    "total_s": 4.0,
    "scenes": [
        {"id": "hook", "form": "title-card", "job": "source", "start": 0.0, "end": 2.0},
        {"id": "body", "form": "callout", "job": "change", "start": 2.0, "end": 4.0},
    ],
}

DUMMY_MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + (b"0123456789ABCDEF" * 32)


def _node_major_version() -> int | None:
    node = shutil.which("node")
    if not node:
        return None
    proc = subprocess.run([node, "--version"], capture_output=True, text=True, check=False, timeout=10)
    match = re.search(r"v?(\d+)\.", (proc.stdout or proc.stderr or "").strip())
    return int(match.group(1)) if match else None


def _chrome_available() -> bool:
    for binary in ("google-chrome", "chromium", "chromium-browser"):
        if shutil.which(binary):
            return True
    mac_chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    return mac_chrome.is_file()


def _resolve_package_root(tmp_dir: Path) -> Path:
    env_root = os.environ.get("CONTENT_STUDIO_MARKETPLACE_ROOT")
    if env_root:
        cand = Path(env_root).expanduser().resolve()
        if (cand / "pyproject.toml").is_file() and (cand / "tools").is_dir():
            return cand
    default_root = Path(__file__).resolve().parents[2]
    if (default_root / "pyproject.toml").is_file() and (default_root / "tools").is_dir():
        return default_root
    raise unittest.SkipTest(
        "Set CONTENT_STUDIO_MARKETPLACE_ROOT to an exported marketplace root containing pyproject.toml and tools/."
    )


def _build_and_install_wheel(pkg_root: Path, tmp_dir: Path) -> tuple[Path, Path, Path, Path, str]:
    """Build a fresh wheel and install it into an isolated temp venv."""
    allow_network = os.environ.get("CS_EVAL_ALLOW_NETWORK") == "1"
    wheelhouse = (os.environ.get("CS_EVAL_WHEELHOUSE") or "").strip()
    dist_dir = tmp_dir / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    venv_dir = tmp_dir / "venv"
    venv_bin = venv_dir / ("Scripts" if os.name == "nt" else "bin")
    venv_python = venv_bin / ("python.exe" if os.name == "nt" else "python")
    cs_bin = venv_bin / ("cs.exe" if os.name == "nt" else "cs")
    install_mode = "online" if allow_network else ("wheelhouse" if wheelhouse else "offline-cache")

    build_env = os.environ.copy()
    build_env.pop("PYTHONPATH", None)

    uv = shutil.which("uv")
    if uv:
        build_cmd = [uv, "build", "--wheel", "--out-dir", str(dist_dir)]
        if not allow_network:
            build_cmd.append("--offline")
        build_cmd.append(str(pkg_root))
        build_proc = subprocess.run(build_cmd, env=build_env, capture_output=True, text=True, check=False, timeout=180)
        if build_proc.returncode != 0 and not allow_network:
            build_proc = subprocess.run(
                [uv, "build", "--wheel", "--offline", "--no-build-isolation", "--out-dir", str(dist_dir), str(pkg_root)],
                env=build_env,
                capture_output=True,
                text=True,
                check=False,
                timeout=180,
            )
        if build_proc.returncode != 0:
            raise AssertionError(
                f"uv build --wheel failed (code={build_proc.returncode}):\n{build_proc.stdout}\n{build_proc.stderr}"
            )
        wheels = sorted(dist_dir.glob("*.whl"))
        if not wheels:
            raise AssertionError(f"No .whl produced in {dist_dir}")
        wheel_path = wheels[-1]

        venv_cmd = [uv, "venv", "--python", sys.executable]
        if not allow_network:
            venv_cmd.append("--offline")
        venv_cmd.append(str(venv_dir))
        venv_proc = subprocess.run(venv_cmd, env=build_env, capture_output=True, text=True, check=False, timeout=60)
        if venv_proc.returncode != 0:
            raise AssertionError(f"uv venv failed:\n{venv_proc.stdout}\n{venv_proc.stderr}")

        install_cmd = [uv, "pip", "install", "--python", str(venv_python)]
        if not allow_network:
            install_cmd.append("--offline")
            if wheelhouse:
                install_cmd.extend(["--no-index", "--find-links", wheelhouse])
        install_cmd.append(str(wheel_path))
        install_proc = subprocess.run(install_cmd, env=build_env, capture_output=True, text=True, check=False, timeout=180)
        if install_proc.returncode != 0:
            raise AssertionError(
                f"uv pip install failed in isolated clean venv (mode={install_mode}, code={install_proc.returncode}):\n"
                f"{install_proc.stdout}\n{install_proc.stderr}"
            )
    else:
        venv_cmd = [sys.executable, "-m", "venv", str(venv_dir)]
        subprocess.run(venv_cmd, env=build_env, capture_output=True, text=True, check=True, timeout=60)
        wheel_cmd = [str(venv_python), "-m", "pip", "wheel", "--no-deps", "--wheel-dir", str(dist_dir)]
        if not allow_network:
            wheel_cmd.extend(["--no-build-isolation", "--no-index"])
            if wheelhouse:
                wheel_cmd.extend(["--find-links", wheelhouse])
        wheel_cmd.append(str(pkg_root))
        subprocess.run(wheel_cmd, env=build_env, capture_output=True, text=True, check=True, timeout=180)
        wheel_path = sorted(dist_dir.glob("*.whl"))[-1]
        install_cmd = [str(venv_python), "-m", "pip", "install"]
        if not allow_network:
            if not wheelhouse:
                raise AssertionError(
                    "pip fallback without uv requires CS_EVAL_WHEELHOUSE or CS_EVAL_ALLOW_NETWORK=1 "
                    "(no silent --no-deps/--system-site-packages fallback)"
                )
            install_cmd.extend(["--no-index", "--find-links", wheelhouse])
        install_cmd.append(str(wheel_path))
        subprocess.run(install_cmd, env=build_env, capture_output=True, text=True, check=True, timeout=180)

    if not cs_bin.is_file():
        raise AssertionError(f"Expected console script at {cs_bin} after wheel install")
    print(f"[e2e] wheel install mode: {install_mode} ({wheel_path.name})", file=sys.stderr)
    return venv_dir, venv_python, cs_bin, wheel_path, install_mode


def _find_runtime_gsap(real_home: Path) -> Path | None:
    """Locate a runtime-installed GSAP script from npm/hyperframes caches (never from a private checkout)."""
    npx_dir = real_home / ".npm" / "_npx"
    if npx_dir.is_dir():
        matches = sorted(npx_dir.glob("*/node_modules/hyperframes/**/gsap.min.js"))
        if matches:
            return matches[-1].resolve()
        matches = sorted(npx_dir.glob("*/node_modules/gsap/dist/gsap.min.js"))
        if matches:
            return matches[-1].resolve()
    return None


def _ffprobe_json(media_path: Path) -> dict:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height:format=duration",
            "-of",
            "json",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return json.loads(proc.stdout)


def _find_host_whisper_model(real_home: Path) -> Path | None:
    search_dirs = [
        real_home / ".local" / "share" / "whisper-cpp" / "models",
        real_home / ".cache" / "whisper-cpp" / "models",
        Path("/opt/homebrew/share/whisper-cpp"),
        Path("/usr/local/share/whisper-cpp"),
    ]
    env_model = (os.environ.get("WHISPER_MODEL") or "").strip()
    if env_model:
        cand = Path(env_model).expanduser()
        if cand.is_file():
            return cand.resolve()
        if cand.is_dir():
            search_dirs.insert(0, cand)
    for directory in search_dirs:
        if directory.is_dir():
            models = sorted(p for p in directory.glob("ggml-*.bin") if p.is_file())
            if models:
                return models[0].resolve()
    return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_ready(url: str, proc: subprocess.Popen[str], timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise AssertionError(f"Review server exited early (code={proc.returncode}):\n{out}\n{err}")
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except urllib.error.HTTPError:
            return
        except OSError as exc:
            last_err = exc
            time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for review server at {url}: {last_err}")


def _http_json(
    url: str,
    body: dict | None = None,
    *,
    headers: dict[str, str] | None = None,
    raw_body: bytes | None = None,
) -> tuple[int, dict]:
    req_headers: dict[str, str] = {}
    if raw_body is not None:
        data = raw_body
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    else:
        data = None
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=3.0) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


class CleanWheelPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="cs-clean-wheel-e2e-")
        cls.tmp_root = Path(cls._tmp.name).resolve()
        cls.real_home = Path.home().resolve()
        cls.pkg_root = _resolve_package_root(cls.tmp_root)
        cls.venv_dir, cls.venv_python, cls.cs_bin, cls.wheel_path, cls.install_mode = _build_and_install_wheel(
            cls.pkg_root, cls.tmp_root
        )

        cls.isolated_home = cls.tmp_root / "stranger-home"
        cls.isolated_home.mkdir()
        cls.xdg_config = cls.isolated_home / ".config"
        cls.xdg_config.mkdir()
        cls.workspace = cls.tmp_root / "stranger-workspace"
        cls.workspace.mkdir()
        cls.outside_cwd = cls.tmp_root / "unrelated-cwd"
        cls.outside_cwd.mkdir()
        cls.motion_output: Path | None = None

        venv_bin = cls.cs_bin.parent
        cls.clean_env: dict[str, str] = {
            "PATH": f"{venv_bin}{os.pathsep}{os.environ.get('PATH', os.defpath)}",
            "HOME": str(cls.isolated_home),
            "XDG_CONFIG_HOME": str(cls.xdg_config),
            "CONTENT_STUDIO_WORKSPACE": str(cls.workspace),
        }
        if os.name == "nt":
            for win_var in ("SYSTEMROOT", "COMSPEC", "TEMP", "TMP"):
                if os.environ.get(win_var):
                    cls.clean_env[win_var] = os.environ[win_var]
        assert "PYTHONPATH" not in cls.clean_env

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "_tmp"):
            cls._tmp.cleanup()

    def _run_cs(
        self,
        *args: str,
        cwd: Path | None = None,
        env_extra: dict[str, str] | None = None,
        timeout: int = 60,
    ) -> subprocess.CompletedProcess[str]:
        env = dict(self.clean_env)
        if env_extra:
            env.update(env_extra)
        env.pop("PYTHONPATH", None)
        return subprocess.run(
            [str(self.cs_bin), *args],
            cwd=cwd or self.outside_cwd,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )

    def _run_venv_python(
        self,
        code: str,
        *,
        cwd: Path | None = None,
        env_extra: dict[str, str] | None = None,
        timeout: int = 60,
    ) -> subprocess.CompletedProcess[str]:
        env = dict(self.clean_env)
        if env_extra:
            env.update(env_extra)
        env.pop("PYTHONPATH", None)
        return subprocess.run(
            [str(self.venv_python), "-c", code],
            cwd=cwd or self.outside_cwd,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )

    def _run_venv_module(
        self,
        module: str,
        *args: str,
        cwd: Path | None = None,
        env_extra: dict[str, str] | None = None,
        timeout: int = 90,
    ) -> subprocess.CompletedProcess[str]:
        env = dict(self.clean_env)
        if env_extra:
            env.update(env_extra)
        env.pop("PYTHONPATH", None)
        return subprocess.run(
            [str(self.venv_python), "-m", module, *args],
            cwd=cwd or self.outside_cwd,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )

    def test_01_isolation_setup_doctor_pipeline_graph_and_crate(self) -> None:
        # Prove installed wheel isolation: pkg_root and private source checkout never appear on sys.path.
        iso_proc = self._run_venv_python(
            "import json, sys, tools\n"
            "from pathlib import Path\n"
            "print(json.dumps({'sys_path': sys.path, 'tools_file': str(Path(tools.__file__).resolve())}))\n"
        )
        self.assertEqual(iso_proc.returncode, 0, iso_proc.stderr)
        iso = json.loads(iso_proc.stdout)
        self.assertIn(str(self.venv_dir), iso["tools_file"])
        bad_root = str(self.pkg_root)
        private_marker = "content-" + "agent"
        for entry in iso["sys_path"]:
            resolved = str(Path(entry).resolve()) if entry else str(self.outside_cwd)
            self.assertNotEqual(resolved, bad_root, f"pkg_root leaked onto sys.path: {iso['sys_path']}")
            self.assertNotIn(private_marker, resolved, f"private checkout leaked onto sys.path: {entry}")

        # `cs setup --non-interactive` on a separate fresh directory
        setup_ws = self.tmp_root / "setup-workspace"
        setup_ws.mkdir()
        setup_proc = self._run_cs(
            "--workspace",
            str(setup_ws),
            "setup",
            "--non-interactive",
            "--name",
            "Maya Lin",
            "--brand",
            "Nova Studio",
            "--timezone",
            "America/Los_Angeles",
            "--json",
            cwd=setup_ws,
            env_extra={"CONTENT_STUDIO_WORKSPACE": str(setup_ws)},
        )
        self.assertEqual(setup_proc.returncode, 0, f"cs setup failed:\n{setup_proc.stdout}\n{setup_proc.stderr}")
        self.assertTrue((setup_ws / "creator.json").is_file())

        # `cs init` in primary E2E workspace (pass --workspace explicitly before creator.json exists)
        init_proc = self._run_cs(
            "--workspace",
            str(self.workspace),
            "init",
            "--name",
            "Maya Lin",
            "--brand",
            "Nova Studio",
            "--timezone",
            "America/Los_Angeles",
        )
        self.assertEqual(init_proc.returncode, 0, f"cs init failed:\n{init_proc.stdout}\n{init_proc.stderr}")
        self.assertTrue((self.workspace / "creator.json").is_file())
        self.assertTrue(json.loads(init_proc.stdout)["config_valid"])

        # `cs doctor`
        doc_proc = self._run_cs("doctor", "--no-process-env", "--json")
        self.assertEqual(doc_proc.returncode, 0, doc_proc.stderr)
        doc = json.loads(doc_proc.stdout)
        self.assertTrue(doc["workspace"]["detected"])
        self.assertTrue(doc["workspace"]["config_valid"])

        # `cs project new`, `cs status`, `cs recall`, `cs reindex`
        proj_proc = self._run_cs(
            "project", "new", "local-ai-stack", "--format", "youtube-short", "--title", "Local AI Stack"
        )
        self.assertEqual(proj_proc.returncode, 0, proj_proc.stderr)
        proj_dir = Path(json.loads(proj_proc.stdout)["path"])
        self.assertTrue((proj_dir / "content-manifest.yaml").is_file())

        st_proc = self._run_cs("status", "--json")
        self.assertEqual(st_proc.returncode, 0, st_proc.stderr)
        self.assertTrue(
            any("local-ai-stack" in str(p.get("project_id", "")) for p in json.loads(st_proc.stdout).get("projects", []))
        )

        rec_proc = self._run_cs("recall", "Local AI Stack", "--json")
        self.assertEqual(rec_proc.returncode, 0, rec_proc.stderr)
        self.assertGreaterEqual(len(json.loads(rec_proc.stdout).get("matches", [])), 1)

        idx_proc = self._run_cs("reindex", "--json")
        self.assertEqual(idx_proc.returncode, 0, idx_proc.stderr)

        # `tools.pipeline.phase` & `tools.pipeline.validate_episode`
        phase_proc = self._run_venv_module("tools.pipeline.phase", "status", str(proj_dir))
        self.assertEqual(phase_proc.returncode, 0, f"phase status failed:\n{phase_proc.stdout}\n{phase_proc.stderr}")

        val_proc = self._run_venv_module("tools.pipeline.validate_episode", str(proj_dir), "--stage", "research")
        self.assertIn(val_proc.returncode, (0, 1), f"validate_episode crashed:\n{val_proc.stdout}\n{val_proc.stderr}")

        # `tools.workspace.graph`
        gst_proc = self._run_venv_module("tools.workspace.graph", "--self-test")
        self.assertEqual(gst_proc.returncode, 0, f"graph --self-test failed:\n{gst_proc.stdout}\n{gst_proc.stderr}")
        gb_proc = self._run_venv_module("tools.workspace.graph", "build")
        self.assertEqual(gb_proc.returncode, 0, f"graph build failed:\n{gb_proc.stdout}\n{gb_proc.stderr}")
        gs_proc = self._run_venv_module("tools.workspace.graph", "status")
        self.assertEqual(gs_proc.returncode, 0, f"graph status failed:\n{gs_proc.stdout}\n{gs_proc.stderr}")

        # `tools.assets.crate.app`
        crate_st = self._run_cs("crate", "--self-test")
        self.assertEqual(crate_st.returncode, 0, crate_st.stderr)
        self.assertTrue(json.loads(crate_st.stdout)["passed"])

        crate_data = self._run_cs("crate", "data")
        self.assertEqual(crate_data.returncode, 0, crate_data.stderr)
        for key in ("counts", "sound", "graphics", "looks"):
            self.assertIn(key, json.loads(crate_data.stdout))

        crate_ep = self._run_venv_python(
            "import json\n"
            "from pathlib import Path\n"
            "from tools.assets.crate import app\n"
            f"app.configure_workspace(Path({str(self.workspace)!r}))\n"
            "p = app.poster('item:missing/item')\n"
            "ad = app.artifact_data()\n"
            "print(json.dumps({'ok': True, 'poster': p, 'has_counts': 'counts' in ad, 'has_media_files': 'media_files' in ad}))\n"
        )
        self.assertEqual(crate_ep.returncode, 0, f"crate entry points failed:\n{crate_ep.stdout}\n{crate_ep.stderr}")
        self.assertTrue(json.loads(crate_ep.stdout)["ok"])

    def test_02_generation_menu_quote_require_live_test_false_and_spend_gate(self) -> None:
        # Neutral exported catalog sets require_live_test: false for fresh public workspaces
        cfg_proc = self._run_venv_python(
            "import json\n"
            "from tools.generation import registry\n"
            "cfg = registry.load_effective_config()\n"
            "print(json.dumps({'require_live_test': cfg.get('require_live_test'), 'model_count': len(cfg.get('models', {}))}))\n"
        )
        self.assertEqual(cfg_proc.returncode, 0, f"generation config failed:\n{cfg_proc.stdout}\n{cfg_proc.stderr}")
        cfg_data = json.loads(cfg_proc.stdout)
        self.assertFalse(cfg_data["require_live_test"], f"Expected require_live_test=False in clean export: {cfg_data}")
        self.assertGreaterEqual(cfg_data["model_count"], 10)

        for job in ("image", "video"):
            menu_proc = self._run_venv_module("tools.generation.generate", "menu", "--job", job)
            self.assertEqual(menu_proc.returncode, 0, f"generate menu {job} failed:\n{menu_proc.stdout}\n{menu_proc.stderr}")
            self.assertTrue(menu_proc.stdout.strip())

        for model_id in ("flux-3", "openai-gpt-image-1", "gemini-imagen-4"):
            q_proc = self._run_venv_module("tools.generation.generate", "quote", "--job", "image", "--model", model_id, "--n", "1")
            self.assertEqual(q_proc.returncode, 0, f"generate quote {model_id} failed:\n{q_proc.stdout}\n{q_proc.stderr}")
            self.assertGreater(float(json.loads(q_proc.stdout)["about_usd"]), 0.0)

        # Direct fal, OpenAI & Gemini adapters hit spend gate exit 3 (GateRefused) when key set and ledger empty
        out_png = self.workspace / "gated.png"
        for provider, key_name, extra_args in (
            ("fal", "FAL_KEY", ("--model", "flux-3")),
            ("openai", "OPENAI_API_KEY", ()),
            ("gemini", "GEMINI_API_KEY", ()),
        ):
            ref_proc = self._run_cs(
                "gen",
                "--json",
                "image",
                "Minimal desk",
                "-o",
                str(out_png),
                "--provider",
                provider,
                *extra_args,
                "--yes",
                env_extra={key_name: f"sentinel_{provider}_e2e_12345"},
            )
            self.assertEqual(ref_proc.returncode, 3, f"Expected exit 3 for {provider}:\n{ref_proc.stdout}\n{ref_proc.stderr}")
            ref_data = json.loads(ref_proc.stdout)
            if provider == "fal":
                self.assertEqual(ref_data.get("gate"), "refused", ref_data)
                self.assertFalse(ref_data.get("sent", True), ref_data)
            else:
                self.assertEqual(ref_data["error"], "spend_gate_refused")
            self.assertFalse(out_png.exists())

            miss_proc = self._run_cs(
                "gen",
                "--json",
                "--no-process-env",
                "image",
                "Minimal desk",
                "-o",
                str(out_png),
                "--provider",
                provider,
                *extra_args,
                "--yes",
            )
            self.assertEqual(miss_proc.returncode, 2, f"Expected exit 2 missing key for {provider}:\n{miss_proc.stdout}\n{miss_proc.stderr}")
            miss_data = json.loads(miss_proc.stdout)
            if provider == "fal":
                self.assertFalse(miss_data.get("sent", True), miss_data)
                self.assertIn("FAL_KEY", str(miss_data.get("refused", "")))
            else:
                self.assertEqual(miss_data["error"], "missing_credential")

    def test_03_writing_validators_and_real_post_renders(self) -> None:
        # Validators + text hygiene using bundled short-script fixtures inside the installed wheel
        vs_proc = self._run_venv_python(
            "import json, subprocess, sys\n"
            "from pathlib import Path\n"
            "import tools.writing.scripts.validate_short_script as vss\n"
            "fx = vss._fixtures_dir()\n"
            "p = subprocess.run([sys.executable, '-m', 'tools.writing.scripts.validate_short_script', "
            "'--packet', str(fx / 'pass.short-script.json'), '--script', str(fx / 'pass.script.md')], "
            "capture_output=True, text=True)\n"
            "bad = subprocess.run([sys.executable, '-m', 'tools.writing.scripts.validate_short_script', "
            "'--packet', str(fx / 'fail.short-script.json')], "
            "capture_output=True, text=True)\n"
            "print(json.dumps({'pass_rc': p.returncode, 'fail_rc': bad.returncode, 'pass_out': p.stdout[:200], 'err': p.stderr[:200]}))\n"
        )
        self.assertEqual(vs_proc.returncode, 0, f"validate_short_script failed:\n{vs_proc.stdout}\n{vs_proc.stderr}")
        vs_res = json.loads(vs_proc.stdout)
        self.assertEqual(vs_res["pass_rc"], 0, f"pass fixture failed: {vs_res}")
        self.assertNotEqual(vs_res["fail_rc"], 0, f"fail fixture unexpectedly passed: {vs_res}")

        # Split-mode script-lock approval MUST reject automated/agent approvers ("claude", "agent").
        lock_proc = self._run_venv_python(
            "import hashlib, json\n"
            "from tools.writing.scripts import validate_short_script as vss\n"
            "txt = '# Demo\\nHello.\\n'\n"
            "sha = hashlib.sha256(txt.encode('utf-8')).hexdigest()\n"
            "def run(approver):\n"
            "    r = vss.Report()\n"
            "    p = {'status': 'locked', 'approvals': {'script_lock': {'status': 'approved', 'approved_by': approver, 'script_sha256': sha}}}\n"
            "    vss.check_lock(p, txt, r)\n"
            "    return [e['code'] for e in r.failures]\n"
            "print(json.dumps({'claude': run('claude'), 'agent': run('agent'), 'creator': run('Maya Lin')}))\n"
        )
        self.assertEqual(lock_proc.returncode, 0, f"check_lock split-mode check failed:\n{lock_proc.stdout}\n{lock_proc.stderr}")
        lk = json.loads(lock_proc.stdout)
        self.assertIn("locked_without_sid_approval", lk["claude"], lk)
        self.assertIn("locked_without_sid_approval", lk["agent"], lk)
        self.assertEqual(lk["creator"], [], lk)

        vp_proc = self._run_venv_module("tools.writing.posts.validate_post", "--self-test")
        self.assertEqual(vp_proc.returncode, 0, f"validate_post failed:\n{vp_proc.stdout}\n{vp_proc.stderr}")

        ct_proc = self._run_cs("run", "tools.writing.clean_text", "--self-test")
        self.assertEqual(ct_proc.returncode, 0, ct_proc.stderr)
        self.assertTrue(json.loads(ct_proc.stdout)["passed"])

        draft_path = self.workspace / "draft-post.md"
        draft_path.write_text("Local tools let a creator test every script and render before paying for APIs.\n", encoding="utf-8")
        chk_proc = self._run_cs("run", "tools.writing.check_text", str(draft_path), "--json")
        self.assertEqual(chk_proc.returncode, 0, chk_proc.stderr)
        chk = json.loads(chk_proc.stdout)
        self.assertIn("human_score", chk)
        self.assertIn("verdict", chk)

    def test_03b_real_post_renders(self) -> None:
        # Real PNG renders via Chrome (render_explainer, render_story, quadrant_build).
        # Pass host HOME on macOS because headless Chrome stalls on Keychain/Crashpad under a bogus HOME.
        if not _chrome_available():
            self.skipTest("Chrome/Chromium is required for real post PNG renders")
        chrome_env = {"HOME": str(self.real_home)} if sys.platform == "darwin" else None
        qb_st = self._run_venv_module("tools.writing.posts.quadrant_build", "--self-test", env_extra=chrome_env, timeout=60)
        self.assertEqual(qb_st.returncode, 0, f"quadrant_build --self-test failed:\n{qb_st.stdout}\n{qb_st.stderr}")

        render_dir = self.workspace / "post-renders"
        render_dir.mkdir(exist_ok=True)
        explainer_spec = render_dir / "explainer.json"
        explainer_spec.write_text(
            json.dumps(
                {
                    "kick": "Local Benchmark",
                    "title": "Latency Comparison",
                    "byline": "Maya Lin",
                    "handle": "@mayalin",
                    "modules": [
                        {
                            "type": "stat",
                            "value": "2.4x",
                            "line": "Faster local builds",
                            "source": "Synthetic E2E fixture",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        re_out = render_dir / "explainer-out"
        re_proc = self._run_venv_module(
            "tools.writing.posts.render_explainer", str(explainer_spec), "--out", str(re_out), "--as", "onepager",
            env_extra=chrome_env,
            timeout=60,
        )
        self.assertEqual(re_proc.returncode, 0, f"render_explainer real render failed:\n{re_proc.stdout}\n{re_proc.stderr}")
        re_pngs = sorted(re_out.rglob("*.png"))
        self.assertGreaterEqual(len(re_pngs), 1, f"No explainer PNG emitted in {re_out}")
        self.assertTrue(re_pngs[0].read_bytes().startswith(PNG_MAGIC))

        story_spec = render_dir / "story.json"
        story_spec.write_text(
            json.dumps(
                {
                    "kick": "Archive Story",
                    "byline": "Maya Lin",
                    "slides": [
                        {"kind": "text", "title": "First [[local]] render", "text": "Synthetic E2E story slide."},
                        {"kind": "close", "line": "Keep it verifiable."},
                    ],
                    "credits": ["Synthetic E2E fixture"],
                }
            ),
            encoding="utf-8",
        )
        rs_out = render_dir / "story-out"
        rs_proc = self._run_venv_module(
            "tools.writing.posts.render_story", str(story_spec), "--out", str(rs_out),
            env_extra=chrome_env,
            timeout=60,
        )
        self.assertEqual(rs_proc.returncode, 0, f"render_story real render failed:\n{rs_proc.stdout}\n{rs_proc.stderr}")
        rs_pngs = sorted(rs_out.rglob("*.png"))
        self.assertGreaterEqual(len(rs_pngs), 2, f"Expected 2 story slide PNGs in {rs_out}")
        self.assertTrue(rs_pngs[0].read_bytes().startswith(PNG_MAGIC))

        # Real quadrant_build render (topic.json + items.csv) — assert rendered PNG exists with PNG magic
        q_dir = render_dir / "quadrant-topic"
        q_dir.mkdir(exist_ok=True)
        (q_dir / "topic.json").write_text(
            json.dumps(
                {
                    "title": "Tool\nMatrix",
                    "dek": "{n} synthetic tools",
                    "x": {"low": "← slower", "high": "faster →"},
                    "y": {"low": "↓ less control", "high": "more control ↑"},
                    "sources": ["Synthetic E2E fixture"],
                }
            ),
            encoding="utf-8",
        )
        csv_lines = ["label,icon,x_value,y_value,x_source,y_source"]
        for idx in range(28):
            csv_lines.append(f"Tool {idx},{chr(0x1F400 + idx)},{idx * 3 + 1},{(idx * 7) % 50 + 1},test,test")
        (q_dir / "items.csv").write_text("\n".join(csv_lines) + "\n", encoding="utf-8")
        qb_proc = self._run_venv_module(
            "tools.writing.posts.quadrant_build", str(q_dir), "--render",
            env_extra=chrome_env,
            timeout=60,
        )
        self.assertEqual(qb_proc.returncode, 0, f"quadrant_build --render failed:\n{qb_proc.stdout}\n{qb_proc.stderr}")
        q_pngs = sorted((q_dir / "renders").rglob("*.png"))
        self.assertGreaterEqual(len(q_pngs), 1, f"No quadrant_build PNG emitted under {q_dir / 'renders'}")
        self.assertTrue(q_pngs[0].read_bytes().startswith(PNG_MAGIC))

    def test_04_motion_mmg_gsap_runtime_hyperframes_and_editing_imports(self) -> None:
        # Real mmg CLI + deterministic lint + canvas builder checks (independent of private brand/rejected.md fixtures)
        mmg_rt = self._run_venv_module("tools.motion.mmg", "route", "a kinetic number counting from 0 to 100")
        self.assertEqual(mmg_rt.returncode, 0, f"mmg route failed:\n{mmg_rt.stdout}\n{mmg_rt.stderr}")
        mmg_chk = self._run_venv_python(
            "import json\n"
            "from tools.motion import mmg\n"
            "bad = mmg.det_lint('<script>Math.random()</script>')\n"
            "clean = mmg.det_lint('<script>tl.to(\"#x\", {x: 10, duration: 1});</script>')\n"
            "fn, why = mmg.builder_for('canvas', 'page')\n"
            "print(json.dumps({'bad_hits': len(bad), 'clean_hits': len(clean), 'canvas_callable': callable(fn), 'why': why}))\n"
        )
        self.assertEqual(mmg_chk.returncode, 0, f"mmg lint/builder check failed:\n{mmg_chk.stdout}\n{mmg_chk.stderr}")
        mc = json.loads(mmg_chk.stdout)
        self.assertGreaterEqual(mc["bad_hits"], 1)
        self.assertEqual(mc["clean_hits"], 0)
        self.assertTrue(mc["canvas_callable"], mc["why"])

        # Review Focus #4: unconditionally verify missing-GSAP RuntimeError with stripped PATH and isolated HOME
        stripped_env = {
            "PATH": str(self.cs_bin.parent),
            "HOME": str(self.isolated_home),
            "XDG_CONFIG_HOME": str(self.xdg_config),
            "CONTENT_STUDIO_WORKSPACE": str(self.workspace),
        }
        miss_proc = subprocess.run(
            [
                str(self.venv_python),
                "-c",
                (
                    "import json, os\n"
                    "from pathlib import Path\n"
                    "from tools.motion.runtime.gsap_resolver import resolve_gsap_script\n"
                    "os.environ.pop('CONTENT_STUDIO_GSAP_JS', None)\n"
                    "err = None\n"
                    "try:\n"
                    "    resolve_gsap_script(search_roots=[Path.cwd()], allow_legacy_vendor=False, allow_cdn=False)\n"
                    "except RuntimeError as exc:\n"
                    "    err = str(exc)\n"
                    "print(json.dumps({'err': err}))\n"
                ),
            ],
            cwd=self.outside_cwd,
            env=stripped_env,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        self.assertEqual(miss_proc.returncode, 0, f"missing-GSAP probe failed:\n{miss_proc.stdout}\n{miss_proc.stderr}")
        miss_err = json.loads(miss_proc.stdout)["err"]
        self.assertIsNotNone(miss_err, "Expected RuntimeError when GSAP and hyperframes are absent")
        self.assertIn("hyperframes", miss_err.lower())
        self.assertIn("gsap", miss_err.lower())

        # Positive env override check
        fake_gsap = self.tmp_root / "gsap-runtime.min.js"
        fake_gsap.write_text("window.gsap = { to: () => {} };\n", encoding="utf-8")
        gsap_env_proc = self._run_venv_python(
            "import json\n"
            "from pathlib import Path\n"
            "from tools.motion.runtime.gsap_resolver import resolve_gsap_script\n"
            "p, src = resolve_gsap_script(search_roots=[Path.cwd()], allow_legacy_vendor=False)\n"
            "print(json.dumps({'resolved': str(p), 'source': src}))\n",
            cwd=self.outside_cwd,
            env_extra={"CONTENT_STUDIO_GSAP_JS": str(fake_gsap)},
        )
        self.assertEqual(gsap_env_proc.returncode, 0, gsap_env_proc.stderr)
        g_ok = json.loads(gsap_env_proc.stdout)
        self.assertEqual(g_ok["source"], "env")
        self.assertEqual(Path(g_ok["resolved"]).resolve(), fake_gsap.resolve())

        # Execute real canonical functions in tools.editing.editorial and tools.editing.vertical
        ed_proc = self._run_venv_python(
            "import json\n"
            "from tools.editing.editorial import build_composition as bc, verify_short_render as vsr\n"
            "from tools.editing.vertical import build_short_edit_plan as bsep, qa_short_cut as qsc, short_edit_lib as sel\n"
            "col = bc.css_collisions()\n"
            "sar_good = vsr.sar_ok({'sample_aspect_ratio': '1:1'})\n"
            "score = vsr.score_sentence('local tools run fast', 'local tools run fast')\n"
            "nw = qsc.num_words(14)\n"
            "ls = qsc.line_score(['local', 'ai'], ['local', 'ai'])\n"
            "nm = sel.norm('Hello,')\n"
            "has_build = callable(bsep.build)\n"
            "print(json.dumps({'col_ok': isinstance(col, (list, dict)), 'sar_good': bool(sar_good), "
            "'score': float(score), 'nw': nw, 'ls': float(ls), 'nm': nm, 'has_build': has_build}))\n"
        )
        self.assertEqual(ed_proc.returncode, 0, f"editing execution failed:\n{ed_proc.stdout}\n{ed_proc.stderr}")
        ed = json.loads(ed_proc.stdout)
        self.assertTrue(ed["col_ok"])
        self.assertTrue(ed["sar_good"])
        self.assertGreater(ed["score"], 0.9)
        self.assertEqual(ed["nw"], "fourteen")
        self.assertGreater(ed["ls"], 0.9)
        self.assertEqual(ed["nm"], "hello")
        self.assertTrue(ed["has_build"])

        # Real GSAP-driven HyperFrames composition via tools.motion.runtime.project.make()
        node_major = _node_major_version()
        if node_major is None or node_major < 22 or not shutil.which("npx"):
            self.skipTest("Node.js 22+ and npx are required for real HyperFrames render")
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("ffmpeg and ffprobe are required to verify HyperFrames render")
        runtime_gsap = _find_runtime_gsap(self.real_home)
        if runtime_gsap is None:
            self.skipTest("Runtime-installed GSAP (via hyperframes or npm) is required for real GSAP HyperFrames render")

        scene_dir = self.workspace / "projects" / "local-ai-stack" / "assets" / "motion" / "eval-smoke"
        mk_scene = self._run_venv_python(
            "import json\n"
            "from pathlib import Path\n"
            "from tools.motion.runtime import project\n"
            f"d = Path({str(scene_dir)!r})\n"
            "body = '<div id=\"card\" style=\"position:absolute;left:60px;top:520px;width:600px;padding:40px 48px;"
            "border-radius:24px;background:#1e293b;border:3px solid #38bdf8;color:#f8fafc;font-family:Inter,sans-serif;"
            "font-size:52px;font-weight:700;text-align:center;\">Local AI Stack</div>'\n"
            "js = 'tl.fromTo(\"#card\", {opacity: 0, y: 48, scale: 0.95}, "
            "{opacity: 1, y: 0, scale: 1, duration: 1.4, ease: \"power2.out\"}, 0);'\n"
            "css = 'html,body,#stage{background:#0f172a;}'\n"
            "project.make(d, body, js, seconds=2.0, css=css, width=720, height=1280, fps=30)\n"
            "html = (d / 'index.html').read_text(encoding='utf-8')\n"
            "print(json.dumps({'gsap_copied': (d / 'assets' / 'gsap.min.js').is_file(), "
            "'has_timeline': 'window.__timelines' in html, 'no_bypass': 'data-no-timeline' not in html}))\n",
            env_extra={"CONTENT_STUDIO_GSAP_JS": str(runtime_gsap)},
        )
        self.assertEqual(mk_scene.returncode, 0, f"project.make failed:\n{mk_scene.stdout}\n{mk_scene.stderr}")
        ms = json.loads(mk_scene.stdout)
        self.assertTrue(ms["gsap_copied"], ms)
        self.assertTrue(ms["has_timeline"], ms)
        self.assertTrue(ms["no_bypass"], ms)

        hf_cache_src = self.real_home / ".cache" / "hyperframes"
        hf_cache_dst = self.isolated_home / ".cache" / "hyperframes"
        if hf_cache_src.is_dir() and not hf_cache_dst.exists():
            hf_cache_dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                hf_cache_dst.symlink_to(hf_cache_src)
            except OSError:
                pass
        tier1_extra = {"npm_config_cache": str(self.real_home / ".npm")} if (self.real_home / ".npm").is_dir() else {}

        out_mp4 = self.workspace / "projects" / "local-ai-stack" / "exports" / "review" / "motion-smoke.mp4"
        render_help = self._run_cs("motion", "render", "--help")
        render_args = ["motion", "render", str(scene_dir), "-o", str(out_mp4), "--fps", "30"]
        if "--quality" in render_help.stdout:
            render_args.extend(["--quality", "draft"])

        proc = self._run_cs(*render_args, env_extra=tier1_extra, timeout=180)
        self.assertEqual(proc.returncode, 0, f"cs motion render failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertTrue(json.loads(proc.stdout)["ok"])
        probe = _ffprobe_json(out_mp4)
        v_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "video"]
        self.assertEqual(v_streams[0].get("codec_name"), "h264")
        self.assertEqual((int(v_streams[0]["width"]), int(v_streams[0]["height"])), (720, 1280))
        type(self).motion_output = out_mp4

    def test_05_sound_bank_ffmpeg_lufs_short_and_whisper(self) -> None:
        sb_proc = self._run_venv_module("tools.audio.catalog.sound_bank", "list")
        self.assertEqual(sb_proc.returncode, 0, f"sound_bank list failed:\n{sb_proc.stdout}\n{sb_proc.stderr}")

        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("ffmpeg and ffprobe are required for audio/video pipeline")

        media_dir = self.workspace / "projects" / "local-ai-stack" / "edit" / "eval-media"
        media_dir.mkdir(parents=True, exist_ok=True)
        voice_wav = media_dir / "voice.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=3:sample_rate=48000",
                "-c:a", "pcm_s16le", str(voice_wav),
            ],
            check=True,
            timeout=30,
        )
        mixed_wav = media_dir / "mixed.wav"
        mix_proc = self._run_cs("media", "mix-audio", str(voice_wav), "-o", str(mixed_wav), "--target-lufs", "-14.0")
        self.assertEqual(mix_proc.returncode, 0, f"mix-audio failed:\n{mix_proc.stdout}\n{mix_proc.stderr}")
        probe_proc = self._run_cs("media", "probe", str(mixed_wav), "--lufs")
        self.assertEqual(probe_proc.returncode, 0, probe_proc.stderr)
        lufs = json.loads(probe_proc.stdout).get("integrated_lufs")
        self.assertIsNotNone(lufs)
        self.assertAlmostEqual(float(lufs), -14.0, delta=2.0)

        srt_path = media_dir / "captions.srt"
        cap_proc = self._run_cs("media", "caption", "Local tools let every creator ship faster.", "-o", str(srt_path), "--duration", "2.0")
        self.assertEqual(cap_proc.returncode, 0, cap_proc.stderr)

        source_video = self.motion_output
        if source_video is None or not source_video.is_file():
            source_video = media_dir / "fallback-video.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "testsrc=duration=2:size=720x1280:rate=30",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source_video),
                ],
                check=True,
                timeout=30,
            )

        short_mp4 = media_dir / "short-final.mp4"
        rs_proc = self._run_cs("media", "render-short", str(source_video), "-o", str(short_mp4), "--audio", str(mixed_wav), "--srt", str(srt_path))
        self.assertEqual(rs_proc.returncode, 0, f"render-short failed:\n{rs_proc.stdout}\n{rs_proc.stderr}")
        sp = _ffprobe_json(short_mp4)
        vs = [s for s in sp.get("streams", []) if s.get("codec_type") == "video"]
        as_ = [s for s in sp.get("streams", []) if s.get("codec_type") == "audio"]
        self.assertEqual((int(vs[0]["width"]), int(vs[0]["height"])), (1080, 1920))
        self.assertEqual(vs[0]["codec_name"], "h264")
        self.assertEqual(as_[0]["codec_name"], "aac")

        sheet_png = media_dir / "contact-sheet.png"
        cs_proc = self._run_cs("media", "contact-sheet", str(short_mp4), "-o", str(sheet_png))
        self.assertEqual(cs_proc.returncode, 0, cs_proc.stderr)
        self.assertTrue(sheet_png.read_bytes().startswith(PNG_MAGIC))

        if shutil.which("whisper-cli"):
            nonexistent = str(self.tmp_root / "nonexistent-ggml.bin")
            wh_miss = self._run_cs(
                "media", "transcribe", str(voice_wav), "-o", str(media_dir / "miss.srt"),
                "--model", nonexistent, env_extra={"WHISPER_MODEL": nonexistent},
            )
            self.assertNotEqual(wh_miss.returncode, 0)
            self.assertIn("missing_whisper_model", wh_miss.stdout + "\n" + wh_miss.stderr)

    def test_06_thumbnail_checks_native_and_simulated_non_darwin(self) -> None:
        thumb_png = self.workspace / "thumb-smoke.png"
        mk_proc = self._run_venv_python(
            "from PIL import Image, ImageDraw\n"
            f"im = Image.new('RGB', (1280, 720), (16, 24, 40))\n"
            "d = ImageDraw.Draw(im)\n"
            "d.rectangle((80, 120, 620, 420), fill=(255, 90, 31))\n"
            "d.text((120, 220), 'LOCAL AI', fill=(255, 255, 255))\n"
            f"im.save({str(thumb_png)!r})\n"
        )
        self.assertEqual(mk_proc.returncode, 0, mk_proc.stderr)

        # Native check (uses Apple Vision on macOS when [macos-vision] extra is installed; else structured skip)
        nat_proc = self._run_venv_python(
            "import json, sys\n"
            "from pathlib import Path\n"
            "from tools.thumbnails.checks import check_thumbnail\n"
            "from tools.shared import vision\n"
            f"res = check_thumbnail.check(Path({str(thumb_png)!r}))\n"
            "ocr = vision.ocr_text_boxes(Path(" + repr(str(thumb_png)) + "))\n"
            "print(json.dumps({'platform': sys.platform, 'vision_avail': vision.vision_available(), 'ocr_status': ocr.status, 'reason': ocr.reason, 'has_checks': isinstance(res, dict)}))\n"
        )
        self.assertEqual(nat_proc.returncode, 0, f"check_thumbnail native failed:\n{nat_proc.stdout}\n{nat_proc.stderr}")
        nat = json.loads(nat_proc.stdout)
        self.assertTrue(nat["has_checks"])
        if nat["vision_avail"]:
            self.assertEqual(nat["ocr_status"], "ok")
        else:
            self.assertEqual(nat["ocr_status"], "skipped_platform_unsupported")
            self.assertIn("macOS Apple Vision required", str(nat.get("reason") or ""))

        # Simulated non-macOS (Linux, Apple Vision/Quartz blocked) -> structured skipped_platform_unsupported
        sim_proc = self._run_venv_python(
            "import builtins, json, sys, zoneinfo\n"
            "from pathlib import Path\n"
            "from tools.shared import vision\n"
            "from tools.thumbnails.checks import check_thumbnail\n"
            "sys.platform = 'linux'\n"
            "_orig_import = builtins.__import__\n"
            "def _block(name, *a, **kw):\n"
            "    if name.split('.')[0] in {'Vision', 'Quartz', 'Foundation', 'AppKit', 'objc'}:\n"
            "        raise ModuleNotFoundError(name)\n"
            "    return _orig_import(name, *a, **kw)\n"
            "builtins.__import__ = _block\n"
            f"ocr = vision.ocr_text_boxes(Path({str(thumb_png)!r}))\n"
            f"faces = vision.detect_faces(Path({str(thumb_png)!r}))\n"
            f"res = check_thumbnail.check(Path({str(thumb_png)!r}))\n"
            "print(json.dumps({'ocr': ocr.status, 'faces': faces.status, 'reason': ocr.reason, 'check_ok': isinstance(res, dict)}))\n"
        )
        self.assertEqual(sim_proc.returncode, 0, f"non-darwin simulation failed:\n{sim_proc.stdout}\n{sim_proc.stderr}")
        sim = json.loads(sim_proc.stdout)
        self.assertEqual(sim["ocr"], "skipped_platform_unsupported")
        self.assertEqual(sim["faces"], "skipped_platform_unsupported")
        self.assertTrue(sim["check_ok"])

    def test_07_posting_dry_run_same_video_releases_and_calendar(self) -> None:
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg is required for check_same_video E2E verification")
        vid_a = self.workspace / "vid-a.mp4"
        vid_b = self.workspace / "vid-b.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=320x240:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(vid_a)],
            check=True,
            timeout=30,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(vid_b)],
            check=True,
            timeout=30,
        )
        sv_proc = self._run_venv_python(
            "import json\n"
            "from pathlib import Path\n"
            "from tools.posting.shared.transport import check_same_video\n"
            f"check_same_video(Path({str(vid_a)!r}), Path({str(vid_a)!r}))\n"
            "mismatch = False\n"
            "try:\n"
            f"    check_same_video(Path({str(vid_a)!r}), Path({str(vid_b)!r}))\n"
            "except Exception:\n"
            "    mismatch = True\n"
            "print(json.dumps({'same_ok': True, 'mismatch_rejected': mismatch}))\n"
        )
        self.assertEqual(sv_proc.returncode, 0, f"check_same_video failed:\n{sv_proc.stdout}\n{sv_proc.stderr}")
        self.assertTrue(json.loads(sv_proc.stdout)["mismatch_rejected"])

        pub_proc = self._run_cs("publish", "youtube", str(vid_a), "--title", "Local AI Stack")
        self.assertEqual(pub_proc.returncode, 0, pub_proc.stderr)
        pub = json.loads(pub_proc.stdout)
        self.assertTrue(pub["dry_run"])
        self.assertEqual(pub["flag_to_execute"], "--confirm-publish")

        # releases.yaml ledger write/read
        rel_proc = self._run_venv_python(
            "import json\n"
            "from pathlib import Path\n"
            "from tools.posting.shared.context import open_direct_context, record_release, load_releases\n"
            f"ctx = open_direct_context(Path({str(self.workspace)!r}), backend_name='env', allow_process_env=False)\n"
            "record_release(ctx, platform='youtube', remote_id='yt_e2e_001', title='E2E Test', visibility='unlisted')\n"
            "rows = load_releases(ctx)\n"
            "print(json.dumps({'count': len(rows), 'id': rows[0]['remote_id'], 'has_yaml': (Path(" + repr(str(self.workspace)) + ") / 'releases.yaml').is_file()}))\n"
        )
        self.assertEqual(rel_proc.returncode, 0, f"releases ledger failed:\n{rel_proc.stdout}\n{rel_proc.stderr}")
        rel_info = json.loads(rel_proc.stdout)
        self.assertEqual(rel_info["count"], 1)
        self.assertTrue(rel_info["has_yaml"])

        # content_calendar & month_plan
        cc_sync = self._run_venv_module("tools.planning.calendar.content_calendar", "sync")
        self.assertEqual(cc_sync.returncode, 0, f"content_calendar sync failed:\n{cc_sync.stdout}\n{cc_sync.stderr}")
        cc_st = self._run_venv_module("tools.planning.calendar.content_calendar", "status")
        self.assertEqual(cc_st.returncode, 0, f"content_calendar status failed:\n{cc_st.stdout}\n{cc_st.stderr}")
        mp_brief = self._run_venv_module("tools.planning.calendar.month_plan", "brief", "--month", "2026-12")
        self.assertEqual(mp_brief.returncode, 0, f"month_plan brief failed:\n{mp_brief.stdout}\n{mp_brief.stderr}")

    def test_08_review_http_servers_csrf_and_containment(self) -> None:
        cases = [
            ("tools.review.scripts.script_review", "review-script"),
            ("tools.review.cuts.cut_player", "review-cut"),
            ("tools.review.cuts.beat_review", "review-beat"),
        ]
        for mod, slug in cases:
            with self.subTest(module=mod):
                proj = self.workspace / "projects" / slug
                (proj / "exports" / "review").mkdir(parents=True, exist_ok=True)
                (proj / "assets" / "motion" / "short").mkdir(parents=True, exist_ok=True)
                (proj / "script.md").write_text(DEMO_SCRIPT, encoding="utf-8")
                (proj / "exports" / "review" / "demo-v01.mp4").write_bytes(DUMMY_MP4)
                (proj / "assets" / "motion" / "short" / "scenes.json").write_text(json.dumps(DEMO_SCENES, indent=2) + "\n", encoding="utf-8")
                extra = ["serve", str(proj)] if "script_review" in mod else ["serve", str(proj), "v01"]
                port = _free_port()
                env = dict(self.clean_env)
                env.pop("PYTHONPATH", None)
                proc = subprocess.Popen(
                    [str(self.venv_python), "-m", mod, *extra, "--port", str(port)],
                    cwd=self.outside_cwd,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                def _stop(p=proc):
                    if p.poll() is None:
                        p.terminate()
                        p.wait(timeout=5)
                    for fh in (p.stdout, p.stderr):
                        if fh is not None:
                            fh.close()
                self.addCleanup(_stop)
                base = urllib.parse.urlunsplit(("http", f"127.0.0.1:{port}", "", "", ""))
                _wait_ready(f"{base}/", proc)

                with urllib.request.urlopen(f"{base}/", timeout=3.0) as resp:
                    self.assertEqual(resp.status, 200)
                    html = resp.read().decode("utf-8")
                m = re.search(r'<meta\s+name="review-token"\s+content="([^"]+)"', html)
                self.assertIsNotNone(m, f"Missing review-token meta in {mod}")
                token = m.group(1)

                code, data = _http_json(f"{base}/data")
                self.assertEqual(code, 200)
                if "script_review" in mod:
                    valid_note = {"beat": data["sections"][0]["id"], "quote": "Start", "said": "Tighten", "kind": "wording", "script_sha256": data["script_sha256"]}
                elif "cut_player" in mod:
                    valid_note = {"t": 1.0, "said": "Trim", "kind": "speech", "render_stamp": data["render_stamp"]}
                else:
                    valid_note = {"t": 1.0, "said": "Scale", "kind": "graphics", "beat": "hook", "render_stamp": data["render_stamp"]}

                # Missing token -> 403
                with self.assertRaises(urllib.error.HTTPError) as ctx_tok:
                    _http_json(f"{base}/note", valid_note)
                self.assertEqual(ctx_tok.exception.code, 403)
                ctx_tok.exception.close()

                # Foreign Origin -> 403
                with self.assertRaises(urllib.error.HTTPError) as ctx_orig:
                    _http_json(f"{base}/note", valid_note, headers={"X-Review-Token": token, "Origin": "https://evil.invalid"})
                self.assertEqual(ctx_orig.exception.code, 403)
                ctx_orig.exception.close()

                # Non-JSON -> 415
                with self.assertRaises(urllib.error.HTTPError) as ctx_ct:
                    _http_json(f"{base}/note", raw_body=json.dumps(valid_note).encode("utf-8"), headers={"X-Review-Token": token, "Content-Type": "text/plain"})
                self.assertEqual(ctx_ct.exception.code, 415)
                ctx_ct.exception.close()

                # Path traversal containment
                with self.assertRaises(urllib.error.HTTPError) as ctx_trav:
                    urllib.request.urlopen(f"{base}/../../etc/passwd", timeout=3.0)
                self.assertIn(ctx_trav.exception.code, (400, 403, 404))
                ctx_trav.exception.close()

                # Valid note -> 200
                code_ok, saved = _http_json(f"{base}/note", valid_note, headers={"X-Review-Token": token})
                self.assertEqual(code_ok, 200)
                self.assertEqual(saved["id"], "N001")

                # Video range on cut_player and beat_review
                if "script_review" not in mod:
                    req = urllib.request.Request(f"{base}/video", headers={"Range": "bytes=0-31"})
                    with urllib.request.urlopen(req, timeout=3.0) as vresp:
                        self.assertEqual(vresp.status, 206)
                        self.assertEqual(vresp.read(), DUMMY_MP4[:32])

                proc.terminate()
                proc.wait(timeout=5)

    def test_09_wheel_metadata_declares_imported_deps(self) -> None:
        # Inspect built wheel METADATA (Requires-Dist) and verify every third-party top-level package
        # imported across Wave 1 E2E entry points is declared (core deps required; never silently masked).
        with zipfile.ZipFile(self.wheel_path) as zf:
            meta_name = next(n for n in zf.namelist() if n.endswith(".dist-info/METADATA"))
            raw_meta = zf.read(meta_name).decode("utf-8")
        msg = email.parser.Parser().parsestr(raw_meta)
        core_dists: set[str] = set()
        opt_dists: set[str] = set()
        for req in msg.get_all("Requires-Dist") or []:
            m = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)", req)
            if not m:
                continue
            norm = re.sub(r"[-_.]+", "-", m.group(1)).lower()
            if re.search(r";.*\bextra\s*==", req):
                opt_dists.add(norm)
            else:
                core_dists.add(norm)
        opt_dists -= core_dists
        # Confirm Darwin-only optional extras stay classified as optional, never core.
        for extra_dist in ("pyobjc-core", "pyobjc-framework-vision"):
            self.assertNotIn(extra_dist, core_dists, f"{extra_dist} misclassified as core dependency: {core_dists}")
            self.assertIn(extra_dist, opt_dists, f"{extra_dist} missing from optional dependencies: {opt_dists}")

        audit_proc = self._run_venv_python(
            "import importlib, importlib.metadata, json, sys\n"
            "before = set(sys.modules)\n"
            "mods = [\n"
            "    'tools.workspace.cs_cli', 'tools.workspace.graph', 'tools.pipeline.phase',\n"
            "    'tools.pipeline.validate_episode', 'tools.generation.generate', 'tools.generation.registry',\n"
            "    'tools.writing.scripts.validate_short_script', 'tools.writing.posts.validate_post',\n"
            "    'tools.writing.posts.render_explainer', 'tools.writing.posts.render_story',\n"
            "    'tools.writing.posts.quadrant_build', 'tools.motion.mmg', 'tools.motion.runtime.project',\n"
            "    'tools.editing.editorial.build_composition', 'tools.editing.editorial.verify_short_render',\n"
            "    'tools.editing.vertical.build_short_edit_plan', 'tools.editing.vertical.qa_short_cut',\n"
            "    'tools.audio.catalog.sound_bank', 'tools.thumbnails.checks.check_thumbnail',\n"
            "    'tools.posting.shared.context', 'tools.posting.shared.transport',\n"
            "    'tools.planning.calendar.content_calendar', 'tools.planning.calendar.month_plan',\n"
            "    'tools.assets.crate.app', 'tools.review.scripts.script_review',\n"
            "    'tools.review.cuts.cut_player', 'tools.review.cuts.beat_review',\n"
            "]\n"
            "for m in mods:\n"
            "    importlib.import_module(m)\n"
            "pkg_map = importlib.metadata.packages_distributions()\n"
            "allowed = set()\n"
            "seen_dists = set()\n"
            "def expand(dist_name):\n"
            "    norm = dist_name.lower().replace('_', '-').replace('.', '-')\n"
            "    if norm in seen_dists:\n"
            "        return\n"
            "    seen_dists.add(norm)\n"
            "    allowed.add(norm)\n"
            "    try:\n"
            "        reqs = importlib.metadata.distribution(dist_name).requires or []\n"
            "    except importlib.metadata.PackageNotFoundError:\n"
            "        return\n"
            "    import re\n"
            "    for r in reqs:\n"
            "        if re.search(r';.*\\bextra\\s*==', r):\n"
            "            continue\n"
            "        m = re.match(r'^\\s*([A-Za-z0-9][A-Za-z0-9._-]*)', r)\n"
            "        if m:\n"
            "            expand(m.group(1))\n"
            "for r in (importlib.metadata.distribution('content-studio').requires or []):\n"
            "    import re\n"
            "    if re.search(r';.*\\bextra\\s*==', r):\n"
            "        continue\n"
            "    m = re.match(r'^\\s*([A-Za-z0-9][A-Za-z0-9._-]*)', r)\n"
            "    if m:\n"
            "        expand(m.group(1))\n"
            "third = set()\n"
            "for name in sys.modules:\n"
            "    top = name.split('.', 1)[0]\n"
            "    if top in sys.stdlib_module_names or top in {'tools', '__main__', '__future__', 'cython_runtime'} or top.startswith('_'):\n"
            "        continue\n"
            "    if name in before:\n"
            "        continue\n"
            "    dists = pkg_map.get(top) or [top]\n"
            "    third.add((top, tuple(sorted(dists))))\n"
            "print(json.dumps({'third_party': sorted([t, list(ds)] for t, ds in third), 'allowed_closure': sorted(allowed)}))\n"
        )
        self.assertEqual(audit_proc.returncode, 0, f"dep audit failed:\n{audit_proc.stdout}\n{audit_proc.stderr}")
        audit = json.loads(audit_proc.stdout)
        third = audit["third_party"]
        # Strictly require every imported third-party dist to sit in the unconditional CORE closure
        # (never union opt_dists, so an unguarded import of an optional extra fails loudly).
        core_closure = set(audit["allowed_closure"]) | core_dists
        missing: list[str] = []
        for top, dists in third:
            normed = {re.sub(r"[-_.]+", "-", d).lower() for d in dists}
            if normed & core_closure:
                continue
            missing.append(f"{top} -> {sorted(normed)}")
        self.assertEqual(
            missing,
            [],
            f"Third-party packages imported by core E2E modules (install_mode={self.install_mode}) missing from "
            f"wheel CORE Requires-Dist closure: {missing}\ncore={sorted(core_dists)}\nopt={sorted(opt_dists)}",
        )


if __name__ == "__main__":
    unittest.main()
