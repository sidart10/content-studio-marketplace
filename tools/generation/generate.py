#!/usr/bin/env python3
"""Paid generation through one switchable layer (ADR 0002, issue #124). Jobs run here: video, image.
Music, upscaling and masks are on the menu too, but each still runs through its own working tool.

Run through the secrets wrapper so the provider keys are in the environment:

    tools/workspace/with-secrets.sh python3 -m tools.generation.generate menu --job video
    ... generate quote     --model veo-3.1-fast --seconds 4
    ... generate run       --model veo-3.1-fast --seconds 4 --prompt "..." --out clip.mp4 --video VID-...
    ... generate run       --job image --model nano-banana-pro --prompt "..." --aspect 9:16 --out page.png --video VID-...
    ... generate compare   --models wan-3.0,veo-3.1-fast --seconds 4 --prompt "..." --out-dir DIR [--confirm-total 1.20]
    ... generate live-test --model wan-3.0 --out-dir DIR
    ... generate prices    [--job image] [--write]
    ... generate model-check [--out report.json]         # monthly: what hosts list and charge now; reports only
    ... generate keys                                   # key names the layer knows and which are set

Rules this command enforces, none of them optional:
- The model comes from, later wins: the job default, the video type's default, the project's visual plan
  (--plan PLAN.json --asset ID reads generation_budget.items[].model), then --model (Sid's words).
- A model that is blocked, has no key, no price on file, or no passing live test is refused.
- Every paid call passes the spend gate first (exit 3 and one ask for Sid when no approval covers it) and is
  recorded after.
- A failed call stops. The other usable models are listed with their prices; nothing is switched.
- compare prints the total first and sends nothing until --confirm-total repeats it.
- An image that shows Sid is never made here (--shows-sid is refused): it goes through the likeness pipeline,
  whose default is his bake-off winner.

Exit codes: 0 done, 1 the provider failed, 2 refused by a rule here, 3 refused by the spend gate.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.generation import registry  # noqa: E402

REFUSED, GATE_REFUSED, FAILED = 2, 3, 1
TEST_PROMPT = "A paper boat drifts across a still pond in soft morning light."
PRICING_URL = "https://api.fal.ai/v1/models/pricing"
ELEVEN_MODELS_URL = "https://api.elevenlabs.io/v1/models"
SUFFIX = {"video": ".mp4", "image": ".png"}


class Refused(Exception):
    """A rule in this command stopped the call. Nothing was sent."""


def _gate():
    from tools.shared import spend_gate
    return spend_gate


def _today() -> str:
    return dt.date.today().isoformat()


def _say(payload: Dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


# ---------- choosing the model and building the adapter's inputs ----------

def resolve_model(cfg: Dict[str, Any], job: str, *, model: Optional[str] = None, plan: Optional[str] = None,
                  asset: Optional[str] = None, video_type: Optional[str] = None) -> Tuple[str, str]:
    """Later wins: job default, video type default, the project's visual plan, then the named model."""
    picked, source = registry.default_model(cfg, job, video_type)
    if plan:
        items = (json.loads(Path(plan).read_text(encoding="utf-8")).get("generation_budget") or {}).get("items") or []
        for item in items:
            if isinstance(item, dict) and item.get("asset_id") == asset and item.get("model"):
                picked, source = str(item["model"]), f"visual plan ({asset})"
    if model:
        picked, source = model, "named in the request"
    if not picked:
        raise Refused(f"{job} has no model to use: {source}")
    if picked not in cfg["models"] or cfg["models"][picked].get("job") != job:
        raise Refused(f"{picked!r} is not a {job} model in tools/generation/models.json (source: {source})")
    if cfg["models"][picked].get("route"):
        model = cfg["models"][picked]
        raise Refused(f"{model['name']} runs through its own tool, which checks the spend gate itself: {model['route']}. "
                      f"Its model name and price are in tools/generation/models.json under wrapped_tools['{model['settings']}'].")
    return picked, source


def _choice(model: Dict[str, Any], key: str, value: Optional[str], inputs: Dict[str, Any]) -> Optional[str]:
    """Set one of the model's named options (resolution, quality). Returns the value used, or None."""
    spec = model.get(key)
    if not spec:
        if value:
            raise Refused(f"{model['name']} has no {key} choice")
        return None
    wanted = value or spec["default"]
    match = next((c for c in spec["choices"] if c.lower() == wanted.lower()), None)
    if not match:
        raise Refused(f"{model['name']} offers {key} {spec['choices']}, not {wanted}")
    inputs[spec["field"]] = match
    return match


def build_inputs(model: Dict[str, Any], *, prompt: str, seconds: Optional[int] = None, resolution: Optional[str] = None,
                 aspect: Optional[str] = None, audio: Optional[bool] = None, image: Any = None, out: Path,
                 quality: Optional[str] = None, count: int = 1, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Spell the common options the way this model's adapter expects them."""
    images = [image] if isinstance(image, str) else list(image or [])
    for ref in images:
        if not ref.startswith("https://") and not Path(ref).is_file():
            raise Refused(f"image not found: {ref}")
    inputs: Dict[str, Any] = dict(model.get("inputs") or {})
    inputs["prompt"] = prompt
    if model["job"] == "image":
        _choice(model, "resolution", resolution, inputs)
        _choice(model, "quality", quality, inputs)
        spec = model.get("aspect") or {}
        if spec.get("map"):
            if aspect not in spec["map"]:
                raise Refused(f"{model['name']} offers aspect {sorted(spec['map'])}, not {aspect}")
            inputs[spec["field"]] = spec["map"][aspect]
        elif spec.get("choices"):
            if aspect not in spec["choices"]:
                raise Refused(f"{model['name']} offers aspect {spec['choices']}, not {aspect}")
            inputs[spec["field"]] = aspect
        if count != 1:
            if not model.get("count_field"):
                raise Refused(f"{model['name']} makes one image per call")
            inputs[model["count_field"]] = int(count)
        urls = [r for r in images if r.startswith("https://")]
        paths = [r for r in images if not r.startswith("https://")]
        if urls:
            inputs["image_urls"] = urls
        if paths:
            inputs["image_paths"] = paths
        inputs["operation"] = "edit" if images else "generate"
    else:
        spec = model["seconds"]
        if seconds not in spec["choices"]:
            raise Refused(f"{model['name']} takes {spec['choices'][0]} to {spec['choices'][-1]} seconds "
                          f"({spec['choices']}), not {seconds}")
        inputs[spec["field"]] = {"str": str(seconds), "str_s": f"{seconds}s", "int": int(seconds)}[spec["as"]]
        _choice(model, "resolution", resolution, inputs)
        choices = (model.get("aspect") or {}).get("choices") or []
        if choices:
            if aspect not in choices:
                raise Refused(f"{model['name']} offers aspect {choices}, not {aspect}")
            inputs[model["aspect"]["field"]] = aspect
        if audio is not None and model.get("audio"):
            inputs[model["audio"]["field"]] = bool(audio)
        if images and model.get("image") is False:
            raise Refused(f"{model['name']} is set up for text to video only on {model['host']}")
        if model.get("needs_image") and not images:
            raise Refused(f"{model['name']} needs a start image (--image)")
        if images:
            first = images[0]
            inputs["operation"] = "image_to_video"
            if first.startswith("https://"):
                inputs["image_url"] = first
            elif model.get("image") == "path":
                inputs["image_path"] = first
            else:  # this adapter only takes a URL: put the file in the host's own upload store first
                from tools.generation.vendor.openmontage.video._shared import upload_image_fal
                inputs["image_url"] = upload_image_fal(first)
        else:
            inputs["operation"] = "text_to_video"
    inputs.update(extra or {})
    inputs["output_path"] = str(out)
    return inputs


def price_for(model: Dict[str, Any], inputs: Dict[str, Any], *, seconds: Optional[int], count: int) -> float:
    resolution = inputs.get((model.get("resolution") or {}).get("field", ""))
    if model["job"] == "image":
        key = "edit_price" if inputs.get("operation") == "edit" else "price"
        return registry.estimate_usd(model, None, resolution, count=count, price_key=key)
    return registry.estimate_usd(model, seconds, resolution)


def alternatives(cfg: Dict[str, Any], job: str, tools: Dict[str, Any], rows: List[Dict[str, Any]], *,
                 seconds: Optional[int], skip: str) -> List[Dict[str, Any]]:
    """The other models that could do this job right now, cheapest first, each with its price."""
    out = []
    for model_id, model in cfg["models"].items():
        if model_id == skip or model.get("job") != job:
            continue
        if job == "video" and seconds not in model["seconds"]["choices"]:
            continue
        if not registry.state(model_id, cfg, tools, rows)["usable"]:
            continue
        try:
            out.append({"model": model_id, "name": model["name"],
                        "about_usd": registry.estimate_usd(model, seconds, None)})
        except registry.NoPrice:
            continue
    return sorted(out, key=lambda row: row["about_usd"])


def check_usable(model_id: str, cfg: Dict[str, Any], tools: Dict[str, Any], rows: List[Dict[str, Any]], *,
                 allow_untested: bool = False) -> None:
    reasons = registry.state(model_id, cfg, tools, rows)["reasons"]
    if allow_untested:
        reasons = [r for r in reasons if not r.startswith(("no live test", "last live test failed"))]
    if reasons:
        raise Refused(f"{model_id} cannot be used: " + "; ".join(reasons))


def refuse_likeness(args, cfg: Dict[str, Any]) -> None:
    if getattr(args, "shows_sid", False):
        rule = (cfg["jobs"].get("image") or {}).get("likeness") or {}
        raise Refused(f"generated images of the presenter are not made here. Use the likeness pipeline ({rule.get('route')}), default "
                      f"{rule.get('default')} ({rule.get('decided')}). {rule.get('rule', '')}")


# ---------- one paid call ----------

def run_one(cfg: Dict[str, Any], tools: Dict[str, Any], model_id: str, *, prompt: str, seconds: Optional[int] = None,
            resolution: Optional[str] = None, aspect: Optional[str] = None, audio: Optional[bool] = None,
            image: Any = None, out: Path, video: Optional[str], item: Optional[str],
            decision_type: Optional[str] = None, quality: Optional[str] = None, count: int = 1,
            extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Gate, call, record. Returns a result row; raises Refused or the gate's GateRefused before anything is sent."""
    gate = _gate()
    model = cfg["models"][model_id]
    job = cfg["jobs"][model["job"]]
    inputs = build_inputs(model, prompt=prompt, seconds=seconds, resolution=resolution, aspect=aspect, audio=audio,
                          image=image, out=out, quality=quality, count=count, extra=extra)
    estimate = price_for(model, inputs, seconds=seconds, count=count)
    ticket = gate.authorize(job["spend_bucket"], estimate, caller=f"generation:{model_id}",
                            video=video or gate.infer_video(str(out)), item=item,
                            decision_type=decision_type or job["decision_type"])
    out.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    outputs: List[str] = []
    billed: Optional[float] = None   # what the host says it charged, when it says
    try:
        tool = tools[model["tool"]]
        if getattr(tool, "takes_ticket", False):   # the host bills through a tool with its own gate call (treg)
            result = tool.execute_gated(inputs, ticket=ticket, ceiling_usd=estimate, caller=f"generation:{model_id}")
            billed = (result.data or {}).get("billed_usd")
        else:
            result = tool.execute(inputs)
        ok, error = bool(result.success), result.error
        outputs = list(getattr(result, "artifacts", None) or [])
    except Exception as exc:  # an adapter bug is a failed call, never a reason to try another provider
        ok, error = False, f"{type(exc).__name__}: {exc}"
    ok = ok and out.is_file() and out.stat().st_size > 0
    row = {"model": model_id, "name": model["name"], "host": model["host"], "job": model["job"], "ok": ok,
           "about_usd": estimate, "seconds": seconds, "output": str(out) if ok else None,
           "error": None if ok else (error or "no file written"), "took_s": round(time.time() - started, 1),
           "approval": ticket.approval}
    if ok and len(outputs) > 1:
        row["outputs"] = outputs
    unknown = (not ok) and any(word in str(error).lower() for word in ("outcome unknown", "still pending", "timeout", "timed out"))
    if billed is not None and (billed > 0 or ok):
        # The host reported its charge (treg): record that, whether or not a file came back.
        ticket.record(float(billed), estimated=False, model=model_id, endpoint=model.get("endpoint"), seconds=seconds,
                      outcome="ok" if ok else ("unknown" if unknown else "failed"))
        row["recorded_usd"] = round(float(billed), 4)
    elif ok or unknown:
        # The host returns no bill, so the price on file is recorded as an estimate. An unknown outcome is
        # recorded too: the job may have been accepted and billed.
        ticket.record(estimate, estimated=True, model=model_id, endpoint=model.get("endpoint"), seconds=seconds,
                      outcome="ok" if ok else "unknown")
        row["recorded_usd"] = estimate
    if unknown:
        row["warning"] = "The provider may have accepted this job. Check its dashboard before sending it again."
    return row


def probe_seconds(path: Path) -> Optional[float]:
    if not shutil.which("ffprobe"):
        return None
    try:
        text = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                              capture_output=True, text=True, timeout=30).stdout
        return float(json.loads(text)["format"]["duration"])
    except Exception:
        return None


def image_size(path: Path) -> Optional[List[int]]:
    try:
        from PIL import Image
        with Image.open(path) as picture:
            picture.verify()
        with Image.open(path) as picture:
            return list(picture.size)
    except Exception:
        return None


def _clip_args(args) -> Dict[str, Any]:
    return {"prompt": args.prompt, "seconds": args.seconds, "resolution": args.resolution, "aspect": args.aspect,
            "audio": None if args.audio is None else args.audio == "on", "image": args.image, "quality": args.quality,
            "count": args.n}


def _need_seconds(args) -> None:
    if args.job == "video" and args.seconds is None:
        raise Refused("a video needs --seconds")
    if args.job != "video" and args.seconds is not None:
        raise Refused(f"--seconds does not apply to {args.job}")


# ---------- commands ----------

def cmd_menu(args, cfg, tools, errors, rows) -> int:
    lines = []
    for model_id, model in cfg["models"].items():
        if model.get("job") != args.job:
            continue
        status = registry.state(model_id, cfg, tools, rows)
        price = model.get("price") or {}
        line = {"model": model_id, "name": model["name"], "host": model["host"],
                "price": None if price.get("unit_price") is None else f"${price['unit_price']:g} per {price['unit']}",
                "price_checked": price.get("checked"), "usable": status["usable"], "why_not": status["reasons"]}
        if model.get("route"):
            line.update(price=model.get("price_text"), run_with=model["route"], settings=f"wrapped_tools['{model['settings']}']")
        lines.append(line)
    default, why = registry.default_model(cfg, args.job, args.video_type)
    report = {"job": args.job, "default": default, "default_note": why, "usable": sum(1 for l in lines if l["usable"]),
              "of": len(lines), "models": lines, "adapter_errors": errors}
    if (cfg["jobs"][args.job] or {}).get("likeness"):
        report["likeness"] = cfg["jobs"][args.job]["likeness"]
    _say(report)
    return 0


def cmd_quote(args, cfg, tools, errors, rows) -> int:
    _need_seconds(args)
    model_id, source = resolve_model(cfg, args.job, model=args.model, plan=args.plan, asset=args.asset, video_type=args.video_type)
    model = cfg["models"][model_id]
    status = registry.state(model_id, cfg, tools, rows)
    key = "edit_price" if (args.job == "image" and args.edit) else "price"
    _say({"model": model_id, "chosen_by": source, "seconds": args.seconds,
          "about_usd": registry.estimate_usd(model, args.seconds, args.resolution, count=args.n, price_key=key),
          "price": model.get(key), "usable": status["usable"], "why_not": status["reasons"]})
    return 0


def cmd_run(args, cfg, tools, errors, rows) -> int:
    _need_seconds(args)
    refuse_likeness(args, cfg)
    model_id, source = resolve_model(cfg, args.job, model=args.model, plan=args.plan, asset=args.asset, video_type=args.video_type)
    check_usable(model_id, cfg, tools, rows)
    row = run_one(cfg, tools, model_id, out=Path(args.out), video=args.video, item=args.item or args.asset, **_clip_args(args))
    row["chosen_by"] = source
    if not row["ok"]:
        row["not_switched"] = "Nothing else was tried. Pick one of these, or fix the cause and run again."
        row["other_usable_models"] = alternatives(cfg, args.job, tools, rows, seconds=args.seconds, skip=model_id)
    _say(row)
    return 0 if row["ok"] else FAILED


def cmd_compare(args, cfg, tools, errors, rows) -> int:
    _need_seconds(args)
    refuse_likeness(args, cfg)
    ids = [m.strip() for m in args.models.split(",") if m.strip()]
    if len(ids) < 2:
        raise Refused("compare needs at least two models")
    quotes = []
    for model_id in ids:
        resolve_model(cfg, args.job, model=model_id)
        check_usable(model_id, cfg, tools, rows)
        model = cfg["models"][model_id]
        inputs = build_inputs(model, out=Path(args.out_dir) / "x", **_clip_args(args))
        quotes.append({"model": model_id, "about_usd": price_for(model, inputs, seconds=args.seconds, count=args.n)})
    total = round(sum(q["about_usd"] for q in quotes), 2)
    if args.confirm_total is None or abs(args.confirm_total - total) > 0.005:
        _say({"compare": "not started", "total_about_usd": total, "each": quotes,
              "next": f"Show Sid this total. On his yes, run again with --confirm-total {total:.2f}"})
        return REFUSED
    out_dir = Path(args.out_dir)
    results = [run_one(cfg, tools, model_id, out=out_dir / f"{model_id}{SUFFIX[args.job]}", video=args.video,
                       item=args.item, decision_type="provider_comparison", **_clip_args(args)) for model_id in ids]
    page = out_dir / "compare.html"
    out_dir.mkdir(parents=True, exist_ok=True)
    page.write_text(compare_page(args.prompt, args.seconds, results), encoding="utf-8")
    (out_dir / "compare.json").write_text(json.dumps({"prompt": args.prompt, "results": results}, indent=2), encoding="utf-8")
    _say({"compare": "done", "page": str(page), "total_recorded_usd": round(sum(r.get("recorded_usd", 0) for r in results), 2),
          "results": results})
    return 0 if all(r["ok"] for r in results) else FAILED


def compare_page(prompt: str, seconds: Optional[int], results: List[Dict[str, Any]]) -> str:
    cells = []
    for row in results:
        if not row["ok"]:
            body = f'<p class="fail">Failed: {html.escape(str(row["error"]))}</p>'
        elif row.get("job") == "image":
            body = f'<img src="{html.escape(Path(row["output"]).name)}" alt="">'
        else:
            body = f'<video src="{html.escape(Path(row["output"]).name)}" controls loop playsinline></video>'
        length = f" for {seconds} s" if seconds else ""
        cells.append(f'<figure>{body}<figcaption><b>{html.escape(row["name"])}</b><br>about ${row["about_usd"]:.2f}'
                     f'{length}, took {row["took_s"]} s</figcaption></figure>')
    return ("<!doctype html><meta charset=utf-8><title>Model comparison</title><style>"
            "body{font:15px system-ui;margin:24px;background:#111;color:#eee}"
            ".row{display:flex;gap:16px;flex-wrap:wrap}figure{margin:0;flex:1 1 280px;max-width:420px}"
            "video,img{width:100%;border-radius:8px;background:#000}.fail{color:#f88}figcaption{margin-top:8px}"
            f"</style><h1>Same prompt, {len(results)} models</h1><p>{html.escape(prompt)}</p>"
            f'<div class="row">{"".join(cells)}</div>')


def cmd_live_test(args, cfg, tools, errors, rows) -> int:
    """One cheapest-possible clip or image to prove the key, the endpoint and the adapter work. Capped per host."""
    gate = _gate()
    model_id, _ = resolve_model(cfg, args.job, model=args.model)
    model = cfg["models"][model_id]
    check_usable(model_id, cfg, tools, rows, allow_untested=True)
    if model.get("needs_image") and not args.image:
        raise Refused(f"{model['name']} needs a start image (--image) for its test")
    video = model["job"] == "video"
    seconds = model["seconds"]["test"] if video else None
    resolution = (model.get("resolution") or {}).get("test")
    quality = (model.get("quality") or {}).get("test")
    choices = (model.get("aspect") or {}).get("choices") or list((model.get("aspect") or {}).get("map") or [])
    aspect = "9:16" if "9:16" in choices else None
    out = Path(args.out_dir) / f"live-test-{model_id}{SUFFIX[model['job']]}"
    probe = build_inputs(model, prompt=TEST_PROMPT, seconds=seconds, resolution=resolution, aspect=aspect,
                         image=args.image, out=out, quality=quality)
    estimate = price_for(model, probe, seconds=seconds, count=1)
    extra = (cfg.get("live_test_extra_usd") or {}).get(model["host"]) or {}
    cap = float(cfg["live_test_cap_usd_per_host"]) + float(extra.get("usd", 0))
    spent = sum(float(r.get("about_usd") or 0) for r in rows if r.get("host") == model["host"] and r.get("recorded"))
    if spent + estimate > cap + 1e-9:
        raise Refused(f"the {model['host']} live-test budget is ${cap:.2f}: ${spent:.2f} used, this test is about "
                      f"${estimate:.2f}. Ask Sid before testing {model_id}.")
    row = run_one(cfg, tools, model_id, prompt=TEST_PROMPT, seconds=seconds, resolution=resolution, aspect=aspect,
                  audio=False if model.get("audio") else None, image=args.image, out=out, video=None,
                  item=f"live-test:{model['host']}", decision_type="provider_live_test", quality=quality)
    length = probe_seconds(out) if (row["ok"] and video) else None
    size = image_size(out) if (row["ok"] and not video) else None
    if row["ok"] and video and length is not None and length <= 0:
        row["ok"], row["error"] = False, "the file has no duration"
    if row["ok"] and not video and size is None:
        row["ok"], row["error"] = False, "the file is not a readable image"
    test = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "model": model_id, "host": model["host"],
            "tool": model["tool"], "endpoint": model.get("endpoint"), "ok": row["ok"], "error": row["error"],
            "about_usd": estimate, "recorded": "recorded_usd" in row, "clip_seconds": length, "image_size": size,
            "took_s": row["took_s"]}
    folder = gate.ledger_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / registry.TESTS_FILE).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(test, sort_keys=True) + "\n")
    _say({**row, "live_test": "passed" if row["ok"] else "failed", "clip_seconds": length, "image_size": size})
    return 0 if row["ok"] else FAILED


def fetch_fal_price(endpoint: str, key: str) -> Dict[str, Any]:
    request = urllib.request.Request(PRICING_URL + "?" + urllib.parse.urlencode({"endpoint_id": endpoint}),
                                     headers={"Authorization": "Key " + key})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                prices = json.loads(response.read()).get("prices") or []
            return {"listed": True, "price": prices[0] if prices else None}
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return {"listed": False, "price": None}
            if exc.code == 429 and attempt < 4:
                time.sleep(8 * (attempt + 1))
                continue
            raise
    raise RuntimeError("unreachable")


def fetch_treg_price(endpoint: str, model: Optional[str] = None) -> Dict[str, Any]:
    """What treg's catalog charges for one endpoint today, by resolution. A catalog read: free, sends no job."""
    binary = shutil.which("treg")
    if not binary:
        raise RuntimeError("the treg CLI is not on PATH")
    done = subprocess.run([binary, "catalog", "get", endpoint, "--json"], capture_output=True, text=True, timeout=60)
    if done.returncode:
        text = (done.stderr or done.stdout).strip()
        if re.search(r"not found|unknown endpoint|no such|404", text, re.I):
            return {"listed": False, "by_resolution": {}}
        raise RuntimeError(f"treg catalog get failed: {text[-200:]}")
    return treg_price_from_entry((json.loads(done.stdout) or {}).get("endpoint") or {}, model)


def treg_price_from_entry(entry: Dict[str, Any], model: Optional[str] = None) -> Dict[str, Any]:
    """Per-second prices by resolution from one treg catalog entry (its cost table rows timed by body.duration)."""
    cost = entry.get("cost") or {}
    by_resolution = {}
    for row in cost.get("table") or []:
        when = row.get("when") or {}
        if model and when.get("body.model") not in (None, model):
            continue
        if row.get("times") == "body.duration" and when.get("body.resolution") and row.get("value") is not None:
            by_resolution[str(when["body.resolution"])] = float(row["value"])
    listed = bool(entry) and not entry.get("superseded_by") and entry.get("status") not in ("retired", "removed", "disabled")
    return {"listed": listed, "by_resolution": by_resolution, "currency": cost.get("currency", "USD"),
            "superseded_by": entry.get("superseded_by")}


def treg_changes(cfg, fetch, *, jobs=None) -> List[Dict[str, Any]]:
    """Look up every treg model's per-second prices, update cfg in memory, and return what changed."""
    changes = []
    for model_id, model in cfg["models"].items():
        if model.get("host") != "treg" or model.get("route") or (jobs and model.get("job") not in jobs):
            continue
        endpoint = model.get("endpoint")
        found = fetch(endpoint, (model.get("inputs") or {}).get("model"))
        old = model.get("price") or {}
        if not found["listed"]:
            if model.get("listed") is not False:
                changes.append({"model": model_id, "change": "the host no longer lists this endpoint", "endpoint": endpoint,
                                **({"superseded_by": found["superseded_by"]} if found.get("superseded_by") else {})})
            model["listed"], model["listed_checked"] = False, _today()
            continue
        table = found["by_resolution"]
        if not table:
            changes.append({"model": model_id, "change": "the catalog no longer gives a per-second price by resolution; "
                                                         "read the entry by hand", "endpoint": endpoint})
            continue
        default = (model.get("resolution") or {}).get("default")
        rate = table.get(default, max(table.values()))
        was = old.get("by_resolution") or {}
        if was != table or old.get("unit_price") != rate or model.get("listed") is False:
            changes.append({"model": model_id, "change": "price", "was": was or old.get("unit_price"), "now": table,
                            "unit": "seconds"})
        model["price"] = {**old, "unit_price": rate, "by_resolution": table, "unit": "seconds",
                          "currency": found.get("currency", "USD"), "checked": _today(),
                          "source": old.get("source") or f"treg catalog ({endpoint})"}
        model["listed"] = True
        model.pop("listed_checked", None)
    return changes


def fetch_eleven_models(key: str) -> List[str]:
    """The model ids ElevenLabs lists for this account. A free read."""
    request = urllib.request.Request(ELEVEN_MODELS_URL, headers={"xi-api-key": key})
    with urllib.request.urlopen(request, timeout=30) as response:
        return sorted(str(row.get("model_id")) for row in json.loads(response.read()) if row.get("model_id"))


def eleven_missing(cfg, listed: List[str]) -> List[Dict[str, Any]]:
    """Voice engines the config names that ElevenLabs no longer lists. ElevenLabs bills inside a plan, so there is
    no price to compare; a dropped engine is the change that matters."""
    out = []
    for model_id, model in cfg["models"].items():
        if model.get("host") != "elevenlabs":
            continue
        gone = [engine for engine in model.get("engines") or [] if engine not in listed]
        if gone:
            out.append({"model": model_id, "change": "ElevenLabs no longer lists " + ", ".join(gone)})
    return out


FAL_ENDPOINT = re.compile(r"^[a-z0-9-]+(/[A-Za-z0-9._-]+)+$")


def wrapped_fal_endpoints(cfg) -> List[Tuple[str, str]]:
    """(settings block, endpoint) for every fal endpoint a wrapped tool of ours reads from the config."""
    found: List[Tuple[str, str]] = []

    def walk(block_name, node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("endpoint", "model", "sam3") and isinstance(value, str) and FAL_ENDPOINT.match(value):
                    if (block_name, value) not in found:
                        found.append((block_name, value))
                elif key != "replicate":
                    walk(block_name, value)

    blocks = {m.get("settings") for m in cfg["models"].values() if m.get("host") == "fal" and m.get("route")}
    blocks.add("thumbnails.build_generation_request")
    for name in sorted(b for b in blocks if b):
        walk(name, (cfg.get("wrapped_tools") or {}).get(name))
    return found


def wrapped_report(cfg, fetch, key, *, pause=0.0) -> List[Dict[str, Any]]:
    """What fal lists and charges today for the endpoints our wrapped tools call. Those tools keep their own price
    numbers (wrapped_tools), in their own shapes, so this only reports: compare by eye."""
    rows = []
    for block, endpoint in wrapped_fal_endpoints(cfg):
        found = fetch(endpoint, key)
        price = found.get("price") or {}
        rows.append({"tool": block, "endpoint": endpoint, "listed": found["listed"],
                     "host_price": price.get("unit_price"), "unit": price.get("unit")})
        time.sleep(pause)
    return rows


def _treg_available(treg_fetch) -> bool:
    return (
        treg_fetch is not fetch_treg_price
        or bool(os.environ.get("TREG_TOKEN", "").strip())
        or bool(shutil.which("treg"))
    )


def cmd_prices(args, cfg, tools, errors, rows, fetch=fetch_fal_price, treg_fetch=fetch_treg_price) -> int:
    """Ask each host for its current price list. Reports what changed; writes the config only with --write."""
    key = os.environ.get("FAL_KEY") or os.environ.get("FAL_AI_API_KEY")
    if not key:
        raise Refused("FAL_KEY is not in the environment; configure it with `cs connect fal` or your workspace `.env`")
    before_models = json.loads(json.dumps(cfg["models"]))
    changes = price_changes(cfg, fetch, key, jobs=[args.job], pause=args.pause)
    if (
        any(m.get("host") == "treg" and not m.get("route") and m.get("job") == args.job for m in cfg["models"].values())
        and _treg_available(treg_fetch)
    ):
        changes += treg_changes(cfg, treg_fetch, jobs=[args.job])
    if args.write:
        raw_cfg = registry.load_config()
        for model_id, updated in cfg["models"].items():
            if model_id not in raw_cfg["models"]:
                continue
            orig = before_models.get(model_id) or {}
            for field in ("price", "edit_price", "listed", "listed_checked"):
                if updated.get(field) != orig.get(field):
                    if field in updated:
                        raw_cfg["models"][model_id][field] = updated[field]
                    else:
                        raw_cfg["models"][model_id].pop(field, None)
        registry.save_config(raw_cfg)
    _say({"prices": "written" if args.write else "report only (add --write to save)", "changes": changes})
    return 0


def price_changes(cfg, fetch, key, *, jobs=None, pause=0.0) -> List[Dict[str, Any]]:
    """Look up every fal model's current price and listing, update cfg in memory, and return what changed."""
    changes = []
    for model_id, model in cfg["models"].items():
        if model.get("host") != "fal" or model.get("route") or (jobs and model.get("job") not in jobs):
            continue
        for endpoint_key, price_key in (("endpoint", "price"), ("edit_endpoint", "edit_price")):
            endpoint = model.get(endpoint_key)
            if not endpoint:
                continue
            main = endpoint_key == "endpoint"
            found = fetch(endpoint, key)
            old = model.get(price_key) or {}
            if not found["listed"]:
                if main:
                    if model.get("listed") is not False:
                        changes.append({"model": model_id, "change": "the host no longer lists this endpoint", "endpoint": endpoint})
                    model["listed"], model["listed_checked"] = False, _today()
                elif old:
                    changes.append({"model": model_id, "change": "the host no longer lists the edit endpoint", "endpoint": endpoint})
                    model[price_key] = None
            elif found["price"]:
                new = found["price"]
                relisted = main and model.get("listed") is False
                if (old.get("unit_price"), old.get("unit")) != (new["unit_price"], new["unit"]) or relisted:
                    changes.append({"model": model_id, "change": "price" if main else "edit price", "was": old.get("unit_price"),
                                    "now": new["unit_price"], "unit": new["unit"]})
                model[price_key] = {"unit_price": new["unit_price"], "unit": new["unit"], "currency": new.get("currency", "USD"),
                                    "checked": _today(), "source": "fal pricing API"}
                if main:
                    model["listed"] = True
                    model.pop("listed_checked", None)
            time.sleep(pause)
    return changes


NO_PRICE_LIST = {
    "elevenlabs": "billed inside the ElevenLabs plan, so there is no per-call price to compare; the engine list is checked",
    "heygen": "billed in HeyGen plan credits; HeyGen publishes no price list to read, so check its pricing page by hand",
    "treg": "optional route; skipped when TREG_TOKEN is unset and the treg CLI is not installed",
    "openai": "no live pricing API lookup is wired for OpenAI yet; verify against OpenAI's pricing page",
    "gemini": "no live pricing API lookup is wired for Gemini yet; verify against Google's pricing page",
}


def cmd_model_check(args, cfg, tools, errors, rows, fetch=fetch_fal_price, treg_fetch=fetch_treg_price,
                    eleven_fetch=fetch_eleven_models) -> int:
    """The monthly check: compare the config with what each host lists and charges today. Reports only; it never
    writes the config, never spends and never changes a default. Sid decides what to do with the report.
    A host whose lookup fails is named in lookup_failed and the rest of the report still comes out."""
    today = dt.date.today()
    before = json.loads(json.dumps(cfg))
    hosts = sorted({m["host"] for m in before["models"].values()})
    changes, checked, failed, wrapped = [], [], {}, []
    if "fal" in hosts:
        key = os.environ.get("FAL_KEY") or os.environ.get("FAL_AI_API_KEY")
        if not key:
            failed["fal"] = "FAL_KEY is not in the environment; configure it with `cs connect fal` or your workspace `.env`"
        else:
            try:
                changes += price_changes(cfg, fetch, key, pause=args.pause)
                wrapped = wrapped_report(cfg, fetch, key, pause=args.pause)
                checked.append("fal")
            except Exception as exc:  # noqa: BLE001 - one host down must not lose the report
                failed["fal"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    if "treg" in hosts and _treg_available(treg_fetch):
        try:
            changes += treg_changes(cfg, treg_fetch)
            checked.append("treg")
        except Exception as exc:  # noqa: BLE001
            failed["treg"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    listing_only = {}
    if "elevenlabs" in hosts:
        key = os.environ.get("ELEVENLABS_API_KEY")
        if not key:
            failed["elevenlabs"] = "ELEVENLABS_API_KEY is not in the environment; configure it with `cs connect elevenlabs` or your workspace `.env`"
        else:
            try:
                changes += eleven_missing(before, eleven_fetch(key))
                listing_only["elevenlabs"] = NO_PRICE_LIST["elevenlabs"]
            except Exception as exc:  # noqa: BLE001
                failed["elevenlabs"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    stale, untested = [], []
    for model_id, model in before["models"].items():
        if model.get("route"):
            continue
        checked_on = (model.get("price") or {}).get("checked")
        if checked_on and (today - dt.date.fromisoformat(checked_on)).days > args.stale_days:
            stale.append({"model": model_id, "price_checked": checked_on})
        if model.get("price") and model_id not in before.get("blocked", {}):
            test = registry.last_test(model_id, rows)
            if test is None or not test.get("ok"):
                untested.append(model_id)
    not_checked = [h for h in hosts if h not in checked and h not in listing_only and h not in failed]
    report = {"model_check": "report only; nothing was written or spent", "on": today.isoformat(),
              "checked_hosts": checked, "listing_only": listing_only, "lookup_failed": failed,
              "not_checked": not_checked,
              "not_checked_note": {h: NO_PRICE_LIST.get(h, "no price lookup is wired for this host yet; check its "
                                                           "pricing page by hand") for h in not_checked},
              "changes": changes, "prices_older_than_days": {"days": args.stale_days, "models": stale},
              "priced_but_no_passing_live_test": untested,
              "wrapped_tool_endpoints": wrapped,
              "wrapped_tool_note": "fal's listing and price today for the endpoints our wrapped tools call. Their own "
                                   "price numbers live in models.json under wrapped_tools; compare by eye.",
              "defaults": {job: spec.get("default") for job, spec in before["jobs"].items()},
              "next": "Show Sid the changes. To save new prices: generate prices --job <job> --write."}
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    _say(report)
    return 0


def cmd_keys(args, cfg, tools, errors, rows) -> int:
    """Which key names are in the environment right now. Names only; a value is never read out."""
    _say({"keys": registry.keys_report(cfg), "note": cfg.get("keys_note")})
    return 0


COMMANDS = {"model-check": cmd_model_check, "keys": cmd_keys, "menu": cmd_menu, "quote": cmd_quote, "run": cmd_run, "compare": cmd_compare, "live-test": cmd_live_test,
            "prices": cmd_prices}


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="tools.generation.generate", description=__doc__.split("\n\n")[0])
    sub = top.add_subparsers(dest="command", required=True)
    jobs = sorted(registry.PACKAGES)

    def base(p):
        p.add_argument("--job", default="video", choices=jobs)
        p.add_argument("--video-type", help="the video's format, for its default (editorial-short, sketchnote, long-form ...)")

    def clip(p):
        base(p)
        p.add_argument("--seconds", type=int, help="video only")
        p.add_argument("--resolution")
        p.add_argument("--quality", help="image models that have a quality choice")
        p.add_argument("--n", type=int, default=1, help="images per call, where the model allows more than one")
        p.add_argument("--aspect", default="9:16", help="default 9:16 (Shorts)")
        p.add_argument("--audio", choices=("on", "off"), help="the model's own sound, where it has a switch")
        p.add_argument("--image", action="append", help="video: a start frame. image: a reference to edit from "
                                                        "(repeat for several). A local file or an https URL")
        p.add_argument("--shows-sid", action="store_true", help="say so when the picture shows Sid: refused here")
        p.add_argument("--video", help="the project id the cost belongs to (VID-...)")
        p.add_argument("--item", help="the asset or item the approval names")

    base(sub.add_parser("menu"))
    base(sub.add_parser("keys"))
    mc = sub.add_parser("model-check"); base(mc)
    mc.add_argument("--pause", type=float, default=2.5); mc.add_argument("--stale-days", type=int, default=35)
    mc.add_argument("--out", help="also write the report to this file")
    q = sub.add_parser("quote"); base(q)
    q.add_argument("--model"); q.add_argument("--plan"); q.add_argument("--asset")
    q.add_argument("--seconds", type=int); q.add_argument("--resolution"); q.add_argument("--n", type=int, default=1)
    q.add_argument("--edit", action="store_true", help="image: price an edit from references")
    r = sub.add_parser("run"); clip(r)
    r.add_argument("--model"); r.add_argument("--plan"); r.add_argument("--asset")
    r.add_argument("--prompt", required=True); r.add_argument("--out", required=True)
    c = sub.add_parser("compare"); clip(c)
    c.add_argument("--models", required=True, help="comma list, two or more")
    c.add_argument("--prompt", required=True); c.add_argument("--out-dir", required=True)
    c.add_argument("--confirm-total", type=float, help="the total this command printed, after Sid's yes")
    t = sub.add_parser("live-test"); base(t); t.add_argument("--model", required=True)
    t.add_argument("--out-dir", required=True); t.add_argument("--image", action="append")
    p = sub.add_parser("prices"); base(p); p.add_argument("--write", action="store_true")
    p.add_argument("--pause", type=float, default=2.5, help="seconds between price lookups")
    return top


def main(argv: Optional[List[str]] = None) -> int:
    args = parser().parse_args(argv)
    cfg = registry.load_effective_config()
    tools, errors = registry.discover(args.job)
    gate = _gate()
    rows = registry.test_rows(gate.ledger_dir())
    try:
        return COMMANDS[args.command](args, cfg, tools, errors, rows)
    except (Refused, registry.NoPrice) as exc:
        _say({"refused": str(exc), "sent": False})
        return REFUSED
    except gate.GateRefused as exc:
        _say({"gate": "refused", "sent": False, "reason": exc.reason, "ask_id": exc.ask_id, "ask": exc.ask})
        return GATE_REFUSED


if __name__ == "__main__":
    sys.exit(main())
