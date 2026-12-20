"""Batch mechanical motion checks on fresh practice copies. Never issue an approval."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from tools.shared.paths import repo_root

ROOT = repo_root()
PILOT = ROOT / ".state/usage/motion-pilot"
REQUIRED = {("L0", "spec"), ("L1", "on-screen text audit"), ("L1", "structure and determinism"),
            ("L2-L3", "measured layout and motion assertions"), ("L4", "render"), ("L4", "phone text")}


def check_report(report, canvas, video, digest):
    """Fail closed if a partial check would look like an ordinary critic handoff."""
    if report["content_hash"] != digest or report["passed"] is not False:
        raise ValueError("unexpected check state for a fresh practice render")
    layers = report["layers"]
    if not layers or layers[-1]["layer"] != "L5":
        raise ValueError("missing critic layer")
    info = {k: report[k] for k in ("failed_layer", "next", "escalate") if k in report}
    info["critic"] = layers[-1]
    for layer in layers:
        if layer["name"] == "phone text":
            info["phone"] = layer
    if report["failed_layer"] or any(x["passed"] is False for x in layers) or layers[-1].get("vetoes"):
        info["failures"] = [x for x in layers if x["passed"] is False]
        return dict(info, state="blocked")
    required = REQUIRED.copy()
    if canvas:
        required.update({("L1", "canvas engine determinism"), ("L2-L3", "canvas pixel seeks and motion")})
    observed = {(x["layer"], x["name"]): x for x in layers[:-1]}
    if (not required <= observed.keys() or len(observed) != len(layers) - 1
            or any(x["passed"] is not True for x in layers[:-1]) or layers[-1]["passed"] is not None):
        raise ValueError("missing, skipped or unexpected check")
    if Path(observed["L4", "render"]["render"]).resolve() != video:
        raise ValueError("checked a different render")
    if (type(info["phone"]["text_passed"]) is not bool or not info["phone"].get("report_only")
            or not isinstance(info["phone"]["failed"], list)):
        raise ValueError("missing phone text result")
    return dict(info, state="needs_independent_review")


def run(spec):
    info = {"state": "error"}
    try:
        spec = spec.resolve()
        if not spec.is_relative_to(PILOT / "runs") or spec.name != "spec.json":
            raise ValueError("only fresh practice copies under .state/usage/motion-pilot/runs")
        data = json.loads(spec.read_text())
        folder = spec.parent
        if (data["status"] != "frames" or data["caller"] != "offline-test-fixture"
                or (data["form"], data["variant"]) not in {("canvas", "page"), ("chart", "system-diagram")}
                or data["budget"]["tier"] != "full" or not data["styleframes"]["pick"]["id"]
                or data["styleframes"]["pick"]["by"] != "agent"
                or data.get("outputs") or data.get("build", {}).get("builder")
                or any((folder / name).exists() for name in ("build", "checks", "renders", "sheets", "critic.jsonl"))
                or any(f.is_symlink() for f in folder.rglob("*"))):
            raise ValueError("expected a fresh full-tier fixture with a frozen practice pick")
        evidence = folder / "proof"
        evidence.mkdir(mode=0o700)
        info["evidence"] = str(evidence.relative_to(ROOT))
        for step in ("validate", "build", "check", "sheet"):
            info["step"] = step
            cmd = [sys.executable, "-B", "-m", "tools.motion.mmg", step, str(spec)]
            if step == "build":
                cmd.extend(["--quality", "looks"])
            start = time.monotonic()
            stdout, stderr = evidence / (step + ".json"), evidence / (step + ".log")
            record = dict(step=step, code=None)
            try:
                with stdout.open("w") as out, stderr.open("w") as err:
                    result = subprocess.run(cmd, cwd=ROOT, stdout=out, stderr=err, timeout=1200,
                                            env=dict(os.environ, MMG_NO_TIDY="1", npm_config_offline="true",
                                                     PRODUCER_MAX_WORKERS="1", PRODUCER_BROWSER_GPU_MODE="software"))
                record["code"] = result.returncode
            except (OSError, subprocess.TimeoutExpired) as exc:
                record["error"] = str(exc)
                raise
            finally:
                with (evidence / "steps.jsonl").open("a") as log:
                    record["seconds"] = time.monotonic() - start
                    print(json.dumps(record), file=log)
            rep = json.loads(stdout.read_text())
            if step == "check":
                if result.returncode != 1:
                    raise ValueError("unexpected check exit for a fresh fixture")
                decision = check_report(rep, data["form"] == "canvas", video, digest)
                if decision["state"] == "blocked":
                    return {**info, **decision}
                info.update({k: v for k, v in decision.items() if k != "state"})
            elif result.returncode not in (0, 1) or (result.returncode == 0) != (rep["ok"] is True):
                raise ValueError(f"unexpected {step} result (exit {result.returncode})")
            elif result.returncode:
                return dict(info, state="blocked", failure=rep, code=result.returncode)
            elif step == "validate":
                info["warnings"] = rep["warnings"]
            elif step == "build":
                video = (ROOT / rep["render"]).resolve()
                digest = rep["content_hash"]
                if (not digest or not video.is_file() or not video.stat().st_size
                        or video.parent != folder / "renders" or rep["variant"] != data["styleframes"]["pick"]["id"]):
                    raise ValueError("missing or unexpected render")
                info.update(render=rep["render"], content_hash=digest)
            else:
                sheet = (ROOT / rep["sheet"]).resolve()
                if ((ROOT / rep["video"]).resolve() != video or not rep["times"] or sheet.parent != folder / "sheets"
                        or not sheet.is_file() or not sheet.stat().st_size):
                    raise ValueError("missing or mismatched contact sheet")
                info.update(sheet=rep["sheet"], times=rep["times"], state="needs_independent_review")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, subprocess.TimeoutExpired) as exc:
        info["error"] = str(exc)
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    result = run(parser.parse_args().spec)
    print(json.dumps(result, separators=(",", ":")))
    sys.exit(2 if result["state"] == "error" else 1)
