"""Minimal fal.ai queue client (standard library only) plus cost estimates.

Needs FAL_KEY in the environment: run scripts through `tools/workspace/with-secrets.sh`,
which loads the 1Password Environment "AI Agents". If FAL_KEY is missing, ask
Sid to add it to that Environment; never ask for the key in chat.

Every run() goes through the spend gate (tools/shared/spend_gate.py): it needs a live approval of Sid's that covers
the provider (images by default; music for beds) and the video or item, inside its budget, and records the cost
against the video and run. A refusal exits 3 with one ask for Sid; nothing is sent.

Endpoints are overridable because fal publishes more than one ID for the same
model (FAL_GPT_IMAGE_EDIT, FAL_GPT_IMAGE, FAL_UPSCALE).
"""
import base64
import json
import mimetypes
import os
import time
import urllib.request

# Model names and prices live in the one generation config (tools/generation/models.json, wrapped_tools,
# ADR 0002). This module keeps its own queue client and spend-gate calls; only the constants moved.
if not __package__:
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
from tools.generation.registry import wrapped as _wrapped  # noqa: E402

_CFG = _wrapped("thumbnails.fal_api")


def _endpoint(spec):
    """The endpoint on file; an env override still wins, because fal publishes more than one ID per model."""
    return os.environ.get(spec["env"], spec["endpoint"]) if spec.get("env") else spec["endpoint"]


GPT_IMAGE = _endpoint(_CFG["gpt_image"])
GPT_IMAGE_EDIT = _endpoint(_CFG["gpt_image_edit"])
UPSCALE = _endpoint(_CFG["upscale"])
# Whole-scene thumbnails (make_sid_edit.py scene). gpt25 is the likeness default (Sid's bake-off, 2026-10-18);
# another model touches his face only when he names it.
SCENE_MODELS = {
    key: {"endpoint": GPT_IMAGE_EDIT if spec.get("endpoint_from") == "gpt_image_edit" else _endpoint(spec),
          "args": spec["args"], "usd": sum(spec["usd_parts"][1:], spec["usd_parts"][0])}
    for key, spec in _CFG["scene_models"].items()
}
LIKENESS_DEFAULT = _CFG["likeness_default"]

# USD per output image for GPT Image 2 (date in the config), nearest size.
# Edits also bill input-image tokens; the estimate adds a margin for that.
PRICE = dict(_CFG["gpt_image_2_usd_per_image"])
EDIT_INPUT_MARGIN = _CFG["edit_input_margin_usd"]
UPSCALE_PRICE = _CFG["upscale"]["usd"]


def estimate(kind, quality="high", n=1):
    if kind == "upscale":
        return round(UPSCALE_PRICE * n, 3)
    per = PRICE[quality] + (EDIT_INPUT_MARGIN if kind == "edit" else 0)
    return round(per * n, 3)


def _key():
    k = os.environ.get("FAL_KEY")
    if not k:
        raise SystemExit("FAL_KEY is not set. Run through tools/workspace/with-secrets.sh; if it is still missing, "
                         "ask Sid to add FAL_KEY to the 1Password Environment 'AI Agents'.")
    return k


def data_uri(path):
    mime = mimetypes.guess_type(path)[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()


def _req(url, payload=None, method="GET"):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method,
                               headers={"Authorization": f"Key {_key()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as resp:
        return json.loads(resp.read())


def endpoint_estimate(endpoint):
    """USD for one call when the caller gave none: the known price, else the highest image price (overestimate)."""
    for m in SCENE_MODELS.values():
        if m["endpoint"] == endpoint:
            return m["usd"]
    if endpoint == UPSCALE:
        return UPSCALE_PRICE
    if endpoint == GPT_IMAGE_EDIT:
        return PRICE["high"] + EDIT_INPUT_MARGIN
    return PRICE["high"] if endpoint == GPT_IMAGE else 0.30


def run(endpoint, arguments, timeout=600, *, cost_usd=None, provider="image", video=None, item=None,
        decision_type="image_generation", caller=None):
    """Check the spend gate, submit to the fal queue, wait, record the cost, return the result JSON."""
    from tools.shared import spend_gate as gate
    estimate = float(cost_usd if cost_usd is not None else endpoint_estimate(endpoint))
    try:
        ticket = gate.authorize(provider, estimate, caller=caller or f"fal_api:{endpoint}",
                                video=video or gate.infer_video(), item=item, decision_type=decision_type)
    except gate.GateRefused as exc:
        gate.refuse_exit(exc)
    sub = _req(f"https://queue.fal.run/{endpoint}", arguments, "POST")
    # fal bills on submit; record now (an estimate: fal returns no price) so a failed poll still counts
    ticket.record(estimate, estimated=True, endpoint=endpoint, request_id=sub.get("request_id"))
    status_url, response_url = sub["status_url"], sub["response_url"]
    t0 = time.time()
    while True:
        st = _req(status_url)
        if st.get("status") == "COMPLETED":
            return _req(response_url)
        if st.get("status") in ("FAILED", "ERROR"):
            raise RuntimeError(f"fal {endpoint} failed: {st}")
        if time.time() - t0 > timeout:
            raise TimeoutError(f"fal {endpoint} still running after {timeout}s; request {sub.get('request_id')}")
        time.sleep(2)


def download(url, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with urllib.request.urlopen(url, timeout=120) as r, open(dst, "wb") as f:
        f.write(r.read())
    return dst
