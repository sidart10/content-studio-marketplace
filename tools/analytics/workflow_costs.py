"""Local shortlist from observed delegated jobs. No raw descriptions or tool text leave the reader."""
from __future__ import annotations

from collections import Counter, defaultdict
import datetime as dt
import json
from pathlib import Path
import re
from statistics import median

from tools.analytics import video_costs as vc
from tools.analytics.usage_reconciliation import opaque

SPECIALISTS = {
    "motion-critic": "Motion review",
    "editorial-reviewer": "Script review",
    "writing-critic": "Writing critique",
    "cut-reviewer": "Cut review",
    "content-researcher": "Content research",
    "content-scriptwriter": "Script drafting",
    "thumbnail-critic": "Thumbnail review",
}
READ_THRESHOLDS = (64_000, 128_000, 200_000)
# Only a complete, unconditional sleep loop. Never match a bounded wait, readiness test or quoted example.
IDLE_LOOP = re.compile(r"\s*(?:until\s+false|while\s+(?:true|:))\s*;\s*do\s+sleep\s+\d+(?:\.\d+)?s?\s*;\s*done\s*;?\s*")
EXPERIMENT = re.compile(r"\b(?:pilot|experiment|trial|benchmark|practice|fixture|bake.off|prototype|evals?|replays?)\b", re.I)
MOTION = re.compile(r"\b(?:animat\w*|scenes?|style[ -]?frames?|restage|cards?|motion graphics|critic.prep|"
                    r"vetoes|rebuild [bs]\d+|office kit|series hub)\b", re.I)
MIXED = re.compile(r"\b(?:rough cut|words round|through handoff|continue build|video build|build .* video)\b", re.I)
REPO_SHORT = re.compile(r"repo short:\s*([a-z0-9-]+)", re.I)
# A signal counts once per tool action. File reads alone cannot establish production.
SIGNALS = {
    "motion": re.compile(r"assets/motion/|\btools[./]motion[./](?:mmg|runtime)\b"),
    "edit": re.compile(r"exports/review/|\btools[./]editing[./]|\bedit/(?:composition|cut|timeline)"),
    "script": re.compile(r"\bscript\.md\b|validate_short_script"),
    "visual_plan": re.compile(r"visual[-_]plan|plan-short-visuals"),
    "localize": re.compile(r"hinglish|\btools[./]localize[./]", re.I),
    "maintenance": re.compile(r"\btools[./]testing[./]|\bstudio-plugin/evals/"),
}


def classify(role: str, description: str, signals: Counter):
    """Keep recurring candidates separate from experiments, general work and mixed deliverables."""
    if EXPERIMENT.search(description):
        return None, "Experiment or pilot"
    if role == "motion-critic" and not signals["motion"]:
        return None, "Unconfirmed motion review"
    if role in SPECIALISTS:
        return SPECIALISTS[role], "dedicated_role"
    if signals["maintenance"]:
        return None, "Testing or upkeep"
    if role not in {"general-purpose", "fork", "claude"}:
        return None, "Other delegated work"
    name = description.lower()
    if "hinglish" in name and signals["localize"]:
        return "Hinglish localization", "assignment_and_tools"
    if "visual plan" in name and signals["visual_plan"]:
        return "Visual planning", "assignment_and_tools"
    if "draft" in name and signals["script"] and not signals["edit"]:
        return "Script drafting", "assignment_and_tools"
    if MIXED.search(description) and signals["edit"]:
        return None, "Mixed video production"
    if MOTION.search(description) and signals["motion"] >= 2 and signals["motion"] > 3 * signals["edit"]:
        return "Motion creation and revisions", "assignment_and_tools"
    return None, "Other delegated work"


def evidence(path: Path, identities: set[str], start: str, end: str, *, idle=None):
    """Use only tool calls belonging to this job's own counted receipts inside the window."""
    metadata = path.with_suffix(".meta.json")
    try:
        meta = json.loads(metadata.read_text())
        role, description = meta["agentType"], meta["description"]
        if not isinstance(description, str) or not isinstance(role, str):
            raise ValueError
        signals = Counter()
        calls = set()
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if "tool_use" not in line:
                    continue
                rec = json.loads(line)
                if rec.get("type") != "assistant":
                    continue
                msg = rec["message"]
                rid = rec.get("requestId")
                key = opaque("claude", "request", rid) if rid else opaque("claude", "message", msg.get("id"))
                if key not in identities:
                    continue
                stamp = vc._ts(rec.get("timestamp"))
                if not stamp or not stamp.tzinfo or not start <= stamp.astimezone(vc.TZ).date().isoformat() <= end:
                    continue
                for block in msg.get("content", []):
                    if not isinstance(block, dict) or block.get("type") != "tool_use":
                        continue
                    tool = block.get("name")
                    if tool not in ("Write", "Edit", "MultiEdit", "Bash"):
                        continue
                    args = block.get("input", {})
                    text = args.get("command" if tool == "Bash" else "file_path") or ""
                    call = (key, block.get("id") or opaque(tool, text))
                    if call in calls:
                        continue
                    calls.add(call)
                    if (idle is not None and tool == "Bash" and not args.get("run_in_background")
                            and IDLE_LOOP.fullmatch(text)):
                        idle.add(key)
                    signals.update(k for k, pattern in SIGNALS.items() if pattern.search(text))
        label, basis = classify(role, description, signals)
        # An agent ID is scoped to the transcript folder. Never construct a path from metadata.
        parent = meta.get("parentAgentId")
        parent_ref = opaque(str(path.parent), parent) if isinstance(parent, str) and parent else None
        target = REPO_SHORT.fullmatch(description.strip())
        slug = None
        if target and not signals["maintenance"] and signals["script"] and signals["edit"] and signals["motion"]:
            slug = target.group(1).lower()
        return label, basis, dict(signals), parent_ref, slug
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return None, "Missing job evidence", {}, None, None


def repo_batches(jobs, parents, roots):
    """Second view of the same charges. Only follow explicit same-folder parent links."""
    if not roots:
        return []
    from tools.analytics import video_scorecard
    folders = video_scorecard.project_folders()
    cases = {}
    for root, slug in roots.items():
        matches = [p for name, p in folders.items() if re.fullmatch(r"VID-\d{4}-\d\d-repo-" + re.escape(slug), name)]
        if len(matches) != 1 or matches[0].name not in jobs[root]["projects"]:
            continue
        folder = matches[0]
        cases[root] = {"project": folder.name, "root_job": root, "session": jobs[root]["session"],
                       "manifest_rough_cut": video_scorecard.approval(folder), "version_join_verified": False,
                       "jobs": Counter(), "usd_by_stage": Counter(), "unpriced": 0}
    for source, job in jobs.items():
        node, seen = source, set()
        while node in parents and node not in seen and node not in cases:
            seen.add(node)
            node = parents[node]
        if node not in cases:
            continue
        stage = "Production" if source == node else job["label"] or "Other children"
        case = cases[node]
        case["jobs"][stage] += 1
        case["usd_by_stage"][stage] += job["cost"]["usd"]
        case["unpriced"] += job["cost"]["unpriced"]
    for case in cases.values():
        case["usd"] = round(sum(case["usd_by_stage"].values()), 9)
    return sorted(cases.values(), key=lambda c: -c["usd"])


def after_idle_loop(events, idle):
    """Only associate the next counted request in this job. Other work may have run during the gap."""
    result = Counter(idle_loop_requests=len(idle))
    if not idle:
        return result
    ordered = sorted(events)
    for (start, _, key, _), (end, _, _, cost) in zip(ordered, ordered[1:]):
        if key not in idle:
            continue
        seconds = (dt.datetime.fromisoformat(end) - dt.datetime.fromisoformat(start)).total_seconds()
        if seconds >= 300:
            result["idle_resumes"] += 1
            result["idle_gap_seconds"] += seconds
            result["idle_resume_cache_write_5m_usd"] += cost
    return result


def cost_drivers(jobs):
    """Price historical reads above each threshold independently. No routing or savings claim."""
    long_jobs = [j for j in jobs if j["records"] > 200]
    return {
        "priced_components_usd": {
            field: round(sum(j.get(field + "_usd", 0) for j in jobs), 9)
            for field in vc.TOKEN_FIELDS
        },
        "over_200_requests": {"jobs": len(long_jobs), "usd": round(sum(j["usd"] for j in long_jobs), 9)},
        "idle_waits_nonadditive": {
            field: round(sum(j.get(field, 0) for j in jobs), 9)
            for field in ("idle_loop_requests", "idle_resumes", "idle_gap_seconds", "idle_resume_cache_write_5m_usd")
        },
        "cache_read_sensitivity_nonadditive": [
            {"tokens_per_request": limit,
             "priced_requests_above": sum(j.get(f"reads_above_{limit}", 0) for j in jobs),
             "excess_read_usd": round(sum(j.get(f"excess_read_{limit}_usd", 0) for j in jobs), 9)}
            for limit in READ_THRESHOLDS
        ],
    }


class Attribution:
    def __init__(self):
        self.paths = {opaque(host, str(p)): p for host, _, p in vc.transcript_files() if host == "claude"}
        self.jobs = {}
        self.exclusions = defaultdict(Counter)
        self.identities = defaultdict(set)
        self.timeline = defaultdict(list)

    def record(self, row, copies, prices):
        """Called only for the one counted observation per identity, never for quarantined receipts."""
        price = vc.token_cost(row, prices)
        charge = Counter(records=1, usd=price or 0, unpriced=int(price is None))
        source = row["source"]
        path = self.paths.get(source)
        if row["host"] != "claude":
            reason = "No workflow link · " + row["host"]
        elif len({r["source"] for r in copies}) > 1:
            reason = "Shared across transcripts"
        elif path is None:
            reason = "Missing job evidence"
        elif path.parent.name != "subagents":
            reason = "Direct sessions"
        else:
            reason = None
        if reason:
            self.exclusions[reason].update(charge)
            return
        job = self.jobs.setdefault(source, {"session": row["session"], "days": Counter(),
                                            "projects": set(), "cost": Counter()})
        job["projects"].add(row["project"])
        job["days"][row["day"]] += price or 0
        job["cost"].update(charge)
        self.identities[source].add(row["identity"])
        write_usd = 0
        if price is not None:
            rate = vc.rate_for(row["model"], prices)
            for field in vc.TOKEN_FIELDS:
                amount = row[field] * float(rate.get(field) or 0) / 1e6
                job["cost"][field + "_usd"] += amount
                if field.startswith("cache_"):
                    job["cost"]["cache_usd"] += amount
                if field == "cache_write_5m":
                    write_usd = amount
            for limit in READ_THRESHOLDS:
                excess = row["cache_read"] - limit
                if excess > 0:
                    job["cost"][f"reads_above_{limit}"] += 1
                    job["cost"][f"excess_read_{limit}_usd"] += excess * float(rate.get("cache_read") or 0) / 1e6
        self.timeline[source].append((row["at"], row["position"], row["identity"], write_usd))

    def finish(self, totals):
        groups = defaultdict(list)
        agent_refs = {opaque(str(self.paths[s].parent), self.paths[s].stem.removeprefix("agent-")): s
                      for s in self.jobs if self.paths[s].stem.startswith("agent-")}
        parents, roots = {}, {}
        for source, job in self.jobs.items():
            days = job["days"]
            idle = set()
            label, basis, signals, parent, slug = evidence(
                self.paths[source], self.identities[source], min(days), max(days), idle=idle)
            job["label"] = label
            if parent in agent_refs:
                parents[source] = agent_refs[parent]
            if slug:
                roots[source] = slug
                basis = "Repo Short production"
            if not label:
                self.exclusions[basis].update(job["cost"])
                continue
            groups[label].append({"job": source, "session": job["session"], "days": dict(sorted(days.items())),
                                  "evidence": basis, "actions": signals, **after_idle_loop(self.timeline[source], idle),
                                  **job["cost"]})
        shortlist = []
        for name, jobs in groups.items():
            days = set().union(*(j["days"] for j in jobs))
            sessions = {j["session"] for j in jobs}
            # Multiple children of the same parent can all be part of a single production batch.
            if len(sessions) < 2 or len(days) < 2:
                for j in jobs:
                    self.exclusions["Recurrence unconfirmed · " + name].update(
                        {k: j[k] for k in ("records", "usd", "unpriced")})
                continue
            priced = [j for j in jobs if not j["unpriced"]]
            costs = sorted(j["usd"] for j in priced)
            by_session = Counter()
            weekly = Counter()
            for j in jobs:
                by_session[j["session"]] += j["usd"]
                for day, price in j["days"].items():
                    date = dt.date.fromisoformat(day)
                    monday = date - dt.timedelta(days=date.weekday())
                    weekly[monday.isoformat()] += price
            shortlist.append({
                "workflow": name, "jobs": len(jobs), "sessions": len(sessions), "active_days": len(days),
                "records": sum(j["records"] for j in jobs), "unpriced": sum(j["unpriced"] for j in jobs),
                "usd": round(sum(by_session.values()), 9),
                "cache_usd": round(sum(j.get("cache_usd", 0) for j in jobs), 9),
                "cost_drivers": cost_drivers(jobs),
                "largest_session_usd": round(max(by_session.values()), 9),
                "week_start_usd": {k: round(v, 9) for k, v in sorted(weekly.items())},
                "median_priced_job_usd": round(median(costs), 9) if costs else None,
                "evidence": dict(Counter(j["evidence"] for j in jobs)),
                "largest_jobs": sorted(jobs, key=lambda j: (-j["usd"], j["job"]))[:5],
            })
        excluded = [{"workflow": reason, "records": c["records"], "usd": round(c["usd"], 9),
                     "unpriced": c["unpriced"]} for reason, c in self.exclusions.items()]
        for key, ledger in (("records", "counted"), ("usd", "counted_usd"), ("unpriced", "counted_unpriced")):
            if abs(sum(g[key] for g in shortlist + excluded) - totals[ledger]) > 1e-6:
                raise ValueError(f"Workflow totals disagree with reconciliation for {key}")
        return {"version": 1, "ranking_verified": False, "pilot": None,
                "unit": "delegated job within window, not an approved output",
                "repo_short_cases_nonadditive": repo_batches(self.jobs, parents, roots),
                "shortlist": sorted(shortlist, key=lambda g: -g["usd"]),
                "excluded": sorted(excluded, key=lambda g: -g["usd"])}
