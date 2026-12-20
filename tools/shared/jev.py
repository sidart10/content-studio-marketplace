"""TypeSafe Jev calls: one pinned model, a response cache, retries and a call log.

Jev answers typed questions about a piece of text (`state`): `choice` (one option from up to 255, with a
probability per option and a confidence), `noul` (probability of yes) and `score` (ordered levels). It never
writes text. Code keeps the rules, thresholds and side effects; a Jev answer is one input to them, and anything
under a task's measured threshold goes to Claude or Sid as before (plan:
workspace/1-Projects/PROJ-2026-07-youtube-content-system/jev-classifier-plan.md).

The key is `JEV_KEY` in the 1Password Environment "AI Agents" (`TYPESAFE_API_KEY` also works); run callers
through `tools/workspace/with-secrets.sh`. Never send footage transcripts or family speech: Jev is a cloud service and the
footage bank's consent gate denies cloud processing by default.

    from tools.shared import jev
    ans = jev.ask({"comment": text}, {"kind": jev.choice("Which kind of comment is `comment`?", {...})},
                  caller="social-reply:sort")
    ans.answers["kind"]["choice"], ans.answers["kind"]["confidence"]

    python3 -m tools.shared.jev --self-test   # offline checks with a fake transport
"""

from __future__ import annotations

import concurrent.futures as _cf
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from tools.shared.paths import repo_root

REPO = repo_root()
URL = os.environ.get("TYPESAFE_BASE_URL", "https://api.typesafe.ai").rstrip("/") + "/v1/systemone"
MODEL = "jev-1.13.0"            # pinned: thresholds are tuned per model version, so never an alias
USD_PER_INPUT_TOKEN = 0.042 / 1_000_000   # TypeSafe models page, 2026-10-18; output tokens are free
CACHE = Path(os.environ.get("JEV_CACHE_DIR") or Path.home() / ".cache/content-agent/jev")
LOG = REPO / ".state/jev/calls.jsonl"     # git-ignored
RETRY_STATUS = {429, 529}

Transport = Callable[[bytes, Dict[str, str], float], Tuple[int, bytes]]


class JevError(RuntimeError):
    def __init__(self, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.status = status


class Answer:
    def __init__(self, body: Dict[str, Any], seconds: float, cached: bool):
        self.body = body
        self.answers: Dict[str, Dict[str, Any]] = body.get("answers", {})
        self.model: str = body.get("model", "")
        self.input_tokens: int = int((body.get("usage") or {}).get("input_tokens") or 0)
        self.cost_usd = self.input_tokens * USD_PER_INPUT_TOKEN
        self.seconds = seconds
        self.cached = cached


def choice(instructions: Any, criteria: Dict[str, Any]) -> Dict[str, Any]:
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


def noul(instructions: Any, true: Optional[str] = None, false: Optional[str] = None) -> Dict[str, Any]:
    q: Dict[str, Any] = {"type": "noul", "instructions": instructions}
    if true or false:
        q["criteria"] = {k: v for k, v in (("true", true), ("false", false)) if v}
    return q


def score(instructions: Any, levels: List[Any]) -> Dict[str, Any]:
    return {"type": "score", "instructions": instructions, "criteria": levels}


def question_hash(questions: Dict[str, Any], model: str = MODEL) -> str:
    """Identifies a question set: changing any wording changes it, so old results never mix with new ones."""
    return hashlib.sha256(json.dumps([model, questions]).encode()).hexdigest()[:12]   # order-sensitive, like the request


def _key() -> str:
    key = (os.environ.get("JEV_KEY") or os.environ.get("TYPESAFE_API_KEY") or "").strip()
    if not key:
        raise JevError("JEV_KEY is not set; run through tools/workspace/with-secrets.sh (1Password Environment 'AI Agents')")
    return key


def _urllib(body: bytes, headers: Dict[str, str], timeout: float) -> Tuple[int, bytes]:
    req = urllib.request.Request(URL, body, headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def ask(state: Any, questions: Dict[str, Any], *, caller: str, model: str = MODEL, cache: bool = True,
        timeout: float = 20.0, transport: Optional[Transport] = None, log: Optional[Path] = LOG) -> Answer:
    """One request: every question in `questions` is answered about the same `state`."""
    payload = json.dumps({"model": model, "state": state, "questions": questions}).encode()   # never sort: option order is part of the question
    digest = hashlib.sha256(payload).hexdigest()
    path = CACHE / f"{digest}.json"
    if cache and path.is_file():
        return Answer(json.loads(path.read_text(encoding="utf-8")), 0.0, True)
    headers = {"Authorization": f"Bearer {_key()}", "Content-Type": "application/json"}
    send = transport or _urllib
    started = time.perf_counter()
    for attempt in range(5):
        status, raw = send(payload, headers, timeout)
        if status not in RETRY_STATUS:
            break
        time.sleep(min(2 ** attempt, 16))
    seconds = time.perf_counter() - started
    if status != 200:
        raise JevError(f"jev {status}: {raw[:300].decode('utf-8', 'replace')}", status)
    body = json.loads(raw)
    result = Answer(body, seconds, False)
    if cache:
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(body), encoding="utf-8")
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "caller": caller,
                                     "model": result.model, "questions": question_hash(questions, model),
                                     "input_tokens": result.input_tokens, "cost_usd": round(result.cost_usd, 8),
                                     "ms": round(seconds * 1000)}) + "\n")
    return result


def ask_many(jobs: Iterable[Tuple[Any, Dict[str, Any]]], *, caller: str, workers: int = 8, **kw: Any) -> List[Answer]:
    """Run (state, questions) jobs concurrently; results keep the input order."""
    jobs = list(jobs)
    with _cf.ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda job: ask(job[0], job[1], caller=caller, **kw), jobs))


def _self_test() -> int:
    import tempfile
    global CACHE
    calls: List[bytes] = []

    def fake(body: bytes, headers: Dict[str, str], timeout: float) -> Tuple[int, bytes]:
        calls.append(body)
        if len(calls) == 1:
            return 429, b"busy"
        q = json.loads(body)["questions"]
        return 200, json.dumps({"model": MODEL, "usage": {"input_tokens": 1000},
                                "answers": {k: {"type": "noul", "noul": 0.9} for k in q}}).encode()

    os.environ.setdefault("JEV_KEY", "test-key")
    with tempfile.TemporaryDirectory() as tmp:
        CACHE = Path(tmp) / "cache"
        log = Path(tmp) / "calls.jsonl"
        a = ask("hi", {"x": noul("Is it a greeting?")}, caller="self-test", transport=fake, log=log)
        assert a.answers["x"]["noul"] == 0.9 and len(calls) == 2, "retries a 429 once, then answers"
        assert abs(a.cost_usd - 0.000042) < 1e-12
        b = ask("hi", {"x": noul("Is it a greeting?")}, caller="self-test", transport=fake, log=log)
        assert b.cached and len(calls) == 2, "second identical call is served from the cache"
        assert len(log.read_text().splitlines()) == 1, "cached answers are not logged as calls"
        assert question_hash({"x": noul("a")}) != question_hash({"x": noul("b")})
        fwd, rev = choice("q", {"a": None, "b": None}), choice("q", {"b": None, "a": None})
        assert question_hash({"x": fwd}) != question_hash({"x": rev}), "option order is part of the question"
    print("jev self-test: ok")
    return 0


if __name__ == "__main__":
    sys.exit(_self_test() if "--self-test" in sys.argv else (print(__doc__) or 0))
