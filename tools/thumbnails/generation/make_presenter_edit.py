#!/usr/bin/env python3
"""Gated presenter thumbnail/cover editing routes (parameterized by creator profile and likeness ledger).

Supports ``styled``, ``rebuild``, ``variant``, ``edit``, ``scene``, ``black``, and ``upscale``
using the active workspace layout (``resolve_layout()``) and creator profile (``creator_profile()``).
Every output is registered in the active likeness ledger (unrated) for blind rating.
Every command is a dry run unless ``--yes`` is passed.
"""
from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse
import contextlib
import contextvars
import copy
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

_EDITS_ENV_VAR: contextvars.ContextVar[str] = contextvars.ContextVar("_EDITS_ENV_VAR", default="PRESENTER_EDITS_DIR")
_EDITS_DEFAULT_VAR: contextvars.ContextVar[str] = contextvars.ContextVar("_EDITS_DEFAULT_VAR", default="~/Pictures/presenter-thumbnail-edits")
_REAL_PREFIXES_VAR: contextvars.ContextVar[tuple[str, ...]] = contextvars.ContextVar("_REAL_PREFIXES_VAR", default=())


@contextlib.contextmanager
def profile_defaults(*, edits_env: str = "PRESENTER_EDITS_DIR", default_edits_dir: str = "~/Pictures/presenter-thumbnail-edits", extra_real_prefixes: tuple[str, ...] = ()):
    """Temporarily override edits dir env/default and extra real-photo prefixes for a CLI call."""
    t1 = _EDITS_ENV_VAR.set(edits_env)
    t2 = _EDITS_DEFAULT_VAR.set(default_edits_dir)
    t3 = _REAL_PREFIXES_VAR.set(tuple(extra_real_prefixes))
    try:
        yield
    finally:
        _EDITS_ENV_VAR.reset(t1)
        _EDITS_DEFAULT_VAR.reset(t2)
        _REAL_PREFIXES_VAR.reset(t3)

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import creator_profile, resolve_layout
from tools.thumbnails import studio_lib as L  # noqa: E402
from tools.thumbnails.checks import colour_pairs  # noqa: E402
from tools.thumbnails.generation import fal_api  # noqa: E402

HERE = os.path.dirname(os.path.realpath(__file__))
KEEP = (
    "Keep their face, face shape, eyes, eyebrows, nose, lips, teeth, skin tone, expression, "
    "hair style and length, pose, hands, camera angle and framing exactly identical. Same person, not a lookalike."
)
STANDING_FIXES = (
    "Grooming fixes only: reduce under-eye shadows so the under-eye skin matches cheek tone; keep hair natural and "
    "awake eyes with full irises visible. No beauty retouching, no skin smoothing, no glow or rim halo."
)
BLACK = (
    "Edit this photo. Change ONLY the background to a solid, pure, flat black studio backdrop with no light spill "
    "and no glow around the hair. " + KEEP + " Keep clothing and lighting exactly identical. Photorealistic, no text."
)
FACE_RULES = (
    "Keep expression and head angle exactly as in Image 1 (same eyes, eyebrows, mouth and tilt). Head and shoulders "
    "fill at least a third of the frame height. Relight gently: keep natural skin tone, no colour cast on skin."
)
SCENE = """{roles}

A real photograph for a YouTube thumbnail, 16:9. Scene: {scene}. Subject: the presenter from Image 1, framed chest-up, \
placed on the {side} third of the frame, head filling about 40% of the frame height, looking into the lens. \
{pose}.

Lighting: {light} The light matches the scene's light direction and colour. Background about two stops darker than the face.

Camera: 85mm portrait lens at f/2.8, eye level, sharp focus on the eyes, background softly out of focus but \
recognisable. Real skin texture, visible pores, natural asymmetry, fine flyaway hairs.

Keep exactly from Image 1: face, facial structure, eyes, eyebrows, nose, lips, teeth, skin tone, hairline and hair length. \
Same real person, not a lookalike; do not beautify or change age. \
{fixes}

Composition: uncluttered, one dominant colour, high contrast, rich natural colour, clean empty space on the \
{other} third for a headline. No text, letters, numbers, logos or watermarks anywhere."""
DEFAULT_LIGHT = (
    "large soft key light from camera-{key} at 45 degrees, a slightly warm rim light from behind on the "
    "{rim} outlining hair and shoulders."
)
VARIANT_KEEP = (
    "Keep everything else exactly the same as Image 1: face, facial structure, expression, eyes, eyebrows, "
    "nose, teeth, skin tone, hair (same real person, not a lookalike, do not beautify), "
    "clothing, camera position, framing and lighting."
)
LOOK = {
    "tasteful": (
        "Look: premium and professional, like a high-end editorial portrait. Plain warm neutral backdrop (soft "
        "greige and light warm beige) with a gentle vignette; soft natural window light from camera-left with a "
        "gentle fill; natural colour grading; no coloured gels, no neon, no glow, no rim halo; crisp detail, "
        "sharp focus on the eyes."
    ),
}


def presenter_name() -> str:
    return str(creator_profile().get("name") or "presenter")


def likeness_script() -> str:
    return str(engine_root() / "tools/presenter/likeness/likeness_review.py")


def edits_dir(*, env_var: str | None = None, default_dir: str | None = None) -> str:
    env_key = env_var or _EDITS_ENV_VAR.get()
    env = os.environ.get(env_key)
    if env:
        return os.path.expanduser(env)
    layout = resolve_layout()
    if layout.mode == "split":
        return str(layout.state_dir / "presenter-thumbnail-edits")
    return os.path.expanduser(default_dir or _EDITS_DEFAULT_VAR.get())


def style_sets_path() -> str:
    return os.path.join(L.studio_dir(), "style-refs/style-sets.yaml")


def ocr_script() -> str:
    return os.path.join(os.path.dirname(HERE), "checks", "text_ocr.py")


def today_dir(*, edits_root: str | None = None) -> str:
    d = os.path.join(edits_root or edits_dir(), datetime.date.today().isoformat())
    os.makedirs(d, exist_ok=True)
    return d


def register(paths, method):
    subprocess.run([sys.executable, likeness_script(), "add", "--method", method, *paths], check=True)


def ledger_item(ref):
    items = L.ledger()["items"]
    if ref in items:
        return ref, items[ref]
    path = os.path.abspath(os.path.expanduser(ref))
    digest = L.sha(path)[:16] if os.path.exists(path) else None
    if digest in items:
        return digest, items[digest]
    raise SystemExit(f"{ref} is not in the likeness ledger")


def need_yes(ref):
    key, item = ledger_item(ref)
    if item.get("label") != "yes":
        raise SystemExit(
            f"{os.path.basename(item['path'])} is rated {item.get('label')!r}. {presenter_name()} must rate it 'yes' first."
        )
    return key, item


def unique(path):
    stem, ext = os.path.splitext(path)
    n, p = 2, path
    while os.path.exists(p):
        p, n = f"{stem}-{n}{ext}", n + 1
    return p


def gpt_edit(src, prompt, n, quality, name, a, refs=(), size="auto"):
    who = presenter_name()
    cost = fal_api.estimate("edit", quality, n)
    print(f"model {fal_api.GPT_IMAGE_EDIT} | {n} image(s) | quality {quality} | size {size} | est. ${cost:.2f}")
    print(f"input: {src}" + "".join(f"\nreference: {r}" for r in refs) + f"\nprompt: {prompt}")
    if not a.yes:
        print("dry run: nothing generated. Add --yes to generate and bill.")
        return []
    res = fal_api.run(
        fal_api.GPT_IMAGE_EDIT,
        {
            "prompt": prompt,
            "image_urls": [fal_api.data_uri(p) for p in (src, *refs)],
            "num_images": n,
            "quality": quality,
            "image_size": size,
            "output_format": "png",
        },
    )
    L.log_event("spend", usd=cost, what=f"{who} edit {name}: {n}x GPT Image 2 edit {quality} (estimate)", model=fal_api.GPT_IMAGE_EDIT)
    outs = []
    for i, im in enumerate(res.get("images", []), 1):
        outs.append(fal_api.download(im["url"], unique(os.path.join(today_dir(), f"{name}{'' if n == 1 else f'-{i}'}.png"))))
    return outs


def real_source(source, extra_real_prefixes=()):
    src = os.path.abspath(os.path.expanduser(source))
    real_dirs = (
        os.path.join(L.studio_dir(), "refs"),
        os.path.expanduser("~/Pictures/presenter-shoot-"),
        *(os.path.expanduser(p) for p in _REAL_PREFIXES_VAR.get()),
        *(os.path.expanduser(p) for p in extra_real_prefixes),
    )
    is_real = any(src.startswith(d) for d in real_dirs)
    if not is_real:
        try:
            _, item = ledger_item(src)
            is_real = item.get("kind") == "real"
        except SystemExit:
            pass
    if not is_real:
        raise SystemExit(
            f"edit and scene start from a real, sharp photo of {presenter_name()} (refs/real/ or a registered real ledger item)"
        )
    return src


def face_lock(outs, base_path, name):
    """Restore presenter face from the base photo into each output. Returns images that passed."""
    from tools.presenter.likeness import face_restore

    raw_dir, rej_dir = os.path.join(today_dir(), "_raw"), os.path.join(today_dir(), "_face-rejected")
    os.makedirs(raw_dir, exist_ok=True)
    passed = []
    for o in outs:
        raw = unique(os.path.join(raw_dir, os.path.basename(o)))
        os.replace(o, raw)
        r = face_restore.restore(raw, base_path, out=o)
        L.log_event(
            "face_lock", name=name, raw=raw, base=base_path, status=r["status"],
            align_err=r["align_err"], base_sim=r["base_sim"], reason=r.get("reason", ""),
        )
        if r["status"] == "restored":
            passed.append(o)
            print(f"face locked: {os.path.basename(o)} (landmark error {r['align_err']:.1%}, match {r['base_sim']})")
        else:
            os.makedirs(rej_dir, exist_ok=True)
            if os.path.exists(o):
                os.remove(o)
            os.replace(raw, unique(os.path.join(rej_dir, os.path.basename(raw))))
            print(f"rejected: {os.path.basename(o)}: {r['reason']}")
    return passed


def rounds(a, generate, base_path, name):
    passed = []
    for rnd in range(1, a.max_rounds + 1):
        outs = generate(rnd)
        passed += face_lock(outs, base_path, name) if a.face_lock else outs
        if len(passed) >= a.want:
            break
        if rnd < a.max_rounds:
            print(f"round {rnd}: {len(passed)} of {a.want} passed; generating again")
    if len(passed) < a.want:
        print(
            f"only {len(passed)} of {a.want} passed after {a.max_rounds} round(s). Nothing else is shown. "
            "Try a base photo whose expression matches the design, or a simpler design."
        )
    return passed


def cmd_edit(a):
    src = real_source(a.source)
    if L.check_name(a.name, "concept"):
        raise SystemExit("--name is lowercase-kebab: <frame>-<outfit-or-pose>[-<background>]")
    prompt = f"Edit this photo: {a.change.strip()}. {KEEP} {STANDING_FIXES} Photorealistic photo, no text."
    outs = gpt_edit(src, prompt, a.n, a.quality, a.name, a)
    if outs:
        register(outs, f"GPT Image 2 edit of real photo {os.path.basename(src)} ({a.change.strip()}), make_presenter_edit.py {datetime.date.today()}")
        print("\n".join(outs))
        print(f"next: {presenter_name()} rates them blind (likeness_review.py serve --only-unlabeled)")


def cmd_scene(a):
    who = presenter_name()
    src = real_source(a.source)
    if L.check_name(a.name, "concept"):
        raise SystemExit("--name is lowercase-kebab: <scene>-<frame>")
    ids = [need_yes(r)[1]["path"] for r in (a.identity or [])]
    refs = [r if os.path.isabs(r) else L.studio_path(r) for r in (a.ref or [])]
    for r in ids + refs:
        if not os.path.exists(r):
            raise SystemExit(f"image not found: {r}")
    roles = ["Image 1 is the identity reference: this exact person."]
    n = 2
    for _ in ids:
        roles.append(f"Image {n} is the same person (approved likeness), for identity only.")
        n += 1
    for _ in refs:
        roles.append(f"Image {n} is the scene reference: use only its setting, props and lighting, never its people.")
        n += 1
    other = "left" if a.side == "right" else "right"
    light = a.light or DEFAULT_LIGHT.format(key=a.side, rim=other)
    prompt = SCENE.format(
        roles=" ".join(roles), scene=a.scene.strip().rstrip("."), side=a.side,
        pose=a.pose.strip().rstrip("."), light=light, fixes=STANDING_FIXES, other=other,
    )
    m = fal_api.SCENE_MODELS[a.model]
    cost = round(m["usd"] * a.n, 3)
    print(f"model {m['endpoint']} | {a.n} image(s) | {m['args']} | est. ${cost:.2f}")
    print("inputs: " + ", ".join([src, *ids, *refs]) + f"\nprompt:\n{prompt}")
    if not a.yes:
        print("dry run: nothing generated. Add --yes to generate and bill.")
        return
    res = fal_api.run(
        m["endpoint"],
        {"prompt": prompt, "image_urls": [fal_api.data_uri(p) for p in (src, *ids, *refs)],
         "num_images": a.n, "output_format": "png", **m["args"]},
    )
    L.log_event("spend", usd=cost, what=f"{who} scene {a.name}: {a.n}x {m['endpoint']} (estimate)", model=m["endpoint"])
    outs = [fal_api.download(im["url"], unique(os.path.join(today_dir(), f"{a.name}-{a.model}{'' if a.n == 1 else f'-{i}'}.png")))
            for i, im in enumerate(res.get("images", []), 1)]
    if outs:
        register(
            outs,
            f"{m['endpoint']} scene from real photo {os.path.basename(src)}"
            + (f" + approved {', '.join(os.path.basename(i) for i in ids)}" if ids else "")
            + (f" + scene refs {', '.join(os.path.basename(r) for r in refs)}" if refs else "")
            + f" ({a.scene.strip()[:100]}), make_presenter_edit.py scene {datetime.date.today()}",
        )
        print("\n".join(outs))
        print(f"next: {who} rates them blind (likeness_review.py serve --only-unlabeled)")


def ocr(path, text):
    r = subprocess.run([sys.executable, ocr_script(), path, "--expect", text], capture_output=True, text=True)
    v = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {"status": "error", "message": r.stderr[-200:]}
    return f"{v['status'].upper()} ({v['message']})"


def people(a):
    out = []
    for spec in (getattr(a, "person", None) or []):
        if "=" not in spec:
            raise SystemExit(f'--person needs "label=path", got {spec!r}')
        label, path = (x.strip() for x in spec.split("=", 1))
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.exists(path):
            raise SystemExit(f"person photo not found: {path}")
        out.append((label, path))
    return out


def person_lines(pp, first):
    return [
        f"Image {first + i} is a real photo of {label}, who also appears in the thumbnail: keep their face, facial "
        "structure, eyes, eyebrows, nose, skin tone, hair and glasses exactly as in this photo; same real person, not a "
        "lookalike, do not beautify or change age. Use only the person from this photo, not its background."
        for i, (label, _) in enumerate(pp)
    ]


def colour_check(path):
    r = colour_pairs.measure(path)
    return f"{r['status'].upper()} {r['message']}"


def cover_model(a):
    model = copy.deepcopy(fal_api.SCENE_MODELS[a.model])
    if getattr(a, "aspect_ratio", "16:9") == "9:16":
        args = model["args"]
        if isinstance(args.get("image_size"), dict):
            size = args["image_size"]
            size["width"], size["height"] = size["height"], size["width"]
        elif "aspect_ratio" in args:
            args["aspect_ratio"] = "9:16"
        else:
            args["image_size"] = "portrait_16_9"
    return model


def cmd_styled(a):
    import yaml

    who = presenter_name()
    sets_path = style_sets_path()
    sets = yaml.safe_load(open(sets_path))["sets"]
    names = [n.strip() for n in a.style.split(",") if n.strip()]
    for n in names:
        if n not in sets:
            raise SystemExit(f"unknown style set {n!r}; choose from {sorted(sets)} (style-refs/style-sets.yaml)")
    if L.check_name(a.name, "concept"):
        raise SystemExit("--name is lowercase-kebab: <idea>")
    lists, files = [sets[n]["files"] for n in names], []
    for i in range(max(len(x) for x in lists)):
        for x in lists:
            if i < len(x) and x[i] not in files:
                files.append(x[i])
    styles_dir = os.path.join(L.studio_dir(), "style-refs")
    styles = [os.path.join(styles_dir, f) for f in files]
    gone = [s for s in styles if not os.path.exists(s)]
    if gone:
        print(f"warning: {len(gone)} style reference(s) missing, skipped: "
              + ", ".join(os.path.relpath(g, styles_dir) for g in gone))
        styles = [s for s in styles if s not in gone]
    styles = styles[: a.n_styles]
    if not styles:
        raise SystemExit("no style references on disk for this set")
    style_desc = " / ".join(sets[n]["description"] for n in names)
    tag = "+".join(names)
    ids = [need_yes(r)[1]["path"] for r in (a.identity or [])]
    if not ids:
        raise SystemExit(f"--identity: at least one ledger 'yes' image of {who}")
    logos = [r if os.path.isabs(r) else L.studio_path(r) for r in (a.ref or [])]
    pp = people(a)
    imgs = styles + ids + [p for _, p in pp] + logos
    if len(imgs) > 16:
        raise SystemExit(f"{len(imgs)} images; the model takes 16 at most (lower --n-styles)")
    for p in imgs:
        if not os.path.exists(p):
            raise SystemExit(f"image not found: {p}")
    s0, i0, p0, l0 = 1, len(styles) + 1, len(styles) + len(ids) + 1, len(styles) + len(ids) + len(pp) + 1
    rng = lambda a_, n: f"Image {a_}" if n == 1 else f"Images {a_}-{a_ + n - 1}"  # noqa: E731
    parts = [
        f"{rng(s0, len(styles))} are style references: proven YouTube thumbnails. Match their design language: "
        f"layout conventions, lighting, colour, typography, depth and level of polish ({style_desc}). "
        "Never copy their people, their text, their characters or their exact composition.",
        f"{rng(i0, len(ids))} show the presenter. "
        + ("The presenter is this exact person" if pp else "The only person in the thumbnail is this exact person")
        + ": keep their face, facial structure, eyes, eyebrows, nose, skin tone and hair exactly; same real person, not a "
        "lookalike, do not beautify. " + STANDING_FIXES,
    ]
    parts += person_lines(pp, p0)
    if logos:
        parts.append(f"{rng(l0, len(logos))} are real logos: reproduce each exactly as given, never redraw or invent a logo.")
    ratio = getattr(a, "aspect_ratio", "16:9")
    parts.append(f"Make one {'vertical Short cover' if ratio == '9:16' else 'YouTube thumbnail'}, {ratio}: {a.brief.strip().rstrip('.')}.")
    if a.colours:
        field, pop = [c.strip() for c in a.colours.split(",", 1)]
        parts.append(
            f"Colour: build the thumbnail on two colours far apart on the colour wheel. {field.capitalize()} is "
            f"the large field (the background, the set or the light on it); {pop} goes on the hero object, the "
            "caption accent and a rim or practical light, so it pops against the field. Everything else stays "
            "neutral. Keep the presenter's skin tone natural; never tint their face with either colour."
        )
    parts.append(
        f'The only text in the thumbnail is exactly: "{a.text}", spelled exactly, large and bold, in the style of '
        "the references; no other words, letters or numbers anywhere."
        if a.text
        else "No text, letters or numbers anywhere."
    )
    prompt = "\n\n".join(parts)
    m = cover_model(a)
    cost = round((m["usd"] + 0.003 * len(imgs)) * a.n, 3)
    print(f"model {m['endpoint']} | {a.n} image(s) | {len(styles)} style refs + {len(ids)} {who} + {len(pp)} other people + {len(logos)} logos | est. ${cost:.2f}")
    print(f"prompt:\n{prompt}")
    if not a.yes:
        print("dry run: nothing generated. Add --yes to generate and bill.")
        return
    res = fal_api.run(
        m["endpoint"],
        {"prompt": prompt, "image_urls": [fal_api.data_uri(p) for p in imgs],
         "num_images": a.n, "output_format": "png", **m["args"]},
        cost_usd=cost,
    )
    L.log_event("spend", usd=cost, what=f"styled thumbnail {a.name} ({tag}): {a.n}x {m['endpoint']} (estimate)", model=m["endpoint"])
    outs = [fal_api.download(im["url"], unique(os.path.join(today_dir(), f"{a.name}-{tag}-{i}.png")))
            for i, im in enumerate(res.get("images", []), 1)]
    if not outs:
        return
    register(
        outs,
        f"styled thumbnail ({tag} style refs, {who} from {', '.join(os.path.basename(i) for i in ids)}) via "
        f"{m['endpoint']}: {a.brief.strip()[:100]}, make_presenter_edit.py styled {datetime.date.today()}",
    )
    for o in outs:
        if a.text:
            print(f"{o}\n   text: {ocr(o, a.text)}")
        else:
            print(o)
        print(f"   colour: {colour_check(o)}")
    print(f"next: contact-sheet them, drop any with the wrong face or a failed text check; {who} rates the rest (likeness_review.py serve --only-unlabeled)")


def cmd_rebuild(a):
    who = presenter_name()
    key, item = need_yes(a.item)
    if L.check_name(a.name, "concept"):
        raise SystemExit("--name is lowercase-kebab: <idea>")
    design = os.path.abspath(os.path.expanduser(a.design))
    logos = [r if os.path.isabs(r) else L.studio_path(r) for r in (a.ref or [])]
    pp = people(a)
    for p in [design, *logos]:
        if not os.path.exists(p):
            raise SystemExit(f"image not found: {p}")
    l0 = 3 + len(pp)
    logo_line = (
        f" Images {l0}-{l0 - 1 + len(logos)} are the real logos used in the design: reproduce them exactly."
        if len(logos) > 1
        else f" Image {l0} is the real logo used in the design: reproduce it exactly."
        if logos
        else ""
    )
    logo_line += "".join(" " + x + " Place that person where they appear in Image 2." for x in person_lines(pp, 3))
    prompt = (
        "Image 1 is a real photograph of the presenter and is the base image. Keep their face exactly as in Image 1: face "
        "shape, eyes, eyebrows, nose, mouth, smile, teeth, skin tone, skin texture and hair, unchanged and pixel-faithful. "
        "Same real person; do not regenerate or beautify their face. "
        + ("Dress them in the clothing shown in Image 2.\n\n" if a.clothing_from_design else "Keep their clothing from Image 1.\n\n")
        + "Image 2 is the finished YouTube thumbnail design to rebuild around them: copy its layout, background, "
        "lighting, objects, logos and its caption text exactly as written." + logo_line + "\n\n"
        "Place the presenter from Image 1 where the presenter is in Image 2 and relight with Image 2's light. "
        + FACE_RULES + " Use case: a 16:9 YouTube thumbnail. No other text."
    )
    m = cover_model(a)
    if getattr(a, "aspect_ratio", "16:9") == "9:16":
        prompt = prompt.replace(
            "Use case: a 16:9 YouTube thumbnail.",
            "Use case: a vertical 9:16 Short cover, preserving the portrait layout of Image 2.",
        )
    cost = round((m["usd"] + 0.01) * a.n, 3)
    print(f"model {m['endpoint']} | {a.n} image(s) per round, up to {a.max_rounds} round(s) until {a.want} pass | base "
          f"{os.path.basename(item['path'])} | est. ${cost:.2f} per round, ${cost * a.max_rounds:.2f} at most | face lock "
          f"{'on' if a.face_lock else 'OFF'}\nprompt:\n{prompt}")
    if not a.yes:
        print("dry run: nothing generated. Add --yes to generate and bill.")
        return

    def generate(rnd):
        res = fal_api.run(
            m["endpoint"],
            {"prompt": prompt, "image_urls": [fal_api.data_uri(p) for p in (item["path"], design, *[q for _, q in pp], *logos)],
             "num_images": a.n, **m["args"]},
            cost_usd=cost,
        )
        L.log_event("spend", usd=cost, what=f"rebuild {a.name} on ledger {key} (round {rnd}): {a.n}x {m['endpoint']} (estimate)", model=m["endpoint"])
        return [fal_api.download(im["url"], unique(os.path.join(today_dir(), f"{a.name}-rebuild-{a.model}-{i}.png")))
                for i, im in enumerate(res.get("images", []), 1)]

    outs = rounds(a, generate, item["path"], a.name)
    if outs:
        register(
            outs,
            f"rebuild of ledger yes {key} ({os.path.basename(item['path'])}) into design {os.path.basename(design)} via "
            f"{m['endpoint']}{', face restored from the base photo' if a.face_lock else ''}, make_presenter_edit.py rebuild "
            f"{datetime.date.today()}",
        )
        for o in outs:
            print(o)
            if a.text:
                print("   text: " + ocr(o, a.text))
            print("   colour: " + colour_check(o))
        print(f"next: {who} rates (likeness_review.py serve --only-unlabeled)")


def cmd_variant(a):
    who = presenter_name()
    key, item = need_yes(a.item)
    if L.check_name(a.name, "concept"):
        raise SystemExit("--name is lowercase-kebab: <idea>-<frame>")
    refs = [r if os.path.isabs(r) else L.studio_path(r) for r in (a.ref or [])]
    for r in refs:
        if not os.path.exists(r):
            raise SystemExit(f"reference not found: {r}")
    roles = "".join(f" Image {i} is a reference ({os.path.basename(r)}): copy it exactly where the change uses it."
                    for i, r in enumerate(refs, 2))
    text_rule = ("Any text must be exactly the words given in quotes above, spelled exactly; no other words anywhere."
                 if a.allow_text else "No text, letters or numbers anywhere.")
    prompt = (
        f"Edit Image 1. Make one change only: {a.change.strip().rstrip('.')}.{roles} "
        + (LOOK[a.look] + " " if a.look else "")
        + (VARIANT_KEEP.replace(", camera position, framing and lighting", " and camera angle") if a.look else VARIANT_KEEP)
        + " " + FACE_RULES.split(". ")[0] + ". Real photograph, real skin texture and pores. "
        + text_rule
    )
    m = fal_api.SCENE_MODELS[a.model]
    cost = round(m["usd"] * a.n, 3)
    print(f"model {m['endpoint']} | {a.n} image(s) | {m['args']} | est. ${cost:.2f}")
    print("inputs: " + ", ".join([item["path"], *refs]) + f"\nprompt:\n{prompt}")
    print(f"up to {a.max_rounds} round(s) until {a.want} pass; face lock {'on' if a.face_lock else 'OFF'}")
    if not a.yes:
        print("dry run: nothing generated. Add --yes to generate and bill.")
        return

    def generate(rnd):
        res = fal_api.run(
            m["endpoint"],
            {"prompt": prompt, "image_urls": [fal_api.data_uri(p) for p in (item["path"], *refs)],
             "num_images": a.n, "output_format": "png", **m["args"]},
        )
        L.log_event("spend", usd=cost, what=f"{who} variant {a.name} (round {rnd}): {a.n}x {m['endpoint']} (estimate)", model=m["endpoint"])
        return [fal_api.download(im["url"], unique(os.path.join(today_dir(), f"{a.name}-{a.model}-{i}.png")))
                for i, im in enumerate(res.get("images", []), 1)]

    outs = rounds(a, generate, item["path"], a.name)
    if outs:
        register(
            outs,
            f"single-change variant of ledger yes {key} ({os.path.basename(item['path'])}) via {m['endpoint']}"
            f"{' (face restored from the base photo)' if a.face_lock else ''}: "
            f"{a.change.strip()[:110]}, make_presenter_edit.py variant {datetime.date.today()}",
        )
        print("\n".join(outs))
        print(f"next: contact-sheet them, reject any that changed the person, then {who} rates (likeness_review.py serve --only-unlabeled)")


def cmd_black(a):
    key, item = need_yes(a.item)
    stem = os.path.splitext(os.path.basename(item["path"]))[0]
    outs = gpt_edit(item["path"], BLACK, 1, a.quality, f"{stem}-black", a)
    if outs:
        register(outs, f"GPT Image 2 background-only swap to pure black of ledger {key}, make_presenter_edit.py {datetime.date.today()}")
        print(outs[0])
        print(f"next: {presenter_name()} rates it; once 'yes', run `upscale` on it")


def cmd_upscale(a):
    key, item = need_yes(a.item)
    cost = fal_api.estimate("upscale")
    print(f"model {fal_api.UPSCALE} RealESRGAN_x4plus face=False | est. ${cost:.2f} | input {item['path']}")
    if not a.yes:
        print("dry run: nothing generated. Add --yes to upscale and bill.")
        return
    res = fal_api.run(
        fal_api.UPSCALE,
        {"image_url": fal_api.data_uri(item["path"]), "scale": 4, "model": "RealESRGAN_x4plus", "face": False},
    )
    L.log_event("spend", usd=cost, what=f"ESRGAN 4x of ledger {key}", model=fal_api.UPSCALE)
    stem = os.path.splitext(os.path.basename(item["path"]))[0]
    img = res.get("image") or (res.get("images") or [{}])[0]
    out = fal_api.download(img["url"], unique(os.path.join(today_dir(), f"{stem}-4x.png")))
    subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), "thumbnail_studio.py"), "add-compositing", out, "--from", key], check=True)


def main():
    who = presenter_name()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    x = sp.add_parser("edit")
    x.add_argument("source")
    x.add_argument("--name", required=True)
    x.add_argument("--change", required=True, help="clothes and/or background only")
    x.add_argument("--n", type=int, default=2)
    x.set_defaults(f=cmd_edit)
    x = sp.add_parser("styled")
    x.add_argument("--name", required=True)
    x.add_argument("--style", required=True, help="style set in thumbnail-studio/style-refs/style-sets.yaml")
    x.add_argument("--brief", required=True, help=f"ONE sentence: what {who} is doing and the hero objects")
    x.add_argument("--text", help="the exact headline the model writes (checked by Apple Vision afterwards)")
    x.add_argument("--colours", help='"field,pop": the colour pair from the concept spec')
    x.add_argument("--identity", action="append", help=f"ledger 'yes' image of {who} (1-2)")
    x.add_argument("--ref", action="append", help="kit logo tile (repeatable)")
    x.add_argument("--person", action="append", help='"label=photo" of another real person in the thumbnail (repeatable)')
    x.add_argument("--n-styles", type=int, default=8)
    x.add_argument("--model", choices=list(fal_api.SCENE_MODELS), default=fal_api.LIKENESS_DEFAULT)
    x.add_argument("--n", type=int, default=4)
    x.set_defaults(f=cmd_styled)
    x = sp.add_parser("rebuild")
    x.add_argument("item", help=f"ledger path or key of an APPROVED photo of {who}, pose close to the design")
    x.add_argument("--design", required=True, help="the styled draft (step 1 output) to rebuild around them")
    x.add_argument("--name", required=True)
    x.add_argument("--ref", action="append", help="kit logo tile used in the design (repeatable)")
    x.add_argument("--person", action="append", help='"label=photo" of another real person in the design (repeatable)')
    x.add_argument("--clothing-from-design", action="store_true")
    x.add_argument("--model", choices=list(fal_api.SCENE_MODELS), default=fal_api.LIKENESS_DEFAULT)
    x.add_argument("--n", type=int, default=2)
    x.add_argument("--text", help="the caption in the design; checked with Apple Vision on every result")
    x.set_defaults(f=cmd_rebuild)
    x = sp.add_parser("variant")
    x.add_argument("item", help=f"ledger path or key of an APPROVED image of {who} (never a previous result)")
    x.add_argument("--name", required=True)
    x.add_argument("--change", required=True, help="the ONE change, naming references as Image 2, Image 3 ...")
    x.add_argument("--ref", action="append", help="logo tile or prop reference, in Image 2.. order (repeatable)")
    x.add_argument("--look", choices=list(LOOK))
    x.add_argument("--allow-text", action="store_true")
    x.add_argument("--model", choices=list(fal_api.SCENE_MODELS), default=fal_api.LIKENESS_DEFAULT)
    x.add_argument("--n", type=int, default=4)
    x.set_defaults(f=cmd_variant)
    x = sp.add_parser("scene")
    x.add_argument("source", help=f"a real photo of {who} with the expression the thumbnail needs")
    x.add_argument("--name", required=True)
    x.add_argument("--scene", required=True)
    x.add_argument("--pose", required=True)
    x.add_argument("--light")
    x.add_argument("--identity", action="append")
    x.add_argument("--ref", action="append")
    x.add_argument("--model", choices=list(fal_api.SCENE_MODELS), default=fal_api.LIKENESS_DEFAULT)
    x.add_argument("--side", choices=["left", "right"], default="right")
    x.add_argument("--n", type=int, default=2)
    x.set_defaults(f=cmd_scene)
    for name, f in (("black", cmd_black), ("upscale", cmd_upscale)):
        x = sp.add_parser(name)
        x.add_argument("item", help="ledger path or key of an approved image")
        x.set_defaults(f=f)
    for p in sp.choices.values():
        p.add_argument("--quality", choices=list(fal_api.PRICE), default="high")
        p.add_argument("--yes", action="store_true", help="actually generate and bill")
    for name in ("styled", "rebuild"):
        sp.choices[name].add_argument("--aspect-ratio", choices=["16:9", "9:16"], default="16:9")
    for name in ("rebuild", "variant"):
        p = sp.choices[name]
        p.add_argument("--want", type=int, default=1)
        p.add_argument("--max-rounds", type=int, default=3)
        p.add_argument("--no-face-lock", dest="face_lock", action="store_false")
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
