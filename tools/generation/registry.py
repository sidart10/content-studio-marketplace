"""The provider registry: which adapters exist, which models the config names, and what state each model is in.

An adapter is one class (one small file) that knows how to call one provider. Adapters are found by scanning
the packages in PACKAGES, so a new file shows up with no other wiring. The config (models.json, beside this
file) names the models Sid can pick: each points at an adapter, carries its fixed inputs, its price with the
date it was checked, and how its length, resolution and aspect options are spelled for that adapter.

A model is usable only when all of these hold (ADR 0002): it is not blocked, its adapter loaded, its key is in
the environment, a price is on file, the host lists it, and its last live test passed.
"""

from __future__ import annotations

import importlib
import inspect
import json
import os
import pkgutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

CONFIG_PATH = Path(__file__).with_name("models.json")
TESTS_FILE = "provider-tests.jsonl"

# job -> packages scanned for adapters. Vendored OpenMontage adapters first, our own after.
PACKAGES: Dict[str, List[str]] = {
    "video": ["tools.generation.vendor.openmontage.video", "tools.generation.adapters"],
    "image": ["tools.generation.vendor.openmontage.graphics", "tools.generation.adapters"],
    # Jobs done by our own working tools (ADR 0002: wrap, do not rewrite). Their models carry a "route".
    "music": [],
    "upscale": [],
    "mask": [],
    "voice": [],
    "twin": [],
    "transcription": [],
}
CAPABILITY_JOB = {"video_generation": "video", "image_generation": "image"}

# Frame sizes for token-priced models (fal: tokens = height x width x fps x seconds / 1024, at 24 fps).
FRAME = {"480p": (854, 480), "540p": (960, 540), "720p": (1280, 720), "768p": (1366, 768),
         "1080p": (1920, 1080), "2k": (2560, 1440), "4k": (3840, 2160)}
TOKEN_FPS = 24


class NoPrice(ValueError):
    """The model has no usable price on file. Nothing may be sent until one is looked up."""


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    return json.loads(Path(path or CONFIG_PATH).read_text(encoding="utf-8"))


def _merge_dicts(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_dicts(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_effective_config(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load base models config merged with <workspace>/generation-overrides.json.

    Resolves `require_live_test`: defaults to False in split creator mode and True in embedded mode,
    unless overridden by the base catalog or the workspace override file.
    """
    from tools.shared.workspace_layout import resolve_layout

    cfg = load_config(path)
    layout = resolve_layout()
    overrides_path = layout.generation_overrides_path
    if overrides_path.is_file():
        overrides = json.loads(overrides_path.read_text(encoding="utf-8"))
        if not isinstance(overrides, dict):
            raise ValueError(f"generation overrides must be a JSON object: {overrides_path}")
        cfg = _merge_dicts(cfg, overrides)
    cfg["require_live_test"] = bool(cfg.get("require_live_test", layout.mode != "split"))
    return cfg


def save_config(cfg: Dict[str, Any], path: Optional[Path] = None) -> None:
    target = Path(path or CONFIG_PATH)
    temporary = target.with_name(target.name + ".part")
    temporary.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(target)


def discover(job: Optional[str] = None) -> Tuple[Dict[str, Any], List[str]]:
    """Load every adapter for a job (or all jobs). Returns ({adapter name: instance}, [load errors])."""
    from tools.generation.vendor.openmontage.base_tool import BaseTool

    tools: Dict[str, Any] = {}
    errors: List[str] = []
    for job_name, packages in PACKAGES.items():
        if job and job != job_name:
            continue
        for package_name in packages:
            try:
                package = importlib.import_module(package_name)
            except Exception as exc:  # a broken package must not hide the others
                errors.append(f"{package_name}: {exc}")
                continue
            for info in pkgutil.iter_modules(package.__path__):
                if info.name.startswith("_"):
                    continue
                try:
                    module = importlib.import_module(f"{package_name}.{info.name}")
                except Exception as exc:
                    errors.append(f"{package_name}.{info.name}: {exc}")
                    continue
                for _, cls in inspect.getmembers(module, inspect.isclass):
                    if cls.__module__ != module.__name__ or not issubclass(cls, BaseTool) or inspect.isabstract(cls):
                        continue
                    if CAPABILITY_JOB.get(getattr(cls, "capability", "")) != job_name:
                        continue
                    try:
                        tools[cls.name] = cls()
                    except Exception as exc:
                        errors.append(f"{cls.__name__}: {exc}")
    return tools, errors


def key_set(model: Dict[str, Any]) -> bool:
    """True when one of the model's keys is in the environment, or its signed-in command-line tool is installed."""
    cli = model.get("signed_in_cli")
    if cli and (Path.home() / ".local/bin" / cli).is_file():
        return True
    return any(os.environ.get(name, "").strip() for name in model.get("keys", []))


def keys_report(cfg: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Every key name the layer knows, what it opens, and whether it is in the environment. Names only, never values."""
    cfg = cfg or load_effective_config()
    out = []
    for name, spec in (cfg.get("keys") or {}).items():
        used_by = sorted(m for m, model in cfg["models"].items() if name in model.get("keys", []))
        out.append({"key": name, "set": bool(os.environ.get(name, "").strip()), "opens": spec.get("opens"),
                    "models": len(used_by), "note": spec.get("note")})
    return out


def test_rows(folder: Optional[Path] = None) -> List[Dict[str, Any]]:
    if folder is None:
        from tools.shared.workspace_layout import resolve_layout
        folder = resolve_layout().ledgers_dir
    path = Path(folder) / TESTS_FILE
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def last_test(model_id: str, rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    mine = [r for r in rows if r.get("model") == model_id]
    return mine[-1] if mine else None


def state(model_id: str, cfg: Dict[str, Any], tools: Dict[str, Any], rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Why a model can or cannot be used right now. `usable` is true only when `reasons` is empty."""
    model = cfg["models"][model_id]
    reasons: List[str] = []
    if model_id in cfg.get("blocked", {}):
        reasons.append("blocked: " + str(cfg["blocked"][model_id].get("reason", "no reason given")))
    if not key_set(model):
        reasons.append("no key (" + " or ".join(model.get("keys", [])) + ")")
    if model.get("route"):
        # A working tool of ours does this job with its own spend-gate calls; it was proven before the layer.
        return {"model": model_id, "usable": not reasons, "reasons": reasons, "last_test": None}
    if model.get("tool") not in tools:
        reasons.insert(1 if model_id in cfg.get("blocked", {}) else 0, f"no adapter ({model.get('tool')})")
    if model.get("listed") is False:
        reasons.append("host does not list it (checked " + str(model.get("listed_checked", "?")) + ")")
    price = model.get("price") or {}
    if price.get("unit_price") is None:
        reasons.append("no price on file")
    else:
        try:
            estimate_usd(model, (model.get("seconds") or {}).get("test", 1), (model.get("resolution") or {}).get("test"))
        except NoPrice as exc:
            reasons.append(f"price not usable: {exc}")
    test = last_test(model_id, rows)
    require_live_test = bool(cfg.get("require_live_test", True))
    if test is None and require_live_test:
        reasons.append("no live test yet")
    elif test is not None and not test.get("ok"):
        reasons.append("last live test failed (" + str(test.get("at", "?"))[:10] + ")")
    return {"model": model_id, "usable": not reasons, "reasons": reasons, "last_test": test}


def estimate_usd(model: Dict[str, Any], seconds: Optional[float], resolution: Optional[str], *, count: int = 1,
                 price_key: str = "price") -> float:
    """Dollars for one call (a clip of `seconds`, or `count` images), from the price on file.

    Raises NoPrice when there is none or its unit is unknown. `price_key` is "edit_price" for an image edit,
    which a host may price differently from a fresh image."""
    price = model.get(price_key) or {}
    if price.get("unit_price") is None:
        raise NoPrice("no price on file" + ("" if price_key == "price" else f" for {price_key.replace('_price', '')}s"))
    unit, rate = str(price.get("unit", "")).lower(), float(price["unit_price"])
    if unit in ("images", "image"):
        spec = model.get("resolution") or {}
        times = (spec.get("price_times") or {}).get(resolution or spec.get("default"), 1)
        return round(rate * int(count) * float(times), 4)
    if unit in ("seconds", "second"):
        if seconds is None:
            raise NoPrice("a per-second price needs a length")
        by_resolution = price.get("by_resolution")
        if by_resolution:   # a host that charges each resolution its own rate
            chosen = resolution or (model.get("resolution") or {}).get("default")
            if chosen not in by_resolution:
                raise NoPrice(f"no per-second price on file for {chosen!r}")
            rate = float(by_resolution[chosen])
        # "margin": how far over its quote the host has been seen to settle, so the approved figure covers the bill.
        return round(rate * float(seconds) * (1 + float(price.get("margin") or 0)), 4)
    if unit == "1000 tokens":
        if seconds is None:
            raise NoPrice("a per-token video price needs a length")
        size = FRAME.get(str(resolution or (model.get("resolution") or {}).get("default") or "").lower())
        if not size:
            raise NoPrice(f"token price needs a known resolution, got {resolution!r}")
        tokens = size[0] * size[1] * TOKEN_FPS * float(seconds) / 1024
        return round(tokens / 1000 * rate, 4)
    if unit in ("videos", "video", "requests", "request", "generations", "generation"):
        return round(rate, 4)
    # "units" and anything else: the host does not say what one unit is, so no figure is invented.
    raise NoPrice(f"price unit {price.get('unit')!r} is not understood; look up what one unit is before using it")


def default_model(cfg: Dict[str, Any], job: str, video_type: Optional[str] = None) -> Tuple[Optional[str], str]:
    """The config's pick for a job: the video type's default if set, else the job default. (None, why) if neither."""
    spec = cfg["jobs"][job]
    if video_type and (spec.get("default_by_video_type") or {}).get(video_type):
        return spec["default_by_video_type"][video_type], f"default for {video_type}"
    if spec.get("default"):
        return spec["default"], "job default"
    return None, spec.get("default_note") or "no default set"


def blocked_engine(engine: Optional[str], cfg: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Why a provider's own model id (eleven_v3, heygen-voice-1 ...) may not be used, or None."""
    cfg = cfg or load_effective_config()
    for model_id, block in (cfg.get("blocked") or {}).items():
        if engine and engine in (cfg["models"].get(model_id, {}).get("engines") or []):
            return f"{block.get('reason', 'no reason given')} ({block.get('by', '?')}, {block.get('on', '?')})"
    return None


def wrapped(name: str) -> Dict[str, Any]:
    """The config block a wrapped tool reads its model names and prices from (effective models config, wrapped_tools)."""
    return load_effective_config()["wrapped_tools"][name]
