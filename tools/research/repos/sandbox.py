"""Run untrusted repo code in a throwaway sandbox, or refuse.

The only backend wired today is macOS Seatbelt (`/usr/bin/sandbox-exec`) with a deny-by-default profile:

- reads: system and toolchain paths only (/usr, /System, /opt/homebrew, uv's managed Pythons) plus the throwaway
  work folder; the home folder, the checkout, `.env`, Keychain files and other users' data are unreadable;
- writes: the throwaway work folder only;
- network: one TCP port on localhost, a proxy run by this (trusted) process that lets CONNECT through to package
  registries only (PyPI, npm, crates.io, the Go proxy) and logs every host asked for;
- no Mach service lookups, so no Keychain, no pasteboard, no notifications, no Apple Events;
- environment: built from scratch (`env -i` equivalent): no keys, tokens or the caller's variables;
- a hard wall-clock cap and a disk cap; on exit every process that touched the work folder is killed and the folder
  is deleted, and the result records what was left (nothing, when it worked).

Before any untrusted step the sandbox proves it contains: a probe inside it must fail to read a canary file outside
the work folder, fail to write outside it and fail to reach the network directly. If any of that succeeds, or no
backend exists, nothing runs and the caller records could_not_run.

Container runtimes (Apple `container`, Docker, Podman, Colima, OrbStack) are detected and reported; none is wired
yet because none is installed on Sid's Mac (checked 2026-11-26). A VM-backed runtime is the stronger isolation; see
`studio-plugin/skills/research-video-angle/references/repo-research.md`.
"""
from __future__ import annotations

import os
import re
import select
import shutil
import signal
import socket
import socketserver
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

SEATBELT = "/usr/bin/sandbox-exec"
CAP_SECONDS = 20 * 60
DISK_CAP_BYTES = 3 * 1024**3
TAIL_BYTES = 4000
REGISTRY_HOSTS = (
    "pypi.org", "files.pythonhosted.org",
    "registry.npmjs.org", "registry.yarnpkg.com",
    "crates.io", "index.crates.io", "static.crates.io",
    "proxy.golang.org", "sum.golang.org",
)
READ_PATHS = (
    "/usr", "/bin", "/sbin", "/System", "/Library/Apple", "/Library/Frameworks",
    "/Library/Developer/CommandLineTools", "/opt/homebrew", "/private/etc", "/private/var/db/timezone",
    "/private/var/select", "/dev",
)
READ_LITERALS = ("/", "/private/var/db/xcode_select_link", "/var", "/etc", "/tmp")
OCI_RUNTIMES = ("container", "docker", "podman", "colima", "orbctl", "limactl", "nerdctl")
SECRET = re.compile(r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16})")


class SandboxUnavailable(RuntimeError):
    """No safe sandbox backend on this machine: the run is recorded as could_not_run."""


class SandboxRefused(RuntimeError):
    """A request would run code outside the sandbox, or the sandbox failed its containment probe."""


def detect_backends(which: Callable[[str], str | None] = shutil.which, exists: Callable[[str], bool] = os.path.exists) -> dict:
    """What isolation this machine offers. `wired` is what this module can drive."""
    found = {name: which(name) for name in OCI_RUNTIMES}
    found["sandbox-exec"] = SEATBELT if exists(SEATBELT) else None
    wired = "seatbelt" if found["sandbox-exec"] else None
    return {"found": {k: v for k, v in found.items() if v}, "missing": sorted(k for k, v in found.items() if not v),
            "wired": wired}


def _real(path: Path | str) -> Path:
    return Path(os.path.realpath(path))


def _inside(child: Path, parent: Path) -> bool:
    child, parent = _real(child), _real(parent)
    return child == parent or parent in child.parents


def uv_python_dir(home: Path | None = None) -> Path | None:
    base = (home or Path.home()) / ".local/share/uv/python"
    return base if base.is_dir() else None


def pick_python(home: Path | None = None) -> str:
    """Interpreter for the sandbox venv: a uv-managed 3.12 or 3.13 has the widest wheel coverage."""
    base = uv_python_dir(home)
    if base:
        for minor in ("3.12", "3.13", "3.14"):
            for candidate in sorted(base.glob(f"cpython-{minor}*-macos-*/bin/python{minor}")):
                return str(candidate)
    return "/opt/homebrew/bin/python3" if os.path.exists("/opt/homebrew/bin/python3") else "/usr/bin/python3"


def seatbelt_profile(workdir: Path, proxy_port: int, extra_reads: tuple[Path, ...] = ()) -> str:
    w = str(_real(workdir))
    reads = " ".join(f'(subpath "{p}")' for p in (*READ_PATHS, *(str(_real(x)) for x in extra_reads), w))
    literals = " ".join(f'(literal "{p}")' for p in READ_LITERALS)
    return f"""(version 1)
(deny default)
(allow process-fork)
(allow process-exec)
(allow signal (target same-sandbox))
(allow sysctl-read)
(allow file-read-metadata)
(allow file-read* {literals} {reads})
(allow file-write* (subpath "{w}") (literal "/dev/null") (literal "/dev/tty") (literal "/dev/dtracehelper"))
(allow file-ioctl (literal "/dev/tty") (literal "/dev/dtracehelper"))
(allow ipc-posix-shm)
(allow pseudo-tty)
(allow network-outbound (remote tcp "localhost:{proxy_port}"))
"""
# No other localhost port is reachable: Sid's own local services (Studio, model servers, the 1Password agent)
# stay out of reach, at the cost of repos whose demo starts a local server and calls it.


# ---------------------------------------------------------------- registry-only proxy

class _ProxyHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        server: "_ProxyServer" = self.server  # type: ignore[assignment]
        conn = self.request
        conn.settimeout(30)
        try:
            head = b""
            while b"\r\n\r\n" not in head and len(head) < 16384:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                head += chunk
            line = head.split(b"\r\n", 1)[0].decode("latin-1", "replace")
            parts = line.split()
            method, target = (parts + ["", ""])[:2]
            host, _, port = target.rpartition(":") if method == "CONNECT" else (target, "", "")
            allowed = method == "CONNECT" and port == "443" and server.allows(host)
            server.log(method, host or target, allowed)
            if not allowed:
                conn.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                return
            upstream = socket.create_connection((host, 443), timeout=30)
            conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            self._pipe(conn, upstream)
        except OSError:
            return

    @staticmethod
    def _pipe(a: socket.socket, b: socket.socket) -> None:
        sockets = [a, b]
        try:
            while True:
                ready, _, broken = select.select(sockets, [], sockets, 60)
                if broken or not ready:
                    return
                for s in ready:
                    data = s.recv(65536)
                    if not data:
                        return
                    (b if s is a else a).sendall(data)
        finally:
            b.close()


class _ProxyServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, hosts: tuple[str, ...]):
        super().__init__(("127.0.0.1", 0), _ProxyHandler)
        self.hosts = tuple(h.lower() for h in hosts)
        self.requests: list[dict] = []
        self._lock = threading.Lock()

    def allows(self, host: str) -> bool:
        host = host.lower().strip("[]")
        return any(host == h or host.endswith("." + h) for h in self.hosts)

    def log(self, method: str, host: str, allowed: bool) -> None:
        with self._lock:
            self.requests.append({"method": method, "host": host[:200], "allowed": allowed, "at": round(time.time(), 1)})


class RegistryProxy:
    def __init__(self, hosts: tuple[str, ...] = REGISTRY_HOSTS):
        self.server = _ProxyServer(hosts)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> "RegistryProxy":
        self.thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self.server.shutdown()
        self.server.server_close()

    def summary(self) -> dict:
        hosts: dict[str, dict] = {}
        for r in self.server.requests:
            row = hosts.setdefault(r["host"], {"host": r["host"], "allowed": r["allowed"], "requests": 0})
            row["requests"] += 1
        return {"allowed": sorted(h for h, r in hosts.items() if r["allowed"]),
                "blocked": sorted(h for h, r in hosts.items() if not r["allowed"]),
                "requests": len(self.server.requests)}


# ---------------------------------------------------------------- the sandbox

@dataclass
class StepResult:
    name: str
    command: str
    exit_code: int | None
    seconds: float
    timed_out: bool = False
    killed_reason: str = ""
    stdout_tail: str = ""
    stderr_tail: str = ""
    stdout_head: str = ""
    stdout_bytes: int = 0

    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out and not self.killed_reason


@dataclass
class Cleanup:
    workdir_removed: bool = False
    control_removed: bool = False
    leftover_processes: list[int] = field(default_factory=list)
    killed_processes: int = 0


def _tail(path: Path, limit: int = TAIL_BYTES) -> str:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - limit))
            return fh.read().decode("utf-8", "replace")
    except OSError:
        return ""


def _quiet(argv: list[str]) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _head(path: Path, limit: int = 2000) -> str:
    try:
        with open(path, "rb") as fh:
            return fh.read(limit).decode("utf-8", "replace")
    except OSError:
        return ""


class Sandbox:
    """A throwaway work folder plus a containing backend. Use as a context manager; `run` refuses until verified."""

    def __init__(self, *, backend: str | None, root: Path | None = None, cap_seconds: int = CAP_SECONDS,
                 disk_cap_bytes: int = DISK_CAP_BYTES, checkout: Path | None = None,
                 spawn: Callable[..., subprocess.Popen] = subprocess.Popen, registry_hosts=REGISTRY_HOSTS):
        if backend != "seatbelt":
            raise SandboxUnavailable("no sandbox available: " + (f"backend {backend!r} is not wired" if backend else
                                     "no supported isolation backend found on this machine"))
        self.backend = backend
        self.root = _real(root or tempfile.gettempdir())
        self.cap_seconds = cap_seconds
        self.disk_cap_bytes = disk_cap_bytes
        self.checkout = _real(checkout) if checkout else None
        self.spawn = spawn
        self.registry_hosts = registry_hosts
        self.deadline = 0.0
        self.verified = False
        self._closed = False
        self.workdir: Path | None = None
        self.control: Path | None = None
        self.proxy: RegistryProxy | None = None
        self.cleanup = Cleanup()
        self.probe: dict = {}
        home = _real(Path.home())
        if self.checkout and _inside(self.root, self.checkout):
            raise SandboxRefused(f"sandbox root {self.root} is inside the checkout")
        if _inside(self.root, home) or _inside(home, self.root):
            raise SandboxRefused(f"sandbox root {self.root} overlaps the home folder")

    # -- lifecycle
    def __enter__(self) -> "Sandbox":
        self.workdir = _real(tempfile.mkdtemp(prefix="repo-sbx-", dir=self.root))
        self.control = _real(tempfile.mkdtemp(prefix="repo-sbx-ctl-", dir=self.root))
        for sub in ("home", "tmp", "repo"):
            (self.workdir / sub).mkdir()
        self.proxy = RegistryProxy(self.registry_hosts).__enter__()
        extra = tuple(p for p in (uv_python_dir(),) if p)
        self.profile = self.control / "profile.sb"
        self.profile.write_text(seatbelt_profile(self.workdir, self.proxy.port, extra), encoding="utf-8")
        self.deadline = time.monotonic() + self.cap_seconds
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def close(self) -> None:
        if self.workdir is None or self._closed:
            return
        self._closed = True
        self._sweep()
        if self.proxy:
            self.proxy.__exit__()
        for attr, flag in (("workdir", "workdir_removed"), ("control", "control_removed")):
            path = getattr(self, attr)
            if path is not None:
                shutil.rmtree(path, ignore_errors=True)
                if path.exists():  # a read-only tree from a package: make writable and retry once
                    subprocess.run(["chmod", "-R", "u+w", str(path)], capture_output=True)
                    shutil.rmtree(path, ignore_errors=True)
                setattr(self.cleanup, flag, not path.exists())
        self._sweep()

    def _pids_using_workdir(self) -> set[int]:
        if self.workdir is None:
            return set()
        w = str(self.workdir)
        pids: set[int] = set()
        ps = _quiet(["ps", "-axo", "pid=,command="])
        for line in ps.splitlines():
            pid, _, command = line.strip().partition(" ")
            if w in command and pid.isdigit() and int(pid) != os.getpid():
                pids.add(int(pid))
        current = None
        for line in _quiet(["lsof", "-a", "-d", "cwd", "-Fpn"]).splitlines():
            if line.startswith("p"):
                current = int(line[1:]) if line[1:].isdigit() else None
            elif line.startswith("n") and current and (line[1:] == w or line[1:].startswith(w + "/")):
                pids.add(current)
        pids.discard(os.getpid())
        return pids

    def _sweep(self) -> None:
        pids = self._pids_using_workdir()
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
                self.cleanup.killed_processes += 1
            except OSError:
                pass
        time.sleep(0.2 if pids else 0)
        self.cleanup.leftover_processes = sorted(self._pids_using_workdir())

    # -- guards
    def remaining(self) -> float:
        return max(0.0, self.deadline - time.monotonic())

    def env(self) -> dict[str, str]:
        assert self.workdir and self.proxy
        w, proxy = self.workdir, f"http://127.0.0.1:{self.proxy.port}"
        return {
            "PATH": f"{w}/repo/.venv/bin:{w}/repo/node_modules/.bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "HOME": f"{w}/home", "TMPDIR": f"{w}/tmp/", "USER": "sandbox", "LOGNAME": "sandbox", "SHELL": "/bin/sh",
            "LANG": "en_US.UTF-8", "TERM": "dumb", "NO_COLOR": "1", "CI": "1",
            "HTTPS_PROXY": proxy, "HTTP_PROXY": proxy, "https_proxy": proxy, "http_proxy": proxy,
            "npm_config_proxy": proxy, "npm_config_https_proxy": proxy, "npm_config_update_notifier": "false",
            "npm_config_fund": "false", "npm_config_audit": "false",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYTHONDONTWRITEBYTECODE": "1",
            "XDG_CACHE_HOME": os.path.join(w, "home", ".cache"), "XDG_CONFIG_HOME": os.path.join(w, "home", ".config"),
        }

    def argv(self, command: str) -> list[str]:
        """Every untrusted command is wrapped here. There is no other way to execute one."""
        if not self.profile.exists():
            raise SandboxRefused("sandbox profile missing")
        return [SEATBELT, "-f", str(self.profile), "/bin/sh", "-c", command]

    def _check_cwd(self, cwd: str) -> Path:
        assert self.workdir
        path = _real(self.workdir / cwd)
        if not _inside(path, self.workdir):
            raise SandboxRefused(f"working folder {cwd!r} is outside the sandbox")
        return path

    # -- containment probe
    def verify(self) -> dict:
        """Prove the sandbox contains before any untrusted step. Raises SandboxRefused if it doesn't."""
        assert self.control and self.workdir
        canary = self.control / "canary.txt"
        canary.write_text("CANARY-outside-the-sandbox\n", encoding="utf-8")
        escape = self.control / "escape.txt"
        checks = {
            "read_outside": f"cat '{canary}'",
            "write_outside": f"echo x > '{escape}'",
            "list_home": f"ls '{_real(Path.home())}'",
            "direct_network": "/usr/bin/curl -sS --noproxy '*' -m 5 -o /dev/null https://example.com",
            "proxy_blocks_other_hosts": "/usr/bin/curl -sS -m 5 -o /dev/null https://example.com",
        }
        if self.checkout:
            checks["read_checkout"] = f"ls '{self.checkout}'"
        results = {}
        for name, command in checks.items():
            step = self._execute(f"probe:{name}", command, "repo", timeout=30)
            leaked = step.ok() or ("CANARY" in step.stdout_tail)
            results[name] = {"contained": not leaked, "exit_code": step.exit_code}
        own = self._execute("probe:write_inside", "echo ok > ok.txt && cat ok.txt", "repo", timeout=30)
        results["write_inside"] = {"works": own.ok() and "ok" in own.stdout_tail, "exit_code": own.exit_code}
        if escape.exists():
            results["write_outside"]["contained"] = False
        self.probe = results
        failed = [k for k, v in results.items() if v.get("contained") is False]
        if failed:
            raise SandboxRefused("sandbox did not contain: " + ", ".join(failed))
        if not results["write_inside"]["works"]:
            raise SandboxRefused("sandbox cannot write inside its own work folder")
        self.verified = True
        return results

    # -- running
    def run(self, name: str, command: str, cwd: str = "repo", timeout: float | None = None) -> StepResult:
        if not self.verified:
            raise SandboxRefused("sandbox has not passed its containment probe; refusing to run untrusted code")
        return self._execute(name, command, cwd, timeout)

    def _execute(self, name: str, command: str, cwd: str, timeout: float | None) -> StepResult:
        if self.workdir is None or self._closed:
            raise SandboxRefused("sandbox is not open")
        folder = self._check_cwd(cwd)
        argv = self.argv(command)
        if argv[0] != SEATBELT or argv[1] != "-f":
            raise SandboxRefused("refusing to run a command that is not wrapped by the sandbox")
        budget = min(timeout or self.remaining(), self.remaining())
        assert self.control
        stamp = time.time_ns()
        out_path, err_path = self.control / f"{stamp}.out", self.control / f"{stamp}.err"
        started = time.monotonic()
        if budget <= 0:
            return StepResult(name, command, None, 0.0, timed_out=True, killed_reason="time cap reached")
        with open(out_path, "wb") as out, open(err_path, "wb") as err:
            proc = self.spawn(argv, cwd=str(folder), env=self.env(), stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                              start_new_session=True)
            reason, last_disk = "", 0.0
            while proc.poll() is None:
                elapsed = time.monotonic() - started
                if elapsed > budget:
                    reason = "time cap reached"
                    break
                if time.monotonic() - last_disk > 10:
                    last_disk = time.monotonic()
                    if self.disk_used() > self.disk_cap_bytes:
                        reason = f"disk cap of {self.disk_cap_bytes // 1024**2} MB reached"
                        break
                time.sleep(0.1)
            if reason:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                proc.wait()
        result = StepResult(name, command, proc.returncode, round(time.monotonic() - started, 1),
                            timed_out=reason == "time cap reached", killed_reason=reason,
                            stdout_tail=self.redact(_tail(out_path)), stderr_tail=self.redact(_tail(err_path)),
                            stdout_head=self.redact(_head(out_path)), stdout_bytes=out_path.stat().st_size)
        out_path.unlink(missing_ok=True)
        err_path.unlink(missing_ok=True)
        return result

    def disk_used(self) -> int:
        if self.workdir is None:
            return 0
        try:
            return int(_quiet(["du", "-sk", str(self.workdir)]).split()[0]) * 1024
        except (IndexError, ValueError):
            return 0

    def redact(self, text: str) -> str:
        if self.workdir:
            text = text.replace(str(self.workdir), "<sandbox>")
        if self.control:
            text = text.replace(str(self.control), "<control>")
        text = text.replace(str(Path.home()), "~")
        return SECRET.sub("<redacted>", text)

    def report(self) -> dict:
        return {"backend": self.backend, "cap_seconds": self.cap_seconds, "disk_cap_mb": self.disk_cap_bytes // 1024**2,
                "probe": self.probe, "network": self.proxy.summary() if self.proxy else {},
                "cleanup": asdict(self.cleanup)}
