"""Call treg (the tool catalog CLI) from plugin scripts, with provenance and a daily spend cap.

    from tools.shared.treg import Treg, TregError
    treg = Treg()                                   # live: runs `treg call`
    treg = Treg(fixture_dir=Path("fixtures"))       # offline: reads <target>.json fixtures (evals)
    result = treg.call("tiktok.tiktok.user.videos", query={"fields": "id,view_count"}, data={"max_count": 20})
    result.body, result.source()                   # parsed JSON, {"provider": "treg", "endpoint", "call_id", ...}

treg injects credentials server-side, so no key passes through here. Every live call is tagged with its caller
(`X-Treg-Meta: skill=<caller>`, tools.shared.treg_client.meta_header) so `treg usage --by skill` and
`python3 -m tools.analytics.treg_spend` say where the money went: pass `Treg(caller="skill:script")` or
`call(..., caller=...)`; without one the running module's name is used (`script:<module>`). Paid calls declare their expected cost
(`cost_usd`) and are refused, before anything is sent, when they would pass either cap:
  - the monthly cap for ALL treg spend in references/treg-budget.json (Sid: $5/month on 2026-10-17, $25/month since 2026-10-18), summed by
    tools.shared.treg_client.month_spend_usd over its own log plus this helper's (listed there under also_count_logs);
  - this helper's daily cap (TREG_DAILY_CAP_USD, default 0.25).
This helper logs to .state/treg/metrics-spend.jsonl (git-ignored; override with TREG_SPEND_LEDGER). Free calls are
never logged or capped. Routed calls (`treg.<capability>`) carry the budget's excluded providers and per-call ceiling
as X-Treg-Route-Exclude / X-Treg-Route-Max-Cost, so they never spend Sid's own provider keys.

Live paid calls are also recorded in the spend gate's ledger (tools/shared/spend_gate.py) against the video
(CONTENT_VIDEO_ID) and run; generation routes need Sid's approval there first. Fixture runs never touch it.

Fixtures: <fixture_dir>/<target with "/" as "__">.json holds the body. A fixture of the form
{"__by__": "<query or data key>", "responses": {"<value>": <body>, ...}} answers by that parameter's value, and
{"__error__": <status>, "body": ...} raises TregError, so evals can exercise quota and fallback paths.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from tools.shared.io import now_utc_z

from tools.shared.paths import repo_root

REPO = repo_root()

DEFAULT_CAP_USD = 0.25
_CALL_ID = re.compile(r"call(?: id|-id)\s+([0-9a-f]{16,})")
_STATUS = re.compile(r"HTTP (\d{3})")


class TregError(RuntimeError):
    def __init__(self, message: str, status: Optional[int] = None, call_id: Optional[str] = None, body: Any = None):
        super().__init__(message)
        self.status, self.call_id, self.body = status, call_id, body

    @property
    def quota_exceeded(self) -> bool:
        return self.status == 403 and "quota" in json.dumps(self.body).lower()


class TregBudgetError(TregError):
    """A paid call would pass the monthly or daily cap; nothing was sent."""


class TregResult:
    def __init__(self, body: Any, endpoint: str, call_id: Optional[str], cost_usd: float, retrieved_at: str):
        self.body, self.endpoint, self.call_id, self.cost_usd, self.retrieved_at = body, endpoint, call_id, cost_usd, retrieved_at

    def source(self) -> Dict[str, Any]:
        return {"provider": "treg", "endpoint": self.endpoint, "call_id": self.call_id,
                "retrieved_at": self.retrieved_at, "cost_usd": self.cost_usd}


def _load_budget() -> Optional[Dict[str, Any]]:
    try:
        from tools.shared.treg_client import load_budget
        return load_budget()
    except Exception:  # no shared budget file: only the daily cap applies
        return None


def default_caller() -> str:
    """`script:<module>` for the running entry point (python -m a.b.c -> a.b.c, python path/x.py -> x)."""
    main = sys.modules.get("__main__")
    spec = getattr(main, "__spec__", None)
    name = getattr(spec, "name", None) or Path(getattr(main, "__file__", None) or (sys.argv[0] if sys.argv else "") or "unknown").stem
    name = name.removeprefix("tools.").removesuffix(".__main__")
    return f"script:{name or 'unknown'}"


def meta_args(caller: Optional[str] = None) -> list:
    """The `--header` pair that tags one `treg call` with its caller; every shell-out to `treg call` adds it."""
    from tools.shared.treg_client import meta_header
    return ["--header", f"X-Treg-Meta: {meta_header(caller or default_caller())}"]


class Treg:
    def __init__(self, fixture_dir: Optional[Path] = None, ledger: Optional[Path] = None, cap_usd: Optional[float] = None,
                 budget: Optional[Dict[str, Any]] = None, caller: Optional[str] = None):
        self.caller = caller
        self.fixture_dir = Path(fixture_dir) if fixture_dir else None
        self.ledger = Path(ledger or os.environ.get("TREG_SPEND_LEDGER") or REPO / ".state/treg/metrics-spend.jsonl")
        # Offline runs never touch the real budget unless a test passes one in.
        self.budget = budget if budget is not None or self.fixture_dir else _load_budget()
        self.cap_usd = float(cap_usd if cap_usd is not None else os.environ.get("TREG_DAILY_CAP_USD", DEFAULT_CAP_USD))
        self.spent_this_run = 0.0
        if not self.fixture_dir and not shutil.which("treg"):
            raise TregError("treg CLI not found: install it (curl -fsSL https://treg.to/install.sh | sh) and run treg login")

    # ---------- budget ----------
    def spent_today(self) -> float:
        if self.fixture_dir or not self.ledger.is_file():
            return self.spent_this_run
        today = _dt.datetime.now(_dt.timezone.utc).date().isoformat()
        total = 0.0
        for line in self.ledger.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if str(event.get("at", "")).startswith(today):
                total += float(event.get("cost_usd") or 0)
        return total

    def _charge(self, endpoint: str, cost_usd: float, call_id: Optional[str], note: str) -> None:
        self.spent_this_run += cost_usd
        if self.fixture_dir:
            return
        if getattr(self, "_ticket", None) is not None:
            self._ticket.record(cost_usd, estimated=True, endpoint=endpoint, call_id=call_id, note=note or None)
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        with self.ledger.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"at": now_utc_z(), "endpoint": endpoint, "cost_usd": cost_usd,
                                     "call_id": call_id, "note": note}, sort_keys=True) + "\n")

    # ---------- calls ----------
    def call(self, target: str, path: Optional[str] = None, *, query: Optional[Dict[str, Any]] = None,
             data: Any = None, method: Optional[str] = None, cost_usd: float = 0.0, note: str = "",
             timeout: int = 120, caller: Optional[str] = None) -> TregResult:
        endpoint = f"{target}/{path}" if path else target
        query = {k: v for k, v in (query or {}).items() if v is not None}
        self._ticket = None
        if cost_usd > 0:
            self._check_caps(endpoint, cost_usd)
        if not self.fixture_dir:
            from tools.shared import spend_gate
            from tools.shared.treg_client import gate_provider
            provider = gate_provider(endpoint)
            if provider != "treg" or cost_usd > 0:
                try:
                    self._ticket = spend_gate.authorize(provider, cost_usd, caller=f"treg:{note or endpoint}",
                                                        video=spend_gate.infer_video(), decision_type=
                                                        "treg_data" if provider == "treg" else provider)
                except spend_gate.GateRefused as exc:
                    raise TregBudgetError(f"spend gate refused {endpoint}, nothing was sent. Ask Sid: {exc.ask}") from exc
        headers = {}
        if target.startswith("treg.") and self.budget:
            if self.budget.get("excluded_providers"):
                headers["X-Treg-Route-Exclude"] = ",".join(self.budget["excluded_providers"])
            headers["X-Treg-Route-Max-Cost"] = str(self.budget.get("per_call_max_usd", 0.05))
        if self.fixture_dir:
            result = self._fixture(target, path, query, data, endpoint)
        else:
            result = self._live(target, path, query, data, method, endpoint, timeout, headers, caller or self.caller)
        if cost_usd > 0:
            self._charge(endpoint, cost_usd, result.call_id, note)
            result.cost_usd = cost_usd
        return result

    def _check_caps(self, endpoint: str, cost_usd: float) -> None:
        if self.budget:
            if self.fixture_dir:
                month = float(self.budget.get("spent_usd", 0)) + self.spent_this_run
            else:
                from tools.shared.treg_client import month_spend_usd
                month = month_spend_usd(self.budget)
            cap = float(self.budget["monthly_cap_usd"])
            if month + cost_usd > cap + 1e-9:
                raise TregBudgetError(f"treg monthly cap ${cap:.2f} reached (${month:.4f} logged this month across all treg "
                                      f"helpers); skipped {endpoint}. Ask Sid before raising it in references/treg-budget.json")
        if self.spent_today() + cost_usd > self.cap_usd + 1e-9:
            raise TregBudgetError(f"treg daily cap ${self.cap_usd:.2f} reached (spent ${self.spent_today():.4f} today); "
                                  f"skipped {endpoint}")

    def command(self, target, path, query, data, method, headers=None, caller: Optional[str] = None) -> list:
        """The `treg call` argv for one call, tagged with its caller (kept separate so tests can check it offline)."""
        command = ["treg", "call", target] + ([path] if path else [])
        for key, value in query.items():
            command += ["--query", f"{key}={value}"]
        if method:
            command += ["--method", method]
        if data is not None:
            command += ["--data", data if isinstance(data, str) else json.dumps(data)]
        for key, value in (headers or {}).items():
            command += ["--header", f"{key}: {value}"]
        return command + meta_args(caller or self.caller)

    def _live(self, target, path, query, data, method, endpoint, timeout, headers=None, caller=None) -> TregResult:
        command = self.command(target, path, query, data, method, headers, caller)
        retrieved_at = now_utc_z()
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
        match = _CALL_ID.search(proc.stderr)
        call_id = match.group(1) if match else None
        try:
            body = json.loads(proc.stdout) if proc.stdout.strip() else None
        except ValueError:
            body = proc.stdout.strip()[:500]
        if proc.returncode != 0:
            status = _STATUS.search(proc.stderr)
            raise TregError(f"treg call {endpoint} failed: {proc.stderr.strip().splitlines()[0] if proc.stderr.strip() else proc.returncode}",
                            int(status.group(1)) if status else None, call_id, body)
        return TregResult(body, endpoint, call_id, 0.0, retrieved_at)

    def _fixture(self, target, path, query, data, endpoint) -> TregResult:
        name = endpoint.replace("/", "__")
        fixture = self.fixture_dir / f"{name}.json"
        if not fixture.is_file():
            raise TregError(f"no fixture for {endpoint} ({fixture.name})", 404)
        body = json.loads(fixture.read_text(encoding="utf-8"))
        if isinstance(body, dict) and "__by__" in body:
            params = dict(query)
            if isinstance(data, dict):
                params.update(data)
            key = str(params.get(body["__by__"]))
            if key not in body["responses"]:
                raise TregError(f"fixture {fixture.name} has no response for {body['__by__']}={key}", 404)
            body = body["responses"][key]
        if isinstance(body, dict) and "__error__" in body:
            raise TregError(f"fixture error for {endpoint}", int(body["__error__"]), "fixture", body.get("body"))
        return TregResult(body, endpoint, "fixture", 0.0, now_utc_z())


def find_number(payload: Any, names: tuple) -> Optional[int]:
    """First integer value under any of `names`, searched depth-first (for provider shapes that vary)."""
    if isinstance(payload, dict):
        for name in names:
            value = payload.get(name)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return int(value)
            if isinstance(value, str) and value.isdigit():
                return int(value)
        for value in payload.values():
            found = find_number(value, names)
            if found is not None:
                return found
    elif isinstance(payload, list):
        for value in payload:
            found = find_number(value, names)
            if found is not None:
                return found
    return None
