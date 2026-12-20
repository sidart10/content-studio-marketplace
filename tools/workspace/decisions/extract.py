"""Read a Claude Code transcript (JSONL) and pull out the decision-log entries (#48).

What counts as Sid's words: a user message the desktop app tagged `origin.kind == "human"`, an AskUserQuestion answer
(his tap), or, in hosts that don't tag messages (cloud, CLI), a plain user message with no app markers. Never Sid's:
messages from another session (`origin.kind == "peer"`, a `<cross-session-message>`, the first prompt of a session
started from another session), fired runs (`<scheduled-task>`, a routine prompt that starts with the run lock),
task notifications, system reminders, compaction summaries and terminal commands. A relayed message that carries an
approval is logged as `relayed` with `counts_as_sid: false`, so the improver can see it but nothing earns from it.

Entry kinds: ask, answer, correction, block, status_ping, relayed. The schema is in docs/decision-log.md.
Standard library only; never raises on a malformed line.
"""
from __future__ import annotations

import hashlib
import json
import re

from tools.workspace.decisions.autonomy import classify_type

SCHEMA = 1

TAG_BLOCKS = re.compile(r"<(system-reminder|pasted_content|artifact-content-authored-by-others)[^>]*>.*?</\1>"
                        r"|<artifact-content-authored-by-others/>", re.S)
NOT_WORDS = re.compile(r"^\s*<(bash-input|bash-stdout|bash-stderr|local-command-|command-name|command-message|"
                       r"task-notification|scheduled-task|cross-session-message|side-sessions-event|ci-monitor-event|"
                       r"teammate-message)")
FIRED = re.compile(r"<scheduled-task\b|This is an automated run of a scheduled task|"
                   r"tools\.workspace\.routines start ")
RELAYED = re.compile(r"<cross-session-message\b|^Another Claude session sent a message|"
                     r"\(from the session that started this one\)|^Background \(from the session", re.M)
SKIPPED = re.compile(r"^\[User did not answer this question")
SUMMARY = re.compile(r"^This session is being continued from a previous conversation")

APPROVE = re.compile(r"^\W*(y|yes|yeah|yea|yep|yup|ok|okay|k|sure|go|go ahead|go for it|do it|send it|ship it|"
                     r"approved?|approve|lgtm|looks good|sounds good|perfect|great|fine|good|cool|done|proceed|"
                     r"continue|carry on|lock it|👍)\b", re.I)
DECLINE = re.compile(r"^\W*(no|nope|nah|not now|not yet|stop|hold|wait|don'?t|cancel|later|skip|pass)\b", re.I)
CORRECTION = re.compile(r"^\W*(no\b|nope\b|wrong\b|not like that|that'?s (not|wrong)|i said\b|i told you|"
                        r"why (did|are|is|would) you|don'?t\b|stop\b|instead\b)"
                        r"|\b(i said|i told you|not what i|you missed|you forgot|still (wrong|not)|same mistake|"
                        r"should(n'?t)? have|again\?|i already said|we talked about)\b", re.I)
STATUS = re.compile(r"\b(what'?s going on|whats going on|wh?at is going on|where are we|any updates?|"
                    r"what'?s the status|status\b|how'?s it going|how is it going|is it (done|ready|finished)|"
                    r"are (we|you|they) (done|finished|ready)|what happened|progress\?|where is (it|the)|"
                    r"finished (yet|now)|ready (yet|now)|still (working|running)|what'?s happening)", re.I)
BLOCKERS = (
    ("classifier", re.compile(r"Permission for this action was denied by the Claude Code auto")),
    ("builtin", re.compile(r"Permission for this command was denied by a built-in")),
    ("sid_rejected", re.compile(r"The user doesn't want to proceed with this tool use")),
    ("hook", re.compile(r"hook error|blocked by .*hook|Hook .*denied|guard:", re.I)),
    ("remote_control", re.compile(r"The user is working over Remote Control")),
)


def _id(session: str, uuid: str, kind: str, n: int = 0) -> str:
    return hashlib.sha1(f"{session}:{uuid}:{kind}:{n}".encode()).hexdigest()[:16]


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", TAG_BLOCKS.sub(" ", text)).strip()


def words(text: str) -> int:
    return len(re.findall(r"\S+", text))


def question_of(text: str) -> str:
    """The trailing question sentences of the agent's prose, which decide its type."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    out = []
    for p in reversed(parts):
        if not p.endswith("?"):
            break
        out.insert(0, p)
    return " ".join(out) or text[-300:]


def verdict(answer: str, options: list[str] | None = None, recommended: str | None = None) -> str:
    """approve_recommended | approve | decline | pick | other."""
    a = answer.strip()
    if recommended and a.lower() == recommended.lower():
        return "approve_recommended"
    if options:
        low = [o.lower() for o in options]
        if a.lower() in low:
            # a tapped option: its own words decide (a "No" or "Not yet" button is a decline)
            if DECLINE.match(a):
                return "decline"
            return "approve" if APPROVE.match(a) else "pick"
    if DECLINE.match(a):
        return "decline"
    if APPROVE.match(a):
        return "approve"
    return "other"


class State:
    """What carries over between end-of-turn runs of one session: the open ask and the session's source flags."""

    def __init__(self, data: dict | None = None):
        d = data or {}
        self.open_ask: dict | None = d.get("open_ask")
        self.pending: dict = d.get("pending", {})          # AskUserQuestion tool_use_id -> ask entries
        self.tools: dict = d.get("tools", {})              # tool_use_id -> short label, for blocks
        self.fired: bool = d.get("fired", False)
        self.seen_first: bool = d.get("seen_first", False)
        self.last_text: dict | None = d.get("last_text")   # the agent's latest prose, for plain-text asks

    def dump(self) -> dict:
        tools = dict(list(self.tools.items())[-200:])
        return {"open_ask": self.open_ask, "pending": self.pending, "tools": tools, "fired": self.fired,
                "seen_first": self.seen_first, "last_text": self.last_text}


def source_of(rec: dict, text: str, state: State) -> str:
    """sid | relayed | fired | system for one user text message."""
    origin = rec.get("origin") if isinstance(rec.get("origin"), dict) else None
    first = not state.seen_first
    state.seen_first = True
    if FIRED.search(text) or (origin or {}).get("subkind") == "scheduled-trigger":
        state.fired = True
        return "fired"
    if state.fired:
        return "fired"
    if (origin or {}).get("kind") == "peer" or RELAYED.search(text):
        return "relayed"
    if rec.get("isMeta") or rec.get("isCompactSummary") or SUMMARY.search(text) or NOT_WORDS.search(text):
        return "system"
    if origin is not None:
        return "sid" if origin.get("kind") == "human" else "system"
    if rec.get("entrypoint") == "claude-desktop":
        # the desktop app tags everything Sid types; an untagged first prompt came from another session
        return "relayed" if first else "system"
    return "sid" if clean(text) else "system"


def _ask_entry(base: dict, uuid: str, n: int, question: str, header: str = "", options=None,
               recommended=None, channel: str = "plain") -> dict:
    return {**base, "id": _id(base["session"], uuid, "ask", n), "kind": "ask", "channel": channel,
            "decision_type": classify_type(f"{header} {question}"), "header": header or None,
            "words": question[:600], "options": options or None, "recommended": recommended}


def _answer_entry(base: dict, uuid: str, n: int, ask: dict, answer: str, source: str) -> dict:
    v = "skipped" if SKIPPED.search(answer) else verdict(answer, ask.get("options"), ask.get("recommended"))
    return {**base, "id": _id(base["session"], uuid, "answer", n), "kind": "answer", "ask_id": ask["id"],
            "ask_at": ask["at"], "decision_type": ask["decision_type"], "words": answer[:600], "source": source,
            "verdict": v, "approval": v in ("approve", "approve_recommended"),
            "correction": bool(CORRECTION.search(answer)) and v not in ("approve_recommended", "skipped"),
            "counts_as_sid": True, "word_count": words(answer)}


def entries_from(records: list[dict], session: str, host: str, state: State) -> list[dict]:
    """Turn transcript records (already parsed) into entries; `state` carries the open ask across calls."""
    out: list[dict] = []
    for rec in records:
        if not isinstance(rec, dict) or rec.get("isSidechain"):
            continue
        kind, uuid, at = rec.get("type"), rec.get("uuid") or "", rec.get("timestamp") or ""
        msg = rec.get("message") if isinstance(rec.get("message"), dict) else {}
        base = {"schema": SCHEMA, "session": session, "host": host, "at": at, "uuid": uuid}
        content = msg.get("content")
        if kind == "assistant" and isinstance(content, list):
            for i, b in enumerate(content):
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and b.get("text", "").strip():
                    state.last_text = {"text": b["text"].strip()[-900:], "uuid": uuid, "at": at}
                if b.get("type") != "tool_use":
                    continue
                name, inp, tid = b.get("name", ""), b.get("input") or {}, b.get("id", "")
                label = inp.get("command") or inp.get("file_path") or inp.get("url") or ""
                state.tools[tid] = f"{name}: {str(label)[:140]}".rstrip(": ")
                if name == "AskUserQuestion":
                    asks = []
                    for n, q in enumerate(inp.get("questions") or []):
                        opts = [o.get("label", "") for o in q.get("options") or [] if isinstance(o, dict)]
                        rec_opt = next((o for o in opts if "(recommended)" in o.lower()), opts[0] if opts else None)
                        e = _ask_entry(base, uuid, i * 10 + n, q.get("question", ""), q.get("header", ""), opts,
                                       rec_opt, "ask_user_question")
                        out.append(e)
                        asks.append(e)
                    state.pending[tid] = asks
                    state.last_text = None
                elif name.endswith("wrap_up") and inp.get("ask"):
                    labels = [a.get("label") for a in inp.get("actions") or [] if isinstance(a, dict) and a.get("label")]
                    e = _ask_entry(base, uuid, i, inp["ask"], "", labels, labels[0] if labels else None, "wrap_up")
                    out.append(e)
                    state.open_ask, state.last_text = e, None
            continue
        if kind != "user":
            continue
        if isinstance(content, list):
            for i, b in enumerate(content):
                if not isinstance(b, dict) or b.get("type") != "tool_result":
                    continue
                tid = b.get("tool_use_id", "")
                body = b.get("content")
                body = body if isinstance(body, str) else _text(body) or json.dumps(body)[:400]
                if tid in state.pending:
                    asks = state.pending.pop(tid)
                    got = (rec.get("toolUseResult") or {}).get("answers") if isinstance(rec.get("toolUseResult"), dict) else None
                    for n, ask in enumerate(asks):
                        if b.get("is_error"):
                            ans = "(declined the question)"
                        else:
                            ans = (got or {}).get(ask["words"]) if got else None
                            if ans is None:
                                m = re.search(re.escape(ask["words"][:80]) + r'.*?"="(.*?)"(?:, "|\. You can)', body, re.S)
                                ans = m.group(1) if m else ""
                        if isinstance(ans, list):          # a multi-select answer
                            ans = ", ".join(str(x) for x in ans)
                        ans = str(ans)
                        if state.fired:
                            continue
                        e = _answer_entry({**base, "at": at}, uuid, i * 10 + n, ask, ans, "sid_tapped")
                        if b.get("is_error"):
                            e["verdict"], e["approval"] = "decline", False
                        out.append(e)
                    continue
                if b.get("is_error"):
                    for who, pat in BLOCKERS:
                        if pat.search(body[:400]):
                            out.append({**base, "id": _id(session, uuid, "block", i), "kind": "block", "blocker": who,
                                        "tool": state.tools.get(tid, ""), "words": body[:300],
                                        "decision_type": classify_type(state.tools.get(tid, "")),
                                        "counts_as_sid": who == "sid_rejected"})
                            break
            text = _text(content)
            if not text.strip():
                continue
        else:
            text = content if isinstance(content, str) else ""
        src = source_of(rec, text, state)
        said = clean(text)
        if src == "relayed":
            if said and (APPROVE.search(said) or re.search(r"\b(approved?|ok(ay)?|yes|send it)\b", said, re.I)):
                out.append({**base, "id": _id(session, uuid, "relayed"), "kind": "relayed", "words": said[:600],
                            "decision_type": classify_type(said[:600]), "counts_as_sid": False,
                            "source": "relayed"})
            continue
        if src != "sid" or not said:
            continue
        ask = state.open_ask
        if ask is None and state.last_text and state.last_text["text"].rstrip().endswith("?"):
            # a question asked in prose at the end of the agent's message
            lt = state.last_text
            ask = _ask_entry({**base, "at": lt["at"]}, lt["uuid"], 99, lt["text"][-600:])
            ask["decision_type"] = classify_type(question_of(lt["text"]))
            out.append(ask)
        state.open_ask, state.last_text = None, None
        if ask is not None:
            out.append(_answer_entry(base, uuid, 0, ask, said, "sid_typed"))
        elif words(said) <= 30 and STATUS.search(said):
            out.append({**base, "id": _id(session, uuid, "status_ping"), "kind": "status_ping", "words": said[:600],
                        "counts_as_sid": True})
        elif CORRECTION.search(said):
            out.append({**base, "id": _id(session, uuid, "correction"), "kind": "correction", "words": said[:600],
                        "decision_type": classify_type(said[:600]), "counts_as_sid": True})
    return out
