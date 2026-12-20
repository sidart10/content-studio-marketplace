"""Standalone safety-gate and local review/Crate HTTP contract tests.

Runnable directly from an exported Content Studio marketplace root (or via an
installed `content-studio` wheel) with zero private data or network calls:
    python3 -m unittest evals/contracts/test_safety_and_review.py -v
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest.mock import patch


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


def _resolve_import_root() -> Path | None:
    """Locate a directory containing `tools/workspace/cs_cli.py` when `tools` is not yet installed."""
    if _has_module("tools.workspace.cs_cli"):
        return None
    env_root = os.environ.get("CONTENT_STUDIO_MARKETPLACE_ROOT")
    candidates: list[Path] = []
    if env_root:
        candidates.append(Path(env_root).expanduser().resolve())
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidates.append(parent)
    for cand in candidates:
        if (cand / "tools" / "workspace" / "cs_cli.py").is_file():
            return cand
    return None


_EXTRA_IMPORT_ROOT = _resolve_import_root()
if _EXTRA_IMPORT_ROOT is not None and str(_EXTRA_IMPORT_ROOT) not in sys.path:
    sys.path.insert(0, str(_EXTRA_IMPORT_ROOT))

import tools.workspace.cs_cli as _cs_cli_mod  # noqa: E402
from tools.workspace.creator.credentials import EnvBackend  # noqa: E402
from tools.workspace.cs_cli import main as cs_main  # noqa: E402
from tools.posting.shared.context import load_releases, open_direct_context, record_release  # noqa: E402


def _checkout_pythonpath() -> str | None:
    """Return the repo/marketplace root for child subprocesses when running from a source tree."""
    if _EXTRA_IMPORT_ROOT is not None:
        return str(_EXTRA_IMPORT_ROOT)
    mod_path = Path(_cs_cli_mod.__file__).resolve()
    if "site-packages" in mod_path.parts or "dist-packages" in mod_path.parts:
        return None
    return str(mod_path.parents[2])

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
    "total_s": 6.0,
    "scenes": [
        {"id": "hook", "form": "title-card", "job": "source", "start": 0.0, "end": 3.0},
        {"id": "body", "form": "callout", "job": "change", "start": 3.0, "end": 6.0},
    ],
}

DUMMY_MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + (b"0123456789ABCDEF" * 32)
DUMMY_WAV = b"RIFF$\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"


def _loopback_url(port: int, path: str = "/", query: str = "") -> str:
    return urllib.parse.urlunsplit(("http", f"127.0.0.1:{port}", path, query, ""))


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
            raise AssertionError(
                f"Review server exited early (code={proc.returncode}):\nSTDOUT:\n{out}\nSTDERR:\n{err}"
            )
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


def _extract_review_token(html_text: str) -> str:
    match = re.search(r'<meta\s+name="review-token"\s+content="([^"]+)"', html_text)
    if not match:
        raise AssertionError('Expected <meta name="review-token" content="..."> in GET / HTML')
    return match.group(1)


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
    req = urllib.request.Request(
        url,
        data=data,
        headers=req_headers,
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=3.0) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _subprocess_env(workspace: Path, home_dir: Path) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(home_dir),
        "XDG_CONFIG_HOME": str(home_dir / ".config"),
        "CONTENT_STUDIO_WORKSPACE": str(workspace),
    }
    py_root = _checkout_pythonpath()
    if py_root is not None:
        env["PYTHONPATH"] = py_root
    elif os.environ.get("PYTHONPATH"):
        env["PYTHONPATH"] = os.environ["PYTHONPATH"]
    return env


class SafetyGateContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="cs-safety-contracts-")
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.ws = self.base / "creator-workspace"
        self.ws.mkdir()
        self.home = self.base / "isolated-home"
        self.home.mkdir()

        code, out, err = self._run_cs(
            "init",
            "--name",
            "Maya Lin",
            "--brand",
            "Nova Studio",
            "--timezone",
            "America/Los_Angeles",
        )
        self.assertEqual(code, 0, f"init failed: {err}\n{out}")

        self.video = self.ws / "sample.mp4"
        self.video.write_bytes(DUMMY_MP4)
        self.audio = self.ws / "sample.wav"
        self.audio.write_bytes(DUMMY_WAV)

    def _run_cs(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cs_main(["--workspace", str(self.ws), *args])
        return code, out.getvalue(), err.getvalue()

    def test_publish_commands_default_to_dry_run_and_never_hit_network(self) -> None:
        cases = [
            ("youtube", ["publish", "youtube", str(self.video), "--title", "Local AI Stack"]),
            (
                "instagram",
                [
                    "publish",
                    "instagram",
                    "--media-url",
                    "https://cdn.example.invalid/demo.mp4",
                    "--caption",
                    "Local AI stack preview.",
                ],
            ),
            ("linkedin", ["publish", "linkedin", "Local tools keep creator workflows portable."]),
            ("x", ["publish", "x", "Local tools keep creator workflows portable."]),
            ("tiktok", ["publish", "tiktok", str(self.video)]),
        ]
        with patch.object(
            urllib.request,
            "urlopen",
            side_effect=AssertionError("Unexpected outbound HTTP publish request during dry-run"),
        ) as mock_open:
            for platform, argv in cases:
                with self.subTest(platform=platform):
                    code, out, err = self._run_cs(*argv)
                    self.assertEqual(code, 0, f"{platform} dry-run failed: {err}\n{out}")
                    payload = json.loads(out)
                    self.assertTrue(payload["ok"])
                    self.assertTrue(payload["dry_run"])
                    self.assertTrue(payload["approval_required"])
                    self.assertEqual(payload["flag_to_execute"], "--confirm-publish")
                    self.assertEqual(payload["platform"], platform)
            mock_open.assert_not_called()

    def test_paid_ai_commands_default_to_dry_run_and_never_hit_network(self) -> None:
        out_mp3 = self.ws / "out.mp3"
        out_png = self.ws / "out.png"
        out_mp4 = self.ws / "presenter.mp4"
        out_srt = self.ws / "transcript.srt"

        cases = [
            ("voice speak", ["voice", "speak", "Hello from local studio.", "-o", str(out_mp3)]),
            ("gen image", ["gen", "image", "Minimal desk setup illustration", "-o", str(out_png)]),
            ("presenter render", ["presenter", "render", "Welcome back to the channel.", "-o", str(out_mp4)]),
            ("transcribe", ["transcribe", str(self.audio), "-o", str(out_srt)]),
            ("study video", ["study", "video", str(self.video)]),
        ]
        with patch.object(
            urllib.request,
            "urlopen",
            side_effect=AssertionError("Unexpected outbound billed API request during dry-run"),
        ) as mock_open:
            for label, argv in cases:
                with self.subTest(command=label):
                    code, out, err = self._run_cs(*argv)
                    self.assertEqual(code, 0, f"{label} dry-run failed: {err}\n{out}")
                    payload = json.loads(out)
                    self.assertTrue(payload["ok"])
                    self.assertTrue(payload["dry_run"])
                    self.assertTrue(payload["approval_required"])
                    self.assertEqual(payload["flag_to_execute"], "--yes")
            mock_open.assert_not_called()

    def test_secret_redaction_and_dotenv_permissions(self) -> None:
        dummy_secrets = {
            "OPENAI_API_KEY": "sentinel_openai_token_918273",
            "ELEVENLABS_API_KEY": "sentinel_eleven_token_827364",
            "YOUTUBE_CLIENT_SECRET": "sentinel_yt_secret_736455",
            "STUDIO_ACCESS_CLIENT_SECRET": "sentinel_studio_secret_645546",
            "IGDM_AGENT_API_TOKEN": "sentinel_igdm_token_554637",
        }
        backend = EnvBackend(self.ws, allow_process_env=False)
        for key, value in dummy_secrets.items():
            backend.set(key, value)

        env_file = self.ws / ".env"
        self.assertTrue(env_file.is_file())
        if os.name == "posix":
            mode = stat.S_IMODE(env_file.stat().st_mode)
            self.assertEqual(mode, 0o600, f"Expected .env permissions 0600, got {oct(mode)}")

        commands = [
            ["doctor", "--no-process-env", "--json"],
            ["doctor", "--no-process-env"],
            ["keys", "--no-process-env", "list", "--json"],
            ["keys", "--no-process-env", "list"],
            ["status", "--json"],
        ]
        for argv in commands:
            with self.subTest(argv=argv):
                code, out, err = self._run_cs(*argv)
                self.assertEqual(code, 0, f"{argv} failed: {err}")
                combined = out + "\n" + err
                for key, secret_value in dummy_secrets.items():
                    self.assertNotIn(
                        secret_value,
                        combined,
                        f"Secret value for {key} leaked in output of `cs {' '.join(argv)}`",
                    )

    def test_parser_rejects_abbreviated_confirmation_flags(self) -> None:
        abbreviated_cases = [
            ["publish", "youtube", str(self.video), "--title", "Demo", "--c"],
            ["publish", "x", "Demo post", "--c"],
            ["voice", "speak", "Hello", "-o", str(self.ws / "v.mp3"), "--y"],
            ["gen", "image", "Desk scene", "-o", str(self.ws / "g.png"), "--y"],
            ["presenter", "render", "Intro line", "-o", str(self.ws / "p.mp4"), "--y"],
            ["transcribe", str(self.audio), "--y"],
            ["study", "video", str(self.video), "--y"],
            ["dm", "apply", "--post-id", "post_1", "--keyword", "GUIDE", "--dm-text", "Link", "--c"],
        ]
        for argv in abbreviated_cases:
            with self.subTest(argv=argv):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    with self.assertRaises(SystemExit) as ctx:
                        cs_main(["--workspace", str(self.ws), *argv])
                self.assertEqual(ctx.exception.code, 2, f"Expected argparse exit 2 for {argv}, got {ctx.exception.code}")

    def test_publish_check_fails_when_assets_or_credentials_missing_and_release_ledger_is_idempotent(self) -> None:
        # Missing media + credentials must fail non-zero
        code, out, err = self._run_cs("publish", "--no-process-env", "check", "youtube")
        self.assertNotEqual(code, 0, f"Expected publish check to fail without media/creds: {out}\n{err}")
        report = json.loads(out)
        self.assertFalse(report["ok"])

        code_ig, out_ig, _ = self._run_cs("publish", "--no-process-env", "check", "instagram")
        self.assertNotEqual(code_ig, 0)
        self.assertFalse(json.loads(out_ig)["ok"])

        # Release ledger deduplicates repeated (platform, remote_id) writes idempotently
        ctx = open_direct_context(self.ws, backend_name="env", allow_process_env=False)
        record_release(ctx, platform="youtube", remote_id="yt_demo_001", title="First title", visibility="unlisted")
        record_release(ctx, platform="youtube", remote_id="yt_demo_001", title="Updated title", visibility="public")
        record_release(ctx, platform="x", remote_id="x_demo_001", title="Launch post", visibility="public")

        releases = load_releases(ctx)
        self.assertEqual(len(releases), 2)
        yt_rows = [r for r in releases if r["platform"] == "youtube"]
        self.assertEqual(len(yt_rows), 1)
        self.assertEqual(yt_rows[0]["remote_id"], "yt_demo_001")
        self.assertEqual(yt_rows[0]["title"], "Updated title")

    def test_gen_require_live_test_false_and_spend_gate_exit_3(self) -> None:
        # Fresh public workspace allows menu/quote with require_live_test: false
        code_menu, out_menu, err_menu = self._run_cs("gen", "menu", "--job", "image")
        self.assertEqual(code_menu, 0, f"gen menu failed: {err_menu}\n{out_menu}")
        self.assertTrue(out_menu.strip())

        code_quote, out_quote, err_quote = self._run_cs("gen", "quote", "--job", "image", "--model", "openai-gpt-image-1", "--n", "1")
        self.assertEqual(code_quote, 0, f"gen quote failed: {err_quote}\n{out_quote}")
        quote_data = json.loads(out_quote)
        self.assertGreater(float(quote_data["about_usd"]), 0.0)

        # Spend gate still refuses unapproved paid generation with exit code 3 (GateRefused)
        backend = EnvBackend(self.ws, allow_process_env=False)
        backend.set("OPENAI_API_KEY", "sentinel_openai_gate_test_12345")
        out_png = self.ws / "gated.png"
        with patch.object(
            urllib.request,
            "urlopen",
            side_effect=AssertionError("Network call must not happen before spend gate approval"),
        ) as mock_open:
            code_ref, out_ref, err_ref = self._run_cs(
                "gen",
                "--no-process-env",
                "--json",
                "image",
                "Minimal desk",
                "-o",
                str(out_png),
                "--provider",
                "openai",
                "--yes",
            )
            mock_open.assert_not_called()
        self.assertEqual(code_ref, 3, f"Expected spend-gate exit 3, got {code_ref}: {out_ref}\n{err_ref}")
        ref_payload = json.loads(out_ref)
        self.assertEqual(ref_payload["error"], "spend_gate_refused")
        self.assertFalse(out_png.exists())

        # Missing API key returns actionable exit code 2 before spend gate or network
        backend.delete("OPENAI_API_KEY")
        code_miss, out_miss, err_miss = self._run_cs(
            "gen",
            "--no-process-env",
            "--json",
            "image",
            "Minimal desk",
            "-o",
            str(out_png),
            "--provider",
            "openai",
            "--yes",
        )
        self.assertEqual(code_miss, 2, f"Expected missing key exit 2, got {code_miss}: {out_miss}\n{err_miss}")
        self.assertEqual(json.loads(out_miss)["error"], "missing_credential")


class ReviewAndCrateContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="cs-review-contracts-")
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.home = self.base / "isolated-home"
        self.home.mkdir()
        self.ws = self.base / "creator-workspace"
        self.ws.mkdir()

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cs_main([
                "--workspace",
                str(self.ws),
                "init",
                "--name",
                "Maya Lin",
                "--brand",
                "Nova Studio",
                "--timezone",
                "America/Los_Angeles",
            ])
        self.assertEqual(code, 0, err.getvalue())

        self.proj = self.ws / "projects" / "demo-short"
        (self.proj / "exports" / "review").mkdir(parents=True)
        (self.proj / "assets" / "motion" / "short").mkdir(parents=True)
        (self.proj / "script.md").write_text(DEMO_SCRIPT, encoding="utf-8")
        (self.proj / "exports" / "review" / "demo-v01.mp4").write_bytes(DUMMY_MP4)
        (self.proj / "assets" / "motion" / "short" / "scenes.json").write_text(
            json.dumps(DEMO_SCENES, indent=2) + "\n",
            encoding="utf-8",
        )
        self.sub_env = _subprocess_env(self.ws, self.home)

    def _run_cs_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tools.workspace.cs_cli", "--workspace", str(self.ws), *args],
            cwd=self.ws,
            env=self.sub_env,
            capture_output=True,
            text=True,
            check=False,
        )

    def _spawn_module(self, module: str, *args: str) -> subprocess.Popen[str]:
        proc = subprocess.Popen(
            [sys.executable, "-m", module, *args],
            cwd=self.ws,
            env=self.sub_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(lambda: (proc.terminate(), proc.wait(timeout=5)) if proc.poll() is None else None)
        return proc

    def test_review_page_self_test_build_and_check(self) -> None:
        st = self._run_cs_cli("review", "page", "--self-test")
        self.assertEqual(st.returncode, 0, st.stderr)
        self.assertTrue(json.loads(st.stdout)["ok"])

        src_html = self.base / "review-src.html"
        built_html = self.base / "review-built.html"
        bad_html = self.base / "review-bad.html"

        src_html.write_text(
            "<!doctype html><title>Demo</title><style>/* @kit */\n.note { color: var(--accent); }</style>"
            "<main class='page'><h1>Review</h1></main>\n",
            encoding="utf-8",
        )
        bad_html.write_text(
            "<!doctype html><title>Bad</title><style>.note { color: #ff00aa; }</style>",
            encoding="utf-8",
        )

        built = self._run_cs_cli("review", "page", "build", str(src_html), "--out", str(built_html))
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertTrue(json.loads(built.stdout)["ok"])
        built_text = built_html.read_text(encoding="utf-8")
        self.assertNotIn("/* @kit */", built_text)
        self.assertIn("--accent:", built_text)
        self.assertIn('name="viewport"', built_text)

        chk_ok = self._run_cs_cli("review", "page", "check", str(built_html))
        self.assertEqual(chk_ok.returncode, 0, chk_ok.stderr)
        self.assertTrue(json.loads(chk_ok.stdout)["ok"])

        chk_bad = self._run_cs_cli("review", "page", "check", str(bad_html))
        self.assertNotEqual(chk_bad.returncode, 0)
        self.assertFalse(json.loads(chk_bad.stdout)["ok"])

    def test_crate_self_test_and_data(self) -> None:
        st = self._run_cs_cli("crate", "--self-test")
        self.assertEqual(st.returncode, 0, st.stderr)
        self.assertTrue(json.loads(st.stdout)["passed"])

        data_proc = self._run_cs_cli("crate", "data")
        self.assertEqual(data_proc.returncode, 0, data_proc.stderr)
        payload = json.loads(data_proc.stdout)
        for key in ("counts", "sound", "graphics", "looks"):
            self.assertIn(key, payload)

    def _assert_csrf_guards_block_post(self, base: str, token: str, valid_body: dict) -> None:
        # 1. Missing X-Review-Token -> 403
        with self.assertRaises(urllib.error.HTTPError) as ctx_tok:
            _http_json(f"{base}/note", valid_body)
        self.assertEqual(ctx_tok.exception.code, 403)
        ctx_tok.exception.close()

        # 2. Foreign Origin -> 403
        with self.assertRaises(urllib.error.HTTPError) as ctx_orig:
            _http_json(
                f"{base}/note",
                valid_body,
                headers={"X-Review-Token": token, "Origin": "https://evil.invalid"},
            )
        self.assertEqual(ctx_orig.exception.code, 403)
        ctx_orig.exception.close()

        # 3. Non-JSON Content-Type: text/plain -> 415
        with self.assertRaises(urllib.error.HTTPError) as ctx_ct:
            _http_json(
                f"{base}/note",
                raw_body=json.dumps(valid_body).encode("utf-8"),
                headers={"X-Review-Token": token, "Content-Type": "text/plain"},
            )
        self.assertEqual(ctx_ct.exception.code, 415)
        ctx_ct.exception.close()

        # Zero notes written after all three rejected requests
        code_after, data_after = _http_json(f"{base}/data")
        self.assertEqual(code_after, 200)
        self.assertEqual(data_after.get("notes", []), [])

        # 4. Path traversal containment check -> never leaks host files (400/403/404)
        for bad_path in ("/../../etc/passwd", "/..%2F..%2Fetc%2Fpasswd"):
            with self.assertRaises(urllib.error.HTTPError) as ctx_trav:
                urllib.request.urlopen(f"{base}{bad_path}", timeout=3.0)
            self.assertIn(ctx_trav.exception.code, (400, 403, 404))
            ctx_trav.exception.close()

    def test_script_review_live_http_contracts(self) -> None:
        if not _has_module("tools.review.scripts.script_review"):
            self.fail("tools.review.scripts.script_review is not importable")
        port = _free_port()
        proc = self._spawn_module("tools.review.scripts.script_review", "serve", str(self.proj), "--port", str(port))
        base = _loopback_url(port, "")
        _wait_ready(f"{base}/", proc)

        with urllib.request.urlopen(f"{base}/", timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("--accent:", html)
        token = _extract_review_token(html)

        code, data = _http_json(f"{base}/data")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(data["sections"]), 2)
        first_beat = data["sections"][0]["id"]

        valid_note = {
            "beat": first_beat,
            "quote": "Start with the result",
            "said": "Tighten the opening line",
            "kind": "wording",
            "script_sha256": data["script_sha256"],
        }
        self._assert_csrf_guards_block_post(base, token, valid_note)

        code, saved = _http_json(
            f"{base}/note",
            valid_note,
            headers={"X-Review-Token": token},
        )
        self.assertEqual(code, 200)
        self.assertEqual(saved["id"], "N001")
        self.assertEqual(saved["status"], "open")

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            _http_json(
                f"{base}/note",
                {
                    "beat": first_beat,
                    "quote": "Start",
                    "said": "Stale digest",
                    "kind": "wording",
                    "script_sha256": "stale_digest",
                },
                headers={"X-Review-Token": token},
            )
        self.assertEqual(ctx.exception.code, 409)
        ctx.exception.close()

    def test_cut_player_live_http_contracts_auto_register_and_range(self) -> None:
        if not _has_module("tools.review.cuts.cut_player"):
            self.fail("tools.review.cuts.cut_player is not importable")
        # Deliberately zero qa-plan / qa-mix files in self.proj to verify standalone auto-registration
        self.assertFalse((self.proj / "edit/full/qa-plan-v01.json").exists())
        self.assertFalse((self.proj / "edit/full/qa-v01-mix.wav").exists())

        port = _free_port()
        proc = self._spawn_module("tools.review.cuts.cut_player", "serve", str(self.proj), "v01", "--port", str(port))
        base = _loopback_url(port, "")
        _wait_ready(f"{base}/", proc)

        with urllib.request.urlopen(f"{base}/", timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("--accent:", html)
        token = _extract_review_token(html)

        code, data = _http_json(f"{base}/data")
        self.assertEqual(code, 200)
        self.assertIsNone(data["warning"])
        self.assertEqual(data["render"], "exports/review/demo-v01.mp4")
        self.assertIsNotNone(data["render_stamp"])

        range_req = urllib.request.Request(f"{base}/video", headers={"Range": "bytes=0-63"})
        with urllib.request.urlopen(range_req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 206)
            self.assertTrue((resp.headers.get("Content-Range") or "").startswith("bytes 0-63/"))
            self.assertEqual(resp.read(), DUMMY_MP4[:64])

        valid_note = {
            "t": 1.25,
            "t_end": 2.5,
            "said": "Trim silence before hook",
            "kind": "speech",
            "render_stamp": data["render_stamp"],
        }
        self._assert_csrf_guards_block_post(base, token, valid_note)

        code, saved = _http_json(
            f"{base}/note",
            valid_note,
            headers={"X-Review-Token": token},
        )
        self.assertEqual(code, 200)
        self.assertEqual(saved["id"], "N001")

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            _http_json(
                f"{base}/note",
                {"t": 1.0, "said": "Stale render", "kind": "speech", "render_stamp": "0-0"},
                headers={"X-Review-Token": token},
            )
        self.assertEqual(ctx.exception.code, 409)
        ctx.exception.close()

        with self.assertRaises(urllib.error.HTTPError) as ctx_miss:
            _http_json(
                f"{base}/note",
                {"t": 1.0, "said": "Missing stamp", "kind": "speech"},
                headers={"X-Review-Token": token},
            )
        self.assertEqual(ctx_miss.exception.code, 409)
        ctx_miss.exception.close()

    def test_beat_review_live_http_contracts_auto_register_and_range(self) -> None:
        if not _has_module("tools.review.cuts.beat_review"):
            self.fail("tools.review.cuts.beat_review is not importable")
        port = _free_port()
        proc = self._spawn_module("tools.review.cuts.beat_review", "serve", str(self.proj), "v01", "--port", str(port))
        base = _loopback_url(port, "")
        _wait_ready(f"{base}/", proc)

        with urllib.request.urlopen(f"{base}/", timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("--accent:", html)
        token = _extract_review_token(html)

        code, data = _http_json(f"{base}/data")
        self.assertEqual(code, 200)
        self.assertTrue(data["registered"])
        self.assertEqual([b["id"] for b in data["beats"]], ["hook", "body"])
        self.assertIsNotNone(data["render_stamp"])

        range_req = urllib.request.Request(f"{base}/video", headers={"Range": "bytes=16-79"})
        with urllib.request.urlopen(range_req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 206)
            self.assertTrue((resp.headers.get("Content-Range") or "").startswith("bytes 16-79/"))
            self.assertEqual(resp.read(), DUMMY_MP4[16:80])

        valid_note = {
            "t": 1.0,
            "said": "Increase title scale",
            "kind": "graphics",
            "beat": "hook",
            "render_stamp": data["render_stamp"],
        }
        self._assert_csrf_guards_block_post(base, token, valid_note)

        code, saved = _http_json(
            f"{base}/note",
            valid_note,
            headers={"X-Review-Token": token},
        )
        self.assertEqual(code, 200)
        self.assertEqual(saved["id"], "N001")
        self.assertEqual(saved["beat"], "hook")

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            _http_json(
                f"{base}/note",
                {
                    "t": 1.0,
                    "said": "Stale beat render",
                    "kind": "graphics",
                    "beat": "hook",
                    "render_stamp": "0-0",
                },
                headers={"X-Review-Token": token},
            )
        self.assertEqual(ctx.exception.code, 409)
        ctx.exception.close()

        with self.assertRaises(urllib.error.HTTPError) as ctx_miss:
            _http_json(
                f"{base}/note",
                {
                    "t": 1.0,
                    "said": "Missing beat stamp",
                    "kind": "graphics",
                    "beat": "hook",
                },
                headers={"X-Review-Token": token},
            )
        self.assertEqual(ctx_miss.exception.code, 409)
        ctx_miss.exception.close()


if __name__ == "__main__":
    unittest.main()
