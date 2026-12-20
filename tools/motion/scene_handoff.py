"""Pin one trusted frozen scene for offline replay. No project writes or approvals.

Keep the full evidence next to the compact JSON. Verify against an independently
frozen copy before use. The digest detects drift, it does not authenticate a sender.
"""

import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from tools.motion import mmg
from tools.motion.proof import REQUIRED
from tools.motion.render_lock import render_lock
from tools.motion.runtime import render
from tools.shared.paths import repo_root

PILOT = repo_root() / ".state/usage/motion-pilot/scenes"
LOCKS = ("AGENTS.md", "script.md", "short-visual-plan.json", "timing.json", "edit/notes-ledger.json",
         "memory.md", "content-manifest.yaml", "shorts-profile.md")
FIELDS = ("project", "request", "viewer_job", "form", "variant", "canvas", "duration_s", "handles",
          "placement", "style", "copy", "beats", "camera", "sound", "assertions")


def required(base, name):
    """Resolve an existing nonempty evidence file in its own subtree."""
    path = (base / name).resolve(strict=True)
    if not path.is_relative_to(base) or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"missing or misplaced {name}")
    return path


def fingerprint(folder):
    files = {}
    for path in folder.rglob("*"):
        if path.is_symlink() or path.name.startswith(".env"):
            raise ValueError("unexpected link or environment file in snapshot")
        if path.is_file():
            files[path.relative_to(folder).as_posix()] = mmg.sha_file(path)
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def handoff(folder):
    folder = folder.resolve(strict=True)
    if not folder.is_relative_to(PILOT) or folder == PILOT or any(x.startswith(".env") for x in folder.parts):
        raise ValueError("use a private practice copy under .state/usage/motion-pilot/scenes")
    digest = fingerprint(folder)
    spec = json.loads(required(folder, "spec.json").read_text())
    if spec["budget"]["tier"] != "full":
        raise ValueError("expected the full production tier")
    for name in ("index.html", "spec.resolved.json"):
        required(folder / "build", name)
    stale = mmg.stale_build(spec, folder / "build")
    if stale:
        raise ValueError(stale)
    build = spec["lineage"]["content_hash"]
    locks = list(LOCKS)
    for name in ("DESIGN.md", "tokens.json"):
        locks.append(f"styles/{spec['style']['pack']}/{name}")
    for name in locks:
        required(folder / "locks", name)
    required(folder, "critic.jsonl")
    frames = spec["styleframes"]
    pick = frames["pick"]
    alternatives = {}
    for variant in frames["variants"]:
        if not variant["stills"] or variant["id"] in alternatives:
            raise ValueError("missing or ambiguous styleframe row")
        for image in variant["stills"]:
            required(folder / "frames", Path(image).relative_to("frames"))
        alternatives[variant["id"]] = variant["stills"]
    if pick["id"] not in alternatives or len(alternatives) < 2:
        raise ValueError("missing historical choice or alternatives")
    # Never fall back to an older successful check when the most recent one is absent or failed.
    record = spec["outputs"]["checks"][-1]
    report = required(folder / "checks", Path(record["report"]).relative_to("checks"))
    check = json.loads(report.read_text())
    if (record["content_hash"] != build or any(check[k] != record[k] for k in
            ("content_hash", "at", "failed_layer", "passed")) or not check["layers"]
            or check["layers"][-1]["layer"] != "L5"):
        raise ValueError("incomplete or mismatched check history")
    required_layers = REQUIRED.copy()
    if spec["form"] == "canvas":
        required_layers.update({("L1", "canvas engine determinism"), ("L2-L3", "canvas pixel seeks and motion")})
    if not required_layers <= {(x["layer"], x["name"]) for x in check["layers"]}:
        raise ValueError("missing historical mechanical checks")
    findings = [layer for layer in check["layers"] if layer["passed"] is not True or layer.get("failed")
                or layer.get("vetoes") or layer.get("advisory_vetoes") or layer.get("warnings")]
    failed = next((x["layer"] for x in check["layers"] if x["passed"] is False), None)
    if check["failed_layer"] != failed or (check["passed"] and any(x["passed"] is not True for x in check["layers"])):
        raise ValueError("inconsistent historical outcome")
    return {
        "schema": "motion-handoff.v1", "scene": spec["id"], "snapshot_sha256": digest, "content_hash": build,
        "scope": "Frozen replay only. Historical picks and checks grant no approval.",
        "next": "Keep the locked decisions. Recheck the new render and obtain independent review before creator review.",
        **{k: spec[k] for k in FIELDS}, "pick": pick, "stills": alternatives, "sheet_times": mmg.sheet_times(spec),
        "last_check": {**record, "findings": findings, "critic": check["layers"][-1],
                       "escalate": check.get("escalate")},
        "consult": {"locked_inputs": ["locks/" + name for name in locks], "full_spec": "spec.json",
                    "assets_and_rights": "spec.json#/inputs", "critic_history": "critic.jsonl"},
    }


def verify(folder, packet):
    if json.dumps(packet, sort_keys=True) != json.dumps(handoff(folder), sort_keys=True):
        raise ValueError("scene or handoff changed since capture")


def preview(folder, packet):
    """Render a proof once in scratch. Only reuse an intact pinned copy for the identical handoff."""
    verify(folder, packet)
    if packet["canvas"]["fps"] != 30:
        raise ValueError("this replay covers 30 fps scenes only")
    cache = PILOT / "previews"
    if cache.is_symlink() or cache.is_relative_to(folder.resolve()):
        raise ValueError("expected private preview storage outside the snapshot")
    cache.mkdir(mode=0o700, exist_ok=True)
    key = hashlib.sha256(json.dumps(packet, sort_keys=True).encode()).hexdigest()
    entry = cache / key
    # Published cache entries are immutable. A reader need not wait behind unrelated renders.
    cached = entry.exists()
    lock = nullcontext() if cached else render_lock(who="scene replay", log=lambda msg: print(msg, file=sys.stderr))
    with lock:
        verify(folder, packet)
        if entry.is_symlink():
            raise ValueError("unexpected preview link")
        reused = entry.exists()
        if not reused:
            if cached:
                raise ValueError("preview removed during verification")
            with tempfile.TemporaryDirectory(dir=cache) as work:
                build = shutil.copytree(folder / "build", Path(work) / "build")
                if mmg.build_hash(build) != packet["content_hash"]:
                    raise ValueError("copied build changed")
                output = Path(work) / "result"
                output.mkdir(mode=0o700)
                movie = render.render(build, output / "preview.mp4", "mp4", "looks", fps=30)
                meta = mmg.render_checks(json.loads((folder / "spec.json").read_text()), movie)
                if meta["passed"] is not True:
                    raise ValueError(f"render check failed {meta['problems']}")
                verify(folder, packet)
                (output / "receipt.json").write_text(json.dumps({"key": key, "sha256": mmg.sha_file(movie)}))
                output.rename(entry)
        receipt = json.loads(required(entry, "receipt.json").read_text())
        movie = required(entry, "preview.mp4")
        if receipt != {"key": key, "sha256": mmg.sha_file(movie)}:
            raise ValueError("preview changed, do not reuse")
        return dict(preview=str(movie), reused=reused, sha256=receipt["sha256"], review_required=True,
                    historical_failure=packet["last_check"]["failed_layer"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--verify", type=Path, help="check the packet stored outside the frozen scene")
    parser.add_argument("--preview", action="store_true", help="render or reuse a verified scratch preview")
    args = parser.parse_args()
    if args.preview and not args.verify:
        parser.error("--preview requires --verify")
    try:
        if args.verify:
            packet = args.verify.resolve(strict=True)
            if (not packet.is_relative_to(PILOT) or packet.suffix != ".json"
                    or any(x.startswith(".env") for x in packet.parts)):
                raise ValueError("expected a private pilot JSON file")
            data = json.loads(packet.read_text())
            if args.preview:
                os.environ.update(npm_config_offline="true", PRODUCER_MAX_WORKERS="1",
                                  PRODUCER_BROWSER_GPU_MODE="software")
                print(json.dumps(preview(args.folder, data)))
            else:
                verify(args.folder, data)
                print('{"unchanged":true}')
        else:
            print(json.dumps(handoff(args.folder), ensure_ascii=False, separators=(",", ":")))
    except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError,
            render.RenderError, subprocess.SubprocessError) as exc:
        print(f"Cannot resume this scene. {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
