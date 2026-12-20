"""treg.to calls with a hard monthly cap and a local spend log.

Every paid treg call from a skill script goes through `call()`. It reads TREG_TOKEN from the
environment (run the script through `tools/workspace/with-secrets.sh`), refuses a call when the month's
logged spend plus the per-call ceiling would pass the cap in `references/treg-budget.json`, and
appends one line per call to the spend log (`.state/treg/spend.jsonl`, git-ignored). A call whose
cost treg did not report is counted at the per-call ceiling. Interactive MCP or `treg call` use
is not in this log; `treg balance` shows the team total.

Routed endpoints (`treg.<capability>`) get the per-call ceiling as X-Treg-Route-Max-Cost and the
budget's excluded providers as X-Treg-Route-Exclude, so a routed call never spends Sid's own
ScrapeCreators or Apify credits.

Every call also goes through the spend gate (tools/shared/spend_gate.py): data calls are inside the standing treg
budget and are only recorded against the video (video= or CONTENT_VIDEO_ID) and run; image and video generation
routes need a live approval of Sid's and their budget first. A call with an injected transport (tests) skips the gate
unless CONTENT_GATE_DIR points it at a fixture folder.

    python3 -m tools.shared.treg_client spend        # this month's logged spend vs the cap
    python3 -m tools.shared.treg_client --self-test  # offline checks with a fake transport
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from tools.shared.paths import plugin_root

def _plugin_root() -> Path:
    return plugin_root()


def _workspace_root() -> Path:
    return _plugin_root().parent


def _budget_path() -> Path:
    return _plugin_root() / "references" / "treg-budget.json"


def __getattr__(name: str) -> Any:
    if name == "PLUGIN_ROOT":
        return _plugin_root()
    if name == "WORKSPACE_ROOT":
        return _workspace_root()
    if name == "BUDGET_PATH":
        return _budget_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


BASE_URL = "https://treg.to"
RETRY_STATUSES = {409, 429, 500, 502, 503, 504}


class TregError(RuntimeError):
    """A treg call failed. `status`, `detail` and `call_id` say how."""

    def __init__(self, message: str, status: Optional[int] = None, detail: Any = None, call_id: Optional[str] = None):
        super().__init__(message)
        self.status = status
        self.detail = detail
        self.call_id = call_id


class BudgetError(TregError):
    """The call would pass the monthly cap; nothing was sent."""


class Result:
    def __init__(self, body: Any, status: int, cost_micro: Optional[int], call_id: Optional[str], served_by: Optional[str], replayed: bool,
                 headers: Optional[Dict[str, str]] = None, raw: Optional[bytes] = None):
        self.raw = raw   # the response bytes as sent (a downloaded file)
        self.headers = headers or {}   # upstream response headers, lower-case (a YouTube upload's Location, a LinkedIn post's x-restli-id)
        self.body = body
        self.status = status
        self.cost_micro = cost_micro
        self.call_id = call_id
        self.served_by = served_by
        self.replayed = replayed

    @property
    def output(self) -> Any:
        """Routed calls wrap the answer in {output, raw, _treg}; direct calls return it as is."""
        if isinstance(self.body, dict) and "_treg" in self.body and "output" in self.body:
            return self.body["output"]
        return self.body


# Transport: (method, url, headers, body bytes or None, timeout) -> (status, headers, body bytes).
Transport = Callable[[str, str, Dict[str, str], Optional[bytes], float], Tuple[int, Dict[str, str], bytes]]


def _urllib_transport(method: str, url: str, headers: Dict[str, str], body: Optional[bytes], timeout: float) -> Tuple[int, Dict[str, str], bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, {k.lower(): v for k, v in response.headers.items()}, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in (exc.headers or {}).items()}, exc.read() or b""


def load_budget(path: Optional[Path] = None) -> Dict[str, Any]:
    budget = json.loads(Path(path or _budget_path()).read_text(encoding="utf-8"))
    for key in ("monthly_cap_usd", "per_call_max_usd"):
        if not isinstance(budget.get(key), (int, float)) or budget[key] < 0:
            raise TregError(f"treg budget {key} must be a non-negative number")
    return budget


def _spend_log(budget: Dict[str, Any]) -> Path:
    log = Path(budget.get("spend_log", ".state/treg/spend.jsonl")).expanduser()
    return log if log.is_absolute() else _workspace_root() / log


def _month_key(moment: _dt.datetime, budget: Dict[str, Any]) -> str:
    try:
        from zoneinfo import ZoneInfo

        moment = moment.astimezone(ZoneInfo(budget.get("month_timezone", "America/Los_Angeles")))
    except Exception:  # zoneinfo data missing: fall back to UTC months
        moment = moment.astimezone(_dt.timezone.utc)
    return moment.strftime("%Y-%m")


def month_spend_usd(budget: Dict[str, Any], now: Optional[_dt.datetime] = None) -> float:
    """Logged spend this month. Calls with an unreported cost count at the per-call ceiling."""
    month = _month_key(now or _dt.datetime.now(_dt.timezone.utc), budget)
    total_micro = 0
    log = _spend_log(budget)
    for line in log.read_text(encoding="utf-8").splitlines() if log.is_file() else []:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("month") != month:
            continue
        cost = entry.get("cost_micro")
        if isinstance(cost, int):
            total_micro += int(cost)
        elif isinstance(entry.get("ceiling_micro"), int):   # a video clip sent with its own approved ceiling
            total_micro += entry["ceiling_micro"]
        else:
            total_micro += int(budget["per_call_max_usd"] * 1_000_000)
    # Other treg helpers' logs ({"at", "cost_usd"} lines) count against the same monthly cap.
    for other in budget.get("also_count_logs") or []:
        path = Path(other).expanduser()
        path = path if path.is_absolute() else _workspace_root() / path
        for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
            try:
                entry = json.loads(line)
                at = _dt.datetime.fromisoformat(str(entry["at"]).replace("Z", "+00:00"))
                cost_usd = float(entry.get("cost_usd") or 0)
            except (ValueError, KeyError, TypeError):
                continue
            if _month_key(at, budget) == month:
                total_micro += int(round(cost_usd * 1_000_000))
    return total_micro / 1_000_000


def _log(budget: Dict[str, Any], entry: Dict[str, Any]) -> None:
    log = _spend_log(budget)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")


# treg routes that generate media: the gate's image / video buckets, which need Sid's approval
VIDEO_GEN = re.compile(r"seedance|\bveo|wan-?2|kling|hailuo|runway|text-to-video|image-to-video|video[._-]?gen", re.I)
IMAGE_GEN = re.compile(r"gpt-image|seedream|nano-banana|imagen|flux|gemini[._-]?image|text-to-image|image[._-]?(gen|edit)", re.I)


def meta_header(caller: str) -> str:
    """The X-Treg-Meta value that tags a call with its caller, so `treg usage --by skill` (and
    tools.analytics.treg_spend) can say where the money went. One rule for every path: treg_client, the
    `treg call` wrapper (tools.shared.treg) and the agent Bash hook (tools/workspace/hooks/treg_tag.py)."""
    return "skill=" + re.sub(r"[^A-Za-z0-9._:-]", ":", caller.strip() or "unknown")


def gate_provider(endpoint: str) -> str:
    if VIDEO_GEN.search(endpoint):
        return "video"
    if IMAGE_GEN.search(endpoint):
        return "image"
    return "treg"


def _cli_token() -> Optional[str]:
    """The treg CLI's own sign-in (~/.treg/config.json, mode 600), so treg calls work without 1Password
    (Sid, 2026-10-18: approving 1Password for every run is not workable). TREG_TOKEN still wins when set."""
    path = Path(os.environ.get("TREG_CONFIG") or Path.home() / ".treg/config.json").expanduser()
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("token") or None
    except (OSError, ValueError):
        return None


def call(
    endpoint: str,
    *,
    caller: str,
    method: str = "POST",
    query: Optional[Dict[str, Any]] = None,
    data: Optional[Dict[str, Any]] = None,
    timeout: float = 240.0,
    budget: Optional[Dict[str, Any]] = None,
    transport: Optional[Transport] = None,
    token: Optional[str] = None,
    now: Optional[_dt.datetime] = None,
    prefer: Optional[str] = None,
    extra_headers: Optional[Dict[str, str]] = None,
    raw_body: Optional[bytes] = None,
    content_type: Optional[str] = None,
    video: Optional[str] = None,
    decision_type: Optional[str] = None,
    ceiling_usd: Optional[float] = None,
    ticket: Any = None,
) -> Result:
    """Call one treg catalog endpoint by id. Raises BudgetError before sending, TregError on failure.

    `ceiling_usd` and `ticket` are for video generation routes only (Sid, 2026-12-17: a treg video call's ceiling
    is its quoted price that the spend gate approved, inside the monthly cap). `ticket` is the spend-gate ticket
    the provider layer already holds for this clip; with it this function does not ask the gate again and leaves
    the recording to the layer, so one clip is approved and recorded once. Its free status checks and download
    pass the same ticket with a ceiling of 0."""
    budget = budget or load_budget()
    token = token or os.environ.get("TREG_TOKEN") or _cli_token()
    if not token:
        raise TregError("TREG_TOKEN is not set; run the script through tools/workspace/with-secrets.sh")
    moment = now or _dt.datetime.now(_dt.timezone.utc)
    spent = month_spend_usd(budget, moment)
    ceiling = float(budget["per_call_max_usd"])
    if ceiling_usd is not None or ticket is not None:
        if gate_provider(endpoint) != "video":
            raise TregError(f"only video generation routes may set their own ceiling or bring a gate ticket, not {endpoint}")
        if ticket is not None and not callable(getattr(ticket, "record", None)):
            raise TregError("ticket must be a spend-gate ticket")
        if ceiling_usd is not None:
            if ceiling_usd < 0:
                raise TregError("ceiling_usd cannot be negative")
            ceiling = float(ceiling_usd)
    if spent + ceiling > float(budget["monthly_cap_usd"]) + 1e-9:
        raise BudgetError(
            f"treg monthly cap reached: ${spent:.4f} logged this month, cap ${budget['monthly_cap_usd']:.2f}; "
            "nothing was sent. Ask Sid before raising the cap in references/treg-budget.json."
        )
    layer_ticket, ticket = ticket, None
    if layer_ticket is None and (transport is None or os.environ.get("CONTENT_GATE_DIR")):
        from tools.shared import spend_gate
        provider = gate_provider(endpoint)
        try:
            ticket = spend_gate.authorize(provider, ceiling, caller=caller, video=video or spend_gate.infer_video(),
                                          decision_type=decision_type or ("treg_data" if provider == "treg" else provider))
        except spend_gate.GateRefused as exc:   # a BudgetError, so callers stop the way they do at the cap
            raise BudgetError(f"spend gate refused {endpoint}, nothing was sent. Ask Sid: {exc.ask}") from exc

    if "?" in endpoint:   # an upload URL with its own query string: send it as params, as the treg CLI does
        endpoint, _, inline = endpoint.partition("?")
        query = {**dict(urllib.parse.parse_qsl(inline, keep_blank_values=True)), **(query or {})}
    url = f"{BASE_URL}/call/{endpoint}"   # a catalog id, a tool and its path ("linkedin/rest/images"), or a full upstream URL
    if query:
        url += "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None}, doseq=True)
    key = uuid.uuid4().hex
    headers = {
        "X-Treg-Token": token,
        "Idempotency-Key": key,
        "X-Treg-Meta": meta_header(caller),
        "Accept": "application/json",
        "User-Agent": "youtube-content-studio/treg_client",
    }
    for name, value in (extra_headers or {}).items():   # upstream headers a vendor requires (LinkedIn-Version ...)
        if not name.lower().startswith("x-treg-"):
            headers[name] = value
    if endpoint.endswith("result.retrieve"):
        headers["Accept"] = "*/*"   # the finished file itself, not JSON
    if endpoint.startswith("treg."):
        headers["X-Treg-Route-Max-Cost"] = f"{ceiling:g}"
        excluded = budget.get("excluded_providers") or []
        if excluded:
            headers["X-Treg-Route-Exclude"] = ",".join(excluded)
        if prefer:
            headers["X-Treg-Route-Prefer"] = prefer
    body = None
    if raw_body is not None:   # file bytes for an upload leg (video, image), sent as is
        body = raw_body
        headers["Content-Type"] = content_type or "application/octet-stream"
    elif data is not None and method.upper() != "GET":
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"

    send = transport or _urllib_transport
    attempts = 0
    while True:
        attempts += 1
        try:
            status, response_headers, raw = send(method.upper(), url, headers, body, timeout)
        except (OSError, urllib.error.URLError) as exc:
            status, response_headers, raw = 0, {}, str(exc).encode("utf-8")
        if (status == 0 or status in RETRY_STATUSES) and attempts < 3:
            wait = 5.0
            try:
                wait = float(json.loads(raw.decode("utf-8")).get("detail", {}).get("retry_after_s", wait))
            except Exception:
                wait = float(response_headers.get("retry-after", wait) or wait)
            time.sleep(min(max(wait, 1.0), 30.0))
            continue
        break

    try:
        parsed: Any = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        parsed = raw.decode("utf-8", "replace")
    cost_header = response_headers.get("x-treg-cost-micro")
    cost_micro: Optional[int] = int(cost_header) if cost_header and cost_header.lstrip("-").isdigit() else None
    if cost_micro is None and isinstance(parsed, dict):
        charged = (parsed.get("_treg") or {}).get("charged_micro") if isinstance(parsed.get("_treg"), dict) else None
        if charged is None and isinstance(parsed.get("detail"), dict):
            charged = parsed["detail"].get("charged_micro")
        cost_micro = int(charged) if isinstance(charged, int) else None
    if cost_micro is None and (status == 0 or status >= 500):
        cost_micro = 0  # treg bills nothing for a 5xx, timeout or network error
    if cost_micro is None and 400 <= status < 500 and isinstance(parsed, dict) and "detail" in parsed:
        cost_micro = 0  # treg's own refusal ({"detail": ...}) happens before the provider is called
    call_id = response_headers.get("x-treg-call-id")
    served_by = response_headers.get("x-treg-served-by")
    if not served_by and isinstance(parsed, dict) and isinstance(parsed.get("_treg"), dict):
        served_by = parsed["_treg"].get("served_by")
    replayed = response_headers.get("x-treg-idempotent-replay") == "true"
    _log(
        budget,
        {
            "at": moment.astimezone(_dt.timezone.utc).isoformat().replace("+00:00", "Z"),
            "month": _month_key(moment, budget),
            "caller": caller,
            "endpoint": endpoint,
            "status": status,
            "cost_micro": cost_micro,
            "call_id": call_id,
            "served_by": served_by,
            "replayed": replayed,
            **({"ceiling_micro": int(round(ceiling * 1_000_000))} if ceiling_usd is not None else {}),
        },
    )
    if ticket is not None and cost_micro != 0:   # free calls (posting, refusals, 5xx) stay out of the spend ledger
        ticket.record(ceiling if cost_micro is None else cost_micro / 1_000_000, estimated=cost_micro is None,
                      endpoint=endpoint, status=status, call_id=call_id, served_by=served_by)
    if not 200 <= status < 300:
        # treg's own refusals carry "detail"; a provider's error comes back as the provider's body (e.g. {"error": {...}})
        detail = (parsed.get("detail") or parsed.get("error") or parsed) if isinstance(parsed, dict) else parsed
        raise TregError(f"treg {endpoint} returned HTTP {status}: {str(detail)[:300]}", status, detail, call_id)
    return Result(parsed, status, cost_micro, call_id, served_by, replayed, response_headers, raw)


def _self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        budget = {"monthly_cap_usd": 0.009, "per_call_max_usd": 0.004, "excluded_providers": ["scrapecreators"],
                  "spend_log": str(Path(folder) / "spend.jsonl"), "month_timezone": "America/Los_Angeles"}
        seen: List[Dict[str, str]] = []

        def fake(method: str, url: str, headers: Dict[str, str], body: Optional[bytes], timeout: float):
            seen.append(headers)
            payload = {"output": {"ok": True}, "_treg": {"served_by": "crawl4ai.x", "charged_micro": 900}}
            return 200, {"x-treg-cost-micro": "900", "x-treg-call-id": "c1"}, json.dumps(payload).encode()

        when = _dt.datetime(2026, 10, 17, 12, tzinfo=_dt.timezone.utc)
        result = call("treg.x.user.posts", caller="self-test", data={"username": "a"}, budget=budget, transport=fake, token="t", now=when)
        assert result.output == {"ok": True} and result.cost_micro == 900, result.body
        assert seen[0]["X-Treg-Route-Exclude"] == "scrapecreators" and seen[0]["X-Treg-Route-Max-Cost"] == "0.004"
        call("crawl4ai.x.user.posts", caller="self-test", data={}, budget=budget, transport=fake, token="t", now=when)
        assert "X-Treg-Route-Exclude" not in seen[1], "direct ids must not carry routing headers"
        assert abs(month_spend_usd(budget, when) - 0.0018) < 1e-9

        def unknown_cost(method, url, headers, body, timeout):
            return 200, {}, b"{}"

        call("x.y", caller="self-test", data={}, budget=budget, transport=unknown_cost, token="t", now=when)
        assert abs(month_spend_usd(budget, when) - 0.0058) < 1e-9, "unreported cost counts at the ceiling"
        try:
            call("x.y", caller="self-test", data={}, budget=budget, transport=fake, token="t", now=when)
        except BudgetError:
            pass
        else:
            raise AssertionError("cap should refuse the fourth call")
        next_month = _dt.datetime(2026, 11, 15, tzinfo=_dt.timezone.utc)
        assert month_spend_usd(budget, next_month) == 0.0

        def refused(method, url, headers, body, timeout):
            return 422, {"x-treg-call-id": "c9"}, json.dumps({"detail": {"error": "identity_incomplete", "charged_micro": 0}}).encode()

        try:
            call("treg.x.user.posts", caller="self-test", data={}, budget=budget, transport=refused, token="t", now=next_month)
        except TregError as exc:
            assert exc.status == 422 and exc.call_id == "c9"
        else:
            raise AssertionError("4xx must raise")
        assert month_spend_usd(budget, next_month) == 0.0, "a refused call that charged nothing costs nothing"

        def refused_text(method, url, headers, body, timeout):
            assert re.fullmatch(r"skill=[A-Za-z0-9._:-]+", headers["X-Treg-Meta"]), headers["X-Treg-Meta"]
            return 422, {}, json.dumps({"detail": "bad meta"}).encode()

        try:
            call("treg.x.user.posts", caller="research/collector", data={}, budget=budget, transport=refused_text, token="t", now=next_month)
        except TregError:
            pass
        assert month_spend_usd(budget, next_month) == 0.0, "a treg refusal with a text detail costs nothing"

        # Video generation: its own approved ceiling, counted against the monthly cap; no other route may set one.
        roomy = {**budget, "monthly_cap_usd": 1.0, "spend_log": str(Path(folder) / "video.jsonl")}

        class FakeTicket:
            recorded: List[float] = []

            def record(self, amount, **_):
                self.recorded.append(amount)

        ticket = FakeTicket()
        call("openrouter.video-gen.seedance-2-5", caller="self-test", data={}, budget=roomy, transport=unknown_cost,
             token="t", now=when, ceiling_usd=0.42, ticket=ticket)
        assert abs(month_spend_usd(roomy, when) - 0.42) < 1e-9, "an unreported video cost counts at its own ceiling"
        assert ticket.recorded == [], "with the layer's ticket the layer records, not this client"
        call("openrouter.video-gen.task.status", caller="self-test", method="GET", query={"id": "j"}, budget=roomy,
             transport=unknown_cost, token="t", now=when, ceiling_usd=0.0, ticket=ticket)
        assert abs(month_spend_usd(roomy, when) - 0.42) < 1e-9, "a free status check adds nothing"
        for bad in ({"ceiling_usd": 5.0}, {"ticket": ticket}):
            try:
                call("treg.x.user.posts", caller="self-test", data={}, budget=roomy, transport=fake, token="t", now=when, **bad)
            except TregError as exc:
                assert "only video generation routes" in str(exc)
            else:
                raise AssertionError("a data route must not set its own ceiling or skip the gate")
        try:
            call("openrouter.video-gen.seedance-2-5", caller="self-test", data={}, budget=roomy, transport=fake, token="t",
                 now=when, ceiling_usd=0.9, ticket=ticket)
        except BudgetError:
            pass
        else:
            raise AssertionError("a clip that would pass the monthly cap is refused before sending")
        try:
            call("openrouter.video-gen.seedance-2-5", caller="self-test", data={}, budget=roomy, transport=fake, token="t",
                 now=when, ceiling_usd=0.1, ticket=object())
        except TregError as exc:
            assert "spend-gate ticket" in str(exc)
        else:
            raise AssertionError("anything that is not a gate ticket is refused")
    print(json.dumps({"ok": True, "self_test": "treg_client"}))
    return 0


def main(argv: List[str]) -> int:
    if "--self-test" in argv:
        return _self_test()
    if argv[:1] == ["spend"]:
        budget = load_budget()
        spent = month_spend_usd(budget)
        print(json.dumps({"month_spend_usd": round(spent, 6), "monthly_cap_usd": budget["monthly_cap_usd"],
                          "remaining_usd": round(budget["monthly_cap_usd"] - spent, 6), "spend_log": str(_spend_log(budget))}))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
