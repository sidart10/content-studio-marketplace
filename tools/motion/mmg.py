#!/usr/bin/env python3
"""make-motion-graphics CLI: the mechanical gates between the creator's words and a checked, logged motion graphic.

    mmg.py route "<request>" [--caller C] [--style PACK] [--aspect 16:9] [--project VID] [--decided "..."]
                                                                  form, variant, style (JSON)
    mmg.py route <spec.json>                                      the same for a card's request, and whether it agrees
    mmg.py new <form> --project <VID> --request "<creator's words>" [--style PACK] [--id SPEC-ID] [--variant V] [--caller C]
               [--stops "Santa Monica,Joshua Tree"] [--decided "quote: <creator's words>"] [--agent-may-pick "<caller's words>"]
    mmg.py new <VID> <spec-id> --form <form> --request "..."      the same, in the order SKILL.md writes it
    mmg.py validate <spec.json> [--repin]                         L0: schema, params, sources, pack, rejects, eases, times
    mmg.py frames <spec.json> [--only sf-atlas,sf-dusk]           styleframe stills and a probe for each variant, then the
                                                                  board (each row builds in frames/<id>/build, never build/)
    mmg.py board <spec.json>                                      rebuild the board from stills already made
    mmg.py build <spec.json> [--variant ID] [--quality Q] [--no-render] [--renders-dir DIR]
    mmg.py render <spec.json> [--quality draft|looks|delivery] [--renders-dir DIR]
    mmg.py check <spec.json> [--keep-going] [--skip-critic "reason"]    L0 to L4 in order, then L5 from critic.jsonl
    mmg.py sheet <spec.json | render file> [--times 0,3.3,6.2] [--out sheet.png]
    mmg.py critic-prep <spec.json> [--mode proof|styleframes] [--against <render> | bank:<VID>/<item>] [--run r2]
                                                                  critic/<run-id>/ for the motion-critic, A/B drawn at random
    mmg.py log <spec.json> --pick sf-dusk --sid-said "his exact words"   (a mix: --mix sf-dusk,sf-atlas)
    mmg.py log <spec.json> --verdict approved|rejected|revise|note --sid-said "his exact words" [--unverified-reason R]
    mmg.py log <spec.json> --note "agent observation" --source <file or check>
    mmg.py log <spec.json> --place --timeline "VLOG v10s-n" --start 0 --dur 6.5 [--unverified-reason R]
                                                                  (any log: --dry-run prints the bank calls; --no-bank
                                                                  saves the card but leaves the bank alone, for
                                                                  practice and benchmark cards)
    mmg.py log <spec.json> --waive text_collision --run r1 --option sf-dusk@1a2b3c4d --reason "probe measured 31 px"
    mmg.py find [--form F] [--style PACK] ["<text>"] [--semantic]  bank items and spec cards of that form and style
    mmg.py upgrade-check <hf-version>                             the motion benchmark run against that version, before
                                                                  HF_VERSION moves (refused until the benchmark renders)
    mmg.py --self-test

Gates in order: `log --pick` needs status `frames` or later, the board and the picked rows' stills; an agent pick
needs the caller's permission on the card (`new --agent-may-pick`). `check` fails L1 when build/ is not the build in
lineage.content_hash, and L5 reads only a judgement whose candidate is `<variant>@<content_hash[:8]>`. `--skip-critic`
is refused while this build has an open veto from a `trusted` critic (tools/motion/critic_calibration.py; while it is
calibrating or advisory, L5 lists vetoes as advisory_vetoes and passes); the first piece of a form in a pack, with no approved video of that form
and pack to compare against, skips with `--skip-critic "first <form> in <pack>"` after a styleframes critic pre-screen
(`critic-prep --mode styleframes`). `log --place` and `log --verdict approved` need a passing check of the current
build, or `--unverified-reason`. Frames, critic runs and sheets of a card with an image or clip from a shoot need the
shoot's recorded agent_vision consent. A form param or style override no builder reads yet exits 3.

Each command prints one JSON object on stdout (progress goes to stderr; --json is accepted and changes nothing).
Exit codes: 0 done, 1 a gate failed, 2 refused (a rejected look, a hand-off, an approved piece), 3 no builder for
this form yet, 4 bad arguments.

Paths in a spec are workspace-relative (`workspace/...`, `studio-plugin/...`), absolute, or relative to the spec
folder. Every time is seconds from the graphic's own start; the render adds `handles.head` before t = 0 and
`handles.tail` after `duration_s`. Spec schema: ../assets/motion-spec.v1.schema.json; guide: ../references/spec-card.md;
router table: ../references/forms/index.md; layers: ../references/verification.md.

Builders: route-map `regional` (tools/motion/runtime/forms/route_map.py, the real OSRM road via tools.motion.runtime.route.driving_route,
the muted relief from tools/editing/vlog/map_base.py) and title-card `quote` (tools/motion/runtime/forms/quote_title.py). Any
other form runs when tools/motion/runtime/forms/<form_with_underscores>.py exposes from_spec(spec, params, ctx) returning
(body, script, css, fonts, assets) for lib/motion/project.make(); otherwise frames and build stop and name the recipe.

Standard library first. validate, new, check and --self-test re-run under the workspace .venv for jsonschema (without it
they fall back to a built-in reader of the same schema); frames, board, build, render, sheet and critic-prep re-run
there for Pillow and numpy. GRAPHICS_BANK_DIR points log and find at another bank, as it does for graphics_bank.py. Nothing here calls a paid service: OSRM routes and AWS terrain tiles are free and cached, renders
are local, and `hyperframes snapshot` always runs with --describe false.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout


import argparse
import copy
import fnmatch
import hashlib
import importlib
import importlib.util
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = engine_root()
PLUGIN = ROOT / "studio-plugin"  # studio-plugin when running inside an embedded checkout
SKILL = PLUGIN / "skills/make-motion-graphics"
if PLUGIN.is_dir():
    sys.path.insert(0, str(PLUGIN))  # for lib/
sys.path.insert(0, str(ROOT))
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402
from tools.motion.runtime import recipe as motion_recipe  # noqa: E402
from tools.motion import styles  # noqa: E402
from tools.motion import critic_calibration  # noqa: E402

SCHEMA = HERE / "assets/motion-spec.v1.schema.json"
FORM_ASSETS = HERE / "assets/forms"
FORMS_DIR = SKILL / "references/forms"
INDEX = FORMS_DIR / "index.md"
CANON = SKILL / "references/craft-canon.md"
BRIEF_FORMAT = PLUGIN / "skills/design-explainer-motion/references/motion-brief-format.md"
BANK = ROOT / "tools/motion/explainer/graphics_bank.py"
HIDDEN_CODE = ROOT / "tools/editing/longform/hidden_code_check.py"
PROBE = ROOT / "tools/motion/runtime/probe.py"
BENCHMARK = PLUGIN / "evals/motion-system/run_benchmark.py"
FOOTAGE_BANK = ROOT / "tools/footage/footage_bank.py"


def _layout():
    return resolve_layout()


def _ws_root() -> Path:
    return _layout().workspace_root


def _projects_dir() -> Path:
    return _layout().projects_dir


def _archive_dir() -> Path:
    return _layout().archive_dir


def _styles_dir() -> Path:
    return _layout().brand_dir / "styles"


def _rejected_path() -> Path:
    return _layout().brand_dir / "rejected.md"


def _relief_dir() -> Path:
    return _layout().banks_dir / "geo/relief"


def _places_path() -> Path:
    return _layout().banks_dir / "geo/places.json"


def _bank_history_path() -> Path:
    return Path(os.environ.get("GRAPHICS_BANK_DIR") or (_layout().banks_dir / "graphics-bank")) / "history.jsonl"


def _footage_bank_history() -> Path:
    return Path(os.environ.get("FOOTAGE_BANK") or (_layout().banks_dir / "footage-bank")) / "history.jsonl"
VIDEO_EXT = {".mp4", ".mov", ".webm", ".m4v"}

FORMS = ["route-map", "place-stamp", "kinetic-number", "title-card", "photo-moment", "chart", "callout", "post-card",
         "ui-recreation", "lower-third", "transition", "logo-reveal", "canvas"]
# forms that can be built as a seamless loop (spec `loop`; craft-canon §4.5). Route maps, place stamps, lower thirds and
# transitions are one-way moves; a hand-built card (build.builder) may loop too.
LOOP_FORMS = {"title-card", "kinetic-number", "chart", "post-card", "logo-reveal", "callout", "photo-moment", "ui-recreation"}
STATUS = ["draft", "spec_ok", "frames", "picked", "built", "verified", "sid_review", "approved", "rejected"]
CALLERS = {"edit-vlog", "compose-editorial-short", "design-explainer-motion", "edit-vertical-short", "social-derivatives",
           "plan-short-visuals", "plan-video-visuals", "sid"}
VERTICAL_CALLERS = {"compose-editorial-short", "edit-vertical-short", "plan-short-visuals"}
HF_KINDS = {"appearsBy", "before", "staysInFrame", "keepsMoving"}
EASE_BANNED = ["back", "elastic", "bounce"]
EXPORT_EXT = {"mov-4444-alpha": ("mov", "mov"), "mp4": ("mp4", "mp4"), "webm-alpha": ("webm", "webm")}
POP_QUESTION = "Which moment is this for, and what should the viewer take from it?"
DEFAULT_OVERRIDABLE = ["graphics.type.*", "graphics.margin_px.*", "graphics.motion.*", "layout.*", "type.*_px"]
NEEDS = {"validate": "jsonschema", "new": "jsonschema", "check": "jsonschema", "frames": "PIL", "board": "PIL", "compare": "jsonschema",
         "build": "PIL", "render": "PIL", "sheet": "numpy", "critic-prep": "numpy", "export-loop": "numpy"}

# Durations, placements and handles per form (references/intake.md "Defaults per form").
FORM_DEFAULTS = {
    "canvas": (4.0, "full-frame", 0.0),
    "route-map": (6.5, "full-frame", 1.0), "place-stamp": (3.5, "overlay", 1.0), "kinetic-number": (3.0, "overlay", 0.5),
    "title-card": (4.0, "overlay", 1.0), "photo-moment": (4.0, "overlay", 0.5), "chart": (5.0, "full-frame", 0.5),
    "callout": (2.5, "overlay", 0.0), "post-card": (4.0, "full-frame", 0.0), "ui-recreation": (6.0, "full-frame", 0.0),
    "lower-third": (3.5, "overlay", 0.5), "transition": (0.6, "full-frame", 0.0), "logo-reveal": (2.5, "overlay", 0.5),
}


class Fail(Exception):
    """A gate or argument failure: main() prints its JSON and exits with its code."""

    def __init__(self, msg: str, code: int = 1, **extra):
        super().__init__(msg)
        self.code, self.payload = code, {"ok": False, "error": msg, **extra}


def say(*a):
    print(*a, file=sys.stderr)


def out(obj, code: int = 0):
    print(json.dumps(obj, indent=1, ensure_ascii=False))
    return code


def now() -> str:
    from tools.shared.io import now_local_seconds
    return now_local_seconds()


def rel(p) -> str:
    p = Path(p).resolve()
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


_LEGACY_RESOURCE_DIRS = {
    "studio-plugin/lib/motion": "tools/motion/runtime",
    "studio-plugin/skills/design-explainer-motion/assets/sketchnote-9x16-kit":
        "tools/motion/explainer/assets/sketchnote-9x16-kit",
    "studio-plugin/skills/compose-editorial-short/assets/kit": "tools/editing/editorial/assets/kit",
}


def resolve(p, spec_dir: Path | None = None) -> Path:
    path = Path(str(p))
    if path.is_absolute():
        candidate = path
    elif str(p).startswith(("workspace/", "studio-plugin/", "tools/")):
        candidate = ROOT / path
    else:
        candidate = (spec_dir or ROOT) / path
    if candidate.exists():
        return candidate
    try:
        relative = candidate.relative_to(ROOT)
    except ValueError:
        return candidate
    if str(p).startswith(("lib/motion/", "skills/design-explainer-motion/assets/",
                          "skills/compose-editorial-short/assets/")):
        relative = Path("studio-plugin") / path
    if ".." in relative.parts:
        return candidate
    for old, new in _LEGACY_RESOURCE_DIRS.items():
        if relative.is_relative_to(old):
            resource = ROOT / new / relative.relative_to(old)
            if resource.is_file():
                return resource
    return candidate


def sha_file(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def slug(text: str, n: int = 5) -> str:
    stop = STOP | {"route", "map", "card", "title", "classy", "muted", "posh", "quiet", "nice"}
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower().replace("\u2019", "'").replace("'s", ""))
    words = [w for w in re.findall(r"[a-z0-9]+", text) if w not in stop][:n]
    return "-".join(words)[:60].strip("-") or "graphic"


def dget(d, path: str, default=None):
    cur = d
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return default
    return cur


def deep_merge(a: dict, b: dict) -> dict:
    out_ = copy.deepcopy(a)
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out_.get(k), dict):
            out_[k] = deep_merge(out_[k], v)
        else:
            out_[k] = copy.deepcopy(v)
    return out_


# ---------------------------------------------------------------- spec files
def spec_path_of(arg) -> Path:
    p = Path(arg)
    if p.is_dir():
        p = p / "spec.json"
    if not p.is_file():
        raise Fail(f"no spec at {p}", 4)
    return p.resolve()


def load_spec(arg):
    p = spec_path_of(arg)
    try:
        return json.loads(p.read_text()), p
    except json.JSONDecodeError as e:
        raise Fail(f"{p} is not JSON: {e}", 1)


def save_spec(p: Path, spec: dict) -> None:
    fd, tmp = tempfile.mkstemp(prefix=".spec.", dir=p.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, p)


def project_dir(name_or_path: str) -> Path:
    p = Path(name_or_path)
    if p.is_dir() and (p / "content-manifest.yaml").exists():
        return p.resolve()
    for base in (_projects_dir(), _archive_dir()):
        if (base / name_or_path).is_dir():
            return (base / name_or_path).resolve()
    if p.is_dir():
        return p.resolve()
    raise Fail(f"no project {name_or_path} under {rel(_projects_dir())}", 4)


def project_of_spec(spec: dict, p: Path) -> str:
    if spec.get("project"):
        return spec["project"]
    parts = p.parent.parts  # .../<VID>/assets/motion/<spec-id>
    return parts[-4] if len(parts) >= 4 and parts[-2] == "motion" and parts[-3] == "assets" else p.parent.name


def set_status(spec: dict, new: str, force: bool = False) -> str:
    cur = spec.get("status", "draft")
    if force or cur not in STATUS or STATUS.index(new) > STATUS.index(cur) or new in ("approved", "rejected"):
        spec["status"] = new
    return spec["status"]


# ---------------------------------------------------------------- style packs
def design_status(d: Path) -> str:
    rec = d / "DESIGN.md"
    lines = rec.read_text().splitlines() if rec.is_file() else []
    if not lines or lines[0].strip() != "---":
        return ""
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("status:"):
            return (line.split(":", 1)[1].split() or [""])[0].lower()
    return ""


def pack_problem(name: str):
    """(dir or None, problem or "") for a style pack name."""
    styles_dir = _styles_dir()
    rejected = _rejected_path()
    if not name or "/" in name or name.startswith((".", "_")):
        return None, f"style.pack takes a folder name under {rel(styles_dir)}, not {name!r}"
    d, arch = styles_dir / name, styles_dir / "_archive" / name
    if d.is_dir() and design_status(d) == "rejected":
        return None, f"style {name} is marked rejected in {rel(d / 'DESIGN.md')}; see {rel(rejected)}"
    if not d.is_dir() and arch.is_dir():
        return None, f"style {name} is archived ({rel(arch)}): the creator turned it down; see {rel(rejected)}"
    if not d.is_dir():
        return None, f"no style pack {name} under {rel(styles_dir)}"
    return d, ""


def pack_tokens(name: str) -> dict:
    d, _ = pack_problem(name)
    t = (d / "tokens.json") if d else None
    return json.loads(t.read_text()) if t and t.is_file() else {}


def pack_sha(name: str) -> str:
    d, _ = pack_problem(name)
    t = (d / "tokens.json") if d else None
    return sha_file(t) if t and t.is_file() else ""


def usable_packs() -> list:
    styles_dir = _styles_dir()
    return sorted(d.name for d in styles_dir.iterdir() if d.is_dir() and not d.name.startswith(("_", "."))
                  and design_status(d) != "rejected") if styles_dir.is_dir() else []


def pack_canvas(name: str) -> dict:
    c = pack_tokens(name).get("canvas") or {}
    c = c.get("full", c) if isinstance(c, dict) else {}
    w, h, fps = int(c.get("width", 1920)), int(c.get("height", 1080)), int(c.get("fps", 30))
    return {"aspect": aspect_of(w, h), "w": w, "h": h, "fps": fps}


def aspect_of(w: int, h: int) -> str:
    a, b = w, h
    while b:
        a, b = b, a % b
    return f"{w // a}:{h // a}"


# ---------------------------------------------------------------- rejects and banned terms
NEG = {"no", "not", "never", "avoid", "without", "unlike", "instead", "except", "nothing", "don't", "dont", "stop"}


def _norm(t: str) -> str:
    t = str(t).lower().replace("’", "'").replace("“", '"').replace("”", '"').replace("`", "")
    return re.sub(r"\s+", " ", re.sub(r"(?<=[a-z0-9])-(?=[a-z0-9])", " ", t)).strip()


def _phrase_re(phrase: str):
    p = _norm(phrase)
    return re.compile(r"(?<![a-z0-9])" + re.escape(p) + r"(?:s|es|ed|d|ing)?(?![a-z0-9])")


def _negated(text: str, start: int) -> bool:
    before = re.findall(r"[a-z']+", text[:start])[-4:]
    return any(w in NEG for w in before)


def _clean_phrase(p: str) -> str:
    p = re.sub(r"\(.*?\)", "", p)
    p = re.sub(r"^(the|a|an)( (four|three|two))? ", "", _norm(p).strip(" .,;:\"'"))
    return p.strip(" .,;:\"'")


def rejected_phrases(path: Path | None = None) -> list:
    """[(phrase, line)] from rejected.md bullets: the bold name, its head before with/on/for, an archived pack's
    folder name, and the items of a comma list in its brackets (the four A/B treatments)."""
    path = _rejected_path() if path is None else path
    found = []
    if not path.is_file():
        return found
    for line in path.read_text().splitlines():
        m = re.match(r"\s*-\s+\*\*(.+?)\*\*\s*(\(([^)]*)\))?", line)
        if not m:
            continue
        title, paren = m.group(1), m.group(3) or ""
        t = _clean_phrase(title)
        ph = {t}
        for sep in (" with ", " on ", " for "):
            if sep in t:
                ph.add(t.split(sep)[0].strip())
        if t.endswith(" kit"):
            ph.add(t[:-4])
        ph |= {w for w in t.split() if "." in w and len(w) > 3}
        for p in [paren] + re.findall(r"\(([^)]*)\)", title):
            if "," in p:
                ph |= {_clean_phrase(re.sub(r"^(and|or) ", "", i.strip())) for i in p.split(",")}
        for arch in re.findall(r"styles/_archive/([a-z0-9-]+)/", line):
            base = re.sub(r"-v\d+$", "", arch)
            ph |= {_norm(arch), _norm(base)}
        found += [(p, line.strip()) for p in sorted(ph) if len(p) >= 4]
    return found


def pack_reject_phrases(pack: str) -> list:
    """[(phrase, line)] from a pack's rejects.md: quoted words in the bold names and the parts after "with"."""
    d, _ = pack_problem(pack)
    f = (d / "rejects.md") if d else None
    found = []
    if not f or not f.is_file():
        return found
    for line in f.read_text().splitlines():
        m = re.match(r"\s*-\s+\*\*(.+?)\*\*", line)
        if not m:
            continue
        title = m.group(1)
        ph = {_norm(q) for q in re.findall(r'"([^"]+)"', title)}
        raw_t = re.sub(r"\(.*?\)", "", title)
        if " with " in raw_t.lower():
            # split the "with" list before normalising, so a hyphenated compound ("first-and-last-frame video") stays
            # one phrase; a single word from that list is too loose to match (it flagged "value first", 2026-10-21)
            tail = raw_t[raw_t.lower().index(" with ") + 6:]
            ph |= {p for p in (_clean_phrase(_norm(x)) for x in re.split(r"\s+and\s+|,\s*", tail)) if len(p.split()) >= 2}
        found += [(p, line.strip()) for p in sorted(ph) if len(p) >= 4]
    return found


def find_rejects(text: str, phrases: list, waivers=()) -> list:
    t = _norm(text)
    hits = []
    for ph, line in phrases:
        if any(_norm(w.get("phrase", "")) in (ph,) or ph in _norm(w.get("phrase", "")) for w in waivers if w.get("sid_said")):
            continue
        for m in _phrase_re(ph).finditer(t):
            if not _negated(t, m.start()):
                hits.append({"phrase": ph, "rejected": line[:400]})
                break
    return hits


def banned_terms() -> list:
    src = CANON if CANON.is_file() else BRIEF_FORMAT
    text = src.read_text() if src.is_file() else ""
    line = next((l for l in text.splitlines() if l.startswith("**Default, everywhere**")), "")
    body = line.split("): ", 1)[1] if "): " in line else ""
    if not body:
        lines = text.splitlines()
        i = next((k for k, l in enumerate(lines) if "banned list" in l.lower() and l.startswith("#")), None)
        body = next((l for l in lines[i + 1:] if l.strip()), "") if i is not None else ""
    terms = []
    for raw in body.rstrip(".").split(","):
        term = _norm(raw.replace('"', "")).strip(" .")
        if not term or "easing" in term:
            continue
        for part in ([term] + term.split(" and ")) if " and " in term else [term]:
            words = part.split()
            if words and len(words[-1]) > 4 and words[-1].endswith("s"):
                words[-1] = words[-1][:-1]
            terms.append(" ".join(words))
    return sorted(set(terms))


# ---------------------------------------------------------------- router
STOP = set("""a an the this that these those our my his her their its it it's of on in at to from for with by as and or is
are be was were show put make made get give use using over through out all how what where who we i me you us one own just
like so then there here up into about very more some any each video graphic graphics animated animation motion please can
could would should want need let lets i'd im it's do does did when while also only""".split())
SPECIAL = {"pop": re.compile(r"(?<![a-z0-9])(?:a|one|the|sticky(?: note)?)\s+pops?(?![a-z0-9])|(?<![a-z0-9])pops(?![a-z0-9])")}

FORM_KEYWORDS = {
    "route-map": ["map", "route", "drive", "drove", "road trip", "journey", "itinerary"],
    "place-stamp": ["place stamp", "stamp", "location title", "place name", "where we are"],
    "kinetic-number": ["count up", "counter", "big number", "percent", "%", "a stat", "the stat", "stats", "statistic",
                       "split flap", "ticker", "odometer"],  # never a bare "stat": it matched "states"
    "title-card": ["title", "chapter", "title card", "chapter card", "opener", "end card", "day card"],
    "photo-moment": ["photo", "snapshot", "burst", "collage", "polaroid"],
    "chart": ["chart", "graph", "bar chart", "benchmark", "plot"],
    "callout": ["highlight", "underline", "circle this", "arrow", "callout", "point at"],
    "post-card": ["post", "x post", "tweet", "comment", "article", "blog post"],
    "ui-recreation": ["ui", "interface", "cursor", "click", "button", "settings screen", "rebuild the page"],
    "lower-third": ["lower third", "name tag", "name and title"],
    "transition": ["transition", "wipe", "whip", "light leak"],
    "logo-reveal": ["logo", "logo reveal", "wordmark"],
}
VARIANT_KEYWORDS = {
    ("route-map", "regional"): ["drive", "leg", "day trip"],
    ("route-map", "national"): ["trip overview", "whole trip", "whole drive", "entire trip", "overall", "all three states",
                                "every leg", "all the legs", "across the country"],
    ("route-map", "local"): ["walk", "around town", "neighbourhood", "neighborhood", "streets"],
    ("place-stamp", "plain"): ["location title", "place name", "where we are"],
    ("place-stamp", "mileage"): ["mileage", "miles so far", "how many miles", "mile counter", "miles"],
    ("place-stamp", "odometer"): ["odometer", "rolling digits"],
    ("place-stamp", "date"): ["date stamp", "camcorder", "date"],
    ("kinetic-number", "count-up"): ["count up", "%", "percent", "big number", "a stat", "the stat", "stats", "price"],
    ("kinetic-number", "odometer"): ["odometer", "digits rolling", "rolling digits"],
    ("kinetic-number", "split-flap"): ["split flap", "departure board"],
    ("title-card", "chapter"): ["chapter", "chapter card"],
    ("title-card", "day"): ["day card", "day title"],
    ("title-card", "opener"): ["opening title", "film title", "opener", "intro title"],
    ("title-card", "end"): ["end card", "closing title"],
    ("title-card", "quote"): ["own words", "quote", "quoted", "his words", "her words", "dad said", "mom said",
                              "dad's line", "mom's line", "line on screen"],
    ("title-card", "kinetic"): ["kinetic title", "kinetic", "tracking out"],
    ("title-card", "episode"): ["episode title"],
    ("photo-moment", "snapshot"): ["burst", "snapshot", "camera flash"],
    ("photo-moment", "print"): ["as a print", "slow push"],
    ("photo-moment", "collage"): ["collage", "photo grid", "all the photos"],
    ("chart", "bar"): ["bar", "compare", "benchmark", "scores"],
    ("chart", "line"): ["line chart", "trend", "over the year", "over time"],
    ("chart", "timeline"): ["timeline", "history", "how it happened"],
    ("chart", "connector-map"): ["connects to", "who connects", "lineage", "built on", "connector", "connector lines",
                                 "network", "badges", "who copied"],
    ("chart", "system-diagram"): ["system diagram", "node diagram", "abstract diagram", "dwarkesh", "boxes and lines",
                                  "dots and lines", "living diagram"],
    ("callout", "highlight"): ["highlight", "underline"],
    ("callout", "circle"): ["circle"],
    ("callout", "arrow"): ["arrow", "point at"],
    ("post-card", "x-post"): ["x post", "tweet", "twitter"],
    ("post-card", "comment"): ["comment"],
    ("post-card", "article"): ["article", "blog", "headline"],
    ("ui-recreation", "ui"): ["rebuild", "settings", "ui"],
    ("ui-recreation", "cursor-demo"): ["cursor", "click", "clicking through"],
    ("lower-third", "long-form"): ["long form", "channel", "intro"],
    ("lower-third", "name-tag"): ["name tag", "who this is", "vlog"],
    ("transition", "leak"): ["light leak", "leak", "day change"],
    ("transition", "whip"): ["whip"],
    ("transition", "push"): ["push"],
    ("logo-reveal", "wordmark"): ["wordmark", "logo"],
}
HANDOFF_KEYWORDS = {
    "design-explainer-motion": ["diagram", "explainer", "explain how", "how it works", "mechanism", "sketchnote",
                                "metaphor", "hand drawn", "pop"],
    "captions": ["captions", "subtitles"],
    "compose-editorial-short": ["whole editorial short", "make the short"],
    "build-channel-brand": ["end screen", "end screens", "sting", "intro sting", "channel sting", "bookend", "bookends",
                            "ograf", "ograf title", "channel brand"],
    "design-video-thumbnail": ["thumbnail", "thumbnails"],
    "social-derivatives": ["short cover", "reel cover", "tiktok cover", "cover image", "cover art", "cover for", "a cover",
                           "the cover"],
    "grade-video": ["lut", "luts", "grade", "colour grade", "color grade", "grading", "film look"],
    "make-3d-shots": ["3d shot", "3d", "blender", "exploded view", "cutaway", "make it 3d"],
    "make-math-animation": ["manim", "3blue1brown", "3b1b", "maths animation", "math animation", "equation", "equations",
                            "gradient descent", "loss curve", "loss landscape", "vectors", "function graph",
                            "graph that draws itself", "plot that draws itself", "curve that draws itself"],
}
HANDED_FORM = {"design-explainer-motion": "diagram", "compose-editorial-short": "editorial-short",
               "build-channel-brand": "channel-brand", "design-video-thumbnail": "thumbnail", "social-derivatives": "cover",
               "grade-video": "grade", "make-3d-shots": "3d-shot",
               "make-math-animation": "math-scene"}
# Fallback when references/forms/index.md is missing: (cues, form, variant, renderer, style cell, builder cell).
BUILTIN_TABLE = [
    (['"canvas engine"'], "canvas", "page", "hyperframes", "editorial-v1-9x16", "ready: `tools/motion/runtime/forms/canvas.py`"),
    (['"show the drive"', '"map for this leg"'], "route-map", "regional", "hyperframes", "vlog-family-v1-16x9", "ready: `tools/motion/runtime/forms/route_map.py`"),
    (['"the whole trip"', '"trip overview"'], "route-map", "national", "hyperframes", "vlog-family-v1-16x9", "recipe-only"),
    (['"our walk around town"'], "route-map", "local", "hyperframes", "vlog-family-v1-16x9", "recipe-only"),
    (['"location title"', '"where we are"'], "place-stamp", "plain", "hyperframes", "vlog-family-v1-16x9", "ready: `edit-vlog/scripts/graphics.py` `place_stamp`"),
    (['"mileage"', '"how many miles so far"'], "place-stamp", "mileage", "hyperframes", "vlog-family-v1-16x9", "ready: `graphics.py` `place_stamp`"),
    (['"count up to"', '"big number"'], "kinetic-number", "count-up", "hyperframes", "editorial-v1-9x16 (Shorts); vlog-family-v1-16x9 (vlog)", "recipe-only"),
    (['"odometer"', '"digits rolling"'], "kinetic-number", "odometer", "hyperframes", "vlog-family-v1-16x9", "recipe-only"),
    (['"split-flap"'], "kinetic-number", "split-flap", "hyperframes", "per video", "recipe-only"),
    (['"chapter card"'], "title-card", "chapter", "hyperframes", "vlog-family-v1-16x9", "ready: `graphics.py` `chapter_card`"),
    (['"opening title"'], "title-card", "opener", "hyperframes", "vlog-family-v1-16x9", "ready: `editorial_titles.py` kind `title`"),
    (['"his own words"', '"put Dad\'s line on screen"'], "title-card", "quote", "hyperframes", "vlog-family-v1-16x9", "ready for styleframes: `tools/motion/runtime/forms/quote_title.py`"),
    (['"kinetic title"'], "title-card", "kinetic", "hyperframes", "vlog-family-v1-16x9", "recipe-only"),
    (['"photo burst"', '"snapshot"'], "photo-moment", "snapshot", "hyperframes", "vlog-family-v1-16x9", "ready: `design-explainer-motion/scripts/snapshot_burst.py`"),
    (['"collage"'], "photo-moment", "collage", "hyperframes", "vlog-family-v1-16x9", "recipe-only"),
    (['"bar chart"', '"benchmark"'], "chart", "bar", "hyperframes", "editorial-v1-9x16", "recipe-only"),
    (['"line chart"'], "chart", "line", "hyperframes", "editorial-v1-9x16", "recipe-only"),
    (['"timeline"'], "chart", "timeline", "hyperframes", "editorial-v1-9x16", "recipe-only"),
    (['"system diagram"', '"node diagram"'], "chart", "system-diagram", "hyperframes", "editorial-v1-9x16", "ready: `tools/motion/runtime/forms/chart_system_diagram.py`"),
    (['"highlight this line"'], "callout", "highlight", "hyperframes", "editorial-v1-9x16", "recipe-only"),
    (['"circle this"', '"arrow to the button"'], "callout", "circle, arrow", "hyperframes", "editorial-v1-9x16", "recipe-only"),
    (['"the X post"', '"that comment"'], "post-card", "x-post, comment", "hyperframes", "editorial-v1-9x16", "recipe-only"),
    (['"the article"'], "post-card", "article", "hyperframes", "editorial-v1-9x16", "recipe-only"),
    (['"rebuild the UI"'], "ui-recreation", "ui", "hyperframes", "editorial-v1-9x16", "recipe-only"),
    (['"cursor clicking Share"'], "ui-recreation", "cursor-demo", "hyperframes", "editorial-v1-9x16", "recipe-only"),
    (['"lower third"', '"name and title"'], "lower-third", "long-form", "remotion-kit", "July Core Video Kit (VD-002)", "ready via `produce-video-assets`"),
    (['"name tag"'], "lower-third", "name-tag", "hyperframes", "vlog-family-v1-16x9", "ready: `editorial_titles.py` kind `name`"),
    (['"transition"', '"light leak"'], "transition", "leak", "hyperframes", "vlog-family-v1-16x9", "ready: `render_transition.py leak`"),
    (['"whip to the next place"'], "transition", "whip, push", "hyperframes", "not vlog-family", "ready: `render_transition.py whip`, `push`"),
    (['"logo reveal"'], "logo-reveal", "wordmark", "hyperframes", "channel brand", "recipe-only"),
    (['"diagram"', '"sketchnote page"', '"pop"'], "hand-off", "", "", "", "`design-explainer-motion`"),
    (['"3D shot"', '"in Blender"', '"exploded view"'], "hand-off", "", "", "", "`make-3d-shots`"),
    (['"react to my hands"', '"follows my hands"', '"swarm"'], "hand-off", "", "", "", "`make-reactive-effects`"),
    (['"captions"', '"subtitles"'], "hand-off", "", "", "", "`subtitle_cues.py`, `burn_captions.py`, editorial `caption_words`"),
    (['"make the Short"'], "hand-off", "", "", "", "`compose-editorial-short`"),
    (['"end screen"', '"intro sting"', '"bookend"', '"OGraf title"'], "hand-off", "", "", "", "`build-channel-brand`"),
    (['"thumbnail"'], "hand-off", "", "", "", "`design-video-thumbnail`"),
    (['"Short cover"', '"Reel cover"'], "hand-off", "", "", "", "`social-derivatives` (`make_short_covers.py`)"),
    (['"LUT"', '"grade"', '"colour grade"'], "hand-off", "", "", "", "`grade-video`"),
]


def _stem(w: str) -> str:
    w = re.sub(r"'s$", "", w)
    for suf in ("ing", "ed"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            w = w[: -len(suf)]
            break
    if len(w) > 3 and w.endswith("s"):
        w = w[:-1]
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return w


def _stems(text: str) -> set:
    return {_stem(w) for w in re.findall(r"[a-z']+", _norm(text)) if w not in STOP and len(w) > 1 and w != "pop"}


def _has(t: str, phrase: str) -> bool:
    p = _norm(phrase)
    if p in SPECIAL:
        return bool(SPECIAL[p].search(t))
    if p == "%":
        return "%" in t
    return bool(_phrase_re(p).search(t))


def _kw(t: str, phrases) -> tuple:
    hits = [p for p in phrases if _has(t, p)]
    return sum(len(_norm(p).split()) for p in hits), hits


def _cue_list(cell: str) -> list:
    """Sid's example words in a router cell: the quoted phrases, plus unquoted pieces such as "a whole editorial Short"."""
    quoted = re.findall(r'"([^"]+)"', cell)
    rest = re.sub(r'"[^"]*"', "", re.sub(r"\(.*?\)", "", cell))
    extra = [r.strip(" ,;.") for r in rest.split(",")]
    return quoted + [r for r in extra if len(r) >= 4][:3]


def _parse_table(text: str) -> list:
    rows, cols = [], None
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            if cols and rows:
                break
            cols = None if not rows else cols
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cols is None:
            low = [c.lower() for c in cells]
            if any("cue" in c for c in low) and any(c.strip() == "form" or c.startswith("form") for c in low):
                cols = {"cues": next(i for i, c in enumerate(low) if "cue" in c),
                        "form": next(i for i, c in enumerate(low) if c.strip() == "form" or c.startswith("form")),
                        "variant": next((i for i, c in enumerate(low) if "variant" in c), None),
                        "renderer": next((i for i, c in enumerate(low) if "renderer" in c), None),
                        "style": next((i for i, c in enumerate(low) if "style" in c), None),
                        "builder": next((i for i, c in enumerate(low) if "builder" in c or "owner" in c or "tool" in c), None)}
            continue
        if set(line.replace("|", "").strip()) <= set("-: "):
            continue
        get = lambda k: cells[cols[k]] if cols.get(k) is not None and cols[k] < len(cells) else ""  # noqa: E731
        rows.append((_cue_list(get("cues")), get("form").strip("` "), get("variant").strip("` "), get("renderer").strip("` "),
                     get("style"), get("builder")))
    return rows


def router_rows():
    """Rows of the router table, one per (form, variant), and where they came from."""
    raw, src = [], "built-in"
    if INDEX.is_file():
        raw = _parse_table(INDEX.read_text())
        src = rel(INDEX)
    if not raw:
        raw, src = [(c, f, v, r, s, b) for c, f, v, r, s, b in BUILTIN_TABLE], "built-in"
    rows = []
    for cues, form, variants, renderer, style, builder in raw:
        cues = [c.strip().strip('"') for c in cues if c.strip().strip('"')]
        if form.lower().replace(" ", "-") in ("hand-off", "handoff"):
            skills = [t for t in re.findall(r"`([^`]+)`", builder) if (PLUGIN / "skills" / t).is_dir()]
            rows.append({"form": "hand-off", "variant": "", "cues": cues, "renderer": "", "style_cell": "",
                         "builder_cell": builder, "skill": skills[0] if skills else None})
            continue
        for v in [x.strip().strip("`") for x in variants.split(",") if x.strip()] or [""]:
            rows.append({"form": form, "variant": v, "cues": cues, "renderer": renderer or "hyperframes",
                         "style_cell": style, "builder_cell": builder})
    return rows, src


def manifest_style(project: str | None):
    if not project:
        return None
    try:
        m = project_dir(project) / "content-manifest.yaml"
    except Fail:
        return None
    if not m.is_file():
        return None
    vals = {}
    for line in m.read_text().splitlines():
        mm = re.match(r"^\s*(design_system|visual_style|video_format|format):\s*\"?([A-Za-z0-9._-]+)", line)
        if mm and mm.group(1) not in vals:
            vals[mm.group(1)] = mm.group(2)
    ds = vals.get("design_system")
    if ds and pack_problem(ds)[0]:
        return ds, f"project manifest design_system ({rel(m)})"
    # the style word maps to its pack through the style registry (lib/styles.py): a Short's 9:16 pack, else 16:9
    vs = vals.get("visual_style")
    if vs:
        shapes = ["9:16", "16:9"] if "short" in (vals.get("format") or "short") else ["16:9", "9:16"]
        for aspect in shapes:
            pack = styles.pack_for(vs, aspect)
            if pack:
                return pack, f"project manifest visual_style: {vs}"
    if vals.get("video_format") == "footage-vlog" and styles.pack_for("vlog", "16:9"):
        return styles.pack_for("vlog", "16:9"), "project manifest video_format: footage-vlog"
    return None


VERTICAL_NO_PACK = "no 9:16 pack for this form yet"


def is_vertical(caller, aspect, text) -> bool:
    """A 9:16 request: the aspect says so, or (with no aspect given) a Shorts caller or the request's own words."""
    if aspect:
        return aspect == "9:16"
    return caller in VERTICAL_CALLERS or bool(_kw(_norm(text), ["short", "shorts", "reel", "tiktok", "vertical", "9:16"])[0])


def pick_style(row: dict, hint, caller, aspect, project, text):
    if hint:
        return hint, "the caller's style hint"
    vertical = is_vertical(caller, aspect, text)
    m = manifest_style(project)
    # a form asked for inside a sketchnote video still gets a form pack; a vertical request never gets a 16:9 project pack
    if m and not m[0].startswith("sketchnote") and not (vertical and "9x16" not in m[0]):
        return m
    cell = row.get("style_cell", "")
    styles_dir = _styles_dir()
    packs = [p for p in re.findall(r"[a-z]+(?:-[a-z0-9]+)*-v\d+(?:-[a-z0-9]+)*", cell) if (styles_dir / p).is_dir()]
    if not packs:
        return None, (cell or "no pack for this form yet") + ": treat it as a new look (three directions on the board)"
    t = _norm(text)
    vlog = caller == "edit-vlog" or aspect == "16:9" or _kw(t, ["vlog", "trip", "family"])[0]
    for p in packs:
        if vertical and "9x16" in p:
            return p, "router default for a Short"
    if vertical:  # the 16:9 pack would be cropped or squashed: ask instead (motion-system review 2026-10-18)
        return None, f"{VERTICAL_NO_PACK} (router: {cell})"
    for p in packs:
        if vlog and "16x9" in p:
            return p, "router default for 16:9"
    if aspect and not any(aspect.replace(":", "x") in p for p in packs):
        return None, (f"no {aspect} pack for this form yet (router: {cell}): long-form is a new look, three directions "
                      "on the board; say so")
    return packs[0], "router default"


STORY_BEATS_RE = re.compile(r"\b(?:across|over|in|into)\s+(?:two|three|four|five|six|several|multiple|many|\d+)\s+beats\b|"
                            r"\bbeat\s*1\b.*\bbeat\s*2\b|\bstep[- ]by[- ]step\b|\bhop by hop\b", re.I | re.S)
STORY_EXPLAIN_RE = re.compile(r"\bexplain(?:s|ing)?\b|\bhow\b.{0,60}\bworks?\b|\bmechanism\b|\bwhat happens when\b",
                              re.I | re.S)


def story_request(text: str) -> str:
    """Why a request is a multi-beat explanation (empty when it is not): several beats or a step-by-step trace
    named outright, or an explanation of how something works that also names beats or steps."""
    m = STORY_BEATS_RE.search(text)
    if not m:
        return ""
    e = STORY_EXPLAIN_RE.search(text)
    return f"multi-beat explanation: {m.group(0)!r}" + (f", {e.group(0)!r}" if e else "")


_FORM_REFERENCE = re.compile(
    r"`((?:tools/motion/runtime|(?:studio-plugin/)?lib/motion)/forms/[^`]+\.py)`"
)


def form_builder_references(cell: str) -> list[str]:
    return _FORM_REFERENCE.findall(cell)


def route(text: str, caller=None, style=None, aspect=None, project=None, decisions=None) -> dict:
    t = _norm(text)
    res = {"request": text, "outcome": None, "form": None, "variant": None}
    hits = find_rejects(text, rejected_phrases())
    if style:
        d, why = pack_problem(style)
        if not d and ("archived" in why or "rejected" in why):
            hits.append({"phrase": style, "rejected": why})
    if hits:
        return dict(res, outcome="refuse", reason="rejected-look", rejects=hits, offer=usable_packs(),
                    message=f"Refused: {hits[0]['phrase']!r} is a look the creator turned down ({rel(_rejected_path())}). "
                            "Offer an approved pack instead.")
    rows, src = router_rows()
    res["table"] = src
    story = story_request(text)
    if story:
        # a multi-beat explanation or a mechanism is an explanation before it is a look: style words ("paper
        # collage", "documentary") never pull it to a form (b14, Short 1 of the agents series, 2026-11-14)
        r = next((x for x in rows if x["form"] == "hand-off" and x.get("skill") == "design-explainer-motion"),
                 {"skill": "design-explainer-motion", "builder_cell": "`design-explainer-motion`", "cues": []})
        return dict(res, outcome="handoff", skill="design-explainer-motion", form=HANDED_FORM.get("design-explainer-motion"),
                    owner="design-explainer-motion", owner_cell=r["builder_cell"].replace("`", ""), why=story,
                    path=["three concepts per beat", "Concept Gate (sound-off pick)", "animatic with scratch narration",
                          "styleframes", "full-quality build"],
                    message="Hand-off: a multi-beat explanation goes through design-explainer-motion's concepts, Concept "
                            "Gate and animatic (or the Story gate in make-motion-graphics SKILL.md) before any "
                            "styleframes, whatever the look; no spec card yet.")
    stems = _stems(text)
    scored = []
    for i, r in enumerate(rows):
        s, why = 0.0, []
        for ph in r["cues"]:
            if _has(t, ph):
                s += 1 + len(_norm(ph).split())
                why.append(f'"{ph}"')
        ov = stems & set().union(*[_stems(ph) for ph in r["cues"]]) if r["cues"] else set()
        s += 0.5 * len(ov)
        why += sorted(ov)
        if r["form"] == "hand-off":
            key = r["skill"] or ("captions" if any("caption" in c.lower() for c in r["cues"]) else "")
            ks, kh = _kw(t, HANDOFF_KEYWORDS.get(key, []))
        else:
            ks, kh = _kw(t, VARIANT_KEYWORDS.get((r["form"], r["variant"]), []))
        scored.append({"i": i, "row": r, "row_score": s + ks, "why": why + kh})
    forms = {}
    for sc in scored:
        r = sc["row"]
        key = ("hand-off", r.get("skill") or r["builder_cell"]) if r["form"] == "hand-off" else ("form", r["form"])
        base, bh = (0, []) if key[0] == "hand-off" else _kw(t, FORM_KEYWORDS.get(r["form"], []))
        cur = forms.get(key)
        total = base + sc["row_score"]
        if cur is None or sc["row_score"] > cur["row_score"]:
            forms[key] = dict(sc, total=total, why=bh + sc["why"])
    ranked = sorted(forms.values(), key=lambda x: (-x["total"], x["i"]))
    best_form = next((x for x in ranked if x["row"]["form"] != "hand-off"), None)
    best_hand = next((x for x in ranked if x["row"]["form"] == "hand-off"), None)
    sketch = bool(style and style.startswith("sketchnote"))  # the router hands every sketchnote style to its owner
    hand_wins = bool(best_hand and best_hand["total"] >= 1.0 and best_hand["total"] >= (best_form["total"] if best_form else 0))
    if sketch or hand_wins:
        if hand_wins:
            r, why = best_hand["row"], ", ".join(best_hand["why"])
        else:
            r = next((x["row"] for x in ranked if x["row"]["form"] == "hand-off" and x["row"].get("skill") == "design-explainer-motion"),
                     {"skill": "design-explainer-motion", "builder_cell": "`design-explainer-motion`", "cues": []})
            why = f"the sketchnote style {style}"
        skill = r.get("skill")
        cues_text = " ".join(r.get("cues", [])).lower()
        handed = HANDED_FORM.get(skill) or ("captions" if "caption" in cues_text or "subtitle" in cues_text else "editorial-short")
        return dict(res, outcome="handoff", skill=skill, form=handed, owner=skill or r["builder_cell"].replace("`", ""),
                    owner_cell=r["builder_cell"].replace("`", ""), why=why,
                    message=f"Hand-off: send it back to the caller for {skill or r['builder_cell'].replace('`', '')} "
                            f"({rel(FORMS_DIR / 'hand-offs.md')}); no spec card here.")
    if not best_form or best_form["total"] < 1.0:
        return dict(res, outcome="question", question=POP_QUESTION,
                    message="Nothing in the request names what the graphic shows; ask the one intake question.")
    r = best_form["row"]
    # A number-led title ("a kinetic title for 3,000 miles") is someone's words until a decision says it is a measured
    # total: prefer quote, and ask the one question while nothing is recorded (motion-system review 2026-10-18).
    question, decision = None, None
    nums = [m.group(0) for m in NUM_RE.finditer(ROAD_RE.sub(" ", text))]
    if r["form"] == "title-card" and r["variant"] in ("kinetic", "quote") and nums:
        decision = recorded_decision(list(decisions or []) + project_decisions(project), text)
        want = "kinetic" if decision and decision.get("decided") == "measured" else "quote"
        r = next((x for x in rows if x["form"] == "title-card" and x["variant"] == want), r)
        if not decision:
            question = NUMBER_QUESTION.format(n=nums[0])
    pack, style_why = pick_style(r, style, caller, aspect, project, text)
    if pack is None and not style and style_why.startswith(VERTICAL_NO_PACK):
        cell = r.get("style_cell") or "none"
        return dict(res, outcome="question", form=r["form"], variant=r["variant"], style=None, style_why=style_why,
                    question=f"There is no 9:16 pack for {r['form']} yet (router default: {cell}). Make it a new 9:16 "
                             "look, with directions on the board, or use the 16:9 pack at 16:9?",
                    message="A vertical request has no 9:16 pack for this form; ask before giving it a 16:9 look.")
    alts = [{"form": x["row"]["form"], "variant": x["row"]["variant"], "score": round(x["total"], 2)}
            for x in ranked if x is not best_form and x["total"] > 0][:3]
    second = alts[0]["score"] if alts else 0
    conf = "high" if best_form["total"] >= 2 and best_form["total"] - second >= 1 else ("medium" if best_form["total"] - second >= 0.5 else "low")
    recipe = FORMS_DIR / f"{r['form']}.md"
    builder_path = next(iter(form_builder_references(r["builder_cell"])), None)
    return dict(res, outcome="form", form=r["form"], variant=r["variant"], renderer=r["renderer"], style=pack,
                style_why=style_why, canvas=pack_canvas(pack) if pack else None,
                builder={"cell": r["builder_cell"].replace("`", ""), "mmg": bool(builder_for(r["form"], r["variant"])[0]),
                         "module": builder_path},
                recipe=rel(recipe), recipe_exists=recipe.is_file(), matched=best_form["why"], alternatives=alts,
                confidence=conf, decision=decision,
                question=question or (None if conf != "low" else POP_QUESTION))


NUMBER_QUESTION = "Show {n} as whose words, or a measured total?"


def parse_decision(said: str, text: str) -> dict:
    """A decision Sid made about a number in a request, from --decided: quote (someone's words) or measured (a
    verified total). `about` is the request's first number, so the router can match it on the next request."""
    t = _norm(said)
    decided = "measured" if re.search(r"measur|verified|total|\bfact", t) else \
        "quote" if re.search(r"quot|words|line|said", t) else None
    if not decided:
        raise Fail("--decided says how the number is shown: quote (someone's words, e.g. \"quote: Dad's line\") or "
                   "measured (a verified total)", 4)
    nums = [m.group(0) for m in NUM_RE.finditer(ROAD_RE.sub(" ", text))]
    return {"about": nums[0] if nums else text[:60], "decided": decided, "sid_said": said.strip(), "at": now()[:10]}


def recorded_decision(decisions, text):
    """The latest recorded decision whose number (or words) the request mentions, else None."""
    nums = _numbers(text)
    for d in reversed([d for d in decisions if isinstance(d, dict) and d.get("decided")]):
        about = str(d.get("about") or "")
        dn = _numbers(about)
        if (dn and any(_num_match(n, x) for n in nums for x in dn)) or (not dn and about and _norm(about) in _norm(text)):
            return d
    return None


def project_decisions(project) -> list:
    """Decisions recorded on any card of the project, so a choice Sid made once holds for the next request."""
    if not project:
        return []
    try:
        base = project_dir(project) / "assets/motion"
    except Fail:
        return []
    found = []
    for f in sorted(base.glob("*/spec.json")) if base.is_dir() else []:
        try:
            found += [d for d in json.loads(f.read_text()).get("decisions") or [] if isinstance(d, dict)]
        except (OSError, json.JSONDecodeError, AttributeError):
            continue
    return found


# ---------------------------------------------------------------- mini JSON Schema reader (when jsonschema is absent)
def _is(x, t):
    if t == "null":
        return x is None
    if t == "boolean":
        return isinstance(x, bool)
    if t == "integer":
        return isinstance(x, int) and not isinstance(x, bool) or isinstance(x, float) and x.is_integer()
    if t == "number":
        return isinstance(x, (int, float)) and not isinstance(x, bool)
    return isinstance(x, {"string": str, "array": list, "object": dict}[t])


def _mv(sch, x, root, path, errs):
    if sch is True or not sch:
        return
    if "$ref" in sch:
        node = root
        for part in sch["$ref"].lstrip("#/").split("/"):
            node = node[part]
        return _mv(node, x, root, path, errs)
    where = path or "$"
    t = sch.get("type")
    if t is not None and not any(_is(x, tt) for tt in (t if isinstance(t, list) else [t])):
        errs.append(f"{where}: expected {'/'.join(t) if isinstance(t, list) else t}")
        return
    if "const" in sch and x != sch["const"]:
        errs.append(f"{where}: must be {sch['const']!r}")
    if "enum" in sch and x not in sch["enum"]:
        errs.append(f"{where}: {x!r} is not one of {sch['enum']}")
    if "anyOf" in sch:
        branch = []
        for b in sch["anyOf"]:
            e = []
            _mv(b, x, root, path, e)
            if not e:
                break
            branch.append((b, e))
        else:
            best = min(branch, key=lambda be: len(be[1]))[1]
            if isinstance(x, dict) and "kind" in x:
                for b, e in branch:
                    if b.get("$ref", "").endswith("assertion_" + str(x["kind"])):
                        best = e
                        break
                else:
                    best = [f"{where}: unknown assertion kind {x['kind']!r}"]
            errs.extend(best)
    if "not" in sch:
        e = []
        _mv(sch["not"], x, root, path, e)
        if not e:
            errs.append(f"{where}: matches a shape it must not have")
    for sub_ in sch.get("allOf", []):
        _mv(sub_, x, root, path, errs)
    if "if" in sch:
        e = []
        _mv(sch["if"], x, root, path, e)
        branch = sch.get("then") if not e else sch.get("else")
        if branch:
            _mv(branch, x, root, path, errs)
    if isinstance(x, str):
        if len(x) < sch.get("minLength", 0):
            errs.append(f"{where}: is empty" if not x else f"{where}: too short")
        if "maxLength" in sch and len(x) > sch["maxLength"]:
            errs.append(f"{where}: longer than {sch['maxLength']}")
        if "pattern" in sch and not re.search(sch["pattern"], x):
            errs.append(f"{where}: {x!r} does not match {sch['pattern']}")
    if _is(x, "number"):
        if "minimum" in sch and x < sch["minimum"]:
            errs.append(f"{where}: below {sch['minimum']}")
        if "maximum" in sch and x > sch["maximum"]:
            errs.append(f"{where}: above {sch['maximum']}")
        if "exclusiveMinimum" in sch and x <= sch["exclusiveMinimum"]:
            errs.append(f"{where}: must be above {sch['exclusiveMinimum']}")
    if isinstance(x, list):
        if len(x) < sch.get("minItems", 0):
            errs.append(f"{where}: needs at least {sch['minItems']} items")
        if "maxItems" in sch and len(x) > sch["maxItems"]:
            errs.append(f"{where}: at most {sch['maxItems']} items")
        if "items" in sch:
            for i, v in enumerate(x):
                _mv(sch["items"], v, root, f"{path}/{i}", errs)
    if isinstance(x, dict):
        for k in sch.get("required", []):
            if k not in x:
                errs.append(f"{where}: missing {k}")
        props, pats = sch.get("properties", {}), sch.get("patternProperties", {})
        for k, v in x.items():
            if k in props:
                _mv(props[k], v, root, f"{path}/{k}", errs)
            elif any(re.search(p, k) for p in pats):
                continue
            elif sch.get("additionalProperties") is False:
                errs.append(f"{where}: unknown field {k}")
            elif isinstance(sch.get("additionalProperties"), dict):
                _mv(sch["additionalProperties"], v, root, f"{path}/{k}", errs)


def schema_errors(schema: dict, inst) -> tuple:
    """([messages], used_jsonschema)."""
    try:
        import jsonschema
    except ImportError:
        e = []
        _mv(schema, inst, schema, "", e)
        return e, False
    v = jsonschema.Draft202012Validator(schema)
    msgs = []
    for e in sorted(v.iter_errors(inst), key=lambda e: list(e.absolute_path)):
        where = "/" + "/".join(str(p) for p in e.absolute_path) if e.absolute_path else "$"
        if e.validator == "anyOf" and isinstance(e.instance, dict):
            kind = e.instance.get("kind")
            sub = [c for c in (e.context or []) if c.relative_schema_path and
                   str(e.schema["anyOf"][c.relative_schema_path[0]].get("$ref", "")).endswith(f"assertion_{kind}")]
            if kind and sub:
                msgs += [f"{where}: {c.message}" for c in sub]
            elif kind:
                msgs.append(f"{where}: unknown assertion kind {kind!r}")
            else:
                msgs.append(f"{where}: matches none of the allowed shapes")
        else:
            msgs.append(f"{where}: {e.message[:300]}")
    return msgs, True


# ---------------------------------------------------------------- assertions (pack + form + piece)
def form_assertions(form: str) -> list:
    f = FORM_ASSETS / form / "assertions.json"
    if not f.is_file():
        return []
    d = json.loads(f.read_text())
    return [dict(a, **{"from": "form"}) for a in d.get("assertions", [])]


def pack_assertions(pack: str) -> list:
    d, _ = pack_problem(pack)
    if not d:
        return []
    f = d / "assertions.json"
    lst = json.loads(f.read_text()).get("assertions", []) if f.is_file() else pack_tokens(pack).get("assertions", [])
    return [dict(a, **{"from": "pack"}) for a in lst if isinstance(a, dict)]


def _when_ok(w: dict, spec: dict) -> bool:
    if not w:
        return True
    ctx = {"variant": spec.get("variant"), "placement": dget(spec, "placement.kind"), "sits_over": dget(spec, "placement.sits_over"),
           "aspect": dget(spec, "canvas.aspect"), "pack": dget(spec, "style.pack")}
    for k in ("variant", "placement", "sits_over", "aspect", "pack"):
        if k in w and ctx[k] not in w[k]:
            return False
    fp = spec.get("form_params") or {}
    if "has_param" in w and dget(fp, w["has_param"]) is None:
        return False
    for k, v in (w.get("param") or {}).items():
        if dget(fp, k) != v:
            return False
    return True


def merged_assertions(spec: dict, params: dict | None = None):
    """(active assertions, dropped [{id, reason}]): pack defaults, then the form's, then the piece's own by id."""
    items, order = {}, []
    for a in pack_assertions(dget(spec, "style.pack", "")) + form_assertions(spec.get("form", "")):
        k = a.get("id") or f"_{len(order)}"
        if k not in items:
            order.append(k)
        items[k] = a
    dropped = []
    for i, a in enumerate(spec.get("assertions") or []):
        k = a.get("id") or f"_piece{i}"
        if a.get("off"):
            items.pop(k, None)
            dropped.append({"id": k, "reason": a.get("reason", "")})
            continue
        if "kind" not in a and k in items:
            items[k] = dict(items[k], **a)
            continue
        if k not in items:
            order.append(k)
        items[k] = dict(a, **{"from": a.get("from", "piece")})
    view = dict(spec, form_params=params if params is not None else spec.get("form_params"))
    return [items[k] for k in order if k in items and _when_ok(items[k].get("when"), view)], dropped


TIME_KEYS = {"bySec", "fromSec", "at"}
NUM_KEYS = {"marginPx", "maxStaticSec", "tolerancePx", "minLagSec", "maxLagSec", "toleranceSec", "scaleMax", "px", "pct",
            "minPx", "maxPx", "value"}


def resolve_value(v, spec: dict, params: dict, tokens: dict, offset: float = 0.0):
    if isinstance(v, dict) and "token" in v:
        got = dget(tokens, v["token"])
        return got if isinstance(got, (int, float)) else v.get("default")
    if isinstance(v, str):
        m = re.match(r"^(end|param:([A-Za-z_][A-Za-z0-9_.]*))([+-][0-9]+(?:\.[0-9]+)?)?$", v)
        if not m:
            return v
        base = spec["duration_s"] if m.group(1) == "end" else dget(params, m.group(2))
        if not isinstance(base, (int, float)):
            raise ValueError(f"{v}: form_params.{m.group(2)} is not a number")
        return round(base + float(m.group(3) or 0) + offset, 4)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v + offset
    return v


def resolve_assertions(spec: dict, params: dict, head: float = 0.0) -> list:
    """The merged assertions in the schema's own field names (probe.py reads them as they are), with every time and
    token made a number. Times get `head` added: HyperFrames and the probe measure the composition, which starts
    handles.head before the graphic's t = 0."""
    tokens = pack_tokens(dget(spec, "style.pack", ""))
    active, _ = merged_assertions(spec, params)
    res = []
    for a in active:
        b = {}
        for k, v in a.items():
            if k in TIME_KEYS:
                b[k] = resolve_value(v, spec, params, tokens, head)
            elif k in NUM_KEYS:
                b[k] = resolve_value(v, spec, params, tokens)
            else:
                b[k] = v
        res.append(b)
    return res


# ---------------------------------------------------------------- L0 validate
NUM_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
ROAD_RE = re.compile(r"\b(?:I|US|CA|SR|NV|AZ|UT|OR|WA|NY|TX|FL|Hwy|HWY|Highway|Route|Rte|Interstate)[- ]?\d+[A-Z]?\b")


def _numbers(text: str) -> list:
    return [float(m.group(0).replace(",", "")) for m in NUM_RE.finditer(ROAD_RE.sub(" ", text))]


def _num_match(n: float, v) -> bool:
    try:
        v = float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return False
    return abs(n - v) <= max(0.5, 0.005 * abs(v))


def _input_ref(spec: dict, ref: str):
    for i in spec.get("inputs") or []:
        if ref in (i.get("id"), i.get("role")):
            return i
    return None


def check_copy_sources(spec: dict, E, W):
    inputs = spec.get("inputs") or []
    for ci, c in enumerate(spec.get("copy") or []):
        text, role = c.get("text") or "", c.get("role")
        at = f"/copy/{ci}"
        if role == "quote" and not (c.get("said_by") or (_input_ref(spec, c.get("input", "")) or {}).get("said_by")):
            E("quote_unattributed", at, f"the quote {text!r} needs said_by (who said it), on the copy or its input")
        ref = _input_ref(spec, c["input"]) if c.get("input") else None
        if c.get("input") and ref is None:
            E("copy_input_missing", at, f"copy names input {c['input']!r}, which is not in inputs[] (by id or role)")
        for n in _numbers(text):
            cover = None
            if ref is not None:
                if ref.get("kind") == "number" and not _num_match(n, ref.get("value")):
                    E("number_mismatch", at, f"{text!r} shows {n:g} but input {c['input']!r} is {ref.get('value')!r}")
                    continue
                cover = ref
            else:
                for i in inputs:
                    if i.get("kind") == "number" and _num_match(n, i.get("value")):
                        cover = i
                        break
                    if i.get("kind") == "text" and any(_num_match(n, x) for x in _numbers(str(i.get("value") or ""))):
                        cover = i
                        break
            if cover is None or not (cover.get("source") or "").strip():
                E("number_unsourced", at, f"{text!r} shows {n:g} with no source: add an inputs[] entry (kind number, value, "
                                          "source) or name one with copy.input. A model never picks a number.")
            elif not cover.get("verified") and role != "quote":
                E("number_unverified", at, f"{text!r} uses an unverified number ({cover.get('role')}): show it only as "
                                           "someone's attributed words (role quote with said_by), or verify the input")


def check_route_map(spec: dict, params: dict, where: str, E, W, tokens: dict, first: bool = True, spec_dir: Path | None = None):
    from tools.motion.runtime.forms import route_map
    rt = params.get("route") if isinstance(params.get("route"), dict) else {}
    source = rt.get("source", "osrm")
    stops = rt.get("stops") or []
    if not first:  # a variant row: only what a direction may change
        stops = []
    elif source == "osrm" and (not isinstance(stops, list) or len(stops) < 2):
        E("route_stops", f"{where}/route/stops", "an OSRM route needs at least two stops {name, lon, lat} at city or park "
                                                 "centres (never a street address)")
        stops = []
    for i, s in enumerate(stops):
        if not isinstance(s, dict) or not s.get("name") or not isinstance(s.get("lon"), (int, float)) or not isinstance(s.get("lat"), (int, float)):
            E("route_stop", f"{where}/route/stops/{i}", "each stop needs name, lon and lat")
        elif not (-180 <= s["lon"] <= 180 and -90 <= s["lat"] <= 90):
            E("route_stop", f"{where}/route/stops/{i}", "lon/lat out of range")
        elif not str(s.get("source") or "").strip():
            E("stop_unsourced", f"{where}/route/stops/{i}/source",
              f"{s['name']!r} has no source for its coordinates: take the public centre from {rel(_places_path())} "
              "(mmg.py new --stops \"A,B\") or name where lon/lat came from. Never a home or street address.")
    labels = params.get("labels") if isinstance(params.get("labels"), list) else []
    if first and not labels:
        E("route_labels", f"{where}/labels", "route-map needs its stop labels (name, lon, lat; the first is on screen at 0 s)")
    for i, l in enumerate(labels if first else []):
        if isinstance(l, dict) and stops and isinstance(l.get("lon"), (int, float)) and isinstance(l.get("lat"), (int, float)) \
                and not any(isinstance(s, dict) and abs(l["lon"] - (s.get("lon") or 0)) <= 0.01
                            and abs(l["lat"] - (s.get("lat") or 0)) <= 0.01 for s in stops):
            W("label_off_stop", f"{where}/labels/{i}", f"label {l.get('name')!r} sits on no route stop: its pin would "
                                                         "mark a place the road does not pass")
    if first:
        inp = next((i for i in spec.get("inputs") or [] if i.get("role") == "route" and i.get("path")), None)
        f = resolve(inp["path"], spec_dir) if inp else None
        if f is not None and f.suffix == ".json" and f.is_file():
            try:
                data = json.loads(f.read_text())
            except json.JSONDecodeError:
                data = {}
            got = data.get("stops") or []
            want = [[s.get("lon"), s.get("lat")] for s in stops if isinstance(s, dict)] if source == "osrm" else []
            if got and want and (len(got) != len(want) or any(abs(a[0] - b[0]) > 0.01 or abs(a[1] - b[1]) > 0.01
                                                               for a, b in zip(got, want) if None not in b)):
                E("route_stops_mismatch", "/inputs", f"{inp['path']} was routed between {got}, not the card's stops")
            miles = data.get("miles")
            for c in spec.get("copy") or []:
                ref = _input_ref(spec, c.get("input", "")) if c.get("input") else None
                if miles and ref and "mile" in str(ref.get("role", "")) + str(ref.get("unit", "")) and not _num_match(miles, ref.get("value")):
                    E("miles_mismatch", "/inputs", f"input {ref.get('role')} says {ref.get('value')} but the route is {miles} mi")
            for n in _numbers(str(params.get("miles_line") or "")):
                if miles and not _num_match(n, miles):
                    E("miles_mismatch", f"{where}/miles_line", f"the miles line shows {n:g} but the route is {miles} mi")
    allowed = dget(tokens, "policies.map_directions") or list(route_map.DIRECTIONS)
    d = params.get("direction", "atlas")
    if d not in route_map.DIRECTIONS or d not in allowed:
        E("route_direction", f"{where}/direction", f"direction {d!r}: use one of {sorted(set(allowed) & set(route_map.DIRECTIONS))}")
    tilt = params.get("tilt_deg", params.get("tilt", 0))
    if not isinstance(tilt, (int, float)) or not 0 <= tilt <= 40:
        E("route_tilt", f"{where}/tilt_deg", "tilt_deg is 0 (flat) to 40")
    if source not in ("osrm", "gpx", "geojson") or "waypoints" in params or "waypoints" in rt:
        E("route_hand_drawn", where, "never hand waypoints: the line is the OSRM route or the creator's GPX/GeoJSON")
    accent = (dget(tokens, "graphics.accent") or "").lower()
    rc = str(params.get("route_color") or "").lower()
    if rc and accent and rc == accent:
        E("route_accent", f"{where}/route_color", f"the route is never the accent {accent} (N007: \"not a red line\")")
    if params.get("palette", "muted") == "vibrant":
        E("route_palette", f"{where}/palette", "the vibrant relief is the rejected option (\"looks so cheap\"); use muted")
    lane = params.get("lane", "relief")
    if lane != "relief":
        W("route_lane", f"{where}/lane", f"lane {lane!r} is recipe-only; mmg.py builds the relief lane")
    if not first:
        return
    if not any(i.get("role") == "route" for i in spec.get("inputs") or []):
        E("route_input", "/inputs", "route-map needs a route input (role route, kind geojson or gpx, source OSRM or the creator's GPX)")
    if source in ("gpx", "geojson") and not rt.get("path"):
        E("route_path", f"{where}/route/path", f"a {source} route needs its file path")
    if not any(c.get("role") == "credit" and "openstreetmap" in c.get("text", "").lower() for c in spec.get("copy") or []):
        rights = " ".join((i.get("rights") or "") for i in spec.get("inputs") or [] if i.get("role") == "route").lower()
        if "description" not in rights:
            W("route_credit", "/copy", "no on-screen credit: add a copy credit \"Route © OpenStreetMap contributors (OSRM)\" "
                                       "or record that the credit goes in the description (route input rights)")


ONSCREEN_PARAMS = ("title", "eyebrow", "sub", "attribution", "miles_line", "credit")


def check_onscreen_params(spec: dict, params: dict, where: str, E):
    """copy[] holds every on-screen string: a title, miles line, credit or label set in form_params must be there too."""
    texts = {c.get("text") for c in spec.get("copy") or [] if isinstance(c, dict)}
    shown = [(k, params.get(k)) for k in ONSCREEN_PARAMS if isinstance(params.get(k), str) and params.get(k)]
    if params.get("show_title") is False:
        shown = [(k, v) for k, v in shown if k != "title"]
    if params.get("show_miles") is False:
        shown = [(k, v) for k, v in shown if k != "miles_line"]
    shown += [(f"labels/{i}/name", l.get("name")) for i, l in enumerate(params.get("labels") or [])
              if isinstance(l, dict) and l.get("name")]
    for k, v in shown:
        if v not in texts:
            E("copy_missing", f"{where}/{k}", f"{v!r} is drawn on screen but is not in copy[] (copy holds every on-screen "
                                              "string, with its role and source)")


LIST_FIELDS = ("inputs", "copy", "layers", "beats", "camera", "sound", "assertions", "knobs", "mood_words")
DICT_FIELDS = ("viewer_job", "form_params", "placement", "canvas", "handles", "style", "build", "export", "references",
               "styleframes", "budget", "lineage", "outputs")


def _shape_view(spec: dict) -> dict:
    """The card with mis-shaped fields emptied (a list of plain strings, a string where an object belongs), so the
    gates after the schema can read it; the schema has already reported each of those fields."""
    v = dict(spec)
    for k in LIST_FIELDS:
        items = spec.get(k)
        v[k] = [x for x in items if isinstance(x, (dict, str) if k == "mood_words" else dict)] if isinstance(items, list) else []
    for k in DICT_FIELDS:
        if not isinstance(spec.get(k), dict):
            v[k] = {}
    return v


def validate_spec(spec: dict, p: Path) -> dict:
    """L0. Never raises on a malformed card: every problem comes back as an error."""
    errors, warnings = [], []

    def E(code, at, msg):
        errors.append({"code": code, "at": at, "msg": msg})

    def W(code, at, msg):
        warnings.append({"code": code, "at": at, "msg": msg})

    schema = json.loads(SCHEMA.read_text())
    msgs, used = schema_errors(schema, spec)
    for m in msgs:
        E("schema", m.split(":", 1)[0], m.split(":", 1)[1].strip() if ":" in m else m)
    if not isinstance(spec, dict):
        return {"ok": False, "errors": errors, "warnings": warnings, "jsonschema": used}
    try:
        _validate_more(_shape_view(spec) if msgs else spec, p, E, W)
    except Exception as e:  # a shape the schema did not catch; report it, never crash the gate
        E("unreadable", "$", f"the card could not be checked past the schema ({type(e).__name__}: {e}); fix the "
                             "fields above first")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "jsonschema": used}


def check_loop(spec: dict, E, W) -> None:
    """L0 for a loop graphic (spec `loop`, Sid 2026-10-22): the piece is exactly one cycle, a whole number of frames
    (and of GIF frames), every declared period divides it, nothing smears across the seam, and the form can loop."""
    lp = spec.get("loop")
    if not lp:
        return
    L = lp.get("length_s")
    if not isinstance(L, (int, float)) or L <= 0:
        E("loop_length", "/loop/length_s", "a loop needs length_s > 0")
        return
    fps = float(dget(spec, "canvas.fps") or 30)
    dur = spec.get("duration_s")
    if isinstance(dur, (int, float)) and abs(dur - L) > 0.5 / fps:
        E("loop_length_mismatch", "/duration_s", f"duration_s {dur:g} must equal loop.length_s {L:g}: a loop is one cycle")
    if (dget(spec, "handles.head", 0) or 0) or (dget(spec, "handles.tail", 0) or 0):
        E("loop_handles", "/handles", "a loop has no head or tail handle (the editor repeats it with export-loop --hold)")
    if abs(L * fps - round(L * fps)) > 1e-6:
        E("loop_frames_not_integer", "/loop/length_s", f"{L:g} s at {fps:g} fps is not a whole number of frames")
    gfps = dget(lp, "gif.fps")
    if lp.get("feeds") and gfps and abs(L * gfps - round(L * gfps)) > 1e-6:
        E("loop_gif_frames", "/loop/gif/fps", f"{L:g} s at {gfps:g} GIF fps is not a whole number of frames")
    for i, per in enumerate(lp.get("periods_s") or []):
        k = round(L / per) if per else 0
        if not per or k < 1 or abs(k * per - L) > 0.5 / fps:
            ok_ = ", ".join(f"{L / n:g}" for n in range(1, 7))
            E("loop_period_not_divisor", f"/loop/periods_s/{i}", f"period {per:g} s does not divide the {L:g} s loop; "
                                                                 f"use L/k: {ok_} s")
    if dget(spec, "export.motionBlur"):
        E("loop_motion_blur", "/export/motionBlur", "no sub-frame motion blur on a loop: samples past L are clamped, so "
                                                    "the seam frame smears differently")
    if spec.get("form") not in LOOP_FORMS and not dget(spec, "build.builder"):
        E("loop_form", "/form", f"{spec.get('form')} is a one-way move and cannot loop; loop forms: {sorted(LOOP_FORMS)} "
                                "or a hand-built card")
    if lp.get("kind") == "cycle":
        W("loop_cycle_poster", "/loop/kind", "a cycle loop starts on the settled, finished figure: frame 0 is its poster")


def _validate_more(spec: dict, p: Path, E, W) -> None:
    """The gates after the schema: pack, rejects, eases and times, data truth, budget, styleframes, form params."""
    spec_dir = p.parent
    form, variant = spec.get("form"), spec.get("variant")
    dur = spec.get("duration_s") if isinstance(spec.get("duration_s"), (int, float)) else 0
    tail = dget(spec, "handles.tail", 0) or 0
    bound = dur + tail + 1e-6
    if spec.get("id") and spec_dir.name != spec["id"] and p.name == "spec.json":
        W("id_folder", "/id", f"id {spec['id']!r} differs from its folder {spec_dir.name!r}")
    if form and spec.get("id") and not str(spec["id"]).startswith(form):
        W("id_form", "/id", f"ids start with the form ({form}-...)")
    if spec.get("caller") and spec["caller"] not in CALLERS:
        W("caller", "/caller", f"unknown caller {spec['caller']!r}; known: {sorted(CALLERS)}")

    # style pack
    pack = dget(spec, "style.pack", "")
    tokens = {}
    if pack:
        d, why = pack_problem(pack)
        if not d:
            E("style_pack", "/style/pack", why)
        else:
            tokens = pack_tokens(pack)
            if pack.startswith("sketchnote"):
                E("style_handoff", "/style/pack", "sketchnote styles hand off to design-explainer-motion (forms/hand-offs.md)")
            pin = dget(spec, "style.pack_sha", "")
            if pin and pin != pack_sha(pack):
                W("pack_changed", "/style/pack_sha", f"{pack}/tokens.json changed since this card was pinned; read the change, "
                                                     "then validate --repin")
            c = pack_canvas(pack)
            if dget(spec, "canvas.aspect") and dget(spec, "canvas.aspect") != c["aspect"] and dget(spec, "placement.kind") != "sub-composition":
                W("canvas_pack", "/canvas", f"canvas {dget(spec, 'canvas.aspect')} but {pack} is {c['aspect']}")
            if dget(spec, "canvas.fps") and dget(spec, "canvas.fps") != c["fps"]:
                W("canvas_fps", "/canvas/fps", f"{pack} runs at {c['fps']} fps")
            allow = dget(tokens, "policies.overridable") or DEFAULT_OVERRIDABLE
            for k in (dget(spec, "style.overrides") or {}):
                if dget(tokens, k) is None:
                    E("override_unknown", f"/style/overrides/{k}", f"{k} is not a token in {pack}/tokens.json")
                elif not any(fnmatch.fnmatch(k, pat) for pat in allow):
                    E("override_not_allowed", f"/style/overrides/{k}", f"{k} is not overridable (allowed: {allow}); "
                                                                      "colours, fonts and palettes are the pack's look")

    # rejected looks and the banned list
    waivers = dget(spec, "references.reject_waivers") or []
    fields = [("/request", spec.get("request") or "", True), ("/mood_words", " , ".join(spec.get("mood_words") or []), False),
              ("/variant", variant or "", False), ("/viewer_job", json.dumps(spec.get("viewer_job") or {}), False),
              ("/form_params", json.dumps(spec.get("form_params") or {}), False),
              ("/style/overrides", json.dumps(dget(spec, "style.overrides") or {}), False),
              ("/styleframes/variants", json.dumps([{k: v.get(k) for k in ("id", "name", "differs", "params")} for v in
                                                    dget(spec, "styleframes.variants") or [] if isinstance(v, dict)]), False),
              ("/layers", json.dumps(spec.get("layers") or []), False), ("/beats", json.dumps(spec.get("beats") or []), False)]
    rej, prej, banned = rejected_phrases(), pack_reject_phrases(pack) if pack else [], banned_terms()
    for at, text, is_request in fields:
        for h in find_rejects(text, rej, waivers):
            E("rejected_look", at, f"{h['phrase']!r} is a look the creator turned down: {h['rejected'][:220]}")
        for h in find_rejects(text, prej, waivers):
            W("pack_reject", at, f"{h['phrase']!r} matches {pack}/rejects.md: {h['rejected'][:200]}")
        for term in banned:
            if not is_request and _has(_norm(text), term):
                W("banned", at, f"{term!r} is on the craft canon's banned list (references/craft-canon.md §11)")
            elif is_request and _has(_norm(text), term) and not _negated(_norm(text), _phrase_re(term).search(_norm(text)).start()):
                W("banned_in_request", at, f"the request asks for {term!r}, which the banned list forbids by default; "
                                           "check with the creator before building it")

    # eases, times, sound
    bad_ease = sorted(set(EASE_BANNED) | set(dget(tokens, "motion.banned_eases") or []))
    ease_re = re.compile(r"(?i)\b(" + "|".join(map(re.escape, bad_ease)) + r")")
    for i, b in enumerate(spec.get("beats") or []):
        if not isinstance(b, dict):
            continue
        if ease_re.search(str(b.get("ease", ""))):
            E("ease_banned", f"/beats/{i}/ease", f"{b.get('ease')!r}: no bouncy back, elastic or bounce easing; numbers never "
                                                 "overshoot (house settle: power3.out or expo.out)")
        t0, dd = b.get("t", 0), b.get("dur", 0)
        if isinstance(t0, (int, float)) and isinstance(dd, (int, float)) and t0 + dd > bound:
            E("beat_time", f"/beats/{i}", f"ends at {t0 + dd:g} s, after duration_s + tail ({bound:g} s)")
        cue = b.get("cue") or {}
        if cue.get("kind") == "word":
            check_word_cue(spec, spec_dir, cue, f"/beats/{i}/cue", W)
        elif cue.get("kind") == "beat":
            check_beat_cue(spec, spec_dir, b, f"/beats/{i}/cue", E, fps=float(dget(spec, "canvas.fps") or 30))
    for i, c in enumerate(spec.get("camera") or []):
        if not isinstance(c, dict):
            continue
        if ease_re.search(str(c.get("ease", ""))):
            E("ease_banned", f"/camera/{i}/ease", f"{c.get('ease')!r}: no back, elastic or bounce on the camera")
        if isinstance(c.get("t0"), (int, float)) and isinstance(c.get("t1"), (int, float)):
            if c["t1"] < c["t0"]:
                E("camera_time", f"/camera/{i}", "t1 is before t0")
            if c["t1"] > bound:
                E("camera_time", f"/camera/{i}", f"t1 {c['t1']:g} s is after duration_s + tail ({bound:g} s)")
    check_camera_budget(spec, spec_dir, W)
    hits = sorted(h.get("t", 0) for h in spec.get("sound") or [] if isinstance(h, dict) and isinstance(h.get("t"), (int, float)))
    for a, b in zip(hits, hits[1:]):
        if b - a < SOUND_GAP_S:
            W("sound_spacing", "/sound", f"hits at {a:g} s and {b:g} s are {b - a:.1f} s apart: hits only on the big "
                                         f"moments, about one every {SOUND_GAP_S:g} s at most (craft-canon §8; brand or "
                                         "logo cards dealt in are the one exception)")
    for i, t in enumerate(dget(spec, "styleframes.moments") or []):
        if isinstance(t, (int, float)) and t > bound:
            E("moment_time", f"/styleframes/moments/{i}", f"{t:g} s is after the graphic ends ({bound:g} s)")

    # data truth
    check_copy_sources(spec, E, W)
    for i, inp in enumerate(spec.get("inputs") or []):
        if isinstance(inp, dict) and inp.get("path") and not resolve(inp["path"], spec_dir).exists():
            E("input_missing", f"/inputs/{i}/path", f"{inp['path']} does not exist")
        if isinstance(inp, dict) and inp.get("path") is None and inp.get("value") is None and inp.get("kind") not in ("geojson", "gpx"):
            E("input_empty", f"/inputs/{i}", "an input needs a path or a value")
        if isinstance(inp, dict) and inp.get("role") == motion_recipe.ROLE and inp.get("path"):
            for code, msg in motion_recipe.check(inp, resolve(inp["path"], spec_dir)):
                W(code, f"/inputs/{i}", msg)

    sub = dget(spec, "export.motionBlur.subframes")
    if sub is not None:
        if dget(spec, "export.format") != "mp4":
            E("motion_blur", "/export/motionBlur", "sub-frame motion blur needs export.format mp4: blending re-encodes, "
                                                  "and a re-encode drops the alpha of mov-4444-alpha and webm-alpha")
        fps_ = float(dget(spec, "canvas.fps") or 30)
        if isinstance(sub, int) and fps_ * sub > 240:
            E("motion_blur", "/export/motionBlur/subframes", f"{sub} sub-frames at {fps_:g} fps is over the 240 fps render limit")
    check_loop(spec, E, W)
    # a card's own builder (the hand-build route)
    if dget(spec, "build.builder"):
        fn_, why_ = local_builder(spec, spec_dir)
        if fn_ is None:
            E("builder", "/build/builder", why_)
    # budget, handles, layers
    for i, pd in enumerate(dget(spec, "budget.paid") or []):
        if isinstance(pd, dict) and (pd.get("usd") or 0) > 0 and not (pd.get("approved_by") or "").strip():
            E("paid_unapproved", f"/budget/paid/{i}", f"{pd.get('what')}: a billed step needs the creator's OK (approved_by)")
    if dget(spec, "placement.kind") in ("overlay", "full-frame") and not tail and form != "transition":
        W("no_tail", "/handles/tail", "no tail handle: the editor cannot dissolve out of it (render about 1 s longer)")
    planes = {l.get("depth_plane") for l in spec.get("layers") or [] if isinstance(l, dict)}
    if spec.get("layers") and len(planes) < 3:
        W("flat", "/layers", "fewer than three depth planes reads as a slide")

    # styleframes and the pick
    variants = [v for v in dget(spec, "styleframes.variants") or [] if isinstance(v, dict)]
    ids = [v.get("id") for v in variants]
    if len(set(ids)) != len(ids) or len({v.get("letter") for v in variants}) != len(variants):
        E("variant_ids", "/styleframes/variants", "variant ids and letters must be unique")
    if len(variants) < 2 and not dget(spec, "lineage.parent"):
        E("few_variants", "/styleframes/variants", "a new look needs two or three visually distinct directions before "
                                                   "anything is animated (one row only for new data on an approved look, "
                                                   "with lineage.parent naming it)")
    if len(variants) > 4:
        W("many_variants", "/styleframes/variants", "boards normally hold two to four rows")
    pick = dget(spec, "styleframes.pick")
    st = spec.get("status")
    if isinstance(pick, dict):
        if pick.get("id") and pick["id"] not in ids:
            E("pick_unknown", "/styleframes/pick/id", f"{pick['id']!r} is not a variant id")
        for m in pick.get("mix") or []:
            if m not in ids:
                E("pick_unknown", "/styleframes/pick/mix", f"{m!r} is not a variant id")
        if pick.get("id") is None and not pick.get("mix"):
            E("pick_empty", "/styleframes/pick", "a pick names a variant id or a mix")
        if pick.get("by") == "sid" and not (pick.get("sid_said") or "").strip():
            E("pick_words", "/styleframes/pick/sid_said", "the creator's pick needs exact words")
        if pick.get("by") == "agent" and not (pick.get("reason") or "").strip():
            E("pick_reason", "/styleframes/pick/reason", "an agent pick needs a reason (and only when the caller allowed it)")
        if pick.get("by") == "agent" and not str((dget(spec, "styleframes.agent_pick_allowed") or {}).get("said") or "").strip():
            E("pick_unallowed", "/styleframes/pick/by", "an agent pick needs the caller's recorded permission "
                                                        "(styleframes.agent_pick_allowed, from mmg.py new --agent-may-pick)")
    elif st in STATUS[STATUS.index("picked"):]:
        E("pick_missing", "/styleframes/pick", f"status {st} needs styleframes.pick (the creator picks before anything is animated)")

    # form params
    fp = spec.get("form_params") if isinstance(spec.get("form_params"), dict) else {}
    psch = FORM_ASSETS / str(form) / "params.schema.json"
    sets = [("/form_params", fp)] + [(f"/styleframes/variants/{i}/params", deep_merge(fp, v.get("params") or {}))
                                     for i, v in enumerate(variants) if v.get("params")]
    base_failed = quote_flagged = False
    for k, (at, params) in enumerate(sets):
        if psch.is_file() and not (k and base_failed):
            msgs_ = schema_errors(json.loads(psch.read_text()), params)[0]
            base_failed = base_failed or (k == 0 and bool(msgs_))
            for m in msgs_:
                E("form_params", at + (m.split(":", 1)[0] if m.startswith("/") else ""), m.split(":", 1)[-1].strip())
        check_onscreen_params(spec, params, at, E) if k == 0 else None
        if form == "canvas" and not base_failed:
            from tools.motion.runtime.forms.canvas import engine_files
            try:
                engine_files(params, spec_dir)
            except (OSError, ValueError, TypeError) as exc:
                E("canvas_engine", at, str(exc))
        if form == "route-map":
            check_route_map(spec, params, at, E, W, tokens, first=k == 0, spec_dir=spec_dir)
        if form == "title-card" and params.get("quote_concept") and dget(spec, "placement.kind") == "overlay" and not quote_flagged:
            quote_flagged = True
            E("quote_overlay", "/placement/kind", f"quote_concept {params['quote_concept']!r} ({at}) is a full-frame piece: "
                                                  "print, road and counter own the frame. Use placement full-frame")
    rows, _ = router_rows()
    known = {r["variant"] for r in rows if r["form"] == form}
    if form and known and variant not in known:
        W("variant_unknown", "/variant", f"{variant!r} is not a {form} variant in the router table ({sorted(known)})")
    if form == "kinetic-number" or any(c.get("role") == "number" for c in spec.get("copy") or []):
        active, _ = merged_assertions(spec)
        if not any(a.get("kind") == "noOvershoot" for a in active):
            W("no_overshoot_check", "/assertions", "numbers never overshoot: add a noOvershoot assertion")
    for i, a in enumerate(spec.get("assertions") or []):
        if isinstance(a, dict) and "kind" not in a and not a.get("off"):
            if a.get("id") not in {x.get("id") for x in pack_assertions(pack) + form_assertions(str(form))}:
                E("assertion_patch", f"/assertions/{i}", f"{a.get('id')!r} patches no pack or form default")
        if isinstance(a, dict):
            for k in TIME_KEYS & set(a):
                try:
                    tv = resolve_value(a[k], dict(spec, duration_s=dur), fp, tokens)
                    if isinstance(tv, (int, float)) and tv > bound:
                        E("assertion_time", f"/assertions/{i}/{k}", f"{tv:g} s is after the graphic ends")
                except ValueError as e:
                    E("assertion_time", f"/assertions/{i}/{k}", str(e))


SOUND_GAP_S = 6.0  # craft-canon §8: about one hit every 6 s at most (replaced the old 1.5 s, 2026-10-19)
# craft-canon §5 camera budget (HSD: huashu-design camera-language.md §0, §4.2, §6)
CAM_GAP_S, CAM_WINDOW_S, CAM_MAX_IN_WINDOW = 2.6, 15.0, 5
CAM_PUSH_MIN, CAM_DRIFT_MIN_S = 1.25, 1.5
CAM_PAUSE_SNAP_S = 0.8


def _timing_words(spec, spec_dir):
    """(words, path) from the spec's timing input, words as [{word, start, end}] (start/end None when the file has
    none); (None, path) when unreadable; (None, None) without a timing input. Reads narration timelines ({"w", "start",
    "end"}), whisper-style ({"word"|"text", "start", "end"}) and plain lists."""
    timing = next((i for i in spec.get("inputs") or [] if i.get("role") == "timing" and i.get("path")), None)
    if not timing:
        return None, None
    try:
        data = json.loads(resolve(timing["path"], spec_dir).read_text())
    except (OSError, json.JSONDecodeError):
        return None, timing["path"]
    raw = data.get("words", data) if isinstance(data, dict) else data
    out = []
    for w in raw if isinstance(raw, list) else []:
        if isinstance(w, dict):
            st, en = w.get("start", w.get("t0", w.get("t"))), w.get("end", w.get("t1"))
            out.append({"word": str(w.get("word") or w.get("text") or w.get("w") or ""),
                        "start": st if isinstance(st, (int, float)) else None,
                        "end": en if isinstance(en, (int, float)) else None})
    return out, timing["path"]


def _zoom_ratio(move):
    z0, z1 = (move.get("from") or {}).get("zoom"), (move.get("to") or {}).get("zoom")
    if isinstance(z0, (int, float)) and isinstance(z1, (int, float)) and z0 > 0 and z1 > 0:
        return max(z0, z1) / min(z0, z1)
    return None


def zoom_min_s(ratio):
    """craft-canon §5: a zoom lasts 0.55 s x |log2(ratio)|, kept between 0.30 and 0.94 s."""
    return min(0.94, max(0.30, 0.55 * abs(math.log2(ratio))))


def check_camera_budget(spec, spec_dir, W):
    """Warnings for the camera budget (craft-canon §5). A move counts unless it is continuous or a slow drift (a zoom
    under 1.25x lasting 1.5 s or more, like the sketchnote 1.0-1.07 push)."""
    moves = sorted([(i, c) for i, c in enumerate(spec.get("camera") or []) if isinstance(c, dict)
                    and isinstance(c.get("t0"), (int, float)) and isinstance(c.get("t1"), (int, float))],
                   key=lambda x: x[1]["t0"])

    def counted(c):
        r = _zoom_ratio(c)
        drift = r is not None and r < CAM_PUSH_MIN and c["t1"] - c["t0"] >= CAM_DRIFT_MIN_S
        return not c.get("continuous") and not drift

    fps = float(dget(spec, "canvas.fps") or 30)
    for (i, a), (j, b) in zip(moves, moves[1:]):
        if counted(a) and counted(b) and 0 <= b["t0"] - a["t1"] < CAM_GAP_S:
            W("camera_gap", f"/camera/{j}", f"{b['t0'] - a['t1']:.2f} s after the move before it: keep about "
                                            f"{CAM_GAP_S:g} s between camera moves, or mark them continuous, or cut "
                                            "the weaker move (craft-canon §5)")
    starts = [c["t0"] for _, c in moves if counted(c)]
    for k, t in enumerate(starts):
        n = sum(1 for u in starts[k:] if u - t < CAM_WINDOW_S)
        if n > CAM_MAX_IN_WINDOW:
            W("camera_busy", "/camera", f"{n} camera moves within {CAM_WINDOW_S:g} s from {t:g} s (at most "
                                        f"{CAM_MAX_IN_WINDOW}): cut the weakest, don't squeeze the gaps")
            break
    for i, c in moves:
        r = _zoom_ratio(c)
        if counted(c) and r is not None and r >= CAM_PUSH_MIN:
            need = zoom_min_s(r)
            if c["t1"] - c["t0"] + 0.5 / fps < need:
                W("camera_zoom_fast", f"/camera/{i}", f"a {r:.2f}x zoom over {c['t1'] - c['t0']:.2f} s: give it at "
                                                      f"least {need:.2f} s (0.55 s x |log2 ratio|, craft-canon §5)")
    t_master = dget(spec, "placement.cue.ref.t_master")
    if not isinstance(t_master, (int, float)):
        return
    words, _ = _timing_words(spec, spec_dir)
    timed = [w for w in words or [] if w["start"] is not None and w["end"] is not None]
    for i, c in moves:
        if not counted(c):
            continue
        tm = t_master + c["t0"]
        inside = next((w for w in timed if w["start"] + 0.5 / fps < tm < w["end"] - 0.5 / fps), None)
        if inside:
            gaps = [w["end"] for w in timed if w["end"] <= tm and tm - w["end"] <= CAM_PAUSE_SNAP_S]
            hint = (f"; the pause after {max(gaps):.2f} s is {tm - max(gaps):.2f} s earlier" if gaps else
                    f"; no pause within {CAM_PAUSE_SNAP_S:g} s before it, so mark it continuous or move it")
            W("camera_mid_word", f"/camera/{i}", f"starts inside the word {inside['word']!r} (master {tm:.2f} s): "
                                                 f"start camera moves in a narration pause{hint} (craft-canon §5)")


def check_beat_cue(spec, spec_dir, beat, at, E, fps=30.0):
    """A beat cue lands on the music grid: the spec names the grid (an input with role beat-grid, path to
    sound-library/beats/<id>.json, value = track seconds at the graphic's 0 s) and the beat starts or ends within one
    frame of the grid time its ref names ({"beat": n} or {"downbeat": n}, 0-based, or track seconds)."""
    grid_in = next((i for i in spec.get("inputs") or [] if i.get("role") == "beat-grid" and i.get("path")), None)
    if not grid_in:
        E("cue_grid", at, "a beat cue needs the music's beat grid: an input with role beat-grid and the path to "
                          "workspace/4-Resources/sound-library/beats/<id>.json (value: track seconds at the graphic's 0 s)")
        return
    try:
        grid = json.loads(resolve(grid_in["path"], spec_dir).read_text())
    except (OSError, json.JSONDecodeError):
        E("cue_grid", at, f"cannot read the beat grid {grid_in['path']}")
        return
    ref = (beat.get("cue") or {}).get("ref")
    offset = grid_in.get("value") if isinstance(grid_in.get("value"), (int, float)) else 0.0
    if isinstance(ref, dict) and ("beat" in ref or "downbeat" in ref):
        key = "beat" if "beat" in ref else "downbeat"
        seq, n = grid.get(key + "s") or [], ref[key]
        if not isinstance(n, int) or not 0 <= n < len(seq):
            E("cue_off_grid", at, f"{key} {n!r} is not in the grid ({len(seq)} {key}s)")
            return
        track_t = seq[n]
    elif isinstance(ref, (int, float)):
        track_t = float(ref)
    else:
        E("cue_off_grid", at, "a beat cue's ref is {\"beat\": n}, {\"downbeat\": n} or the track time in seconds")
        return
    want = track_t - offset
    t0, dur = beat.get("t", 0), beat.get("dur", 0) or 0
    if not any(isinstance(x, (int, float)) and abs(x - want) <= 1.0 / fps + 1e-6 for x in (t0, t0 + dur)):
        E("cue_off_grid", at, f"the beat runs {t0:g}-{t0 + dur:g} s but its grid time is {want:.3f} s on the graphic's "
                              "clock: start or land within one frame of it")


def check_word_cue(spec, spec_dir, cue, at, W):
    ref = cue.get("ref")
    word = ref.get("word") if isinstance(ref, dict) else ref
    words, path = _timing_words(spec, spec_dir)
    if path is None:
        W("cue_timing", at, f"word cue {word!r} without a timing input (role timing, the caller's word times)")
        return
    if words is None:
        W("cue_timing", at, f"cannot read the timing file {path}")
        return
    texts = {_norm(w["word"]).strip(".,!?\"'") for w in words}
    if word and _norm(str(word)).strip(".,!?\"'") not in texts:
        W("cue_word", at, f"{word!r} is not a word in {path}")


def c_validate(a):
    spec, p = load_spec(a.spec)
    res = validate_spec(spec, p)
    changed = False
    pack = dget(spec, "style.pack", "")
    if res["ok"]:
        if pack and (a.repin or not dget(spec, "style.pack_sha")):
            spec.setdefault("style", {})["pack_sha"] = pack_sha(pack)
            changed = True
        for inp in spec.get("inputs") or []:  # motion recipes are pinned like the pack: a remeasure shows up
            if inp.get("role") == motion_recipe.ROLE and inp.get("path") and (a.repin or not inp.get("sha256")):
                rp = resolve(inp["path"], p.parent)
                if rp.exists() and inp.get("sha256") != motion_recipe.sha256(rp):
                    inp["sha256"] = motion_recipe.sha256(rp)
                    changed = True
        if spec.get("status") == "draft":
            spec["status"] = "spec_ok"
            changed = True
    if changed:
        save_spec(p, spec)
    return out(dict({"spec": rel(p), "status": spec.get("status")}, **res), 0 if res["ok"] else 1)


# ---------------------------------------------------------------- new
def approved_pitch(pid) -> dict:
    """The graphics bank pitch Sid approved; anything else is refused (ideas only until he picks)."""
    r = bank_run("pitches", "--json")
    if r.returncode:
        raise Fail((r.stderr or r.stdout).strip()[-300:], 1)
    p = next((x for x in json.loads(r.stdout) if x["pitch"] == pid), None)
    if not p:
        raise Fail(f"{pid}: no such pitch in the graphics bank", 4)
    if p["status"] != "approved":
        raise Fail(f"{pid} is {p['status']}; only a pitch the creator approved gets built (ideas only until picked)", 2)
    return p


def c_new(a):
    pitch = approved_pitch(a.from_pitch) if getattr(a, "from_pitch", None) else None
    if pitch and not a.request:
        a.request = f"{pitch['name']}: {pitch['idea']}"
    if not a.request:
        raise Fail("give --request (what the graphic is for), or --from-pitch <approved pitch>", 4)
    pos = list(a.args)
    form = a.form
    if not form:
        form = next((x for x in pos if x in FORMS or x in ("diagram", "captions", "hand-off")), None)
        if form:
            pos.remove(form)
    if form in ("diagram", "captions", "hand-off") or not form:
        raise Fail(f"{form or 'no form given'}: diagrams and explainers go to design-explainer-motion, captions to the "
                   "caption tools (references/forms/hand-offs.md); forms here: " + ", ".join(FORMS), 2 if form else 4)
    if form not in FORMS:
        raise Fail(f"unknown form {form!r}; forms: {', '.join(FORMS)}", 4)
    project = a.project
    if not project and pos:
        project = pos.pop(0)
    if not project:
        raise Fail("give the project: --project <VID> (or `new <VID> <spec-id> --form <form>`)", 4)
    spec_id = a.id or (pos.pop(0) if pos else None)
    proj = project_dir(project)
    decisions = [parse_decision(a.decided, a.request)] if getattr(a, "decided", None) else []
    r = route(a.request, caller=a.caller, style=a.style, project=project, decisions=decisions)
    if r["outcome"] == "refuse":
        raise Fail(r["message"], 2, rejects=r["rejects"], offer=r["offer"])
    if r["outcome"] == "handoff":
        raise Fail(r["message"], 2, skill=r["skill"])
    if r["outcome"] == "question" and r.get("form") == form and not a.style:  # e.g. a vertical request, no 9:16 pack
        raise Fail(f"ask first: {r['question']} Then pass --style with the pack, or make the new look", 4,
                   question=r["question"])
    if getattr(a, "stops", None) and form != "route-map":
        raise Fail("--stops is for route-map cards", 4)
    rows, _ = router_rows()
    form_rows = [x for x in rows if x["form"] == form]
    variant = a.variant or (r["variant"] if r.get("form") == form else (form_rows[0]["variant"] if form_rows else "default"))
    row = next((x for x in form_rows if x["variant"] == variant), form_rows[0] if form_rows else
               {"renderer": "hyperframes", "style_cell": "", "builder_cell": ""})
    pack = a.style or (r.get("style") if r.get("form") == form else None) or pick_style(row, None, a.caller, None, project, a.request)[0]
    if not pack:
        raise Fail(f"no default style pack for {form}/{variant}; pass --style (packs: {', '.join(usable_packs())})", 4)
    d, why = pack_problem(pack)
    if not d:
        raise Fail(why, 2, offer=usable_packs())
    spec_id = spec_id or f"{form}-{slug(a.request)}"
    if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", spec_id):
        raise Fail(f"spec id {spec_id!r}: lowercase kebab, form first", 4)
    base_id, n = spec_id, 2
    while (proj / "assets/motion" / spec_id).exists() and not a.id:
        spec_id, n = f"{base_id}-{n}", n + 1
    folder = proj / "assets/motion" / spec_id
    if (folder / "spec.json").exists():
        raise Fail(f"{rel(folder / 'spec.json')} exists; a change is a new version, not an overwrite", 2)
    stops = place_stops(a.stops) if getattr(a, "stops", None) else None
    spec = default_spec(form, variant, row, pack, a, proj.name, spec_id, stops=stops)
    if decisions:
        spec["decisions"] = decisions
    if pitch:
        spec["lineage"]["pitch"] = pitch["pitch"]
    if getattr(a, "agent_may_pick", None):
        spec["styleframes"]["agent_pick_allowed"] = {"by": a.caller or "sid", "said": a.agent_may_pick.strip(), "at": now()}
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / "spec.json"
    save_spec(p, spec)
    res = validate_spec(spec, p)
    return out({"ok": True, "spec": rel(p), "form": form, "variant": variant, "style": pack, "status": spec["status"],
                "route": {k: r.get(k) for k in ("outcome", "form", "variant", "confidence")},
                "question": r.get("question") if r.get("form") == form else None,
                "to_fill": [f"{e['at']}: {e['msg']}" for e in res["errors"]],
                "next": (f"ask the creator first: {r['question']} Record the answer verbatim with mmg.py log {rel(p)} "
                         "--decided \"<his words>\". " if r.get("form") == form and r.get("question") else "")
                        + "fill the card per references/spec-card.md, then mmg.py validate " + rel(p)})


def load_places() -> dict:
    """Public places bank: {key: {name, lon, lat, source, aliases}}; public centres only."""
    places_path = _places_path()
    if not places_path.is_file():
        raise Fail(f"no {rel(places_path)}: add the public centre with its source first", 4)
    return json.loads(places_path.read_text()).get("places") or {}


def place_stops(names: str) -> list:
    """--stops "Santa Monica,Joshua Tree": route stops at public centres from places.json, each with its source.
    Coordinates are rounded to 4 decimals (about 10 m), the precision the cached Phase 0 routes use."""
    places_path = _places_path()
    places = load_places()
    index = {}
    for key, pl in places.items():
        for n in [key, pl.get("name", "")] + list(pl.get("aliases") or []):
            index[_norm(n).replace("-", " ")] = (key, pl)
    stops = []
    for raw in [x.strip() for x in names.split(",") if x.strip()]:
        hit = index.get(_norm(raw).replace("-", " "))
        if not hit:
            raise Fail(f"no public centre for {raw!r} in {rel(places_path)}; add it there with its source (USGS GNIS or the "
                       "Wikipedia article's coordinates), never a home or street address", 4, known=sorted(places))
        key, pl = hit
        # the label keeps the caller's spelling ("Grand Canyon"), the coordinates and source are the place's
        shown = pl["name"] if _norm(raw).replace("-", " ") in (_norm(key).replace("-", " "), _norm(pl["name"])) \
            else re.sub(r"^(?i:the)\s+", "", raw)
        stops.append({"name": shown, "lon": round(float(pl["lon"]), 4), "lat": round(float(pl["lat"]), 4),
                      "source": f"{rel(places_path)}#{key}: {pl.get('source', '')}".rstrip(": ")})
    if len(stops) < 2:
        raise Fail("--stops needs at least two places, in driving order", 4)
    return stops


def is_video(path) -> bool:
    return Path(str(path or "")).suffix.lower() in VIDEO_EXT


def default_moments(dur, placement, pack) -> list:
    """Opening, signature and landing stills. An overlay fades in and out, so its opening is the first full frame after
    the pack's entrance and its landing the last full frame before the exit (b12 practice brief, 2026-10-21: the old
    [0, middle, end - 0.3] gave a blank still and one mid-fade)."""
    if placement != "overlay":
        return [0.0, round(dur / 2, 1), round(dur - 0.3, 1)]
    mo = dget(pack_tokens(pack) or {}, "motion") or {}
    span = lambda v: max(v) if isinstance(v, list) and v else (v if isinstance(v, (int, float)) else None)
    enter = span((mo.get("entrance") or mo.get("enter") or {}).get("s")) or 0.7
    leave = span((mo.get("exit") or {}).get("s")) or 0.5
    first, last = round(min(enter + 0.1, dur / 3), 1), round(max(dur - leave - 0.2, dur * 2 / 3), 1)
    return [first, round(dur / 2, 1), last]


def default_spec(form, variant, row, pack, a, project, spec_id, stops=None) -> dict:
    from tools.motion.runtime.versions import HF_VERSION
    dur, placement, tail = FORM_DEFAULTS[form]
    canvas = pack_canvas(pack)
    if form == "kinetic-number" and canvas["aspect"] == "9:16":  # a panel-size card for compose-editorial-short:
        placement = "full-frame"                                    # sub-composition is not wired (SKILL.md caller contract)
    if form == "title-card" and variant == "quote":  # print, road and counter own the frame (review 2026-10-18)
        dur, placement = 5.0, "full-frame"
    if placement == "sub-composition":
        tail = 0.0
    fmt = "mp4" if placement == "sub-composition" or canvas["aspect"] == "9:16" else "mov-4444-alpha"
    params = {}
    unwired = set(UNWIRED.get((form, variant), ())) | {k for k, only in VARIANT_ONLY.get(form, {}).items() if variant not in only}
    psch = FORM_ASSETS / form / "params.schema.json"
    if psch.is_file():
        for k, v in (json.loads(psch.read_text()).get("properties") or {}).items():
            if isinstance(v, dict) and "default" in v and k not in unwired:
                params[k] = copy.deepcopy(v["default"])
    variants, knobs, inputs, rejects, copy_ = [], [], [], [], []
    builder = form_builder_references(row.get("builder_cell", ""))
    if form == "route-map":
        from tools.motion.runtime.forms import route_map
        name = "-".join(slug(s["name"], 8) for s in stops) if stops else slug(a.request)
        params = deep_merge({"lane": "relief", "direction": "atlas", "tilt_deg": 0, "palette": "muted",
                             "route": {"source": "osrm", "name": name[:60].strip("-") or "route", "stops": stops or []},
                             "labels": [{k: s[k] for k in ("name", "lon", "lat")} for s in stops or []]}, params)
        allowed = dget(pack_tokens(pack), "policies.map_directions") or list(route_map.DIRECTIONS)
        rows_ = [(f"sf-{d}", route_map.DIRECTIONS[d]["name"], f"direction {d}", {"direction": d})
                 for d in route_map.DIRECTIONS if d in allowed]
        if "dusk" in allowed:  # the Phase 0 board's fourth row: dusk tipped back 34 degrees (the tilt is still Sid's call)
            rows_.append(("sf-dusk-tilt", route_map.DIRECTIONS["dusk"]["name"] + ", tilted 34°", "direction dusk, tilt 34°",
                          {"direction": "dusk", "tilt_deg": 34}))
        for letter, (vid, vname, differs, vparams) in zip("ABCD", rows_):
            variants.append({"id": vid, "letter": letter, "name": vname, "differs": differs, "params": vparams,
                             "stills": []})
        knobs = [{"name": "direction", "path": "form_params.direction", "value": "atlas", "values": list(allowed)},
                 {"name": "tilt", "path": "form_params.tilt_deg", "value": 0, "range": [0, 34]},
                 {"name": "length", "path": "duration_s", "value": dur, "range": [5, 8]}]
        inputs = [{"id": "route", "role": "route", "kind": "geojson", "path": None,
                   "source": "lib/motion/route.py driving_route: OSRM demo server, OpenStreetMap data (fetched at frames)",
                   "rights": "ODbL, credit on screen: Route © OpenStreetMap contributors (OSRM)", "verified": False}]
        copy_ = [{"role": "label", "text": s["name"]} for s in stops or []]
        copy_ += [{"role": "credit", "text": params["credit"]}] if params.get("credit") else []
        rejects = ["vibrant relief: \"looks so cheap\" (2026-10-18)",
                   "accent-orange route and haloed labels: N007 \"not a red line ... remove that white shading\" (2026-10-18)"]
    if form == "title-card" and variant == "quote":
        nums = _numbers(a.request)
        for letter, concept, vname in zip("ABC", ("print", "road", "counter"),
                                          ("The moment as a print", "Full-frame still, quote low", "Ink odometer")):
            vparams = {"quote_concept": concept}
            if concept == "counter" and nums:
                vparams["numeral_value"] = int(nums[0]) if float(nums[0]).is_integer() else nums[0]
            variants.append({"id": f"sf-{concept}", "letter": letter, "name": vname, "differs": f"quote_concept {concept}",
                             "params": vparams, "stills": []})
    refs = {"approved": [], "rejects": rejects, "swipes": [], "styleframe_approvals": []}
    try:
        found = bank_find(form, pack, None, False)
        for it in found.get("results") or []:
            v = (it.get("latest_verdict") or {}).get("verdict")
            if it.get("type") == "swipe":
                refs["swipes"].append(it["key"])
            elif v == "approved" and is_video(it.get("latest_render")):
                refs["approved"].append({"id": it["key"], "sid_said": it.get("sid_said") or "", "path": it.get("spec") or ""})
            elif v == "approved":  # an approved board or still: a direction Sid liked, not an animated piece to match
                refs["styleframe_approvals"].append({"id": it["key"], "sid_said": it.get("sid_said") or "",
                                                     "path": it.get("latest_render") or "",
                                                     "note": "approval of styleframes, not of an animated piece"})
            elif v == "rejected":
                refs["rejects"].append({"id": it["key"], "sid_said": it.get("sid_said") or ""})
    except Exception as e:  # the bank is a reference, never a blocker for a draft
        say(f"bank find skipped: {e}")
    return {
        "schema": "motion-spec.v1", "id": spec_id, "project": project, "created": now()[:10],
        "caller": a.caller or "sid", "request": a.request, "status": "draft",
        "viewer_job": {"sentence": "", "emotion": ""},
        "form": form, "variant": variant, "form_params": params,
        "placement": {"kind": placement, "sits_over": "footage" if placement == "overlay" else "", "neighbours": []},
        "canvas": canvas, "duration_s": dur, "handles": {"head": 0, "tail": tail},
        "style": {"pack": pack, "pack_sha": pack_sha(pack), "overrides": {}}, "mood_words": [],
        "inputs": inputs, "copy": copy_, "layers": [], "beats": [], "camera": [], "sound": [],
        "build": {"renderer": row.get("renderer") or "hyperframes", "blocks": builder, "customize": ""},
        "export": {"format": fmt, "quality": "draft" if placement == "sub-composition" else "looks"},
        "assertions": [], "references": refs,
        "styleframes": {"moments": default_moments(dur, placement, pack), "variants": variants, "board": None,
                        "pick": None},
        "knobs": knobs, "budget": {"tier": "lean", "agents_est": 2, "paid": []},
        "lineage": {"parent": None, "version": 1, "recipe_version": f"{form}-v1", "hf_version": HF_VERSION,
                    "content_hash": None},
    }


# ---------------------------------------------------------------- builders
def local_builder(spec, spec_dir):
    """(callable or None, message) for the card's own builder: build.builder names a file inside the spec folder with
    from_spec(spec, params, ctx), the same contract as tools/motion/runtime/forms/*.py. It is the hand-build route for a form
    with no mmg.py builder; frames, build, render and check then run as usual. ("", "") when the card names none."""
    rel_path = dget(spec or {}, "build.builder")
    if not rel_path:
        return "", ""
    base = Path(spec_dir).resolve()
    f = (base / rel_path).resolve()
    if base not in f.parents:
        return None, f"build.builder {rel_path!r} must be a file inside the spec folder ({rel(base)})"
    if not f.is_file():
        return None, f"build.builder {rel_path!r} does not exist in {rel(base)}"
    try:
        sp = importlib.util.spec_from_file_location(f"mmg_local_builder_{hashlib.sha1(str(f).encode()).hexdigest()[:8]}", f)
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
    except Exception as e:  # report, do not crash
        return None, f"build.builder {rel(f)} failed to import: {type(e).__name__}: {e}"
    if not callable(getattr(m, "from_spec", None)):
        return None, f"build.builder {rel(f)} has no from_spec(spec, params, ctx)"
    return m.from_spec, ""


def builder_for(form, variant, spec=None, spec_dir=None):
    """(callable or None, message). A card's own build.builder wins; then mmg.py's recipe builders."""
    if spec is not None and spec_dir is not None:
        fn, why = local_builder(spec, spec_dir)
        if fn or why:
            return fn, why
    recipe = FORMS_DIR / f"{form}.md"
    if form == "route-map" and variant in ("regional", "", None):
        return build_route_map, ""
    if form == "title-card" and variant == "quote":
        return build_quote_title, ""
    # a variant's own module (tools/motion/runtime/forms/chart_connector_map.py) wins over the form's (tools/motion/runtime/forms/chart.py)
    for mod in [f"tools.motion.runtime.forms.{str(form).replace('-', '_')}_{str(variant or '').replace('-', '_')}"] * bool(variant):
        if (ROOT / (mod.replace(".", "/") + ".py")).is_file():
            try:
                m = importlib.import_module(mod)
                if hasattr(m, "from_spec"):
                    return m.from_spec, ""
            except Exception as e:  # report, do not crash the router
                return None, f"{mod} failed to import: {e}"
    mod = f"tools.motion.runtime.forms.{str(form).replace('-', '_')}"
    if form != "route-map" and (ROOT / (mod.replace(".", "/") + ".py")).is_file():
        try:
            m = importlib.import_module(mod)
            if hasattr(m, "from_spec"):
                return m.from_spec, ""
        except Exception as e:  # report, do not crash the router
            return None, f"{mod} failed to import: {e}"
    rows, _ = router_rows()
    cell = next((r["builder_cell"] for r in rows if r["form"] == form and r["variant"] == variant), "")
    msg = (f"{form} ({variant}) has no mmg.py builder yet. Recipe: {rel(recipe)}{'' if recipe.is_file() else ' (missing)'}"
           + (f"; router table: {cell.replace('`', '')}" if cell else "")
           + ". Hand-build it: write builder.py in the spec folder with from_spec(spec, params, ctx) -> (body, script, css, "
           "fonts, assets), the contract of tools/motion/runtime/forms/*.py (tools/motion/runtime/forms/place_title.py is a small example), "
           "set build.builder to \"builder.py\" in the card, then run frames, build, render and check as usual. When a "
           f"second video needs the same form, promote it to tools/motion/runtime/forms/{str(form).replace('-', '_')}.py.")
    return None, msg


def _copy_text(spec, role):
    return next((c.get("text", "") for c in spec.get("copy") or [] if c.get("role") == role), "")


def route_geometry(spec, params, ctx) -> dict:
    """The road as data: the route input's cached file, else params.route (OSRM via lib/motion/route.py, or a GeoJSON)."""
    rt = params.get("route") if isinstance(params.get("route"), dict) else {}
    inp = next((i for i in spec.get("inputs") or [] if i.get("role") == "route"), None)
    path = (inp or {}).get("path") or (rt.get("path") if rt.get("source") in ("gpx", "geojson") else None)
    if path:
        f = resolve(path, ctx["spec_dir"])
        if f.suffix.lower() == ".gpx":
            raise Fail(f"{path} is GPX: convert it with scripts/route_geometry.py (privacy trim, simplify) first", 3)
        data = json.loads(f.read_text())
        if "coords" in data:
            return data
        geo = data.get("features", [data])[0] if data.get("type") == "FeatureCollection" else data
        geo = geo.get("geometry", geo)
        coords = geo["coordinates"] if geo.get("type") == "LineString" else [c for line in geo.get("coordinates", []) for c in line]
        return {"coords": coords, "credit": (inp or {}).get("rights", ""), "miles": None}
    if rt.get("source", "osrm") != "osrm":
        raise Fail("the route has no file: give inputs[route].path or form_params.route.path", 1)
    from tools.motion.runtime.route import CACHE, driving_route
    stops = [[s["lon"], s["lat"]] for s in rt["stops"]]
    name, eps = rt.get("name") or spec["id"], rt.get("simplify_eps_deg", 0.003)
    say(f"route: OSRM driving route for {len(stops)} stops ({name}), cached under {rel(CACHE)}")
    data = driving_route(stops, name, eps)
    cached = CACHE / f"{name}-{hashlib.sha256(json.dumps([stops, eps]).encode()).hexdigest()[:10]}.json"
    if inp is not None and cached.is_file():
        inp["path"] = rel(cached)
        inp["verified"] = True
        ctx["dirty"] = True
    return data


def _covers(meta: dict, coords) -> bool:
    b = meta.get("bbox") or []
    return len(b) == 4 and all(b[0] <= x <= b[2] and b[1] <= y <= b[3] for x, y in coords)


def relief_base(spec, params, route, ctx):
    """(png, meta): form_params.base {png, meta}; else the Phase 0 muted relief when it covers the road; else a new
    muted relief from edit-vlog/scripts/map_base.py at 2x (3840x2160) for the road's box, recorded back on the card."""
    base = params.get("base") or {}
    base_png = base_meta = None
    if base.get("png"):  # hand-given, or recorded on the card by an earlier run: either way it must cover this road
        base_png = resolve(base["png"], ctx["spec_dir"])
        meta_f = resolve(base["meta"], ctx["spec_dir"]) if base.get("meta") else base_png.with_suffix(".json")
        if not base_png.is_file() or not meta_f.is_file():
            raise Fail(f"base map {base['png']} or its bounds file is missing", 1)
        base_meta = json.loads(meta_f.read_text())
    palette = params.get("palette") or dget(pack_tokens(dget(spec, "style.pack", "")), "graphics.map_palette") or "muted"
    if base.get("png") and not _covers(base_meta, route["coords"]):
        raise Fail(f"the base map {base['png']} does not cover this route (bounds {base_meta.get('bbox')}): a base "
                   "recorded for another road was reused. Remove form_params.base so a relief is built for this one", 1)
    if base.get("png"):
        return base_png, base_meta
    relief_dir = _relief_dir()
    default = relief_dir / f"relief-{palette}-4k-socal.png"
    if default.is_file() and _covers(json.loads(default.with_suffix(".json").read_text()), route["coords"]):
        png = default
    else:
        xs, ys = [c[0] for c in route["coords"]], [c[1] for c in route["coords"]]
        px, py = max(0.3, (max(xs) - min(xs)) * 0.5), max(0.3, (max(ys) - min(ys)) * 0.5)
        bbox = [round(min(xs) - px, 3), round(min(ys) - py, 3), round(max(xs) + px, 3), round(max(ys) + py, 3)]
        png = relief_dir / f"relief-{palette}-{'_'.join(f'{v:g}' for v in bbox)}-3840x2160.png"
        if not png.is_file():
            say(f"relief: building {rel(png)} from AWS Terrain Tiles (free, cached)")
            try:
                from tools.editing.vlog import map_base as geo
            except ImportError as exc:
                raise Fail("relief map generation requires optional tools.editing.vlog.map_base", 3) from exc

            geo.build(bbox, png, 3840, 2160, palette=palette)
    spec["form_params"]["base"] = {"png": rel(png), "meta": rel(png.with_suffix(".json"))}
    ctx["dirty"] = True
    return png, json.loads(png.with_suffix(".json").read_text())


# Params and style overrides a builder does not read yet. Setting one would change nothing on screen, so frames and
# build exit 3 rather than pretend (motion-system review 2026-10-18); a new() card leaves their schema defaults out.
VARIANT_ONLY = {  # schema defaults that mean something only for these variants: new never copies them onto the others
    "title-card": {"quote_marks": ("quote",), "numeral_status": ("quote", "kinetic")},
}
UNWIRED = {
    ("route-map", "regional"): ("label_px", "route_color", "camera", "timing", "draw", "done", "states"),
    ("title-card", "quote"): ("position", "eyebrow", "sub", "over", "rule", "hold_s", "unit"),
}


def unwired_knobs(spec, params) -> list:
    """The set params and style overrides this card's builder ignores."""
    keys = UNWIRED.get((spec.get("form"), spec.get("variant")), ())
    found = [f"form_params.{k}" for k in keys if k in params]
    if spec.get("form") == "title-card" and params.get("quote_marks") is False:
        found.append("form_params.quote_marks (quote_title.py always sets the marks)")
    found += [f"style.overrides.{k}" for k in (dget(spec, "style.overrides") or {})]
    return found


def route_miles_text(spec, params, route) -> str:
    """The miles line, from the route's own distance: the card's copy role sub, which must say route["miles"]."""
    if params.get("show_miles") is False:
        return ""
    text = _copy_text(spec, "sub") or params.get("miles_line", "")
    miles = route.get("miles")
    if text and miles is not None:
        nums = _numbers(text)
        if not nums or not all(_num_match(n, miles) for n in nums):
            raise Fail(f"the miles line {text!r} disagrees with the route: OSRM says {miles} mi. Set copy role sub to the "
                       f"route's distance (for example \"{round(miles):,} miles\")", 1)
    return text


def build_route_map(spec, params, ctx):
    from tools.motion.runtime.forms import route_map
    route = route_geometry(spec, params, ctx)
    png, meta = relief_base(spec, params, route, ctx)
    keys = ("name", "lon", "lat", "dx", "dy", "ax", "ay")
    labels = [{k: s[k] for k in keys if k in s} for s in params.get("labels") or []]
    title = "" if params.get("show_title") is False else (_copy_text(spec, "title") or params.get("title", ""))
    miles = route_miles_text(spec, params, route)
    extra = {}
    if "credit" in inspect.signature(route_map.page).parameters:
        # the on-screen credit is the card's copy, verbatim; a card without one draws none (validate warns, and the
        # form's credit-on-screen assertion fails until the card carries the credit)
        extra["credit"] = _copy_text(spec, "credit") or params.get("credit") or ""
    body, script, css, fonts, assets = route_map.page(
        dict(route, labels=labels), png, meta, params.get("direction", "atlas"), float(params.get("tilt_deg", 0) or 0),
        ctx["seconds"], title=title, miles=miles, W=spec["canvas"]["w"], H=spec["canvas"]["h"], **extra)
    # the final hold keeps breathing through the tail handle at the recipe's own rate (Z_END + 0.02 / 1.2 per second
    # from T - 1.0). Absolute values only: a relative "+=" tween reads its start on first render, so frames depended
    # on seek order (the route_map.py fix of 2026-10-18; DET_LINT now fails "+=" tween values)
    if ctx.get("tail"):
        if "Z_END" not in script:
            raise Fail("route_map.py no longer defines Z_END, so the tail handle cannot keep breathing; update "
                       "build_route_map with the recipe", 3)
        script += ('\nif (TAIL > 0) tl.fromTo(P, { z: Z_END + 0.02 / 1.2 }, { z: Z_END + 0.02 / 1.2 * (1 + TAIL), '
                   'duration: TAIL, ease: "none", immediateRender: false, onUpdate: place }, T);')
    return body, script, css, fonts, assets


def build_quote_title(spec, params, ctx):
    from tools.motion.runtime.forms import quote_title
    if (spec["canvas"]["w"], spec["canvas"]["h"]) != (1920, 1080):
        raise Fail("quote_title.py draws 1920x1080 only", 3)
    quote = next((c for c in spec.get("copy") or [] if c.get("role") == "quote"), None)
    text = params.get("title") or (quote or {}).get("text")
    if not text:
        raise Fail("title-card quote needs the words: form_params.title and a copy entry with role quote and said_by", 1)
    who = params.get("attribution") or (quote or {}).get("said_by") or _copy_text(spec, "credit")
    img = params.get("image") or next((i.get("path") for i in spec.get("inputs") or []
                                       if i.get("kind") == "image" and i.get("role") in ("photo", "still", "image")), None)
    concept = params.get("quote_concept", "print")
    if concept in ("print", "road") and not img:
        raise Fail(f"concept {concept} needs an image (form_params.image or an image input with role photo or still)", 1)
    # the words land on the speaker's own timing: quote_cue_s (his first word) and quote_word_times (every word),
    # seconds from the graphic's start, as the card's assertions measure them
    extra, sig = {}, inspect.signature(quote_title.page).parameters
    if params.get("quote_cue_s") is not None and "cue_s" in sig:
        extra["cue_s"] = float(params["quote_cue_s"])
    if params.get("quote_word_times") and "word_times" in sig:
        extra["word_times"] = [float(x) for x in params["quote_word_times"]]
    return quote_title.page(concept, text, who, str(resolve(img, ctx["spec_dir"])) if img else None, ctx["seconds"],
                            **extra)


def _safe_clear(d: Path):
    if not d.exists():
        return
    if any(d.iterdir()) and not ((d / "AGENTS.md").is_file() and "lib/motion" in (d / "AGENTS.md").read_text()):
        raise Fail(f"{d} is not a lib/motion build folder; refusing to clear it", 2)
    for c in d.iterdir():
        if c.name == "renders":
            continue
        shutil.rmtree(c) if c.is_dir() else c.unlink()


def build_hash(d: Path) -> str:
    from tools.motion.runtime.versions import HF_VERSION
    h = hashlib.sha256(HF_VERSION.encode())
    skip_dirs = {"renders", "snapshots-tmp", ".hyperframes", "node_modules"}
    for f in sorted(d.rglob("*")):
        r = f.relative_to(d)
        if not f.is_file() or r.parts[0] in skip_dirs or f.name in ("AGENTS.md", "spec.resolved.json", "probe-flags.json") \
                or (f.name.startswith(".motion-webgl-") and f.suffix == ".html") \
                or f.name.endswith(".motion.json"):
            continue
        h.update(str(r).encode())
        h.update(sha_file(f).encode())
    return h.hexdigest()


def wrap_script(script: str, dur: float, head: float, tail: float) -> str:
    """Recipe code sees T = duration_s (the designed length) while the composition also holds the handles.

    project.make() declares `const T` as the whole render length; a block-scoped `const T` shadows it, so recipe
    timings never stretch. With a head handle the recipe draws on its own timeline, added to the main one at HEAD.
    TAIL is there for recipes that keep the final hold breathing through the tail (route-map does)."""
    if head:
        return (f"const __main = tl;\n{{ const T = {dur}, HEAD = {head}, TAIL = {tail}; const tl = gsap.timeline();\n"
                f"{script}\n__main.add(tl, HEAD); }}")
    return f"{{ const T = {dur}, HEAD = 0, TAIL = {tail};\n{script}\n}}"


def make_project(spec, p: Path, variant_id: str | None, out_dir: Path):
    """Write the HyperFrames project for one variant. Returns (dir, content_hash, params)."""
    from tools.motion.runtime import project
    v = next((x for x in dget(spec, "styleframes.variants") or [] if x.get("id") == variant_id), None)
    params = deep_merge(spec.get("form_params") or {}, (v or {}).get("params") or {})
    fn, msg = builder_for(spec["form"], spec["variant"], spec, p.parent)
    if fn is None:
        raise Fail(msg, 3)
    bad = unwired_knobs(spec, params)
    if bad:
        raise Fail(f"{spec['form']} ({spec['variant']}{', ' + variant_id if variant_id else ''}): no builder reads "
                   f"{', '.join(bad)} yet, so it would change nothing on screen. Remove it, or wire it into the recipe "
                   "first", 3, unwired=bad)
    head, tail = dget(spec, "handles.head", 0) or 0, dget(spec, "handles.tail", 0) or 0
    seconds = round(spec["duration_s"] + head + tail, 4)
    ctx = {"root": ROOT, "spec_dir": p.parent, "spec_path": p, "seconds": spec["duration_s"], "total": seconds, "head": head,
           "tail": tail, "dirty": False, "variant": variant_id, "resolve": lambda x: resolve(x, p.parent)}
    body, script, css, fonts, assets = fn(spec, params, ctx)
    if ctx["dirty"]:
        save_spec(p, spec)
    _safe_clear(out_dir)
    c = spec["canvas"]
    # The bridge receives absolute composition seconds, including handles, on both clock paths.
    canvas_assets = {"asset_dirs": ctx["asset_dirs"]} if spec["form"] == "canvas" and "asset_dirs" in ctx else {}
    if not canvas_assets:
        script = wrap_script(script, spec["duration_s"], head, tail)
    project.make(out_dir, body, script, seconds, css, fonts, assets,
                 width=c["w"], height=c["h"], fps=c["fps"], **canvas_assets)
    resolved = resolve_assertions(spec, params, head)
    hf = [{k: v for k, v in a.items() if k in ("kind", "selector", "bySec", "a", "b", "withinSelector", "maxStaticSec")}
          for a in resolved if a.get("kind") in HF_KINDS]
    (out_dir / "index.motion.json").write_text(json.dumps({"duration": seconds, "assertions": hf}, indent=1))
    rs = dict(spec, assertions=resolved, form_params=params,
              **{"x-assertion-times": f"composition seconds: the card's times plus handles.head ({head:g} s)"})
    (out_dir / "spec.resolved.json").write_text(json.dumps(rs, indent=1, ensure_ascii=False))
    return out_dir, build_hash(out_dir), params


# ---------------------------------------------------------------- frames, board
def _gate_not_approved(spec, a):
    if spec.get("status") == "approved" and not getattr(a, "force", False):
        raise Fail("this piece is approved: never re-render it; make a new version (new spec folder with lineage.parent)", 2)


def _validated(spec, p):
    res = validate_spec(spec, p)
    if not res["ok"]:
        raise Fail("L0 failed: fix the card first", 1, errors=res["errors"])
    if spec.get("status") == "draft":
        spec["status"] = "spec_ok"
    if not dget(spec, "style.pack_sha"):
        spec["style"]["pack_sha"] = pack_sha(spec["style"]["pack"])
    return res


def c_frames(a):
    from tools.motion.runtime import render
    spec, p = load_spec(a.spec)
    _gate_not_approved(spec, a)
    fn, msg = builder_for(spec.get("form"), spec.get("variant"), spec, p.parent)
    if fn is None:
        raise Fail(msg, 3)
    require_consent(spec, p, "frames", [p.parent / "frames" / "x.png", p.parent / "frames" / "x" / "build" / "assets" / "x.png"])
    prefetch_route(spec, p)  # the road first, so L0 compares the miles line and the stops with it
    _validated(spec, p)
    variants = dget(spec, "styleframes.variants") or []
    if len(variants) < 2:
        ok_parent, why = parent_approved(spec, p)
        if not ok_parent:
            raise Fail("a new look needs two or three distinct directions; one row is only for new data on an approved "
                       f"look, with lineage.parent naming that piece ({why})", 1)
    only = set((a.only or "").split(",")) - {""}
    head = dget(spec, "handles.head", 0) or 0
    moments = dget(spec, "styleframes.moments")
    probes = {}
    for v in variants:
        if only and v["id"] not in only:
            continue
        say(f"frames: {v['letter']} {v['id']} at {moments}")
        # each row builds in its own frames/<id>/build: build/ belongs to the picked build and its content hash
        d, _, _ = make_project(spec, p, v["id"], p.parent / "frames" / v["id"] / "build")
        shots = render.stills(d, p.parent / "frames" / v["id"], [head + t for t in moments])
        shutil.rmtree(d / "snapshots-tmp", ignore_errors=True)
        v["stills"] = [rel_to(s, p.parent) for s in shots]
        say(f"frames: probe {v['id']} (one Chrome seek pass)")
        pr = PROBE_RUN(d, spec, p.parent / "frames" / v["id"] / "probe.json")
        v["probe"] = {"report": rel_to(pr["report"], p.parent) if pr.get("report") else None, "at": now(),
                      "blocks": [f"{f.get('check')} at {float(f.get('at') or 0):.2f} s: {str(f.get('detail') or '')[:160]}"
                                 for f in pr["blocks"]][:8]}
        if pr.get("error"):
            v["probe"]["error"] = pr["error"]
        probes[v["id"]] = v["probe"]
    save_spec(p, spec)
    sigs = {}
    for v in variants:
        stills = [resolve(s, p.parent) for s in v.get("stills") or []]
        if stills and all(s.is_file() for s in stills):
            sigs.setdefault(tuple(sha_file(s) for s in stills), []).append(v["id"])
    same = [ids for ids in sigs.values() if len(ids) > 1]
    if same:
        raise Fail(f"rows {' and '.join(same[0])} give identical stills: a direction must differ on screen (a param no "
                   "builder reads changes nothing). Change or drop a row, then run frames again", 1, identical=same)
    if len(sigs) < 2 and len(variants) >= 2:
        raise Fail(f"the board needs at least two rows with stills ({len(sigs)} so far); run frames for the other rows", 1,
                   stills={v["id"]: v.get("stills") for v in variants})
    recolours = recolour_pairs(variants, p.parent)
    for v in variants:
        twins = [b if a == v["id"] else a for a, b, _ in recolours if v["id"] in (a, b)]
        if twins:
            v.setdefault("probe", {})["recolour_of"] = twins
    set_status(spec, "frames")
    jpg, page = make_board(spec, p)
    save_spec(p, spec)
    blocked = {k: v_["blocks"] for k, v_ in probes.items() if v_["blocks"]}
    warn = [f"rows {a} and {b} have the same shapes in every still (structure {min(sc):.2f} or more): a recolour is not "
            "a direction; change the material, framing or motion idea of one of them (SKILL.md styleframes)"
            for a, b, sc in recolours]
    return out({"ok": True, "spec": rel(p), "status": spec["status"], "board": rel(page), "board_jpg": rel(jpg),
                "stills": {v["id"]: v.get("stills") for v in variants}, "probe": probes,
                **({"warnings": [{"code": "recolour_only", "msg": m} for m in warn]} if warn else {}),
                "next": ("say plainly on the board that " + "; ".join(warn) + "; " if warn else "") +
                        ("state each row's probe blocks in its board note (they are on the board already); " if blocked
                         else "") + "open board.html for the creator with one plain note per row (rough edges stated); record "
                        "his pick with mmg.py log --pick <variant id> --sid-said \"his words\""})


RECOLOUR_MIN = 0.97  # calibrated 2026-10-21 on the b01/b05/b12 boards: real directions fall under it on some moment
                     # (closest: the route-map atlas vs topo rows, same locked road on a different base, 0.959-0.987);
                     # the same shapes recoloured light-to-dark score about 0.99. A warning, not a refusal.


def _edge_mask(path, w=96):
    """The shapes of a still without their colours (lib/motion/seam.py, its one home since 2026-10-22)."""
    from tools.motion.runtime.seam import _edge_mask as em
    return em(path, w)


def structure_similarity(a, b):
    """How much two stills share their shapes, 0..1 (lib/motion/seam.py structure_similarity). None when both are
    near blank."""
    from tools.motion.runtime.seam import structure_similarity as ss
    return ss(a, b)


def recolour_pairs(variants, base):
    """[(id_a, id_b, scores)] for rows whose every non-blank still has the same shapes (a recolour, not a direction)."""
    rows = [(v["id"], [resolve(x, base) for x in v.get("stills") or []]) for v in variants if isinstance(v, dict)]
    out_ = []
    for i, (ia, sa) in enumerate(rows):
        for ib, sb in rows[i + 1:]:
            if not sa or len(sa) != len(sb) or not all(x.is_file() for x in sa + sb):
                continue
            sc = [x for x in (structure_similarity(x, y) for x, y in zip(sa, sb)) if x is not None]
            if sc and min(sc) >= RECOLOUR_MIN:
                out_.append((ia, ib, sc))
    return out_


def run_probe(d: Path, spec, outp: Path) -> dict:
    """lib/motion/probe.py on one build: {report, blocks, ok, error}."""
    if not PROBE.is_file():
        return {"report": None, "blocks": [], "ok": None, "error": "lib/motion/probe.py not present: not run"}
    tok = _styles_dir() / dget(spec, "style.pack", "") / "tokens.json"
    cmd = [sys.executable, str(PROBE), str(d), "--spec", str(d / "spec.resolved.json"), "--out", str(outp)]
    if tok.is_file():
        cmd += ["--tokens", str(tok)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return {"report": None, "blocks": [], "ok": False, "error": "probe.py ran past 15 minutes and was stopped"}
    flags = []
    if outp.is_file():
        try:
            flags = [f for f in json.loads(outp.read_text()).get("flags", []) if f.get("severity") == "block"]
        except json.JSONDecodeError:
            pass
    return {"report": outp if outp.is_file() else None, "blocks": flags, "ok": r.returncode == 0,
            "error": "" if flags or r.returncode == 0 else r.stderr[-800:]}


PROBE_RUN = run_probe  # the self-test swaps in a stub so frames can be tested without Chrome


def prefetch_route(spec, p) -> None:
    """Fetch (or read from the cache) the OSRM road before L0, so validate checks the miles line and the stops against
    the real route instead of skipping them while inputs[route].path is empty."""
    if spec.get("form") != "route-map" or spec.get("variant") not in ("regional", "", None):
        return
    params = spec.get("form_params") if isinstance(spec.get("form_params"), dict) else {}
    rt = params.get("route") if isinstance(params.get("route"), dict) else {}
    inp = next((i for i in spec.get("inputs") or [] if isinstance(i, dict) and i.get("role") == "route"), None)
    stops = rt.get("stops") or []
    if inp is None or inp.get("path") or rt.get("source", "osrm") != "osrm" or len(stops) < 2 or not all(
            isinstance(s, dict) and isinstance(s.get("lon"), (int, float)) and isinstance(s.get("lat"), (int, float))
            for s in stops):
        return  # nothing to fetch, or a card L0 will reject with the reason
    ctx = {"spec_dir": p.parent, "dirty": False}
    try:
        route_geometry(spec, params, ctx)
    except Fail:
        raise
    except Exception as e:  # OSRM down or offline: say so, never draw a guessed road
        raise Fail(f"the OSRM route could not be fetched ({type(e).__name__}: {e}); try again, or supply a GPX file", 1)
    if ctx["dirty"]:
        save_spec(p, spec)


def parent_approved(spec, p) -> tuple:
    """(ok, why): lineage.parent names a piece Sid approved as a video: a spec.json with status approved, or a bank
    item (bank:<VID>/<item> or <VID>/<item>) whose latest verdict is approved on a video version."""
    parent = str(dget(spec, "lineage.parent") or "").strip()
    if not parent:
        return False, "lineage.parent is empty"
    key = parent[5:] if parent.startswith("bank:") else parent
    f = resolve(key, p.parent)
    if f.is_dir():
        f = f / "spec.json"
    if f.suffix == ".json" and f.is_file():
        try:
            st = json.loads(f.read_text()).get("status")
        except (OSError, json.JSONDecodeError, AttributeError):
            st = None
        return (st == "approved", f"{parent} has status {st}" if st != "approved" else "")
    video, _, item = key.replace(":", "/", 1).partition("/")
    evs = [e for e in bank_events() if e.get("video") == video and e.get("item") == item]
    verdicts = [e for e in evs if e.get("event") == "verdict"]
    vers = [e for e in evs if e.get("event") == "version"]
    if not verdicts or verdicts[-1].get("verdict") != "approved":
        return False, f"{parent} has no approved verdict in the graphics bank"
    if not vers or not is_video(vers[-1].get("render")):
        return False, f"{parent} was approved as styleframes or a still, not as an animated piece"
    return True, ""


# ---------------------------------------------------------------- family footage: consent before a frame is viewed
def shoot_roots() -> dict:
    """{root: shoot id} from the footage bank's shoot_registered events (read only; footage_bank.py is the writer)."""
    hist = _footage_bank_history()
    roots = {}
    if hist.is_file():
        for line in hist.read_text().splitlines():
            if '"shoot_registered"' not in line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            for r_ in e.get("roots") or []:
                roots[str(r_).rstrip("/")] = e.get("shoot")
    return roots


def manifest_shoot(vid: str):
    try:
        m = project_dir(vid) / "content-manifest.yaml"
    except Fail:
        return None
    mm = re.search(r"^footage_bank:\s*\n(?:[ \t]+.*\n)*?[ \t]+shoot_id:\s*[\"']?([A-Za-z0-9._-]+)", m.read_text(), re.M) \
        if m.is_file() else None
    return mm.group(1) if mm else None


def shoot_inputs(spec, p) -> list:
    """[(where, path, shoot id or None)] for each image or clip on the card that comes from a shoot: it names its
    shoot (inputs[].shoot), sits under a registered shoot root, or sits under a project's edit/ folder (every image
    there is a footage frame, AGENTS.md rule 12)."""
    cands = [(f"/inputs/{i}", x.get("path"), x.get("shoot")) for i, x in enumerate(spec.get("inputs") or [])
             if isinstance(x, dict) and x.get("kind") in ("image", "video")]
    fp = spec.get("form_params") if isinstance(spec.get("form_params"), dict) else {}
    cands += [("/form_params/image", fp.get("image"), None)] if fp.get("image") else []
    cands += [(f"/styleframes/variants/{i}/params/image", (v.get("params") or {}).get("image"), None)
              for i, v in enumerate(dget(spec, "styleframes.variants") or [])
              if isinstance(v, dict) and isinstance(v.get("params"), dict) and v["params"].get("image")]
    roots, found = None, []
    for where, path, shoot in cands:
        if shoot:
            found.append((where, path, shoot))
            continue
        if not path:
            continue
        f = str(resolve(path, p.parent).resolve())
        roots = shoot_roots() if roots is None else roots
        hit = next((s for r_, s in roots.items() if f == r_ or f.startswith(r_ + "/")), None)
        if hit:
            found.append((where, path, hit))
            continue
        parts = Path(f).parts
        if "1-Projects" in parts and len(parts) > parts.index("1-Projects") + 2 and parts[parts.index("1-Projects") + 2] == "edit":
            found.append((where, path, manifest_shoot(parts[parts.index("1-Projects") + 1])))
    return found


_CONSENT = {}


def consent_granted(shoot: str) -> bool:
    if shoot not in _CONSENT:
        r = subprocess.run([sys.executable, str(FOOTAGE_BANK), "consent", "check", "--scope", shoot, "--class",
                            "agent_vision"], cwd=ROOT, capture_output=True, text=True)
        _CONSENT[shoot] = r.returncode == 0
    return _CONSENT[shoot]


def git_tracked(paths) -> list:
    """The paths git would track (not ignored) inside the repo; outside a repo nothing is tracked."""
    bad = []
    for f in paths:
        r = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", str(f)], capture_output=True, text=True)
        if r.returncode == 1:
            bad.append(rel(f))
    return bad


def require_consent(spec, p, what: str, targets=()) -> list:
    """Refuse `what` when the card shows frames of a shoot without the shoot's recorded agent_vision consent, or would
    write them where git tracks them. Returns the shoot inputs (empty for a card with no footage)."""
    found = shoot_inputs(spec, p)
    probs = []
    for where, path, sid in found:
        if not sid:
            probs.append(f"{where} ({path}) is a footage frame but the card names no shoot: set inputs[].shoot to the "
                         "footage-bank shoot id")
        elif not consent_granted(sid):
            probs.append(f"{where} comes from shoot {sid}, which has no recorded agent_vision consent")
    if probs:
        raise Fail(f"{what}: frames of family footage are viewed only with the shoot's recorded agent_vision consent "
                   f"({rel(FOOTAGE_BANK)} consent check --scope <shoot> --class agent_vision); ask the creator first", 2,
                   consent=probs)
    tracked = git_tracked(targets) if found and targets else []
    if tracked:
        raise Fail(f"{what} would write footage frames where git tracks them ({', '.join(tracked)}); they stay local "
                   "(AGENTS.md rule 12): add the folder to .gitignore first", 2)
    return found


def rel_to(f: Path, base: Path) -> str:
    try:
        return str(Path(f).resolve().relative_to(base.resolve()))
    except ValueError:
        return str(f)


def make_board(spec, p):
    from tools.motion.runtime import board
    names = ["opening", "signature", "landing", "moment 4", "moment 5", "moment 6"]
    rows = []
    for v in dget(spec, "styleframes.variants") or []:
        stills = [resolve(s, p.parent) for s in v.get("stills") or []]
        if not stills or not all(s.is_file() for s in stills):
            say(f"board: {v['letter']} {v['id']} has no stills yet (mmg.py frames --only {v['id']}); left off the board")
            continue
        frames = [(f"{names[i]} {t:.1f} s", s) for i, (t, s) in enumerate(zip(dget(spec, "styleframes.moments"), stills))]
        note = v.get("note") or v.get("differs") or ""
        blocks = (v.get("probe") or {}).get("blocks") or []
        if blocks:  # Sid sees what the probe measured before he picks (motion-system review 2026-10-18)
            note = (note + " " if note else "") + f"Probe, {len(blocks)} blocking: " + "; ".join(blocks[:4]) + \
                   (" ..." if len(blocks) > 4 else "")
        twins = (v.get("probe") or {}).get("recolour_of") or []
        if twins:  # a recolour is not a direction (styleframes rule, measured since 2026-10-21)
            letters = [x.get("letter", x["id"]) for x in dget(spec, "styleframes.variants") or [] if x.get("id") in twins]
            note = (note + " " if note else "") + f"Same shapes as {', '.join(letters)} in every still: a recolour, not a direction."
        rows.append({"id": v["letter"], "name": v["name"], "note": note, "frames": frames})
    if not rows:
        raise Fail("no variant has stills yet: run mmg.py frames", 1)
    title = f"{spec['id']}: pick a direction ({spec['form']}, {dget(spec, 'style.pack')})"
    jpg, page = board.build_board(title, rows, p.parent / "frames", matte=_matte(spec))
    spec["styleframes"]["board"] = rel_to(page, p.parent)
    return jpg, page


def c_board(a):
    spec, p = load_spec(a.spec)
    jpg, page = make_board(spec, p)
    set_status(spec, "frames")
    save_spec(p, spec)
    return out({"ok": True, "spec": rel(p), "board": rel(page), "board_jpg": rel(jpg), "status": spec["status"]})


# ---------------------------------------------------------------- build, render
def picked_variant(spec, a) -> str:
    pick = dget(spec, "styleframes.pick")
    if not isinstance(pick, dict):
        raise Fail("no styleframe pick yet: show the creator the board (mmg.py frames), then record the choice with "
                   "mmg.py log --pick <variant id> --sid-said \"his words\". Nothing is animated before he picks.", 1)
    if pick.get("by") == "sid" and not (pick.get("sid_said") or "").strip():
        raise Fail("the pick has no words from the creator", 1)
    if pick.get("by") == "agent":
        say(f"agent pick ({pick.get('reason')}): show the creator the alternatives at review")
    want = getattr(a, "variant", None)
    if pick.get("id"):
        if want and want != pick["id"]:
            raise Fail(f"the creator picked {pick['id']!r}, not {want!r}; build the pick, or record a new pick first", 1)
        vid = pick["id"]
    elif want:  # a mix: the agent made a variant row combining what Sid named
        vid = want
    else:
        raise Fail("a mix needs its own variant row: add it to styleframes.variants with the combined params the creator "
                   "described, run mmg.py frames --only <its id> so he sees it, then build --variant <its id>", 1)
    if not row_has_stills(spec, a_spec_dir(a), vid):
        raise Fail(f"{vid!r} has no styleframe stills: nothing is animated that the creator has not seen. Run mmg.py frames "
                   f"--only {vid} and show him the board first", 1)
    return vid


def a_spec_dir(a) -> Path:
    return spec_path_of(a.spec).parent


def row_has_stills(spec, spec_dir: Path, vid: str) -> bool:
    v = next((x for x in dget(spec, "styleframes.variants") or [] if isinstance(x, dict) and x.get("id") == vid), None)
    stills = [resolve(s, spec_dir) for s in (v or {}).get("stills") or []]
    return bool(stills) and all(s.is_file() for s in stills)


def c_build(a, render_now: bool | None = None):
    spec, p = load_spec(a.spec)
    _gate_not_approved(spec, a)
    fn, msg = builder_for(spec.get("form"), spec.get("variant"), spec, p.parent)
    if fn is None:
        raise Fail(msg, 3)
    prefetch_route(spec, p)
    _validated(spec, p)
    vid = picked_variant(spec, a)
    if vid not in [v.get("id") for v in dget(spec, "styleframes.variants") or []]:
        raise Fail(f"{vid!r} is not a variant id", 4)
    old_hash = dget(spec, "lineage.content_hash")
    d, h, _ = make_project(spec, p, vid, p.parent / "build")
    spec.setdefault("outputs", {})["build"] = "build"
    spec["lineage"]["content_hash"] = h
    # status follows the build: a new content hash goes back to built (a forced rebuild of an approved piece too); the
    # same hash keeps what the checks and Sid already said about this very build
    if spec.get("status") in ("draft", "spec_ok", "frames", "picked") or (h != old_hash and spec.get("status") in
                                                                           ("verified", "sid_review", "approved")):
        spec["status"] = "built"
    result = {"ok": True, "spec": rel(p), "variant": vid, "build": rel(d), "content_hash": h, "status": spec["status"],
              "changed": h != old_hash}
    if render_now is None:
        render_now = not a.no_render
    if render_now:
        result["render"] = do_render(spec, p, d, h, vid, a.quality or dget(spec, "export.quality", "looks"), a.renders_dir)
    save_spec(p, spec)
    return out(result)


def do_render(spec, p, d, h, vid, quality, renders_dir=None) -> str:
    from tools.motion.runtime import render
    fmt_name = dget(spec, "export.format", "mp4")
    if dget(spec, "placement.kind") == "sub-composition":
        if quality == "delivery":
            raise Fail("a sub-composition is not rendered for delivery: the caller mounts build/ (a draft mp4 is for review)", 2)
        fmt_name = "mp4"
    hf_fmt, ext = EXPORT_EXT[fmt_name]
    out_dir = Path(renders_dir).resolve() if renders_dir else p.parent / "renders"
    sub = int(dget(spec, "export.motionBlur.subframes") or 1)
    mb = f"--mb{sub}" if sub > 1 else ""  # in the name, so the hash cache never returns the unblurred file
    target = out_dir / f"{spec['id']}--{vid}--{quality}{mb}--{h[:12]}.{ext}"
    if target.is_file():
        say(f"render exists (same content hash): {rel(target)}")
    else:
        say(f"render: {quality} {hf_fmt}{f' with {sub} sub-frames' if sub > 1 else ''} -> {rel(target)}")
        render.render(d, target, hf_fmt, quality, fps=float(dget(spec, "canvas.fps") or 30), subframes=sub)
    rec = {"path": rel_to(target, p.parent), "variant": vid, "quality": quality, "format": fmt_name, "content_hash": h,
           **({"motion_blur_subframes": sub} if sub > 1 else {}), "seconds": round(spec["duration_s"] + (dget(spec, "handles.head", 0) or 0) + (dget(spec, "handles.tail", 0) or 0), 4),
           "at": now()}
    renders = spec.setdefault("outputs", {}).setdefault("renders", [])
    if not any(r_["path"] == rec["path"] for r_ in renders):
        renders.append(rec)
    return rel(target)


def c_render(a):
    a.no_render = False
    return c_build(a, render_now=True)


def c_export_loop(a):
    """Feed mp4s, GIFs and in-video holds of a loop graphic's current render (lib/motion/loop_export.py), each with
    its seam checked; recorded in outputs.loops."""
    from tools.motion.runtime.loop_export import FEED_LIMITS, export_loop
    spec, p = load_spec(a.spec)
    lp = spec.get("loop") or {}
    if not lp.get("length_s"):
        raise Fail("this card has no loop: add loop.length_s (and build it as one cycle) before export-loop", 2)
    h = dget(spec, "lineage.content_hash")
    rend = [r_ for r_ in dget(spec, "outputs.renders") or [] if r_.get("content_hash") == h]
    if not rend:
        raise Fail("no render of the current build: mmg.py render <spec> --quality delivery first", 2)
    src = resolve(rend[-1]["path"], p.parent)
    feeds = tuple(FEED_LIMITS) if a.feed == "all" else tuple(f for f in (a.feed or ",".join(lp.get("feeds") or [])).split(",") if f)
    bad = [f for f in feeds if f not in FEED_LIMITS]
    if bad:
        raise Fail(f"unknown feed {bad}; feeds: {sorted(FEED_LIMITS)}", 4)
    tok = pack_tokens(dget(spec, "style.pack", "")) if dget(spec, "style.pack") else {}
    bg = a.bg or dget(tok, "color.paper") or dget(tok, "color.plate") or "#0E0E0E"
    if isinstance(bg, dict):
        bg = bg.get("value") or bg.get("hex") or "#0E0E0E"
    out_dir = Path(a.out_dir) if a.out_dir else p.parent / "renders" / "loops"
    outs = export_loop(src, float(lp["length_s"]), out_dir, feeds, a.hold, bg, spec["id"])
    rec = [{"kind": o["kind"], "path": rel_to(Path(o["path"]), p.parent) if o.get("path") else None,
            "feeds": o.get("feeds") or ([o["feed"]] if o.get("feed") else []), "bytes": o.get("bytes"),
            "passed": o["passed"], "content_hash": h, "at": now(), **({"error": o["error"]} if o.get("error") else {})}
           for o in outs]
    spec.setdefault("outputs", {}).setdefault("loops", []).extend(rec)
    save_spec(p, spec)
    ok_ = all(o["passed"] for o in outs)
    print(json.dumps({"ok": ok_, "outputs": outs}, indent=1, default=str))
    return 0 if ok_ else 1


# ---------------------------------------------------------------- check (L0 to L5)
# the determinism lint lives in lib/motion/determinism.py since 2026-10-22, shared with the editorial and sketchnote
# paths; make-motion-graphics builds use its strict profile
from tools.motion.runtime.determinism import LINT as DET_LINT, lint_names as _det_lint_names  # noqa: E402


def det_lint(html_text: str, banned_eases=(), loop=False) -> list:
    """Determinism and taste lint of a build's index.html: non-deterministic calls, CSS animation, network, relative
    tween values, and back, elastic or bounce eases (plus the pack's motion.banned_eases). A loop also fails an
    infinite repeat (repeat: -1): the timeline must end at L so the seam can be checked."""
    found = _det_lint_names(html_text, "strict")
    eases = sorted(set(EASE_BANNED) | {str(e) for e in banned_eases or () if e})
    hit = re.search(r"""(?i)\bease\s*:\s*["'`]\s*(""" + "|".join(map(re.escape, eases)) + r""")\b""", html_text)
    if hit:
        found.append(f"banned ease {hit.group(1)} (no back, elastic or bounce; numbers never overshoot)")
    if loop and re.search(r"\brepeat\s*:\s*-1\b", html_text):
        found.append("infinite repeat (repeat: -1) in a loop: use repeat = L/period - 1 so the timeline ends at L")
    return found


def ffprobe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                       capture_output=True, text=True)
    return json.loads(r.stdout or "{}") if r.returncode == 0 else {}


def render_checks(spec, render_path: Path) -> dict:
    info = ffprobe(render_path)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v:
        return {"passed": False, "problems": [f"ffprobe found no video stream in {render_path}"]}
    probs = []
    fps = spec["canvas"]["fps"]
    num, den = (v.get("r_frame_rate") or "0/1").split("/")
    got_fps = float(num) / float(den or 1)
    if abs(got_fps - fps) > 0.01:
        probs.append(f"fps {got_fps:g}, canvas {fps}")
    if (v.get("width"), v.get("height")) != (spec["canvas"]["w"], spec["canvas"]["h"]):
        probs.append(f"size {v.get('width')}x{v.get('height')}, canvas {spec['canvas']['w']}x{spec['canvas']['h']}")
    want = spec["duration_s"] + (dget(spec, "handles.head", 0) or 0) + (dget(spec, "handles.tail", 0) or 0)
    got = float(v.get("duration") or info.get("format", {}).get("duration") or 0)
    if abs(got - want) > 1.0 / fps + 1e-3:
        probs.append(f"duration {got:.3f} s, expected {want:.3f} s (duration_s plus handles) within one frame")
    sar = v.get("sample_aspect_ratio")
    if sar not in (None, "", "1:1", "0:1", "N/A"):
        probs.append(f"sample aspect ratio {sar}: players squeeze the picture; render square pixels (setsar=1)")
    fmt = dget(spec, "export.format")
    if render_path.suffix == ".mov" and fmt == "mov-4444-alpha":
        pix = v.get("pix_fmt", "")
        if v.get("codec_name") != "prores" or not pix.startswith("yuva"):
            probs.append(f"not ProRes 4444 with alpha ({v.get('codec_name')} {pix}); never re-encode with prores_ks")
    if render_path.suffix == ".webm" and fmt == "webm-alpha":
        if (v.get("tags") or {}).get("alpha_mode") != "1" and not v.get("pix_fmt", "").startswith("yuva"):
            probs.append("webm without an alpha channel")
    seam_rep = None
    if spec.get("loop"):  # the rendered file's last frame must lead into its first, and its sound must not fade
        from tools.motion.runtime import seam
        seam_rep = seam.check(render_path, "graphic")
        probs += [f"loop seam: {f['detail']} (fix: {f['fix']})" for f in seam_rep["flags"] if f["severity"] == "block"]
    return {"passed": not probs, "problems": probs, "render": str(render_path), "fps": got_fps, "duration": got,
            "pix_fmt": v.get("pix_fmt"), "codec": v.get("codec_name"), "sar": sar,
            **({"seam": {"picture": seam_rep["picture"], "audio": seam_rep["audio"],
                         "review": [f["detail"] for f in seam_rep["flags"] if f["severity"] == "review"]}}
               if seam_rep else {})}


def _candidate(j: dict):
    """(letter, option id) of a judgement's candidate side; a stray non-object option (`"probe": "B"`) is skipped."""
    opts = j.get("options") if isinstance(j.get("options"), dict) else {}
    return next(((s_, o.get("id")) for s_, o in opts.items() if isinstance(o, dict) and o.get("role") == "candidate"),
                (None, None))


CALIBRATION = critic_calibration.status  # the self-test swaps in a stub; real runs read every critic.jsonl


def _jsonl(f: Path) -> list:
    out_ = []
    for l in f.read_text(errors="replace").splitlines():
        try:
            e = json.loads(l) if l.strip() else None
        except json.JSONDecodeError:
            continue
        if isinstance(e, dict):
            out_.append(e)
    return out_


def critic_status(spec, p) -> dict:
    """L5 from critic.jsonl: the latest proof judgement of THIS build (candidate id `<variant>@<content_hash[:8]>`,
    as critic-prep names it), and its vetoes not yet waived. A judgement of an older build never counts.
    Open vetoes block (`vetoes`) only while the critic is `trusted` (tools/motion/critic_calibration.py, Sid
    2026-11-29); otherwise they are advice (`advisory_vetoes`) and the layer passes."""
    f = p.parent / "critic.jsonl"
    if not f.is_file():
        return {"passed": None, "note": "no critic.jsonl yet: run the motion-critic (L5, studio-plugin/agents/motion-critic.md)"}
    lines = _jsonl(f)
    h = dget(spec, "lineage.content_hash") or ""
    proof = [l for l in lines if l.get("event") == "judgement" and l.get("mode") == "proof" and l.get("spec") == spec["id"]]
    judged = [l for l in proof if h and str(_candidate(l)[1] or "").endswith("@" + h[:8])]
    if not judged:
        older = sorted({str(_candidate(l)[1]) for l in proof})
        return {"passed": None, "vetoes": [], "note": f"no proof judgement of this build (@{h[:8] or 'unbuilt'}) yet" +
                (f"; critic.jsonl judges only {', '.join(older)}" if older else "")}
    j = judged[-1]
    cand, cid = _candidate(j)
    waived = {(w.get("code"), w.get("id")) for w in lines if w.get("event") == "veto_waived"}
    open_v = [v for v in j.get("veto") or [] if isinstance(v, dict) and v.get("side") == cand
              and (v.get("code"), v.get("id") or cid) not in waived]
    base = {"judgement_at": j.get("at"), "candidate": cid, "preference_id": j.get("preference_id")}
    cal = CALIBRATION()
    calib = {k: cal.get(k) for k in ("status", "picks", "agreement")}
    if cal.get("status") == "trusted":
        return {"passed": not open_v, **base, "vetoes": open_v, "calibration": calib}
    note = (f"critic is {cal.get('status')} ({cal.get('picks')} scored picks, agreement {cal.get('agreement')}; "
            f"trusted needs {critic_calibration.MIN_PICKS} at {critic_calibration.TRUST_AT}): its vetoes are advice, "
            "not a block")
    return {"passed": True, **base, "vetoes": [], "advisory_vetoes": open_v, "calibration": calib,
            **({"note": note} if open_v else {"note": note.split(":")[0]})}


# Placeholder copy never reaches Sid (Short 1 of the agents series, 2026-11-14: three "STAND-IN: DEMO SCREEN TO
# RECORD" cards shipped through L1-L5 because the builder marked them data-layout-allow-*). The scan reads the built
# markup itself, so no layout exemption hides a match. TODO is upper case only ("todo list" is ordinary English).
PLACEHOLDER_RE = re.compile(r"(?i:\bstand[-\u2010\u2013]ins?\b|\bplaceholders?\b|\blorem\b)|\bTODO\b|\bTKTK\b")
PLACEHOLDER_SRC_RE = re.compile(r"(?i)(placeholder|stand[-_]?in|lorem)[^/]*\.(png|jpe?g|webp|svg|gif|mp4|webm)$")
TEXT_PARAM_KEYS = {"label", "text", "title", "caption", "sub", "credit", "quote", "name", "tag"}
PHONE_TEXT = ROOT / "tools/motion/runtime/phone_text_check.py"
STORY_LONG_S = 15.0  # over this, or over one beat, a graphic is an explanation: beat list, concepts gate, exemplar


def built_text(d: Path) -> dict:
    """What the built composition can show as text, read from build/index.html: text nodes outside <script>, <style>
    and <head>, alt / aria-label / title attributes, CSS `content:` strings, and image sources. Layout exemptions
    (data-layout-allow-*) are ignored on purpose."""
    from html.parser import HTMLParser
    f = d / "index.html"
    if not f.is_file():
        return {"texts": [], "sources": [], "css": []}

    class P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.skip, self.texts, self.sources, self.css, self.in_style = 0, [], [], [], False

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "head", "template", "noscript"):
                self.skip += 1
            if tag == "style":
                self.in_style = True
            for k, v in attrs:
                if v and k in ("alt", "aria-label", "title"):
                    self.texts.append(v.strip())
                if v and k in ("src", "href") and tag in ("img", "image", "video", "source"):
                    self.sources.append(v)

        def handle_endtag(self, tag):
            if tag in ("script", "head", "template", "noscript") and self.skip:
                self.skip -= 1
            if tag == "style":
                self.in_style = False

        def handle_data(self, data):
            if self.in_style:
                self.css += re.findall(r"content\s*:\s*([\"'])(.*?)\1", data)
            elif not self.skip and data.strip():
                self.texts.append(" ".join(data.split()))

    p_ = P()
    p_.feed(f.read_text(encoding="utf-8", errors="replace"))
    return {"texts": p_.texts, "sources": p_.sources, "css": [c[1] for c in p_.css if c[1].strip()]}


def _param_texts(x, key=None) -> list:
    """String values under label-like keys anywhere in form_params (a canvas-drawn form has no DOM text)."""
    if isinstance(x, dict):
        return [s for k, v in x.items() for s in _param_texts(v, k)]
    if isinstance(x, list):
        return [s for v in x for s in _param_texts(v, key)]
    return [x.strip()] if isinstance(x, str) and key in TEXT_PARAM_KEYS and x.strip() else []


def text_audit(spec: dict, d: Path) -> dict:
    """The on-screen text gate: no placeholder copy anywhere in the build, a non-empty copy[] whenever the graphic
    shows words, and a beat list on any graphic over STORY_LONG_S. Static, no Chrome; runs on every check."""
    bt = built_text(d)
    params = _param_texts(spec.get("form_params") or {})
    shown = bt["texts"] + bt["css"] + params
    problems = []
    hits = [m.group(0) + " :: " + s[:90] for s in shown for m in [PLACEHOLDER_RE.search(s)] if m]
    hits += ["image " + s for s in bt["sources"] if PLACEHOLDER_SRC_RE.search(s.split("?")[0])]
    if hits:
        problems.append({"code": "placeholder_visible", "count": len(hits), "found": sorted(set(hits))[:12],
                         "fix": "replace every stand-in with the real thing (a recorded demo, a captured page) or cut "
                                "the beat; data-layout-allow-* does not exempt it"})
    if (d / "index.html").is_file():   # Sid's repeated correction (ticket #47): ideas are pictures, not red word cards
        from tools.review.corrections import word_cards
        cards = word_cards((d / "index.html").read_text(errors="ignore"), (spec.get("style") or {}).get("pack", ""))
        if cards:
            problems.append({"code": "word_card", "count": len(cards), "found": [c["message"] for c in cards][:12],
                             "sid_said": cards[0]["sid_said"],
                             "fix": "show the idea as a made or real picture that acts the line out (Part 1's "
                                    "typewriter, chess clock); text stays to names, dates and quoted sources"})
    wordy = [s for s in shown if re.search(r"[A-Za-z0-9]{2,}", s)]
    copy_texts = [c.get("text", "") for c in spec.get("copy") or [] if (c.get("text") or "").strip()]
    if wordy and not copy_texts:
        problems.append({"code": "copy_empty", "count": len(wordy), "examples": sorted(set(wordy))[:10],
                         "fix": "list every on-screen string in spec.copy[] (role, exact text, its input), so L0 "
                                "checks its source and phone_text_check reads it at phone width"})
    dur = float(spec.get("duration_s") or 0)
    if dur > STORY_LONG_S and not spec.get("beats"):
        problems.append({"code": "no_beat_list", "duration_s": dur,
                         "fix": f"a graphic over {STORY_LONG_S:g} s explains across beats: write beats[] (one per "
                                "script line it acts out) so the critic can score storytelling per beat"})
    return {"passed": not problems, "problems": problems, "strings_seen": len(shown), "copy_strings": len(copy_texts)}


def phone_text(spec: dict, p: Path, render: Path, stamp: str, reports: Path) -> dict:
    """lib/motion/phone_text_check.py on the current build's render: every copy[] string must read at 390 px, hold
    long enough and reach WCAG contrast. Headless (ffmpeg + Apple Vision OCR, local; the probe's Chrome for DOM boxes),
    so it runs inside check on macOS; elsewhere it reports not run. Report only: phone_text_layer never fails L4."""
    if not PHONE_TEXT.is_file():
        return {"passed": None, "note": f"{rel(PHONE_TEXT)} missing: not run"}
    if sys.platform != "darwin":
        return {"passed": None, "note": "phone_text_check needs Apple Vision (macOS): run it on macOS before review"}
    if not [c for c in spec.get("copy") or [] if (c.get("text") or "").strip()]:
        return {"passed": None, "note": "copy[] is empty, so there is nothing to read: fill copy[] (see the text audit)"}
    outp = reports / f"phone-text-{stamp}.json"
    try:
        r = subprocess.run([sys.executable, str(PHONE_TEXT), str(p), "--render", str(render), "--out", str(outp)],
                           capture_output=True, text=True, timeout=3600)
    except subprocess.TimeoutExpired:
        return {"passed": False, "note": "phone_text_check timed out after 3600 s"}
    try:
        rep = json.loads(outp.read_text())
    except (OSError, json.JSONDecodeError):
        return {"passed": False, "note": f"phone_text_check exit {r.returncode} with no report",
                "stderr": (r.stderr or r.stdout)[-800:]}
    fails = [{"text": s_["text"][:60], "why": s_["why"]} for s_ in rep.get("strings") or [] if not s_.get("pass")]
    return {"passed": bool(rep.get("passed")), "report": rel(outp), "strings": len(rep.get("strings") or []),
            "failed": fails[:20]}


PHONE_TEXT_RUN = phone_text  # the self-test swaps in a stub


def phone_text_layer(pt: dict) -> dict:
    """The L4 phone-text entry: report only (Sid, 2026-11-29). Its findings are listed and named in `next`, but the
    layer never fails, so it never blocks the critic, approval or delivery. `text_passed` keeps the real result."""
    pt = dict(pt)
    raw = pt.pop("passed", None)
    return {"passed": True, "report_only": True, "text_passed": raw, **pt}


def mech_passed(layers: list) -> bool:
    """L0-L4 passed: every layer but L5 and the report-only ones."""
    return all(l_.get("passed") for l_ in layers if l_.get("layer") != "L5" and not l_.get("report_only"))


def stale_build(spec, d: Path) -> str:
    """Why build/ cannot be trusted as the card's build, or "" when it is the build in lineage.content_hash."""
    want = dget(spec, "lineage.content_hash")
    if not (d / "index.html").is_file():
        return "no build/: run mmg.py build first"
    if not want:
        return "lineage.content_hash is empty: build/ was not written by mmg.py build; run it"
    cur = build_hash(d)
    if cur != want:
        return (f"build/ ({cur[:12]}) is not the build in lineage.content_hash ({want[:12]}): something rewrote it after "
                "mmg.py build (an older frames run wrote rows there). Rebuild with mmg.py build")
    return ""


REPAIR_PASSES = 2  # verification.md: at most two repair passes per layer, then escalate


def escalation(history: list, failed, content_hash) -> str:
    """The escalate message when this check fails the same layer as the earlier checks after REPAIR_PASSES repairs
    (each repair is a build with a new content hash), else "". The rule was prose until 2026-10-22."""
    if not failed:
        return ""
    hashes = [content_hash]
    for c in reversed(history):
        if c.get("passed") or c.get("failed_layer") != failed:
            break
        h = c.get("content_hash")
        if h and h not in hashes:
            hashes.append(h)
    repairs = len(hashes) - 1
    if repairs < REPAIR_PASSES:
        return ""
    return (f"{failed} failed again after {repairs} repair passes: stop repairing. Show the caller or the creator the finding, "
            "both attempts and a proposal; two failures in the same dimension mean the direction or variant is wrong "
            "(references/verification.md, Repair rule)")


def c_check(a):
    from tools.motion.runtime.versions import HF_CMD
    spec, p = load_spec(a.spec)
    if a.skip_critic is not None:
        if not a.skip_critic.strip():
            raise Fail("--skip-critic needs a reason (for example \"first route-map in vlog-family-v1-16x9\")", 4)
        st = critic_status(spec, p)
        if st.get("vetoes"):
            raise Fail("--skip-critic is refused: the critic's judgement of this build has open vetoes. Fix them, or "
                       "waive each with a measured reason (mmg.py log --waive)", 2, vetoes=st["vetoes"])
    layers, failed = [], None
    stamp = now().replace(":", "").replace("-", "")
    reports = p.parent / "checks"
    reports.mkdir(exist_ok=True)

    def add(layer, name, passed, **kw):
        nonlocal failed
        layers.append(dict(layer=layer, name=name, passed=passed, **kw))
        if passed is False and failed is None:
            failed = layer

    v = validate_spec(spec, p)
    add("L0", "spec", v["ok"], errors=v["errors"], warnings=v["warnings"])
    d = p.parent / "build"
    stale = stale_build(spec, d)
    # static and cheap, so it always runs: placeholder copy, an empty copy[] over visible words, no beat list
    ta = text_audit(spec, d)
    add("L1", "on-screen text audit", ta.pop("passed"), **ta)
    if failed is None or a.keep_going:
        if stale:
            add("L1", "structure", False, problems=[stale])
        else:
            say("L1: hyperframes check --strict --json (headless Chrome)")
            r = subprocess.run(HF_CMD + ["check", ".", "--strict", "--json", "--at-transitions"], cwd=d,
                               capture_output=True, text=True, timeout=900)
            txt = r.stdout[r.stdout.find("{"):] if "{" in r.stdout else ""
            try:
                hf = json.loads(txt) if txt else {}
            except json.JSONDecodeError:
                hf = {"raw": r.stdout[-4000:]}
            (reports / f"hf-check-{stamp}.json").write_text(json.dumps(hf, indent=1))
            hc = subprocess.run([sys.executable, str(HIDDEN_CODE), str(d / "index.html")], capture_output=True, text=True) \
                if HIDDEN_CODE.is_file() else None
            lint = det_lint((d / "index.html").read_text(), dget(pack_tokens(dget(spec, "style.pack", "")), "motion.banned_eases"),
                            loop=bool(spec.get("loop")))
            canvas_warnings = []
            if spec.get("form") == "canvas":
                from tools.motion.runtime import canvas_checks
                engine_findings = canvas_checks.engine_lint(d)
                add("L1", "canvas engine determinism", not engine_findings, findings=engine_findings)
                canvas_warnings = [f for f in (hf.get("layout") or {}).get("findings", [])
                                   if canvas_checks.measures_static_host(spec, f)]
            found = [{"part": part, "code": f_.get("code"), "selector": f_.get("selector"), "message": (f_.get("message") or "")[:200],
                      **({"fix": f_["fixHint"][:200]} if f_.get("fixHint") else {})}
                     for part in ("lint", "runtime", "layout", "motion", "contrast", "hdr") for f_ in ((hf.get(part) or {}).get("findings") or [])
                     if (f_.get("severity") == "error" or (f_.get("severity") == "warning" and hf.get("strict")))
                     and not (part == "layout" and f_ in canvas_warnings)]
            # HyperFrames evaluates a sidecar assertion only when its selector matches one element. A staysInFrame
            # default on [data-role] means every match, and probe.py measures staysInFrame per element at L2-L3, so
            # only those motion_selector_ambiguous findings move to the probe. appearsBy, before and keepsMoving are
            # not measured per match by the probe: their ambiguity stays an L1 failure (review 2026-10-18).
            try:
                hf_asserts = [a_ for a_ in json.loads((d / "spec.resolved.json").read_text()).get("assertions") or []
                              if a_.get("kind") in HF_KINDS]
            except (OSError, json.JSONDecodeError):
                hf_asserts = []
            other = {a_.get(k) for a_ in hf_asserts if a_.get("kind") != "staysInFrame"
                     for k in ("selector", "a", "b", "withinSelector") if a_.get(k)}
            probe_sels = {a_.get("selector") for a_ in hf_asserts if a_.get("kind") == "staysInFrame"} - other - {None}
            to_probe = [f_ for f_ in found if f_["code"] == "motion_selector_ambiguous" and f_["selector"] in probe_sels]
            found = [f_ for f_ in found if f_ not in to_probe]
            hf_ok = r.returncode == 0 or (bool(to_probe) and not found)   # a crash with no findings never passes
            if (canvas_warnings and r.returncode == 1 and not found and hf.get("strict")
                    and hf.get("browserSkipped") is False and not hf["layout"].get("truncated")
                    and not any(hf.get(part, {}).get("errorCount") for part in ("lint", "runtime", "layout", "contrast", "hdr"))):
                hf_ok = True
            ok = hf_ok and (hc is None or hc.returncode == 0) and not lint
            add("L1", "structure and determinism", ok, hyperframes={"exit": r.returncode, "report": rel(reports / f"hf-check-{stamp}.json"),
                                                                   "findings": found[:25],
                                                                   **({"measured_by_canvas_pixels": canvas_warnings} if canvas_warnings else {}),
                                                                   "measured_by_probe": [f_["selector"] for f_ in to_probe],
                                                                   "stderr": "" if found or to_probe or not r.returncode else r.stderr[-800:]},
                hidden_code=(hc.stdout.strip()[-800:] if hc and hc.returncode else "clean"), determinism=lint or "clean")
    if failed is None or a.keep_going:
        if stale:
            add("L2-L3", "measured layout and motion assertions", None, note=f"not run on a stale build/: {stale}")
        elif PROBE.is_file():
            say("L2/L3: lib/motion/probe.py (one Chrome seek pass)")
            outp = reports / f"probe-{stamp}.json"
            pr = PROBE_RUN(d, spec, outp)
            add("L2-L3", "measured layout and motion assertions", bool(pr["ok"]), report=rel(outp), blocks=pr["blocks"][:20],
                stderr=pr.get("error") or "")
        else:
            add("L2-L3", "measured layout and motion assertions", None, note="lib/motion/probe.py not present: not run")
        if spec.get("form") == "canvas" and not stale:
            from tools.motion.runtime.canvas_checks import pixel_check
            pixels = pixel_check(d)
            add("L2-L3", "canvas pixel seeks and motion", pixels.pop("passed"), **pixels)
    if failed is None or a.keep_going:
        h = dget(spec, "lineage.content_hash")
        rend = [r_ for r_ in dget(spec, "outputs.renders") or [] if r_.get("content_hash") == h]
        if not rend:
            add("L4", "render", None, note="no render for the current build: mmg.py render --quality draft, then check again")
        else:
            rp = resolve(rend[-1]["path"], p.parent)
            rc = render_checks(spec, rp) if rp.is_file() else {"passed": False, "problems": [f"{rp} is missing"]}
            add("L4", "render", rc["passed"], **{k: v_ for k, v_ in rc.items() if k != "passed"})
            if a.skip_phone_text:
                add("L4", "phone text", True, report_only=True, note=f"skipped: {a.skip_phone_text.strip()}")
            elif rp.is_file() and (failed is None or a.keep_going):
                say("L4: lib/motion/phone_text_check.py (390 px OCR, hold, contrast)")
                pt = phone_text_layer(PHONE_TEXT_RUN(spec, p, rp, stamp, reports))
                add("L4", "phone text", pt.pop("passed"), **pt)
    l5 = critic_status(spec, p)
    if a.skip_critic:
        l5 = {"passed": True, "note": f"critic skipped: {a.skip_critic.strip()}"}
    add("L5", "motion critic (advice; vetoes block once trusted)", l5.pop("passed"), **l5)
    mech_ok = mech_passed(layers)
    passed = mech_ok and layers[-1]["passed"] is True
    rep = {"spec": rel(p), "at": now(), "content_hash": dget(spec, "lineage.content_hash"), "layers": layers,
           "failed_layer": failed, "passed": passed}
    esc = escalation(dget(spec, "outputs.checks") or [], failed, rep["content_hash"])
    if esc:
        rep["escalate"] = esc
    rp = reports / f"check-{stamp}.json"
    rp.write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    spec.setdefault("outputs", {}).setdefault("checks", []).append({"at": rep["at"], "report": rel_to(rp, p.parent),
                                                                    "passed": passed, "failed_layer": failed,
                                                                    "content_hash": rep["content_hash"]})
    if passed and spec.get("status") == "built":
        spec["status"] = "verified"
    save_spec(p, spec)
    rep["status"] = spec["status"]
    nxt = []
    if mech_ok and not passed:
        nxt.append("L0-L4 passed; the motion-critic (L5) proof run decides whether it is ready for review")
    if layers[-1].get("advisory_vetoes"):
        nxt.append("Critic vetoes (advice, not a block): " + "; ".join(
            f"{v.get('code')} at {v.get('at', '?')}" for v in layers[-1]["advisory_vetoes"][:6]))
    ptl = next((l_ for l_ in layers if l_.get("name") == "phone text" and l_.get("failed")), None)
    if ptl:
        nxt.append(f"Phone text (report only, not a block): {len(ptl['failed'])} string(s) missed at 390 px: " + "; ".join(
            f"\"{x.get('text')}\" {x.get('why')}" for x in ptl["failed"][:6]))
    if nxt:
        rep["next"] = ". ".join(nxt)
    return out(rep, 0 if passed else 1)


# ---------------------------------------------------------------- sheet
def sheet_times(spec) -> list:
    head = dget(spec, "handles.head", 0) or 0
    total = spec["duration_s"] + head + (dget(spec, "handles.tail", 0) or 0)
    fps = dget(spec, "canvas.fps", 30)
    clamp = lambda t: round(min(max(0.0, head + t), total - 2.0 / fps), 3)  # noqa: E731  (the last frame will not seek)
    keep = sorted({clamp(0.0)} | {clamp(t) for t in dget(spec, "styleframes.moments") or []})  # opening and the board's moments
    extra = []
    for b in spec.get("beats") or []:  # both sides of every move
        extra += [b.get("t", 0), b.get("t", 0) + b.get("dur", 0)]
    extra.append(spec["duration_s"] + (dget(spec, "handles.tail", 0) or 0))
    for t in sorted(clamp(x) for x in extra):
        if len(keep) < 16 and all(abs(t - k) >= 0.15 for k in keep):
            keep.append(t)
    return sorted(keep)


def c_sheet(a):
    from tools.motion.runtime import clean_frames

    target = Path(a.target)
    spec = p = None
    if target.suffix == ".json" or target.is_dir():
        spec, p = load_spec(target)
        require_consent(spec, p, "sheet", [p.parent / "sheets" / "x.png"] + ([Path(a.out)] if a.out else []))
        rend = dget(spec, "outputs.renders") or []
        if not rend:
            raise Fail("no render yet: mmg.py render first", 1)
        h = dget(spec, "lineage.content_hash")
        video = resolve(([r_ for r_ in rend if r_.get("content_hash") == h] or rend)[-1]["path"], p.parent)
        times = [float(x) for x in a.times.split(",")] if a.times else sheet_times(spec)
        outp = Path(a.out) if a.out else p.parent / "sheets" / f"{video.stem}.png"
    else:
        video = target.resolve()
        dur = float(ffprobe(video).get("format", {}).get("duration") or 0)
        times = [float(x) for x in a.times.split(",")] if a.times else [round(dur * i / 6, 2) for i in range(6)]
        outp = Path(a.out) if a.out else (video.parent.parent / "sheets" if video.parent.name == "renders" else video.parent) / f"{video.stem}-sheet.png"
    if not video.is_file():
        raise Fail(f"{video} is missing", 1)
    outp.parent.mkdir(parents=True, exist_ok=True)
    matte = _matte(spec or {})
    with tempfile.TemporaryDirectory() as tmp:
        frames, got = [], []
        try:
            scan = clean_frames.scan(video, matte=matte)
            for i, requested in enumerate(times):
                t = scan.pick(requested)
                if t is None:
                    say(f"sheet: no clean frame near {requested:.3f} s, left out")
                    continue
                if t in got:
                    continue
                f = Path(tmp) / f"f{i:03d}.png"
                clean_frames.capture(video, t, f)
                frames.append(f)
                got.append(t)
        except clean_frames.FramePickError as exc:
            raise Fail(str(exc)) from exc
        times = got
        if not frames:
            raise Fail(f"no clean sheet frames in {video}", 1)
        try:
            from PIL import Image, ImageDraw
            tiles = []
            for f, t in zip(frames, times):
                im = Image.open(f).convert("RGBA")
                bg = Image.new("RGBA", im.size, matte + (255,))
                im = Image.alpha_composite(bg, im).convert("RGB")
                im.thumbnail((480, 480))
                tiles.append((im, t))
            cols = min(4, len(tiles))
            tw, th = tiles[0][0].size
            rows = (len(tiles) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * (tw + 8) + 8, rows * (th + 34) + 8), (24, 24, 24))
            dr = ImageDraw.Draw(sheet)
            for i, (im, t) in enumerate(tiles):
                x, y = 8 + (i % cols) * (tw + 8), 8 + (i // cols) * (th + 34)
                sheet.paste(im, (x, y))
                dr.text((x, y + th + 8), f"{t:.2f} s", fill=(220, 220, 220))
            sheet.save(outp)
        except ImportError:
            cols = min(4, len(frames))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-pattern_type", "glob", "-i", f"{tmp}/f*.png", "-vf",
                            f"scale=480:-2,tile={cols}x{(len(frames) + cols - 1) // cols}:padding=4", str(outp)], check=True)
    outp.with_suffix(".json").write_text(json.dumps({"video": rel(video), "times": times}, indent=1))
    if spec is not None:
        sheets = spec.setdefault("outputs", {}).setdefault("sheets", [])
        r_ = rel_to(outp, p.parent)
        if r_ not in sheets:
            sheets.append(r_)
        save_spec(p, spec)
    return out({"ok": True, "sheet": rel(outp), "times": times, "video": rel(video)})


# ---------------------------------------------------------------- critic-prep (the L5 run folder)
def _matte(spec) -> tuple:
    tok = pack_tokens(dget(spec, "style.pack", ""))
    hexv = str(dget(tok, "graphics.matte") or dget(tok, "matte") or "#808080").lstrip("#")
    try:
        return tuple(int(hexv[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (128, 128, 128)


def is_story_graphic(spec: dict) -> bool:
    """A graphic that explains across beats: over STORY_LONG_S seconds, or three or more beats cued on spoken words."""
    words = {json.dumps((b.get("cue") or {}).get("ref"), sort_keys=True) for b in spec.get("beats") or []
             if (b.get("cue") or {}).get("kind") == "word"}
    return float(spec.get("duration_s") or 0) > STORY_LONG_S or len(words) >= 3


def _comparator(spec, p, a, cand):
    """(id, kind, video path) of what the candidate is judged against. A story graphic (is_story_graphic) is never
    judged only against its own previous version: a better-than-last-time board can still be mid (Short 1 of the
    agents series, 2026-11-14), so its comparator is a bank-approved exemplar or a reference render."""
    oid, kind, f = _comparator_pick(spec, p, a, cand)
    if kind == "previous-version" and is_story_graphic(spec):
        raise Fail(f"{spec.get('id')} is a multi-beat explanation ({spec.get('duration_s')} s): judge it against a "
                   "creator-approved exemplar, not only its previous version. Pass --against bank:<VID>/<item> (mmg.py find "
                   "--form <form>; graphics_bank.py find --library), or --against <reference render> --against-kind "
                   "reference (a studied creator's piece the card cites), and run the previous version as a second "
                   "critic run if useful", 2)
    return oid, kind, f


def _comparator_pick(spec, p, a, cand):
    if a.against and a.against.startswith("bank:"):
        key = a.against[5:].replace(":", "/", 1)
        video, item = key.split("/", 1)
        vers = [e for e in bank_events() if e.get("event") == "version" and e.get("video") == video and e.get("item") == item]
        if not vers or not vers[-1].get("render"):
            raise Fail(f"the graphics bank has no render for {key}", 1)
        f = resolve(vers[-1]["render"])
        verdicts = [e for e in bank_events() if e.get("event") == "verdict" and e.get("video") == video and e.get("item") == item]
        if not verdicts or verdicts[-1].get("verdict") != "approved":
            say(f"critic-prep: {key} has no approved verdict; a bank comparator should be a piece the creator approved")
        return f"bank:{video}:{item}", "bank-approved", f
    if a.against:
        f = Path(a.against).resolve()
        mine = {resolve(r_["path"], p.parent).resolve(): r_ for r_ in dget(spec, "outputs.renders") or []}
        r_ = mine.get(f)
        oid = a.against_id or (f"{r_.get('variant')}@{r_['content_hash'][:8]}" if r_ else f.stem)
        return oid, a.against_kind or ("previous-version" if r_ else "bank-approved"), f
    prev = [r_ for r_ in dget(spec, "outputs.renders") or [] if r_.get("content_hash") != cand.get("content_hash")]
    if not prev:
        raise Fail("no comparator: this card has one build only. Pass --against <render file> or "
                   "--against bank:<VID>/<item> (the closest approved piece of the same form and style: mmg.py find)", 1)
    r_ = prev[-1]
    return f"{r_.get('variant')}@{r_['content_hash'][:8]}", "previous-version", resolve(r_["path"], p.parent)


BLIND_DROP = ("status", "lineage", "outputs", "notes", "critic", "references")


def blind_spec(spec: dict, after_pick=None) -> dict:
    """The card as the critic may read it: no pick, no variant names, notes or stills (they name the looks), no
    renders, lineage or notes. The rejects stay, as plain ids. critic-prep writes it to RUN/spec.blind.json."""
    b = {k: copy.deepcopy(v) for k, v in spec.items() if k not in BLIND_DROP}
    sf = b.get("styleframes") or {}
    b["styleframes"] = {"moments": sf.get("moments"), "variants": len(sf.get("variants") or [])}
    refs = spec.get("references") or {}
    b["references"] = {"rejects": [r if isinstance(r, str) else r.get("id") for r in refs.get("rejects") or []]}
    if after_pick:
        b["after_pick"] = after_pick
    return b


def c_critic_prep(a):
    """critic/<run-id>/ for the motion-critic subagent (studio-plugin/agents/motion-critic.md): one contact sheet per
    side with the same moments and tile size, full-size frames named by time, moments.json, optional flattened
    previews and probe reports, and key.json, in an order drawn at random. Never composites over footage."""
    import secrets
    from PIL import Image, ImageDraw
    from tools.motion.runtime import clean_frames
    spec, p = load_spec(a.spec)
    root = p.parent / "critic"
    require_consent(spec, p, "critic-prep", [root / "r0" / "A.png"])
    run_id = a.run or next(f"r{n}" for n in range(1, 10000) if not (root / f"r{n}").exists())
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", run_id):
        raise Fail(f"run id {run_id!r}: letters, digits, dot, dash, underscore", 4)
    run = root / run_id
    if run.exists():
        raise Fail(f"{rel(run)} exists; every critic run gets its own folder", 2)
    head = dget(spec, "handles.head", 0) or 0
    matte = _matte(spec)
    frame_times = []
    sides, mech = [], {}
    if a.mode == "styleframes" and dget(spec, "styleframes.pick") and not getattr(a, "after_pick", None):
        # the pre-screen is for before Sid sees the board; after his pick it can't calibrate the critic against him
        # (the OpenClaw connector card, 2026-10-21: run r2 came after the pick and read it, so its lines leaked)
        raise Fail("this card already has the creator's pick: the styleframes pre-screen runs right after `mmg.py frames`, "
                   "before the board goes to him. To run one anyway, pass --after-pick \"<why>\"; its lines are "
                   "marked after_pick and left out of calibration", 2)
    if a.mode == "styleframes":
        moments = list(dget(spec, "styleframes.moments") or [])
        for v in dget(spec, "styleframes.variants") or []:
            stills = [resolve(s, p.parent) for s in v.get("stills") or []]
            if len(stills) != len(moments) or not all(s.is_file() for s in stills):
                raise Fail(f"{v.get('id')} has no still for every moment: run mmg.py frames first", 1)
            sides.append({"id": v["id"], "role": "variant", "kind": "variant", "stills": stills})
        if not 2 <= len(sides) <= 4:
            raise Fail("styleframes mode takes two to four variants with stills", 1)
    else:
        h = dget(spec, "lineage.content_hash")
        rend = [r_ for r_ in dget(spec, "outputs.renders") or [] if r_.get("content_hash") == h]
        if not rend:
            raise Fail("no render of the current build: mmg.py render, then mmg.py check (L0 to L4) before the critic", 1)
        cand = rend[-1]
        cvid = resolve(cand["path"], p.parent)
        for c in reversed(dget(spec, "outputs.checks") or []):  # the latest mmg.py check of this very build
            try:
                rep = json.loads(resolve(c["report"], p.parent).read_text())
            except (OSError, json.JSONDecodeError, KeyError):
                continue
            if rep.get("content_hash") == h:
                l23 = next((l_ for l_ in rep.get("layers") or [] if l_.get("layer") == "L2-L3"), {})
                mech = {"passed": mech_passed(rep.get("layers") or []),
                        "report": c["report"], "probe": resolve(l23["report"]) if l23.get("report") else None}
                break
        if not mech:
            say("critic-prep: this build has no mmg.py check yet; the critic comes after L0 to L4 pass")
        elif not mech["passed"]:
            say(f"critic-prep: the last check of this build failed ({mech['report']}); fix it before the critic")
        oid, okind, ovid = _comparator(spec, p, a, cand)
        for f in (cvid, ovid):
            if not f.is_file():
                raise Fail(f"{f} is missing", 1)
            if f.suffix.lower() not in (".mp4", ".mov", ".webm", ".m4v"):
                raise Fail(f"{f.name} is not a video: proof mode compares renders moment by moment", 1)
        try:
            candidate = clean_frames.scan(cvid, matte=matte)
            comparator = clean_frames.scan(ovid, matte=matte)
        except clean_frames.FramePickError as exc:
            raise Fail(str(exc)) from exc
        for requested in sheet_times(spec):
            at = candidate.pick(requested, others=(comparator,))
            if at is None:
                say(f"critic-prep: no shared clean frame near {requested:.3f} s, left out")
            elif not any(f"{old - head:.2f}" == f"{at - head:.2f}" for old in frame_times):
                frame_times.append(at)
        if not frame_times:
            raise Fail("no shared clean frames near the requested comparison moments")
        frame_times.sort()
        moments = [round(t - head, 3) for t in frame_times]
        sides = [{"id": f"{cand.get('variant')}@{h[:8]}", "role": "candidate", "kind": "candidate", "video": cvid,
                  "scan": candidate},
                 {"id": oid, "role": "comparator", "kind": okind, "video": ovid, "scan": comparator}]
        if sides[0]["id"] == sides[1]["id"]:
            raise Fail("the comparator is the candidate itself", 4)
    secrets.SystemRandom().shuffle(sides)
    letters = "ABCD"[:len(sides)]
    names = ["opening", "signature", "landing"] if a.mode == "styleframes" and len(moments) == 3 else []
    run.mkdir(parents=True)
    (run / "moments.json").write_text(json.dumps(
        [{"t": t, "name": names[i] if names else ("opening" if i == 0 else f"moment {i + 1}")} for i, t in enumerate(moments)]))
    key, cand_probe = {}, None
    for L, side in zip(letters, sides):
        d = run / L
        d.mkdir()
        frames = []
        for i, t in enumerate(moments):
            f = d / f"{t:.2f}.png"
            if "stills" in side:
                src = side["stills"][i]
            else:
                src = d / f".raw-{i}.png"
                try:
                    scan = side["scan"]
                    clean_frames.capture(side["video"], scan.times[scan.at(frame_times[i])], src)
                except clean_frames.FramePickError as exc:
                    raise Fail(str(exc)) from exc
            im = Image.open(src).convert("RGBA")
            Image.alpha_composite(Image.new("RGBA", im.size, matte + (255,)), im).convert("RGB").save(f)
            if src.name.startswith(".raw-"):
                src.unlink()
            frames.append((f, t))
        tw = 480
        tiles = []
        for f, t in frames:
            im = Image.open(f)
            im = im.resize((tw, round(tw * im.height / im.width)))
            tiles.append((im, t))
        th, cols = tiles[0][0].height, min(4, len(tiles))
        rows = (len(tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * (tw + 8) + 8, rows * (th + 34) + 8), (24, 24, 24))
        dr = ImageDraw.Draw(sheet)
        for i, (im, t) in enumerate(tiles):
            x, y = 8 + (i % cols) * (tw + 8), 8 + (i // cols) * (th + 34)
            sheet.paste(im, (x, y))
            dr.text((x, y + th + 8), f"{t:.2f} s", fill=(220, 220, 220))
        sheet.save(run / f"{L}.png")
        if "video" in side and not a.no_previews:
            c = spec["canvas"]
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"color=c=0x{''.join(f'{v:02x}' for v in matte)}:s={c['w']}x{c['h']}:r={c['fps']}",
                            "-i", str(side["video"]), "-filter_complex", "[0][1]overlay=shortest=1,format=yuv420p",
                            "-c:v", "libx264", "-crf", "20", "-an", str(run / f"{L}.mp4")], capture_output=True)
        if side["role"] == "candidate" and mech.get("probe") and mech["probe"].is_file():
            cand_probe = (L, mech["probe"])
        key[L] = {"id": side["id"], "role": side["role"], "kind": side["kind"]}
    # the probe report stays out of the blind folder when only one side has one: its presence, and the build path
    # inside it, told the judge which side was the candidate (b05 before/after run, 2026-10-21). It is sealed beside
    # key.json, paths stripped, for the judge to read after unblinding.
    if cand_probe:
        L_, src_ = cand_probe
        rep_ = json.loads(Path(src_).read_text())
        for k_ in ("project", "spec", "tokens"):
            rep_.pop(k_, None)
        (run / "sealed").mkdir(exist_ok=True)
        # a neutral name: probe-B.json told the judge which side was the candidate before it judged (atlas r3,
        # 2026-10-21); key.json says whose report it is
        (run / "sealed" / "probe.json").write_text(json.dumps(rep_, indent=1))
        key["probe"] = L_
    (run / "key.json").write_text(json.dumps(key, indent=1))
    (run / "spec.blind.json").write_text(json.dumps(blind_spec(spec, getattr(a, "after_pick", None)), indent=1,
                                                    ensure_ascii=False))
    over = dget(spec, "placement.sits_over") == "footage"
    return out({"ok": True, "spec": rel(p), "mode": a.mode, "run": rel(run), "sides": len(sides), "moments": moments,
                "options": sorted(s["id"] for s in sides),
                "mechanical_checks": ("n/a (styleframes)" if a.mode == "styleframes" else
                                      "not run" if not mech else "passed" if mech["passed"] else "failed"),
                "flattened_over": "#%02X%02X%02X" % matte + (" (the neutral matte, not its footage: footage needs the "
                                                               "shoot's agent_vision consent)" if over else ""),
                "next": f"run the motion-critic subagent with SPEC={rel(p)} MODE={a.mode} RUN={rel(run)}/ (key.json stays "
                        "sealed; do not tell it which side is which), then mmg.py check reads its line in critic.jsonl"})


# ---------------------------------------------------------------- graphics bank: log, find
DRY = []  # log --dry-run collects the bank commands here instead of running them


def bank_run(*args, dry: bool = False) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(BANK), *map(str, args)]
    if dry:
        DRY.append(" ".join(json.dumps(c) if " " in c else c for c in ["python3", rel(BANK), *map(str, args)]))
        return subprocess.CompletedProcess(cmd, 0, "(dry run) " + str(args[0]), "")
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)


def bank_events() -> list:
    hist = _bank_history_path()
    return [json.loads(l) for l in hist.read_text().splitlines() if l.strip()] if hist.is_file() else []


def bank_find(form, style, text, semantic) -> dict:
    args = ["find"] + ([text] if text else []) + (["--form", form] if form else []) + (["--style", style] if style else []) + ["--json"]
    if semantic:
        args.append("--semantic")
    r = bank_run(*args)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
    return json.loads(r.stdout[r.stdout.find("{"):])


def verified_state(spec, p) -> tuple:
    """(ok, why): mmg.py check passed on the current build (status verified or later, and a passing check report of this
    very content hash)."""
    h, st = dget(spec, "lineage.content_hash"), spec.get("status")
    if st not in ("verified", "sid_review", "approved"):
        return False, f"status {st}: mmg.py check has not passed on this build"
    for c in reversed(dget(spec, "outputs.checks") or []):
        try:
            rep = json.loads(resolve(c["report"], p.parent).read_text())
        except (OSError, json.JSONDecodeError, KeyError, TypeError):
            continue
        if h and rep.get("content_hash") == h:
            return (True, "") if rep.get("passed") else (False, f"the last check of this build failed ({c['report']})")
    return False, "no passing check report of the current build"


def pick_gate(spec, p, a, said: str) -> list:
    """Refuse a pick Sid could not have made from the board: status frames or later, the board and every picked row's
    stills on disk, and an agent pick only with the caller's recorded permission. Returns the variant ids."""
    if not said:
        allowed = dget(spec, "styleframes.agent_pick_allowed") or {}
        if not a.agent_reason:
            raise Fail("a pick needs the creator's exact words (--sid-said), or --agent-reason when the caller let the agent pick", 1)
        if not str(allowed.get("said") or "").strip():
            raise Fail("--agent-reason is refused: the card records no permission from the caller to pick for the creator "
                       "(mmg.py new ... --agent-may-pick \"<the caller's words>\"). Show the creator the board instead", 2)
    st = spec.get("status", "draft")
    if st not in STATUS or STATUS.index(st) < STATUS.index("frames") or st == "approved":
        raise Fail(f"status {st}: a pick comes after the creator has seen the board (mmg.py frames, status frames)"
                   + ("; an approved piece is never re-picked, make a new version" if st == "approved" else ""), 2)
    board = dget(spec, "styleframes.board")
    if not board or not resolve(board, p.parent).is_file():
        raise Fail(f"no board on disk ({board or 'styleframes.board is empty'}): run mmg.py frames or board first", 1)
    ids = [v["id"] for v in dget(spec, "styleframes.variants") or [] if isinstance(v, dict)]
    mix = [m for m in (a.mix or "").split(",") if m]
    for x in ([a.pick] if a.pick else []) + mix:
        if x not in ids:
            raise Fail(f"{x!r} is not a variant id ({ids})", 4)
        if not row_has_stills(spec, p.parent, x):
            raise Fail(f"{x!r} has no stills on the board: the creator can only pick a row that has been shown (mmg.py frames --only {x})", 1)
    return ids


def c_log(a):
    """Graphics bank events for one card, always through graphics_bank.py (the only writer of the bank): add the item
    once, a version for each new render of the current build, then Sid's pick, verdict, note or decision, an agent
    note, or a placement. Every gate runs before anything is written."""
    spec, p = load_spec(a.spec)
    video, item = project_of_spec(spec, p), a.item or spec["id"]
    dry, done = bool(a.dry_run), []
    nobank = bool(getattr(a, "no_bank", False))  # practice/benchmark cards: save the card, never touch the bank
    said = (a.sid_said or "").strip()
    unverified = (getattr(a, "unverified_reason", None) or "").strip()
    v = {"approve": "approved", "reject": "rejected"}.get(a.verdict, a.verdict) if a.verdict else None

    # gates first: a refused log writes nothing
    ids = pick_gate(spec, p, a, said) if (a.pick or a.mix) else []
    decision = parse_decision(a.decided, spec.get("request") or "") if (getattr(a, "decided", None) or "").strip() else None
    if v and not said:
        raise Fail("a verdict needs the creator's exact words (--sid-said); agent observations go in --note", 1)
    h = dget(spec, "lineage.content_hash")
    rend = [r_ for r_ in dget(spec, "outputs.renders") or [] if h and r_.get("content_hash") == h]
    if v in ("approved", "rejected") and not rend:
        raise Fail("nothing of the current build is rendered to judge; a styleframe choice is --pick", 1)
    if (v == "approved" or a.place) and not unverified:
        ok_, why = verified_state(spec, p)
        if not ok_:
            raise Fail(f"{'--verdict approved' if v == 'approved' else '--place'} needs a passing mmg.py check of this "
                       f"build ({why}), or --unverified-reason \"<why it goes ahead anyway>\"", 1)
    if a.place and (a.timeline is None or a.start is None):
        raise Fail("--place needs --timeline and --start", 4)
    if a.waive and not (a.run and a.option and (a.reason or "").strip()):
        raise Fail("--waive <veto code> needs --run <run id>, --option <the option id the veto names> and --reason "
                   "(a measured reason, e.g. \"probe measured 31 px between the labels\")", 4)
    last = resolve(rend[-1]["path"], p.parent) if rend else None
    evs = bank_events()
    last_sha = sha_file(last) if last is not None and last.is_file() else None
    new_version = last_sha is not None and not any(
        e.get("event") == "version" and e.get("video") == video and e.get("item") == item and e.get("sha256") == last_sha
        for e in evs)
    if new_version and (p.parent / "build/index.html").is_file():
        stale = stale_build(spec, p.parent / "build")
        if stale:
            raise Fail(f"log would attach build/index.html as the code of {rel(last)}, but {stale}", 1)

    def bank(*args):
        if nobank and not dry:
            done.append(f"bank {args[0]} skipped (--no-bank)")
            return
        r = bank_run(*args, dry=dry)
        if r.returncode:
            raise Fail(f"graphics_bank {args[0]} failed: {(r.stderr or r.stdout).strip()[-400:]}", 1)
        done.append(r.stdout.strip())

    if not any(e.get("event") == "item" and e.get("video") == video and e.get("item") == item for e in evs):
        bank("add", video, item, "--kind", "graphic",
             "--beat", dget(spec, "viewer_job.sentence") or spec["request"], "--source", rel(p.parent),
             "--tags", f"form:{spec['form']},style:{dget(spec, 'style.pack')},variant:{spec['variant']},"
                       f"placement:{dget(spec, 'placement.kind')}",
             "--form", spec["form"], "--style", dget(spec, "style.pack"), "--spec", rel(p),
             "--note", f"motion-spec.v1 card; request: {spec['request'][:200]}")
    if new_version:
        extra = ["--code", rel(p.parent / "build/index.html")] if (p.parent / "build/index.html").is_file() else []
        sheets = dget(spec, "outputs.sheets") or []
        if sheets and resolve(sheets[-1], p.parent).is_file():
            extra += ["--sheet", rel(resolve(sheets[-1], p.parent))]
        bank("version", video, item, "--render", rel(last), "--spec", rel(p), *extra,
             "--note", f"{rend[-1].get('variant')} {rend[-1].get('quality')} {rend[-1].get('content_hash', '')[:12]}")
    if a.pick or a.mix:
        mix = [m for m in (a.mix or "").split(",") if m]
        prev = dget(spec, "styleframes.pick") or {}
        spec["styleframes"]["pick"] = {"id": a.pick or None, "mix": mix, "by": "sid" if said else "agent",
                                       "reason": a.reason or a.agent_reason or "", "sid_said": said, "at": now()}
        # a different pick sends a built piece back to picked; Sid's words on the same pick keep the build's status
        changed = (prev.get("id"), prev.get("mix") or []) != (a.pick or None, mix)
        set_status(spec, "picked", force=changed and spec.get("status") in ("built", "verified", "sid_review"))
        if said:
            bank("feedback", video, item, "--verdict", "note", "--sid-said", said)
            line = {"event": "sid_pick", "at": now(), "spec": spec["id"], "pick": a.pick or None,
                    "over": [i for i in ids if i != a.pick and i not in mix], "sid_said": said}
            if mix:
                line["mix"] = mix
            if not dry:
                with open(p.parent / "critic.jsonl", "a") as f:
                    f.write(json.dumps(line, ensure_ascii=False) + "\n")
            done.append("critic.jsonl sid_pick" + (" (dry run)" if dry else ""))
    if decision:
        spec.setdefault("decisions", []).append(decision)
        done.append(f"decision on {decision['about']}: {decision['decided']}")
    if v == "note":
        bank("feedback", video, item, "--verdict", "note", "--sid-said", said, *(["--at-time", a.at_time] if a.at_time else []))
    elif v:
        n = sum(1 for e in bank_events() if e.get("event") == "version" and e.get("video") == video and e.get("item") == item)
        bank("verdict", video, item, "--verdict", v, "--sid-said", said, *(["--version", n] if n else []))
        spec["status"] = {"approved": "approved", "rejected": "rejected", "revise": "sid_review"}[v]
    if unverified and (v == "approved" or a.place):
        what = "approved" if v == "approved" else "placed"
        text = f"{what} before mmg.py check passed on build {(h or '')[:12]}: {unverified}"
        bank("note", video, item, "--text", text, "--source", rel(p))
        spec.setdefault("notes", []).append(f"{now()[:10]} {text}")
    if a.waive:
        line = {"event": "veto_waived", "at": now(), "spec": spec["id"], "run": a.run, "code": a.waive, "id": a.option,
                "reason": a.reason.strip()}
        if not dry:
            with open(p.parent / "critic.jsonl", "a") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
        done.append(f"critic.jsonl veto_waived {a.waive} on {a.option}" + (" (dry run)" if dry else ""))
    if a.note:
        bank("note", video, item, "--text", a.note, "--source", a.source or rel(p))
    if a.place:
        bank("place", video, item, "--timeline", a.timeline, "--start", a.start, *(["--dur", a.dur] if a.dur else []))
        set_status(spec, "sid_review")
    if dry:
        return out({"ok": True, "dry_run": True, "spec": rel(p), "bank_item": f"{video}/{item}", "would_run": DRY,
                    "status_after": spec["status"]})
    save_spec(p, spec)
    if not nobank:
        bank_run("catalog")
    return out({"ok": True, "spec": rel(p), "bank_item": f"{video}/{item}", "status": spec["status"], "done": done})


def c_find(a):
    if not (a.form or a.style or a.text):
        raise Fail("give --form, --style or a text", 4)
    try:
        bank = bank_find(a.form, a.style, a.text, a.semantic)
    except Exception as e:
        bank = {"error": str(e)}
    specs = []
    for f in sorted(_projects_dir().glob("*/assets/motion/*/spec.json")):
        try:
            s = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if (a.form and s.get("form") != a.form) or (a.style and dget(s, "style.pack") != a.style):
            continue
        if a.text and not all(w in json.dumps(s).lower() for w in a.text.lower().split()):
            continue
        specs.append({"spec": rel(f), "id": s.get("id"), "status": s.get("status"), "variant": s.get("variant"),
                      "pick": dget(s, "styleframes.pick.id"), "board": dget(s, "styleframes.board"),
                      "renders": [r_["path"] for r_ in dget(s, "outputs.renders") or []][-2:],
                      "sheets": (dget(s, "outputs.sheets") or [])[-1:]})
    order = {"approved": 0, "rejected": 2}
    specs.sort(key=lambda x: order.get(x["status"], 1))
    return out({"bank": bank, "specs": specs})


# ---------------------------------------------------------------- route, upgrade-check
def c_route(a):
    arg = a.request
    if arg.endswith(".json") and Path(arg).is_file():
        spec, p = load_spec(arg)
        decisions = [d for d in spec.get("decisions") or [] if isinstance(d, dict)]
        if a.decided:
            decisions.append(parse_decision(a.decided, spec.get("request", "")))
        r = route(spec.get("request", ""), caller=a.caller or spec.get("caller"), style=a.style or dget(spec, "style.pack"),
                  aspect=a.aspect or dget(spec, "canvas.aspect"), project=a.project or project_of_spec(spec, p),
                  decisions=decisions)
        r["spec"] = rel(p)
        if r["outcome"] == "form" and spec.get("form"):
            r["agrees"] = r["form"] == spec.get("form") and r["variant"] == spec.get("variant")
            if not r["agrees"]:
                r["note"] = f"the card says {spec.get('form')}/{spec.get('variant')}; the router reads {r['form']}/{r['variant']}"
    else:
        r = route(arg, caller=a.caller, style=a.style, aspect=a.aspect, project=a.project,
                  decisions=[parse_decision(a.decided, arg)] if a.decided else None)
    return out(r, 2 if r["outcome"] == "refuse" else 0)


def c_upgrade_check(a):
    from tools.motion.runtime.versions import HF_VERSION
    if not re.match(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?$", a.version or ""):
        raise Fail(f"{a.version!r} is not a HyperFrames version (e.g. 0.8.169)", 4)
    if not BENCHMARK.is_file():
        raise Fail(f"no benchmark runner at {rel(BENCHMARK)} yet; HF_VERSION stays {HF_VERSION} until it exists and passes", 3)
    # the candidate goes to the benchmark (MMG_HF_VERSION): a pass counts only when the report says it ran on that
    # very version (hf_version_tested), never on the pinned one
    env = dict(os.environ, MMG_HF_VERSION=a.version)
    r = subprocess.run([sys.executable, str(BENCHMARK), "--json"], cwd=ROOT, capture_output=True, text=True, env=env)
    try:
        rep = json.loads(r.stdout[r.stdout.find("{"):]) if "{" in r.stdout else {}
    except json.JSONDecodeError:
        rep = {}
    not_wired = rep.get("not_wired") or []
    renders = bool(rep) and "deterministic_pass" not in not_wired
    tested = rep.get("hf_version_tested")
    ok = r.returncode == 0 and renders and tested == a.version
    res = {"ok": ok, "current": HF_VERSION, "candidate": a.version, "benchmark": rel(BENCHMARK),
           "tested_version": tested, "routing": rep.get("routing"), "not_wired": not_wired, "stderr": r.stderr[-1000:]}
    if not renders:
        res["note"] = (f"the benchmark scores routing only today ({', '.join(not_wired) or 'no report'} not wired), so it "
                       f"cannot clear HyperFrames {a.version}; HF_VERSION stays {HF_VERSION}")
    elif tested != a.version:
        res["note"] = (f"the benchmark ran on {tested or 'an unreported version'}, not {a.version}; HF_VERSION stays "
                       f"{HF_VERSION}")
    res["next"] = ("change HF_VERSION in lib/motion/versions.py in one commit" if ok else
                   "wire the benchmark's build, check and render scores first (plan Phase 2)")
    return out(res, 0 if ok else 1)


# ---------------------------------------------------------------- self-test
def example_spec() -> dict:
    """The Joshua Tree opening map (Phase 0): Santa Monica to Joshua Tree, 144 miles by OSRM, vlog-family-v1-16x9."""
    from tools.motion.runtime.versions import HF_VERSION
    return {
        "schema": "motion-spec.v1", "id": "route-map-santa-monica-joshua-tree", "project": "VID-2026-10-parents-us-trip-vlog",
        "created": "2026-10-18", "caller": "edit-vlog",
        "request": "Animated route map from Santa Monica to Joshua Tree, classy, muted",
        "status": "spec_ok",
        "viewer_job": {"sentence": "We drove from the coast to the desert in one day", "emotion": "warmth"},
        "form": "route-map", "variant": "regional",
        "form_params": {
            "lane": "relief", "direction": "atlas", "tilt_deg": 0, "palette": "muted",
            "route": {"source": "osrm", "name": "santa-monica-joshua-tree",
                      "stops": [{"name": "Santa Monica", "lon": -118.4912, "lat": 34.0195,
                                 "source": "workspace/4-Resources/geo/places.json#santa-monica: USGS GNIS 1652792"},
                                {"name": "Joshua Tree", "lon": -116.3131, "lat": 34.1347,
                                 "source": "workspace/4-Resources/geo/places.json#joshua-tree: USGS GNIS 1652731"}]},
            "labels": [{"name": "Santa Monica", "lon": -118.4912, "lat": 34.0195, "dx": 0, "dy": 26, "ax": -50, "ay": 0},
                       {"name": "Joshua Tree", "lon": -116.3131, "lat": 34.1347, "dx": 0, "dy": -26, "ax": -50, "ay": -100}],
            "base": {"png": "workspace/4-Resources/geo/relief/relief-muted-4k-socal.png",
                     "meta": "workspace/4-Resources/geo/relief/relief-muted-4k-socal.json"},
            "title": "Santa Monica to Joshua Tree", "miles_line": "144 miles",
            "credit": "Route © OpenStreetMap contributors (OSRM) · Terrain: Mapzen/AWS Terrain Tiles · Natural Earth"},
        "placement": {"kind": "full-frame", "sits_over": "", "neighbours": ["cold open", "first desert shot"]},
        "canvas": {"aspect": "16:9", "w": 1920, "h": 1080, "fps": 30},
        "duration_s": 6.5, "handles": {"head": 0, "tail": 1.0},
        "style": {"pack": "vlog-family-v1-16x9", "pack_sha": "", "overrides": {}},
        "mood_words": ["classy", "muted"],
        "inputs": [
            {"id": "route", "role": "route", "kind": "geojson",
             "path": "workspace/4-Resources/geo/routes/santa-monica-joshua-tree-27b3f4e990.json",
             "source": "lib/motion/route.py driving_route, OSRM demo server (OpenStreetMap), via I-10 and CA-62",
             "rights": "ODbL, credit on screen", "verified": True},
            {"id": "total-miles", "role": "total-miles", "kind": "number", "value": 144, "unit": "mi",
             "source": "OSRM route distance, same call", "rights": "ODbL", "verified": True},
            {"id": "base", "role": "base", "kind": "image", "path": "workspace/4-Resources/geo/relief/relief-muted-4k-socal.png",
             "source": "edit-vlog/scripts/map_base.py, AWS Terrain Tiles and Natural Earth",
             "rights": "public domain; credit Terrain: Mapzen/AWS Terrain Tiles", "verified": True}],
        "copy": [{"role": "label", "text": "Santa Monica"}, {"role": "label", "text": "Joshua Tree"},
                 {"role": "title", "text": "Santa Monica to Joshua Tree"},
                 {"role": "sub", "text": "144 miles", "input": "total-miles"},
                 {"role": "credit", "text": "Route © OpenStreetMap contributors (OSRM) · Terrain: Mapzen/AWS Terrain Tiles · Natural Earth"}],
        "layers": [{"id": "base", "data_role": "base", "kind": "basemap", "depth_plane": 0},
                   {"id": "route", "data_role": "route", "kind": "svg-path", "depth_plane": 1},
                   {"id": "pins", "data_role": "pin", "kind": "block", "depth_plane": 2},
                   {"id": "labels", "data_role": "label", "kind": "text", "depth_plane": 3},
                   {"id": "title", "data_role": "title", "kind": "text", "depth_plane": 4}],
        "beats": [{"t": 0.35, "targets": ["route"], "action": "draw", "dur": 5.5, "ease": "power2.inOut"},
                  {"t": 0.5, "targets": ["title"], "action": "reveal", "dur": 0.8, "ease": "power2.out"},
                  {"t": 6.3, "targets": ["base"], "action": "drift", "dur": 1.2, "ease": "none"}],
        "camera": [{"t0": 0.2, "t1": 6.5, "from": {"on": "start", "zoom": 1.25}, "to": {"on": "whole-route"},
                    "ease": "sine.inOut", "continuous": True}],
        "sound": [],
        "build": {"renderer": "hyperframes", "blocks": ["tools/motion/runtime/forms/route_map.py"], "customize": ""},
        "export": {"format": "mov-4444-alpha", "quality": "looks"},
        "assertions": [{"id": "piece-tip-at-end", "kind": "reaches", "selector": "#tip", "bySec": "end-1.0", "target": "#p1",
                        "tolerancePx": 4, "level": "L3", "severity": "error", "why": "the tip lands on the Joshua Tree pin"}],
        "references": {"approved": [{"id": "VID-2026-10-parents-us-trip-vlog/opening-route-map",
                                     "sid_said": "Yeah, I love this. This is much better. Thank you so much. Please proceed."}],
                       "rejects": ["vibrant relief: \"looks so cheap\"", "N007: \"not a red line ... remove that white shading\""],
                       "swipes": []},
        "styleframes": {"moments": [0.4, 3.3, 6.2],
                        "variants": [{"id": "sf-atlas", "letter": "A", "name": "Paper atlas, ink route", "params": {"direction": "atlas"}},
                                     {"id": "sf-topo", "letter": "B", "name": "Quiet topo, slate route", "params": {"direction": "topo"}},
                                     {"id": "sf-dusk", "letter": "C", "name": "Low-key dusk, ivory route", "params": {"direction": "dusk"}}],
                        "board": None, "pick": None},
        "knobs": [{"name": "direction", "path": "form_params.direction", "value": "atlas", "values": ["atlas", "topo", "dusk"]},
                  {"name": "tilt", "path": "form_params.tilt_deg", "value": 0, "range": [0, 34]}],
        "budget": {"tier": "lean", "agents_est": 2, "paid": []},
        "lineage": {"parent": None, "version": 1, "recipe_version": "route-map-v1", "hf_version": HF_VERSION, "content_hash": None},
    }


def self_test_text_audit(ok) -> None:
    """The on-screen text gate (2026-11-14) and the exemplar comparator rule for story graphics."""
    import types
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "build"
        d.mkdir()
        (d / "index.html").write_text(
            '<html><head><title>TODO head</title><script>// TODO not shown</script></head><body>'
            '<div class="piece demo" data-layout-allow-occlusion data-layout-allow-overlap><div class="demo-tag" '
            'data-layout-allow-overflow>STAND-IN: DEMO SCREEN TO RECORD</div></div><div data-role="label">TOOL CALL</div>'
            '<img src="assets/placeholder-ui.png" alt=""></body></html>')
        s = {"id": "x", "duration_s": 6, "copy": [], "form_params": {}}
        r = text_audit(s, d)
        codes = {p_["code"] for p_ in r["problems"]}
        ok("text audit: a STAND-IN card fails despite data-layout-allow-*, and so does a placeholder image",
           "placeholder_visible" in codes and next(p_ for p_ in r["problems"] if p_["code"] == "placeholder_visible")["count"] == 2,
           json.dumps(r)[:300])
        ok("text audit: words on screen with an empty copy[] fail", "copy_empty" in codes, json.dumps(r)[:200])
        ok("text audit: script and head text are not on screen", not any("not shown" in f_ or "head" in f_
           for p_ in r["problems"] for f_ in p_.get("found", [])), json.dumps(r)[:200])
        (d / "index.html").write_text('<html><body><div data-role="label">TOOL CALL</div>'
                                      '<p>a todo list app, standing in line</p></body></html>')
        s = {"id": "x", "duration_s": 6, "copy": [{"role": "label", "text": "TOOL CALL"}], "form_params": {}}
        ok("text audit: clean copy with ordinary words passes", text_audit(s, d)["passed"], json.dumps(text_audit(s, d))[:200])
        s["form_params"] = {"world": {"nodes": [{"id": "n1", "label": "Lorem ipsum"}]}}
        ok("text audit: a canvas label in form_params is scanned", not text_audit(s, d)["passed"])
        s = {"id": "x", "duration_s": 40, "copy": [{"role": "label", "text": "TOOL CALL"}], "beats": []}
        ok("text audit: a graphic over 15 s with no beats[] fails",
           [p_["code"] for p_ in text_audit(s, d)["problems"]] == ["no_beat_list"])
        red = ROOT / "tools/testing/corrections/fixtures/red-word-cards-part2-v02.html"
        if red.is_file():
            shutil.copy(red, d / "index.html")
            s = {"id": "x", "duration_s": 6, "style": {"pack": "documentary-v0-9x16"},
                 "copy": [{"role": "label", "text": t} for t in ("AI", "WORLD WAR", "ASTEROID", "COLLAPSE")]}
            ok("text audit: the rejected Part 2 red word cards fail (word_card)",
               "word_card" in {p_["code"] for p_ in text_audit(s, d)["problems"]})
            s["style"] = {"pack": "editorial-v1-9x16"}
            ok("text audit: word_card is only for collage and documentary packs",
               "word_card" not in {p_["code"] for p_ in text_audit(s, d)["problems"]})
        else:
            ok("text audit: private red-word-cards fixture absent (skipped)", True)
        ok("route: a three-beat explanation is a story request whatever the look",
           bool(story_request("Explain how an agent works across three beats, in the paper-collage look")))
        ok("route: a single system diagram is not a story request",
           not story_request("A system diagram of the context window filling up"))
        cand = {"content_hash": "1" * 64}
        prev = {"path": "renders/p.mp4", "variant": "sf-a", "content_hash": "2" * 64}
        a_ = types.SimpleNamespace(against=None, against_id=None, against_kind=None)
        long_ = {"id": "x", "duration_s": 40, "outputs": {"renders": [prev]}}
        try:
            _comparator(long_, Path(tmp) / "spec.json", a_, cand)
            refused = False
        except Fail:
            refused = True
        ok("critic-prep: a 40 s graphic is not judged only against its previous version", refused)
        short_ = {"id": "x", "duration_s": 6, "outputs": {"renders": [prev]}}
        ok("critic-prep: a 6 s graphic may still use its previous version",
           _comparator(short_, Path(tmp) / "spec.json", a_, cand)[1] == "previous-version")


def self_test_gates(ok) -> None:
    """The review-fix gates (2026-10-18): pick refusal, stale critic judgement, build hash mismatch, frames that never
    touch build/, and the smaller gates around them. Nothing here renders, opens Chrome or writes the real banks."""
    import contextlib
    import io
    import types

    def run_main(argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = main(argv)
        txt = buf.getvalue()
        try:
            res = json.loads(txt[txt.find("{"):]) if "{" in txt else {}
        except json.JSONDecodeError:
            res = {}
        return code, res

    def fresh(tmp, mut=None):
        folder = Path(tmp) / f"route-map-santa-monica-joshua-tree-{len(list(Path(tmp).iterdir()))}"
        folder.mkdir()
        s = example_spec()
        if mut:
            mut(s, folder)
        sp_ = folder / "spec.json"
        save_spec(sp_, s)
        return s, sp_, folder

    def png(f: Path, colour=(90, 90, 90)):
        from PIL import Image
        f.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (64, 36), colour).save(f)
        return f

    def with_stills(s, folder, ids=None, board=True):
        for i, v in enumerate(s["styleframes"]["variants"]):
            if ids is None or v["id"] in ids:
                v["stills"] = [str(png(folder / "frames" / v["id"] / f"t{t:06.2f}.png", (30 * i, 60, 90)).relative_to(folder))
                               for t in s["styleframes"]["moments"]]
        if board:
            (folder / "frames").mkdir(exist_ok=True)
            (folder / "frames" / "board.html").write_text("<html></html>")
            s["styleframes"]["board"] = "frames/board.html"

    have_pil = importlib.util.find_spec("PIL") is not None
    with tempfile.TemporaryDirectory() as tmp:
        # 1. Sid's pick can be skipped: refused before the board, without stills, or as an unpermitted agent pick
        s, sp_, folder = fresh(tmp)
        code, _ = run_main(["log", str(sp_), "--pick", "sf-dusk", "--sid-said", "C", "--dry-run"])
        ok("pick: refused before status frames (exit 2)", code == 2, str(code))
        if have_pil:
            def frames_no_board(s, folder):
                s["status"] = "frames"
                with_stills(s, folder, board=False)
            s, sp_, folder = fresh(tmp, frames_no_board)
            code, _ = run_main(["log", str(sp_), "--pick", "sf-dusk", "--sid-said", "C", "--dry-run"])
            ok("pick: refused without the board on disk", code == 1, str(code))

            def frames_no_dusk(s, folder):
                s["status"] = "frames"
                with_stills(s, folder, ids={"sf-atlas", "sf-topo"})
            s, sp_, folder = fresh(tmp, frames_no_dusk)
            code, _ = run_main(["log", str(sp_), "--pick", "sf-dusk", "--sid-said", "C", "--dry-run"])
            ok("pick: refused for a row with no stills", code == 1, str(code))

            def frames_all(s, folder):
                s["status"] = "frames"
                with_stills(s, folder)
            s, sp_, folder = fresh(tmp, frames_all)
            code, _ = run_main(["log", str(sp_), "--pick", "sf-dusk", "--agent-reason", "creator is away", "--dry-run"])
            ok("pick: an agent pick without the caller's permission is refused", code == 2, str(code))
            s["styleframes"]["agent_pick_allowed"] = {"by": "edit-vlog", "said": "pick for me, I'm away", "at": "x"}
            save_spec(sp_, s)
            code, _ = run_main(["log", str(sp_), "--pick", "sf-dusk", "--agent-reason", "creator is away", "--dry-run"])
            ok("pick: an agent pick with the caller's recorded permission passes", code == 0, str(code))
            code, _ = run_main(["log", str(sp_), "--pick", "sf-dusk", "--sid-said", "C, the dusk one", "--dry-run"])
            ok("pick: creator's pick from a full board passes", code == 0, str(code))

        def picked_no_stills(s, folder):
            s["status"] = "picked"
            s["styleframes"]["pick"] = {"id": "sf-dusk", "mix": [], "by": "sid", "reason": "", "sid_said": "C"}
        s, sp_, folder = fresh(tmp, picked_no_stills)
        try:
            picked_variant(s, types.SimpleNamespace(spec=str(sp_), variant=None))
            got = None
        except Fail as e:
            got = e.code
        ok("build: picked_variant refuses a row with no stills", got == 1, str(got))

        # 2. L5 accepts only a judgement of this build
        s, sp_, folder = fresh(tmp)
        h_new, h_old = "b" * 64, "a" * 64
        s["lineage"]["content_hash"] = h_new
        save_spec(sp_, s)

        def judgement(cid, veto=()):
            return {"event": "judgement", "mode": "proof", "spec": s["id"], "at": "2026-10-18T12:00:00",
                    "options": {"A": {"id": cid, "role": "candidate"}, "B": {"id": "sf-dusk@cccccccc", "role": "comparator"}},
                    "veto": [dict(v, side="A") for v in veto], "preference_id": cid}
        real_cal = globals()["CALIBRATION"]
        trusted = lambda: {"critic_version": 3, "picks": 24, "agreement": 0.71, "status": "trusted", "blocks": True}  # noqa: E731
        calibrating = lambda: {"critic_version": 3, "picks": 7, "agreement": 0.57, "status": "calibrating", "blocks": False}  # noqa: E731
        try:
            globals()["CALIBRATION"] = trusted
            with open(folder / "critic.jsonl", "w") as f:
                f.write(json.dumps(judgement(f"sf-dusk@{h_old[:8]}")) + "\n")
            st = critic_status(s, sp_)
            ok("critic: a judgement of an older build does not count", st["passed"] is None, json.dumps(st)[:200])
            with open(folder / "critic.jsonl", "a") as f:
                j_ = judgement(f"sf-dusk@{h_new[:8]}", [{"code": "text_collision", "id": f"sf-dusk@{h_new[:8]}"}])
                j_["options"]["probe"] = "A"   # real lines carry a stray string option (why-they-left-openai)
                f.write(json.dumps(j_) + "\n")
            st = critic_status(s, sp_)
            ok("critic: a veto on this build blocks when the critic is trusted",
               st["passed"] is False and len(st["vetoes"]) == 1, json.dumps(st)[:200])
            code, _ = run_main(["check", str(sp_), "--skip-critic", "first route-map in vlog-family-v1-16x9"])
            ok("check: --skip-critic is refused while a trusted critic's veto is open", code == 2, str(code))
            globals()["CALIBRATION"] = calibrating
            st = critic_status(s, sp_)
            ok("critic: a veto is advice while the critic is calibrating (L5 passes, advisory_vetoes listed)",
               st["passed"] is True and not st["vetoes"] and len(st.get("advisory_vetoes") or []) == 1
               and "calibrating" in st.get("note", "") and "7" in st.get("note", ""), json.dumps(st)[:300])
            code, _ = run_main(["check", str(sp_), "--skip-critic", "first route-map in vlog-family-v1-16x9"])
            ok("check: --skip-critic is not refused for an advisory veto", code != 2, str(code))
            globals()["CALIBRATION"] = trusted
            with open(folder / "critic.jsonl", "a") as f:
                f.write(json.dumps({"event": "veto_waived", "spec": s["id"], "run": "r1", "code": "text_collision",
                                    "id": f"sf-dusk@{h_new[:8]}", "reason": "probe measured 31 px"}) + "\n")
            ok("critic: a measured waiver clears the veto", critic_status(s, sp_)["passed"] is True)
        finally:
            globals()["CALIBRATION"] = real_cal

        # 2b. the calibration count: malformed lines skipped, the critic eval set counted, thresholds
        from tools.motion import critic_calibration as cc
        root = Path(tmp) / "cal-root"
        proj = root / "workspace/1-Projects/VID-x/assets/motion/card-a"
        proj.mkdir(parents=True)

        def jline(spec_id, i, pref, extra=None):
            o = {"A": {"id": f"a{i}", "role": "variant"}, "B": {"id": f"b{i}", "role": "variant"}}
            o.update(extra or {})
            return {"event": "judgement", "critic_version": cc.CRITIC_VERSION, "at": f"2026-11-01T00:00:{i:02d}",
                    "spec": spec_id, "options": o, "preference": "A", "preference_id": pref}

        def pline(spec_id, i):
            return {"event": "sid_pick", "at": f"2026-11-02T00:00:{i:02d}", "spec": spec_id, "pick": f"a{i}", "over": [f"b{i}"]}
        rows = ["not json", json.dumps(["a list"]), json.dumps({"event": "judgement", "options": {"A": "plain-id", "B": "x"}}),
                json.dumps(jline("card-a", 0, "a0", {"probe": "B"})), json.dumps(pline("card-a", 0))]
        (proj / "critic.jsonl").write_text("\n".join(rows) + "\n")
        st = cc.status(root)
        ok("calibration: malformed lines are skipped, a stray string option is ignored, one pair scores",
           st["picks"] == 1 and st["status"] == "calibrating" and st["blocks"] is False, json.dumps(st))
        ev = root / cc.EVAL_DIR / "pair-set-1"
        ev.mkdir(parents=True)
        ev_rows = [json.dumps(jline("eval-1", i, f"a{i}" if i < 16 else f"b{i}")) for i in range(1, 22)]
        ev_rows += [json.dumps(pline("eval-1", i)) for i in range(1, 22)]
        (ev / "critic.jsonl").write_text("\n".join(ev_rows) + "\n")
        st = cc.status(root)
        ok("calibration: the critic eval set counts; 22 pairs at 0.73 is trusted and blocks",
           st["picks"] == 22 and st["status"] == "trusted" and st["blocks"] is True, json.dumps(st))
        ev_rows = [json.dumps(jline("eval-1", i, f"b{i}")) for i in range(1, 22)] + ev_rows[21:]
        (ev / "critic.jsonl").write_text("\n".join(ev_rows) + "\n")
        st = cc.status(root)
        ok("calibration: 20+ pairs below 0.65 is advisory and does not block",
           st["status"] == "advisory" and st["blocks"] is False, json.dumps(st))

        # 3. build/ that is not the build in lineage.content_hash fails L1 (no Chrome) and blocks log --code
        s, sp_, folder = fresh(tmp)
        (folder / "build").mkdir()
        (folder / "build" / "index.html").write_text("<html>rewritten by an older frames run</html>")
        (folder / "build" / "AGENTS.md").write_text("lib/motion build")
        s["lineage"]["content_hash"] = "0" * 64
        render_f = folder / "renders" / "x.mp4"
        render_f.parent.mkdir()
        render_f.write_bytes(b"not a real render " + os.urandom(8))
        s.setdefault("outputs", {})["renders"] = [{"path": "renders/x.mp4", "variant": "sf-dusk", "quality": "draft",
                                                    "format": "mp4", "content_hash": "0" * 64}]
        save_spec(sp_, s)
        ok("check: stale_build names a build/ that differs from lineage.content_hash",
           "is not the build in lineage.content_hash" in stale_build(s, folder / "build"))
        real_pt = globals()["PHONE_TEXT_RUN"]
        globals()["PHONE_TEXT_RUN"] = lambda *a_: {"passed": False, "report": "checks/phone-text-x.json", "strings": 2,
                                                   "failed": [{"text": "Joshua Tree", "why": "held 0.4 s, needs 1.2 s"}]}
        try:
            code, rep = run_main(["check", str(sp_), "--keep-going"])
        finally:
            globals()["PHONE_TEXT_RUN"] = real_pt
        l1 = next((l for l in rep.get("layers") or [] if l.get("layer") == "L1" and l.get("name") != "on-screen text audit"), {})
        ok("check: L1 fails on a stale build/ without running HyperFrames", code == 1 and l1.get("passed") is False
           and "lineage.content_hash" in json.dumps(l1.get("problems")), json.dumps(l1)[:200])
        pt = next((l for l in rep.get("layers") or [] if l.get("name") == "phone text"), {})
        ok("check: a phone-text failure is reported, never blocks (report_only, failures listed, named in next)",
           pt.get("passed") is True and pt.get("report_only") is True and pt.get("text_passed") is False
           and pt.get("failed") and "Joshua Tree" in rep.get("next", "")
           and mech_passed([dict(pt), {"layer": "L4", "name": "render", "passed": True}]), json.dumps(pt)[:300])
        DRY.clear()
        code, _ = run_main(["log", str(sp_), "--note", "x", "--source", "self-test", "--dry-run"])
        ok("log: refuses to attach a stale build/ as the code of a render", code == 1, str(code))

        # 16. log versions the current build's render, not the last render added
        shutil.rmtree(folder / "build")
        old_f = folder / "renders" / "old.mp4"
        old_f.write_bytes(b"older build " + os.urandom(8))
        s["outputs"]["renders"].append({"path": "renders/old.mp4", "variant": "sf-atlas", "quality": "draft",
                                        "format": "mp4", "content_hash": "9" * 64})
        save_spec(sp_, s)
        DRY.clear()
        code, res = run_main(["log", str(sp_), "--note", "x", "--source", "self-test", "--dry-run"])
        would = " ".join(res.get("would_run") or [])
        ok("log: versions the render of the current content hash", code == 0 and "renders/x.mp4" in would
           and "renders/old.mp4" not in would, would[:200])

        # 12. --place and --verdict approved need a passing check, or a stated reason
        DRY.clear()
        code, _ = run_main(["log", str(sp_), "--place", "--timeline", "VLOG v10", "--start", "0", "--dry-run"])
        ok("log: --place is refused before a passing check", code == 1, str(code))
        DRY.clear()
        code, _ = run_main(["log", str(sp_), "--verdict", "approved", "--sid-said", "love it", "--dry-run"])
        ok("log: --verdict approved is refused before a passing check", code == 1, str(code))
        DRY.clear()
        code, res = run_main(["log", str(sp_), "--place", "--timeline", "VLOG v10", "--start", "0", "--dry-run",
                              "--unverified-reason", "creator asked to see it in the cut before the critic run"])
        ok("log: --unverified-reason lets --place go ahead and records a note", code == 0
           and any(" note " in w and "before mmg.py check passed" in w for w in res.get("would_run") or []),
           json.dumps(res.get("would_run"))[:200])

        # 4, 2, 20. frames: each row in frames/<id>/build (build/ untouched), a probe per row, identical rows refused
        route_f, base_f = ROOT / example_spec()["inputs"][0]["path"], ROOT / example_spec()["form_params"]["base"]["png"]
        if have_pil and route_f.is_file() and base_f.is_file():
            from tools.motion.runtime import render as render_mod
            real_stills, real_probe = render_mod.stills, globals()["PROBE_RUN"]
            colours = {"sf-atlas": (200, 190, 170), "sf-topo": (150, 160, 150), "sf-dusk": (40, 35, 30)}

            def fake_stills(d, out_dir, times, same=False):
                vid = Path(d).parent.name
                return [png(Path(out_dir) / f"t{t:06.2f}.png", (1, 2, 3) if same else colours.get(vid, (9, 9, 9)))
                        for t in times]

            def fake_probe(d, spec, outp):
                outp.parent.mkdir(parents=True, exist_ok=True)
                flags = [{"check": "text-over-line", "at": 3.3, "severity": "block", "detail": "fixture flag"}] \
                    if Path(d).parent.name == "sf-dusk" else []
                outp.write_text(json.dumps({"flags": flags}))
                return {"report": outp, "blocks": flags, "ok": not flags, "error": ""}
            try:
                render_mod.stills, globals()["PROBE_RUN"] = fake_stills, fake_probe
                s, sp_, folder = fresh(tmp)
                (folder / "build").mkdir()
                (folder / "build" / "keep.txt").write_text("the picked build")
                code, res = run_main(["frames", str(sp_)])
                s2 = json.loads(sp_.read_text())
                ok("frames: rows build in frames/<id>/build and never touch build/", code == 0
                   and (folder / "build" / "keep.txt").is_file() and not (folder / "build" / "index.html").exists()
                   and all((folder / "frames" / v / "build" / "index.html").is_file() for v in colours),
                   json.dumps(res)[:300])
                dusk = next(v for v in s2["styleframes"]["variants"] if v["id"] == "sf-dusk")
                ok("frames: each row is probed and blocking flags reach the row and the board",
                   s2["status"] == "frames" and dusk.get("probe", {}).get("blocks") and "Probe, 1 blocking" in
                   (folder / "frames" / "board.src.html").read_text(), json.dumps(dusk.get("probe"))[:200])
                render_mod.stills = lambda d, o, t: fake_stills(d, o, t, same=True)
                s, sp_, folder = fresh(tmp)
                code, res = run_main(["frames", str(sp_)])
                ok("frames: rows with identical stills are refused", code == 1 and res.get("identical"), json.dumps(res)[:200])
            finally:
                render_mod.stills, globals()["PROBE_RUN"] = real_stills, real_probe

            # 16. build keeps the status of the same build and resets it for a new one
            def picked_all(s, folder):
                with_stills(s, folder)
                s["status"] = "picked"
                s["styleframes"]["pick"] = {"id": "sf-dusk", "mix": [], "by": "sid", "reason": "", "sid_said": "C"}
            s, sp_, folder = fresh(tmp, picked_all)
            code, res = run_main(["build", str(sp_), "--no-render"])
            s2 = json.loads(sp_.read_text())
            s2["status"] = "verified"
            save_spec(sp_, s2)
            code2, res2 = run_main(["build", str(sp_), "--no-render"])
            ok("build: the same content hash keeps status verified", code == 0 and code2 == 0 and res2.get("status") == "verified"
               and res2.get("changed") is False, json.dumps(res2)[:200])
            s2 = json.loads(sp_.read_text())
            s2.update(status="approved")
            s2["lineage"]["content_hash"] = "1" * 64
            save_spec(sp_, s2)
            code3, res3 = run_main(["build", str(sp_), "--no-render", "--force"])
            ok("build: --force on an approved piece with a new build sets built", code3 == 0 and res3.get("status") == "built",
               json.dumps(res3)[:200])
        else:
            ok("frames and build gates (skipped: Pillow, the route cache or the relief base missing)", True)

        # 20. a param or override no builder reads exits 3
        s, sp_, folder = fresh(tmp, lambda s, f: s["form_params"].update(label_px=60))
        try:
            make_project(s, sp_, "sf-dusk", folder / "frames" / "sf-dusk" / "build")
            got = None
        except Fail as e:
            got = e.code
        ok("build: an unwired knob (label_px) exits 3", got == 3, str(got))
        s, sp_, folder = fresh(tmp, lambda s, f: s["style"]["overrides"].update({"graphics.type.map_label_px": 56}))
        try:
            make_project(s, sp_, "sf-dusk", folder / "frames" / "sf-dusk" / "build")
            got = None
        except Fail as e:
            got = e.code
        ok("build: a style override no builder reads exits 3", got == 3, str(got))

        # 14. a base map recorded for another road is refused
        s, sp_, folder = fresh(tmp)
        try:
            relief_base(s, s["form_params"], {"coords": [[-74.0, 40.7], [-73.9, 40.8]]}, {"spec_dir": folder, "dirty": False})
            got = None
        except Fail as e:
            got = e.code
        ok("build: a base map that does not cover the route is refused", got == 1, str(got))

        # 19. frames of a shoot need its agent_vision consent (requires Wave 2 footage_bank.py)
        if not FOOTAGE_BANK.is_file():
            ok("consent: Wave 2 footage_bank.py absent (skipped)", True)
        else:
            fb = Path(tmp) / "footage-bank"
            fb.mkdir()
            (fb / "history.jsonl").write_text(json.dumps({"at": "2026-10-18T00:00:00Z", "event": "consent_set", "scope":
                                                          "fixture-shoot", "class": "agent_vision", "granted": True,
                                                          "sid_said": "fixture"}) + "\n")
            old_env = os.environ.get("FOOTAGE_BANK")
            os.environ["FOOTAGE_BANK"] = str(fb)
            _CONSENT.clear()
            try:
                def shoot_still(s, folder, shoot="other-shoot"):
                    s["inputs"].append({"id": "still", "role": "still", "kind": "image", "path": "still.png", "shoot": shoot,
                                        "source": "footage bank", "rights": "own footage", "verified": True})
                s, sp_, folder = fresh(tmp, shoot_still)
                try:
                    require_consent(s, sp_, "frames")
                    got = None
                except Fail as e:
                    got = e.code
                ok("consent: frames of a shoot without agent_vision consent are refused", got == 2, str(got))
                s, sp_, folder = fresh(tmp, lambda s, f: shoot_still(s, f, "fixture-shoot"))
                ok("consent: a shoot with recorded consent passes", len(require_consent(s, sp_, "frames")) == 1)
                code, _ = run_main(["critic-prep", str(fresh(tmp, shoot_still)[1]), "--mode", "styleframes"])
                ok("consent: critic-prep refuses frames of a shoot without consent", code == 2, str(code))
                edit_png = ROOT / "workspace/1-Projects/VID-2026-10-parents-us-trip-vlog/edit/v10/frame.png"
                s = example_spec()
                s["inputs"].append({"id": "f", "role": "still", "kind": "image", "path": str(edit_png), "source": "edit",
                                    "verified": True})
                found = shoot_inputs(s, sp_)
                ok("consent: an image under a project's edit/ is a footage frame of that project's shoot",
                   found and found[0][2] == (manifest_shoot("VID-2026-10-parents-us-trip-vlog") or found[0][2]) and found[0][2],
                   json.dumps(found))
            finally:
                _CONSENT.clear()
                if old_env is None:
                    os.environ.pop("FOOTAGE_BANK", None)
                else:
                    os.environ["FOOTAGE_BANK"] = old_env

        # 21. upgrade-check passes the version through and counts only a run on that version
        fake = Path(tmp) / "bench.py"
        fake.write_text("import json, os\nprint(json.dumps({'routing': '1/1', 'not_wired': [], "
                        "'hf_version_tested': os.environ.get('MMG_HF_VERSION')}))\n")
        lazy = Path(tmp) / "bench_lazy.py"
        lazy.write_text("import json\nprint(json.dumps({'routing': '1/1', 'not_wired': []}))\n")
        real_bench = globals()["BENCHMARK"]
        try:
            globals()["BENCHMARK"] = fake
            code, res = run_main(["upgrade-check", "0.8.169"])
            ok("upgrade-check: the candidate version reaches the benchmark", code == 0 and res.get("tested_version") == "0.8.169",
               json.dumps(res)[:200])
            globals()["BENCHMARK"] = lazy
            code, _ = run_main(["upgrade-check", "0.8.169"])
            ok("upgrade-check: a benchmark that did not run on the version cannot pass", code == 1, str(code))
            code, _ = run_main(["upgrade-check", "latest"])
            ok("upgrade-check: a version that is not a version is refused", code == 4, str(code))
        finally:
            globals()["BENCHMARK"] = real_bench

    # L0 gates
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "route-map-santa-monica-joshua-tree"
        folder.mkdir()
        p = folder / "spec.json"

        def codes(mut):
            s = example_spec()
            mut(s)
            save_spec(p, s)
            return {e["code"] for e in validate_spec(s, p)["errors"]}
        ok("validate: a stop without a source fails", "stop_unsourced" in codes(
            lambda s: s["form_params"]["route"]["stops"][0].pop("source")))
        ok("validate: a quote concept placed as an overlay fails", "quote_overlay" in codes(lambda s: (
            s.update(form="title-card", variant="quote", form_params={"title": "3,000 miles later!", "quote_concept": "counter",
                                                                      "attribution": "my dad", "numeral_value": 3000}),
            s["placement"].update(kind="overlay", sits_over="footage"))))
        ok("validate: a new look with one row fails", "few_variants" in codes(
            lambda s: s["styleframes"].update(variants=s["styleframes"]["variants"][:1])))
    # 13. lint
    ok("lint: back, elastic and bounce eases fail", any("banned ease" in x for x in det_lint('tl.to(a, {x: 1, ease: "back.out(1.7)"})')))
    ok("lint: the pack's banned eases fail", any("banned ease" in x for x in det_lint('tl.to(a, {ease: "steps(4)"})', ["steps"])))
    ok("lint: a relative tween value fails", any("relative" in x for x in det_lint('tl.to(P, { z: "+=0.02" }, 3)')))
    ok("lint: background, power3 and a relative position argument pass",
       det_lint('#base { background: #fff } tl.to(a, { y: 0, ease: "power3.out" }, "+=0.5")') == [],
       str(det_lint('#base { background: #fff } tl.to(a, { y: 0, ease: "power3.out" }, "+=0.5")')))
    ok("lint: an infinite repeat fails only in a loop", not det_lint('tl.to(a, {x: 1, repeat: -1})') and
       any("infinite repeat" in x for x in det_lint('tl.to(a, {x: 1, repeat: -1})', loop=True)))
    # 5b. loops (Sid 2026-10-22): L0 rules and the repair-pass counter

    def loop_codes(sp_):
        got = []
        check_loop(sp_, lambda c, at, m: got.append(c), lambda c, at, m: got.append("w:" + c))
        return got
    good_loop = {"form": "title-card", "duration_s": 4.0, "canvas": {"fps": 30}, "handles": {"head": 0, "tail": 0},
                 "loop": {"length_s": 4.0, "kind": "ambient", "periods_s": [2.0, 1.0, 4.0], "feeds": ["x"],
                          "gif": {"fps": 15}}}
    ok("loop: a 4 s ambient title card with 2/1/4 s periods passes", loop_codes(good_loop) == [], str(loop_codes(good_loop)))
    bad_loop = {**good_loop, "form": "route-map", "duration_s": 4.5, "handles": {"tail": 1.0},
                "loop": {"length_s": 4.0, "periods_s": [1.3], "kind": "cycle"}, "export": {"motionBlur": {"subframes": 2}}}
    want = {"loop_length_mismatch", "loop_handles", "loop_period_not_divisor", "loop_motion_blur", "loop_form",
            "w:loop_cycle_poster"}
    ok("loop: length, handles, a 1.3 s period, motion blur and a one-way form fail", set(loop_codes(bad_loop)) == want,
       str(loop_codes(bad_loop)))
    ok("loop: 4.01 s at 30 fps is not whole frames",
       "loop_frames_not_integer" in loop_codes({**good_loop, "duration_s": 4.01, "loop": {"length_s": 4.01}}))
    hist = [{"passed": False, "failed_layer": "L2-L3", "content_hash": "h1"},
            {"passed": False, "failed_layer": "L2-L3", "content_hash": "h2"}]
    ok("repair: a third failure of the same layer after two repairs escalates", "stop repairing" in escalation(hist, "L2-L3", "h3"))
    ok("repair: one repair does not escalate yet", escalation(hist[1:], "L2-L3", "h3") == "")
    ok("repair: re-checking the same build is not a repair", escalation(hist, "L2-L3", "h2") == "")
    ok("repair: a different failing layer starts a new count", escalation(hist, "L4", "h3") == "")
    ok("repair: a pass never escalates", escalation(hist, None, "h3") == "")
    # 6. places
    if _places_path().is_file():
        st = place_stops("Santa Monica, Joshua Tree")
        ex = example_spec()["form_params"]["route"]["stops"]
        ok("places: --stops gives the Phase 0 stops (same route cache) with a source each",
           [(x["lon"], x["lat"]) for x in st] == [(x["lon"], x["lat"]) for x in ex] and all("GNIS" in x["source"] for x in st),
           json.dumps(st))
        missing = [k for k, v in load_places().items() if not (v.get("source") and isinstance(v.get("lon"), (int, float)))]
        ok("places: every entry has coordinates and a source", not missing, str(missing))
    # 7, 17, 18. router
    r_ = route("A kinetic title for 3,000 miles", caller="edit-vlog", style="vlog-family-v1-16x9", aspect="16:9")
    ok("router: a number-led title with no decision -> quote, and asks whose words", r_.get("variant") == "quote"
       and r_.get("question") == NUMBER_QUESTION.format(n="3,000"), json.dumps({k: r_.get(k) for k in ("variant", "question")}))
    r_ = route("A kinetic title for 3,000 miles", caller="edit-vlog", style="vlog-family-v1-16x9", aspect="16:9",
               decisions=[parse_decision("quote Dad's line", "A kinetic title for 3,000 miles")])
    ok("router: decided 'quote Dad's line' -> quote, no question", r_.get("variant") == "quote" and not r_.get("question"))
    r_ = route("A kinetic title for 3,000 miles", caller="edit-vlog", style="vlog-family-v1-16x9", aspect="16:9",
               decisions=[{"about": "3,000", "decided": "measured", "sid_said": "show the measured total"}])
    ok("router: decided measured -> kinetic", r_.get("variant") == "kinetic" and not r_.get("question"))
    ok("router: 'what dad said' -> title-card quote", route("put what dad said on screen", caller="edit-vlog",
                                                             aspect="16:9").get("variant") == "quote")
    r_ = route("A vertical route map from Santa Monica to Joshua Tree for the Short", caller="edit-vertical-short")
    ok("router: a vertical request with no 9:16 pack asks instead of giving a 16:9 pack", r_["outcome"] == "question"
       and not r_.get("style"), json.dumps({k: r_.get(k) for k in ("outcome", "style")}))
    for req, skill in [("an end screen for the long-form video", "build-channel-brand"),
                       ("an intro sting for the channel", "build-channel-brand"),
                       ("a thumbnail for the route map video", "design-video-thumbnail"),
                       ("the cover for the Reel", "social-derivatives"), ("a LUT for the desert shots", "grade-video"),
                       ("a ball rolling down the loss curve to the lowest point, like 3Blue1Brown", "make-math-animation")]:
        r_ = route(req, caller="sid")
        ok(f"router: {req!r} hands off to {skill}", r_["outcome"] == "handoff" and r_.get("skill") == skill,
           json.dumps({k: r_.get(k) for k in ("outcome", "skill", "form")}))
    ok("router: 'states' is not a stat", route("a map that covers all three states", caller="edit-vlog",
                                               aspect="16:9").get("form") == "route-map")


def self_test() -> int:
    results = []

    def ok(name, cond, detail=""):
        results.append((name, bool(cond), detail))

    schema = json.loads(SCHEMA.read_text())
    try:
        import jsonschema
        jsonschema.Draft202012Validator.check_schema(schema)
        ok("schema is valid JSON Schema 2020-12", True)
    except ImportError:
        ok("schema parses (jsonschema not installed: structural reader only)", True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "route-map-santa-monica-joshua-tree"
        folder.mkdir()
        p = folder / "spec.json"
        ex = example_spec()

        def run(mut=None):
            s = copy.deepcopy(ex)
            if mut:
                mut(s)
            save_spec(p, s)
            return validate_spec(s, p)

        r = run()
        ok("Joshua Tree example passes L0", r["ok"], "; ".join(f"{e['at']}: {e['msg']}" for e in r["errors"]))
        e2 = []
        _mv(schema, ex, schema, "", e2)
        ok("built-in schema reader agrees on the example", not e2, "; ".join(e2[:3]))
        ok("direction is one of atlas/topo/dusk", ex["form_params"]["direction"] in ("atlas", "topo", "dusk")
           and all(v["params"]["direction"] in ("atlas", "topo", "dusk") for v in ex["styleframes"]["variants"]))

        def codes(mut):
            return {e["code"] for e in run(mut)["errors"]}

        ok("a number with no source fails", "number_unsourced" in codes(
            lambda s: s["copy"].append({"role": "title", "text": "3,000 miles later!"})))
        ok("an unverified number shows only as a quote", "number_unverified" in codes(
            lambda s: s["inputs"][1].update(verified=False)))
        ok("Dad's line as his attributed quote passes", "number_unsourced" not in codes(lambda s: (
            s["inputs"].append({"id": "dad-line", "role": "quote", "kind": "text", "value": "3,000 miles later!",
                                "source": "Dad on camera", "said_by": "Dad", "verified": True}),
            s["copy"].append({"role": "quote", "text": "3,000 miles later!", "input": "dad-line", "said_by": "Dad"}))))
        ok("the archived clean-object pack is refused", "style_pack" in codes(lambda s: s["style"].update(pack="clean-object-v0")))
        ok("a missing pack fails", "style_pack" in codes(lambda s: s["style"].update(pack="nope-v1-16x9")))
        ok("asking for the clean-object look is refused", "rejected_look" in codes(
            lambda s: s.update(request="use the clean-object look for the map")))
        ok("'not the clean-object look' is not refused", "rejected_look" not in codes(
            lambda s: s.update(request="a map, not the clean-object look")))
        ok("bouncy easing fails", "ease_banned" in codes(lambda s: s["beats"][0].update(ease="back.out(1.7)")))
        ok("an unknown direction fails", "route_direction" in codes(lambda s: s["form_params"].update(direction="neon")))
        ok("hand waypoints fail", "route_hand_drawn" in codes(lambda s: s["form_params"]["route"].update(source="hand")))
        ok("a stop label missing from copy fails", "copy_missing" in codes(lambda s: s["copy"].pop(0)))
        ok("a miles line that is not the route's distance fails", "miles_mismatch" in codes(
            lambda s: s["form_params"].update(miles_line="150 miles")))
        ok("creator's pick needs exact words", "pick_words" in codes(lambda s: (
            s.update(status="picked"), s["styleframes"].update(pick={"id": "sf-dusk", "by": "sid", "sid_said": ""}))))
        ok("a paid step without creator's OK fails", "paid_unapproved" in codes(
            lambda s: s["budget"]["paid"].append({"what": "plate", "usd": 0.08, "approved_by": ""})))
        ok("a beat past the end fails", "beat_time" in codes(lambda s: s["beats"][0].update(dur=30)))
        def warns(mut):
            return {w["code"] for w in run(mut)["warnings"]}

        hit = {"sfx": "kit/click-soft.mp3", "db_under_voice": 12}
        ok("sound hits 3 s apart warn (canon: about one every 6 s)", "sound_spacing" in warns(
            lambda s: s.update(sound=[dict(hit, t=0.5), dict(hit, t=3.5)])))
        ok("sound hits 7 s apart do not warn", "sound_spacing" not in warns(
            lambda s: s.update(duration_s=8.5, sound=[dict(hit, t=0.5), dict(hit, t=7.5)])))
        ok("the example's one continuous camera move is within budget",
           not {"camera_gap", "camera_busy", "camera_zoom_fast", "camera_mid_word"} & warns(None))
        mv = lambda t0, t1, z0=1.0, z1=1.5, **k: dict({"t0": t0, "t1": t1, "from": {"zoom": z0}, "to": {"zoom": z1},
                                                        "ease": "power3.inOut"}, **k)
        ok("two pushes 1 s apart warn camera_gap", "camera_gap" in warns(
            lambda s: s.update(camera=[mv(0.2, 0.9), mv(1.9, 2.6, 1.5, 1.0)])))
        ok("two pushes 1 s apart marked continuous do not warn", "camera_gap" not in warns(
            lambda s: s.update(camera=[mv(0.2, 0.9, continuous=True), mv(1.9, 2.6, 1.5, 1.0)])))
        ok("a slow 1.05x drift is not a counted move", "camera_gap" not in warns(
            lambda s: s.update(camera=[mv(0.2, 0.9), mv(1.5, 6.0, 1.0, 1.05)])))
        ok("a 2x zoom in 0.2 s warns camera_zoom_fast (needs 0.55 s)", "camera_zoom_fast" in warns(
            lambda s: s.update(camera=[mv(1.0, 1.2, 1.0, 2.0)])))
        ok("a 2x zoom in 0.6 s is fine", "camera_zoom_fast" not in warns(lambda s: s.update(camera=[mv(1.0, 1.6, 1.0, 2.0)])))
        ok("six moves in 15 s warn camera_busy", "camera_busy" in warns(lambda s: s.update(
            duration_s=16, camera=[mv(k * 2.7, k * 2.7 + 0.6, 1.0 if k % 2 else 1.4, 1.4 if k % 2 else 1.0) for k in range(6)])))
        words = folder / "words.json"
        words.write_text(json.dumps({"words": [{"w": "Santa", "start": 10.0, "end": 10.4},
                                               {"w": "Monica", "start": 10.45, "end": 11.0},
                                               {"w": "first", "start": 11.6, "end": 12.0}]}))
        timed = lambda s: (s["inputs"].append({"id": "words", "role": "timing", "kind": "text", "path": "words.json",
                                               "source": "narration master", "verified": True}),
                           s["placement"].update(cue={"kind": "word", "ref": {"word": "Santa", "t_master": 10.0}}))
        ok("a push starting mid-word warns camera_mid_word", "camera_mid_word" in warns(
            lambda s: (timed(s), s.update(camera=[mv(0.7, 1.4)]))))
        ok("a push starting in the pause after 'Monica' does not", "camera_mid_word" not in warns(
            lambda s: (timed(s), s.update(camera=[mv(1.2, 1.8)]))))
        ok("word cues read narration timelines ({w, start, end})", "cue_word" not in warns(lambda s: (
            timed(s), s["beats"][1].update(cue={"kind": "word", "ref": {"word": "Monica"}}))))
        grid = folder / "grid.json"
        grid.write_text(json.dumps({"bpm": 120, "beats": [0.5, 1.0, 1.5, 2.0], "downbeats": [0.5, 2.5]}))
        gridded = lambda s: s["inputs"].append({"id": "grid", "role": "beat-grid", "kind": "audio", "path": "grid.json",
                                                "value": 0.0, "source": "sound-library beat grid", "verified": True})
        ok("a beat cue without a grid fails cue_grid", "cue_grid" in codes(
            lambda s: s["beats"][1].update(cue={"kind": "beat", "ref": {"beat": 1}})))
        ok("a beat cue on the grid passes", not {"cue_grid", "cue_off_grid"} & codes(lambda s: (
            gridded(s), s["beats"][1].update(t=1.0, cue={"kind": "beat", "ref": {"beat": 1}}))))
        try:
            from PIL import Image, ImageDraw

            def still(name, fg, bg, shape):
                im = Image.new("RGB", (480, 270), bg)
                d_ = ImageDraw.Draw(im)
                if shape == "ring":
                    d_.ellipse((150, 45, 330, 225), outline=fg, width=14)
                    d_.text((215, 120), "2%", fill=fg)
                else:
                    d_.rectangle((40, 110, 440, 150), fill=fg)
                    d_.line((40, 200, 300, 60), fill=fg, width=8)
                im.save(folder / name)
                return name
            rows_ = [{"id": "sf-a", "stills": [still("a.png", (20, 20, 20), (250, 248, 240), "ring")]},
                     {"id": "sf-b", "stills": [still("b.png", (91, 140, 255), (12, 12, 12), "ring")]},
                     {"id": "sf-c", "stills": [still("c.png", (20, 20, 20), (250, 248, 240), "bars")]}]
            pairs = [(a_, b_) for a_, b_, _ in recolour_pairs(rows_, folder)]
            ok("styleframes: the same shapes in other colours are flagged as a recolour", ("sf-a", "sf-b") in pairs, str(pairs))
            ok("styleframes: different shapes are not a recolour",
               ("sf-a", "sf-c") not in pairs and ("sf-b", "sf-c") not in pairs, str(pairs))
        except ImportError:
            ok("styleframes recolour check skipped (Pillow missing)", True)
        (folder / "builder.py").write_text("def from_spec(spec, params, ctx):\n    return '<div></div>', '', '', (), {}\n")
        fn_, why_ = builder_for("kinetic-number", "count-up", {"build": {"builder": "builder.py"}}, folder)
        ok("hand-build: a card's own builder.py is used for a form with no mmg builder", callable(fn_), why_)
        fn_, why_ = builder_for("kinetic-number", "count-up", {"build": {"builder": "../x.py"}}, folder)
        ok("hand-build: a builder outside the spec folder is refused", fn_ is None and "inside the spec folder" in why_, why_)
        ok("hand-build: a missing builder fails L0", "builder" in codes(lambda s: s["build"].update(builder="nope.py")))
        canvas_fn, why_ = builder_for("canvas", "page")
        ok("canvas: the built-in page builder resolves", callable(canvas_fn), why_)
        ok("canvas: L0 rejects a missing engine folder", "canvas_engine" in codes(lambda s: s.update(
            form="canvas", form_params=dict(engine_dir="missing", entry_html="index.html", engine_credit="Studio", license="MIT"),
            styleframes={**s["styleframes"], "variants": []})))
        fn_, why_ = builder_for("kinetic-number", "count-up")
        ok("hand-build: the no-builder message names the hand-build route", fn_ is None and "build.builder" in why_, why_)
        ok("motion blur on an alpha export fails L0", "motion_blur" in codes(
            lambda s: s["export"].update(motionBlur={"subframes": 2})))
        ok("motion blur on an mp4 export passes L0", "motion_blur" not in codes(
            lambda s: s["export"].update(format="mp4", motionBlur={"subframes": 2})))
        if shutil.which("ffmpeg") and shutil.which("ffprobe"):
            from tools.motion.runtime.render import blend_subframes
            src_ = folder / "sub60.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:d=1:r=60", "-c:v",
                            "libx264", "-pix_fmt", "yuv420p", str(src_)], check=True)
            o_ = blend_subframes(src_, folder / "blend30.mp4", 2, 30.0)
            pr_ = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                                             "-show_entries", "stream=r_frame_rate,nb_read_frames", "-of", "json", str(o_)],
                                            capture_output=True, text=True).stdout)["streams"][0]
            ok("motion blur: 60 fps blended 2:1 gives 30 fps, 30 frames for 1 s",
               pr_["r_frame_rate"] == "30/1" and pr_["nb_read_frames"] == "30", str(pr_))
        ok("a beat cue a frame and a half off fails cue_off_grid", "cue_off_grid" in codes(lambda s: (
            gridded(s), s["beats"][1].update(t=1.05, dur=0.8, cue={"kind": "beat", "ref": {"beat": 1}}))))
        ok("a malformed card (copy as plain strings) is refused, not a crash", "schema" in codes(
            lambda s: s.update(copy=["Santa Monica", "144 miles"], placement="full")))
        ok("a colour override is not allow-listed", "override_not_allowed" in codes(
            lambda s: s["style"]["overrides"].update({"graphics.accent": "#FF0000"})))
    # router
    rt = route("Animated route map from Santa Monica to Joshua Tree, classy, muted", caller="edit-vlog",
               style="vlog-family-v1-16x9", aspect="16:9")
    ok("router: Joshua Tree map -> route-map regional", rt["outcome"] == "form" and rt["form"] == "route-map"
       and rt["variant"] == "regional" and rt["style"] == "vlog-family-v1-16x9", json.dumps({k: rt.get(k) for k in ("form", "variant", "style")}))
    rt = route("make it pop", caller="sid")
    ok("router: 'make it pop' asks the one question", rt["outcome"] == "question", rt.get("outcome"))
    rt = route("use the clean-object look", caller="sid")
    ok("router: clean-object look is refused", rt["outcome"] == "refuse", rt.get("outcome"))
    rt = route("A sketchnote page for the context window filling up", caller="edit-vertical-short", style="sketchnote-v1-9x16")
    ok("router: sketchnote page hands off to design-explainer-motion", rt["outcome"] == "handoff"
       and rt.get("skill") == "design-explainer-motion", rt.get("outcome"))
    rt = route("\"2% of the price\" as a count-up", caller="compose-editorial-short", style="editorial-v1-9x16", aspect="9:16")
    ok("router: 2% count-up -> kinetic-number count-up", rt["outcome"] == "form" and rt["form"] == "kinetic-number"
       and rt["variant"] == "count-up", json.dumps({k: rt.get(k) for k in ("form", "variant")}))
    ok("rejected.md yields the clean-object phrase", any(ph == "clean object" for ph, _ in rejected_phrases()))
    ok("the banned list parses", len(banned_terms()) >= 10, str(len(banned_terms())))
    ok("determinism lint catches Math.random and timers", det_lint("<script>Math.random(); setTimeout(f, 3)</script>")
       == ["Math.random", "setTimeout"])
    # wiring: the approved recipe builds a page for the example without network or render, when the caches exist
    ex = example_spec()
    route_f, base_f = ROOT / ex["inputs"][0]["path"], ROOT / ex["form_params"]["base"]["png"]
    if route_f.is_file() and base_f.is_file():
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / ex["id"]
            folder.mkdir()
            p = folder / "spec.json"
            save_spec(p, ex)
            d, h, _ = make_project(ex, p, "sf-dusk", folder / "build")
            html_ = (d / "index.html").read_text()
            side = json.loads((d / "index.motion.json").read_text())
            ok("route-map builds a HyperFrames page from the card", 'data-composition-id="main"' in html_
               and 'id="route"' in html_ and "Joshua Tree" in html_ and len(h) == 64)
            ok("build has no determinism problems", not det_lint(html_), str(det_lint(html_)))
            ok("motion sidecar carries the duration with the tail", abs(side["duration"] - 7.5) < 1e-6, str(side["duration"]))
    else:
        results.append(("route-map page build (skipped: route cache or relief base not on this machine)", True, ""))
    # assertions reach the probe in the schema's names, with composition times (handles.head added)
    ex = example_spec()
    ex["handles"]["head"] = 0.5
    res = {x.get("id"): x for x in resolve_assertions(ex, ex["form_params"], 0.5)}
    tip, halo = res.get("tip-reaches-end") or {}, res.get("no-halo") or {}
    ok("assertions resolve in schema names with the head handle added", tip.get("bySec") == round(6.5 - 1.4 + 0.5, 4)
       and "by" not in tip and "tolerance_px" not in tip and isinstance(halo.get("roles"), list) and "role" not in halo,
       json.dumps({"tip": tip.get("bySec"), "halo": halo.get("roles")}))
    # critic-prep: a styleframes run folder from stills, blind (sheets carry times only) with a sealed key
    try:
        from PIL import Image
    except ImportError:
        Image = None
    if Image is not None:
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / ex["id"]
            folder.mkdir()
            sp_ = folder / "spec.json"
            s = example_spec()
            for i, v in enumerate(s["styleframes"]["variants"]):
                v["stills"] = []
                for t in s["styleframes"]["moments"]:
                    f = folder / "frames" / v["id"] / f"t{t:06.2f}.png"
                    f.parent.mkdir(parents=True, exist_ok=True)
                    Image.new("RGB", (192, 108), (40 * i, 60, 90)).save(f)
                    v["stills"].append(str(f.relative_to(folder)))
            save_spec(sp_, s)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(["critic-prep", str(sp_), "--mode", "styleframes"])
            run = folder / "critic" / "r1"
            key = json.loads((run / "key.json").read_text()) if (run / "key.json").is_file() else {}
            ok("critic-prep writes a blind styleframes run (sheets, frames by time, moments, sealed key)", code == 0
               and sorted(key) == ["A", "B", "C"] and {k["id"] for k in key.values()} == {"sf-atlas", "sf-topo", "sf-dusk"}
               and all(k["role"] == "variant" for k in key.values()) and (run / "A.png").is_file()
               and (run / "B" / "3.30.png").is_file() and len(json.loads((run / "moments.json").read_text())) == 3,
               buf.getvalue()[-300:])
            with contextlib.redirect_stdout(io.StringIO()):
                bad = main(["log", str(sp_), "--waive", "text_collision", "--run", "r1", "--option", "sf-dusk", "--dry-run"])
            ok("a veto waiver needs a measured reason", bad == 4, str(bad))
            blind = json.loads((run / "spec.blind.json").read_text()) if (run / "spec.blind.json").is_file() else {}
            txt = json.dumps(blind)
            ok("critic-prep writes spec.blind.json without the pick or the variants' names", bool(blind)
               and blind["styleframes"]["variants"] == 3 and "pick" not in blind["styleframes"]
               and not any(v["id"] in txt or (v.get("name") or "~") in txt for v in s["styleframes"]["variants"]), txt[:200])
            s2 = json.loads(sp_.read_text())
            s2["styleframes"]["pick"] = {"id": "sf-dusk", "by": "sid", "sid_said": "this one", "at": "2026-10-21T00:00:00"}
            save_spec(sp_, s2)
            with contextlib.redirect_stdout(io.StringIO()):
                late = main(["critic-prep", str(sp_), "--mode", "styleframes"])
                forced = main(["critic-prep", str(sp_), "--mode", "styleframes", "--after-pick", "self-test"])
            b2 = json.loads((folder / "critic" / "r2" / "spec.blind.json").read_text()) if forced == 0 else {}
            ok("a styleframes pre-screen after the creator's pick is refused, and --after-pick marks the run", late == 2
               and forced == 0 and b2.get("after_pick") == "self-test", f"{late} {forced}")
    else:
        results.append(("critic-prep run folder (skipped: Pillow not installed)", True, ""))
    self_test_text_audit(ok)
    self_test_gates(ok)
    width = max(len(n) for n, _, _ in results)
    for n, good, detail in results:
        say(f"{'ok  ' if good else 'FAIL'} {n.ljust(width)} {'' if good else detail}")
    bad = [n for n, good, _ in results if not good]
    print(json.dumps({"self_test": "pass" if not bad else "fail", "checks": len(results), "failed": bad}, indent=1))
    return 1 if bad else 0


def c_compare(a):
    """lib/motion/compare.py: the source and the card's render (or a before and an after) side by side, synced frame by
    frame, with overlay and difference views. Footage stays local: a card's page goes under its git-ignored renders/."""
    from tools.motion.runtime.compare import build_compare
    src = Path(a.source).expanduser().resolve()
    if not src.is_file():
        raise Fail(f"no source clip {a.source}", 4)
    t = Path(a.target).expanduser()
    fps = 30
    if t.name == "spec.json" or t.suffix == ".json":
        spec, p = load_spec(str(t))
        h = dget(spec, "lineage.content_hash")
        rend = [r_ for r_ in dget(spec, "outputs.renders") or [] if h and r_.get("content_hash") == h]
        if not rend:
            raise Fail("no render of the current build: run mmg.py render <spec.json> --quality draft first", 1)
        target = resolve(rend[-1]["path"], p.parent)
        fps = int(float(dget(spec, "canvas.fps") or 30))
        out_dir = Path(a.out) if a.out else p.parent / "renders" / f"compare-{now().replace(':', '').replace('-', '')[:15]}"
        title = f"{spec['id']}: {src.name} vs {target.name}"
    else:
        target = t.resolve()
        if not target.is_file():
            raise Fail(f"no render {a.target}", 4)
        if not a.out:
            raise Fail("give --out for a compare that is not tied to a card", 4)
        out_dir, title = Path(a.out), f"{src.name} vs {target.name}"
    labels = tuple((a.labels.split(",") + ["", ""])[:2])
    page = build_compare(src, target, out_dir, fps=fps, offset=a.offset, labels=labels, title=title)
    return out({"ok": True, "page": rel(page), "source": rel(src), "target": rel(target),
                "next": f"python3 -m http.server -d {rel(page.parent)} 8000 --bind 127.0.0.1, then open "
                        "http://127.0.0.1:8000/compare.html"})


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    argv = [x for x in (sys.argv[1:] if argv is None else argv) if x != "--json"]  # every command prints JSON already
    if "--self-test" in argv:
        reexec_in_workspace_venv("jsonschema")
        return self_test()
    if argv and argv[0] in NEEDS:
        reexec_in_workspace_venv(NEEDS[argv[0]])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("route", help="form, variant and style for a request (or a card's request)")
    s.add_argument("request")
    s.add_argument("--caller"); s.add_argument("--style"); s.add_argument("--aspect"); s.add_argument("--project")
    s.add_argument("--decided", help="the creator's recorded decision on a number in the request: quote (exact words) or measured")
    s = sp.add_parser("new", help="write a draft spec.json from the form's defaults")
    s.add_argument("args", nargs="*", help="FORM, or VID and SPEC-ID")
    s.add_argument("--form"); s.add_argument("--project"); s.add_argument("--request", help="required unless --from-pitch")
    s.add_argument("--from-pitch", help="an approved gap-scan pitch (P004): its idea becomes the request, lineage.pitch links back")
    s.add_argument("--style"); s.add_argument("--id"); s.add_argument("--variant"); s.add_argument("--caller", default="sid")
    s.add_argument("--stops", help="route-map: public places in driving order, from workspace/4-Resources/geo/places.json")
    s.add_argument("--decided", help="the creator's decision on a number in the request, verbatim: quote ... or measured ...")
    s.add_argument("--agent-may-pick", help="the caller's words letting the agent pick a styleframe when the creator delegates")
    s = sp.add_parser("validate", help="L0")
    s.add_argument("spec"); s.add_argument("--repin", action="store_true", help="pin style.pack_sha and every motion recipe's sha256 to the files as they are now")
    s = sp.add_parser("frames", help="styleframe stills for each variant, then the board")
    s.add_argument("spec"); s.add_argument("--only", help="comma-separated variant ids"); s.add_argument("--force", action="store_true")
    s = sp.add_parser("board", help="rebuild the board from existing stills")
    s.add_argument("spec")
    for name in ("build", "render"):
        s = sp.add_parser(name, help="write build/ for the picked variant and render" if name == "build" else "render the picked build")
        s.add_argument("spec"); s.add_argument("--variant"); s.add_argument("--force", action="store_true")
        s.add_argument("--quality", choices=["draft", "looks", "delivery"], default="draft" if name == "render" else None)
        s.add_argument("--renders-dir", help="where renders go (the SSD work folder for big ProRes)")
        if name == "build":
            s.add_argument("--no-render", action="store_true")
    s = sp.add_parser("export-loop", help="feed mp4s, GIFs and in-video holds of a loop graphic, seam-checked")
    s.add_argument("spec"); s.add_argument("--feed", help="x,linkedin,instagram,article or all (default: loop.feeds)")
    s.add_argument("--hold", type=float, help="also a hold covering this many seconds, in whole periods")
    s.add_argument("--bg", help="flatten colour for alpha renders (default: the pack's color.bg)")
    s.add_argument("--out-dir", help="default <spec>/renders/loops/ (git-ignored)")
    s = sp.add_parser("check", help="L0 to L4, then L5 from critic.jsonl")
    s.add_argument("spec"); s.add_argument("--keep-going", action="store_true")
    s.add_argument("--skip-critic", help="reason: an approved recipe batch-reviewed by one critic run, or \"first <form> "
                                         "in <pack>\" after a styleframes critic pre-screen; refused on a trusted critic's open vetoes")
    s.add_argument("--skip-phone-text", help="reason the L4 phone text check does not apply (no words on screen at "
                                             "all); recorded in the report")
    s = sp.add_parser("sheet", help="contact sheet of a render")
    s.add_argument("target"); s.add_argument("--times"); s.add_argument("--out")
    s = sp.add_parser("log", help="graphics bank events for this card")
    s.add_argument("spec"); s.add_argument("--item", help="bank item id when it differs from the spec id")
    s.add_argument("--verdict", choices=["approved", "approve", "rejected", "reject", "revise", "note"])
    s.add_argument("--sid-said"); s.add_argument("--at-time")
    s.add_argument("--pick"); s.add_argument("--mix"); s.add_argument("--reason"); s.add_argument("--agent-reason")
    s.add_argument("--note"); s.add_argument("--source")
    s.add_argument("--decided", help="the creator's decision on the request's number, verbatim (quote ... or measured ...)")
    s.add_argument("--unverified-reason", help="why --place or --verdict approved goes ahead before a passing check")
    s.add_argument("--waive", metavar="VETO_CODE", help="record a measured waiver of one critic veto (needs --run, --option, --reason)")
    s.add_argument("--run", help="critic run id, for --waive"); s.add_argument("--option", help="the option id the veto names")
    s.add_argument("--place", action="store_true"); s.add_argument("--timeline"); s.add_argument("--start", type=float)
    s.add_argument("--dur", type=float)
    s.add_argument("--dry-run", action="store_true", help="print the graphics_bank commands instead of running them")
    s.add_argument("--no-bank", action="store_true",
                   help="save the card (pick, status, critic.jsonl) but write nothing to the graphics bank; for practice "
                        "and benchmark cards, which are not graphics for a video")
    s = sp.add_parser("critic-prep", help="the critic/<run-id>/ folder for the motion-critic subagent (L5)")
    s.add_argument("spec"); s.add_argument("--mode", choices=["proof", "styleframes"], default="proof")
    s.add_argument("--against", help="proof comparator: a render file, or bank:<VID>/<item>; default the previous build")
    s.add_argument("--against-id", help="a descriptive id for --against FILE"); s.add_argument("--run", help="run id (default r1, r2, ...)")
    s.add_argument("--against-kind", choices=["previous-version", "bank-approved", "reference"])
    s.add_argument("--no-previews", action="store_true", help="skip the flattened A.mp4/B.mp4 previews")
    s.add_argument("--after-pick", metavar="WHY", help="styleframes mode only: run a pre-screen although the creator already picked "
                   "(its lines are left out of calibration)")
    s = sp.add_parser("find", help="bank items and spec cards of a form and style")
    s.add_argument("text", nargs="?", default=""); s.add_argument("--form"); s.add_argument("--style")
    s.add_argument("--semantic", action="store_true")
    s = sp.add_parser("upgrade-check", help="run the motion benchmark against a HyperFrames version")
    s.add_argument("version")
    s = sp.add_parser("compare", help="a synced page: a source clip (or a before) against this card's render")
    s.add_argument("source", help="the reference clip, or the before render")
    s.add_argument("target", help="spec.json (its latest render of the current build) or a render file")
    s.add_argument("--out", help="output folder (default: <spec>/renders/compare-<stamp>/ for a card)")
    s.add_argument("--offset", type=float, default=0.0, help="seconds of the target at the source's 0 s")
    s.add_argument("--labels", default="Source,Ours")
    a = ap.parse_args(argv)
    try:
        return run_command(a)
    except Fail as e:
        print(json.dumps(e.payload, indent=1, ensure_ascii=False))
        return e.code


def run_command(a) -> int:
    code = {"route": c_route, "new": c_new, "validate": c_validate, "frames": c_frames, "board": c_board, "build": c_build,
            "render": c_render, "check": c_check, "sheet": c_sheet, "critic-prep": c_critic_prep, "log": c_log,
            "find": c_find, "upgrade-check": c_upgrade_check, "compare": c_compare, "export-loop": c_export_loop}[a.cmd](a)
    if a.cmd in ("render", "critic-prep") and code == 0:
        tidy(a.spec)
    return code


def tidy(spec_arg) -> None:
    """Drop this card's leftovers once it has a new render or critic run (tools/workspace/storage.py): bulky parts of
    critic runs judged a day ago or more, renders superseded twice over and named nowhere. Workspace projects only;
    MMG_NO_TIDY=1 turns it off. Never fails the command; reports on stderr so stdout stays one JSON object."""
    if os.environ.get("MMG_NO_TIDY"):
        return
    try:
        from tools.workspace import storage
    except (ImportError, ModuleNotFoundError) as exc:  # tidying is optional; never breaks a render
        print(f"mmg tidy: skipped ({exc})", file=sys.stderr)
        return
    try:
        item = Path(load_spec(spec_arg)[1]).resolve().parent
        if not item.is_relative_to(storage.PROJECTS.resolve()) or item.parent.name != "motion":
            return
        project = item.parents[2]
        freed = storage.compact_item(item, active=storage.phase(project) != "published")
        if freed:
            print(f"mmg tidy: freed {sum(b for _, b, _ in freed) / 1024 ** 2:.0f} MB of leftovers "
                  f"({len(freed)} paths, logged in .state/storage/)", file=sys.stderr)
    except Exception as exc:  # tidying is a courtesy; it never breaks a render
        print(f"mmg tidy: skipped ({exc})", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
