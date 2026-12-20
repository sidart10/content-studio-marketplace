#!/usr/bin/env python3
"""Automatic checks for one rendered thumbnail. Free and local.

Usage:
  check_thumbnail.py <render.png> [--spec concept.yaml] [--json out.json]

make_thumbnail.py runs this on every render and also passes the helper layers
it produced beside the render (<name>.base.png, .text.png, .overlay.png,
.subject.png, .plate.png). Without them, only the image-level checks run.

Each check returns pass / warn / fail with a message. Any fail blocks
`thumbnail_studio.py final`. Thresholds and their calibration live in
../references/check-thresholds.md.

Checks:
  format      1280x720, export under 2 MB
  likeness    every image of Sid is a ledger "yes" (hard gate)
  face        a face is found, large enough, fully in frame; eye openness reported
  text-words  few words (0-5 ideal)
  text-face   no text over the face
  text-subject  text over hair or hands (warn)
  badge       bottom-right duration-badge zone is clear
  phone-text  smallest text still readable at 168x94
  contrast    text stands out from what is behind it
  colour      a second colour 120-180 degrees from the main one (warn; colour_pairs.py)
  halo        no light fringe around Sid on a dark plate
  logos       every logo comes from the logo kit
  honesty     every visible claim names its proof in the video; no accusations
  title       a title is paired with the thumbnail
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageFilter

from tools.thumbnails import studio_lib as L  # noqa: E402
from tools.thumbnails.checks import colour_pairs  # noqa: E402

BADGE = (1280 - 190, 720 - 64, 1280, 720)      # YouTube duration badge + margin
FACE_FAIL, FACE_WARN = 0.15, 0.20               # face height share of frame
EYES_LOW, EYES_HIGH = 0.17, 0.50                # outside this, flag for a look (info only)
PHONE_FAIL, PHONE_WARN = 5.0, 7.0               # cap height in px at 168 px wide
WORDS_WARN, WORDS_FAIL = 5, 8
HALO_WARN, HALO_FAIL = 0.01, 0.03              # share of hair-edge pixels that are a light fringe
ACCUSE = re.compile(r"\b(lying|liars?|lies|lied|scam(mers?)?|fraud|exposed|hates? you|stealing)\b", re.I)


def res(name, status, msg, **data):
    return {"check": name, "status": status, "message": msg, **data}


def lum(a):
    a = a.astype(float) / 255
    a = np.where(a <= 0.03928, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def alpha_of(path):
    if not path or not os.path.exists(path):
        return None
    im = Image.open(path)
    if im.mode in ("RGBA", "LA"):
        return np.asarray(im.convert("RGBA"))[..., 3].astype(float) / 255
    return np.asarray(im.convert("L")).astype(float) / 255


def text_layers(spec):
    return [l for l in (spec or {}).get("layers", []) if l.get("type") in ("text", "chip", "bubble")]


def visible_words(spec, details=True):
    out = []
    for l in text_layers(spec):
        if not details and l.get("role") == "detail":
            continue
        out.append(re.sub(r"[\[\]]", "", l["text"]).replace("\\n", " ").replace("\n", " "))
    out += (spec or {}).get("plate_text", [])
    return out


def identity(render, results):
    """Face-match floor against Sid's real photos (evaluate-presenter-likeness/scripts/face_id.py). It only catches a
    clearly different person; his face is guaranteed by the face lock and his ledger "yes", so a low score on an
    approved image is a warning that the calibration needs another look, not a failure."""
    try:
        from tools.presenter.likeness import face_id
    except (ImportError, ModuleNotFoundError) as e:
        return res("identity", "warn", f"face match could not run: {e}")
    try:
        cfg = face_id.gate_config()
        if not cfg or not os.path.exists(face_id.MODEL):
            return res("identity", "pass", "face-match model not set up (face_id.py setup); skipped")
        s = face_id.score(os.path.abspath(render))
    except Exception as e:                       # the check must never block a render on a tooling error
        return res("identity", "warn", f"face match could not run: {e}")
    approved = any(r["check"] == "likeness" and r["status"] == "pass" for r in results)
    if s["ref"] is None:
        return res("identity", "warn", "no face to match")
    if s["ref"] < cfg["ref_min"]:
        return res("identity", "warn" if approved else "fail",
                   f"face match {s['ref']} is below the floor {cfg['ref_min']} for Sid's real photos"
                   + (" although Sid approved this image: recalibrate (face_id.py calibrate)" if approved else ""), score=s)
    return res("identity", "pass", f"face match {s['ref']} (floor {cfg['ref_min']})", score=s)


def check(render, spec=None, helpers=None):
    helpers = helpers or {}
    results = []
    img = Image.open(render)
    rgb = np.asarray(img.convert("RGB"))

    # format
    size = os.path.getsize(render)
    if img.size != (1280, 720):
        results.append(res("format", "fail", f"size is {img.size}, needs 1280x720"))
    elif size > 2 * 1024 * 1024:
        results.append(res("format", "warn", f"{size / 1e6:.1f} MB; final export compresses under 2 MB"))
    else:
        results.append(res("format", "pass", f"1280x720, {size / 1e6:.2f} MB"))

    # likeness
    from tools.shared.workspace_layout import creator_profile

    presenter = str(creator_profile().get("name") or "presenter")
    subj = (spec or {}).get("subject")
    presenter_images = [subj["source"]] if subj and subj.get("source") else []
    presenter_images += [
        l["src"] for l in (spec or {}).get("layers", [])
        if l.get("type") == "image"
        and any(k in L.studio_path(l["src"]) for k in ("/likeness/", "/refs/", "presenter-shoot", "sid-shoot"))
    ]
    verdicts = [(p,) + L.likeness_verdict(p) for p in presenter_images]
    bad_l = [f"{os.path.basename(p)}: label={lab!r} ({how})" for p, lab, _, how in verdicts if lab != "yes"]
    if bad_l:
        results.append(res("likeness", "fail", f"image of {presenter} not approved: " + "; ".join(bad_l)
                           + f". Register it and have {presenter} rate it first."))
    elif verdicts:
        results.append(res("likeness", "pass", f"every image of {presenter} is a ledger 'yes' (" +
                           ", ".join(k for _, _, k, _ in verdicts) + ")", ledger_keys=[k for _, _, k, _ in verdicts]))
    elif spec is not None:
        results.append(res("likeness", "pass", f"no image of {presenter} declared in this concept"))

    # face
    from tools.thumbnails.checks import face_metrics
    face_report = face_metrics.analyze(os.path.abspath(render))
    no_face_ok = bool((spec or {}).get("no_presenter_face_ok") or (spec or {}).get("no_sid_face_ok"))
    if face_report.get("status") == "skipped_platform_unsupported":
        face = None
        results.append(res("face", "warn", face_report.get("reason") or "Apple Vision unavailable; face check skipped",
                           status_detail="skipped_platform_unsupported"))
    else:
        faces = face_report.get("faces") or []
        face = faces[0] if faces else None
        if subj and not face:
            results.append(res("face", "fail", f"no face found; {presenter} should be large and clearly visible"))
        elif face and spec is not None and not presenter_images and not no_face_ok:
            results.append(res("likeness", "fail", f"a face is in the thumbnail but no approved image of {presenter} is declared "
                               f"(add subject.source; set no_presenter_face_ok: true only if the face is not {presenter})"))
        elif face:
            share = face["height_share"]
            x, y, w, h = face["box"]
            cut = x < 0 or y < 0 or x + w > 1280 or y + h > 720
            eyes = face["eye_openness"]["mean"]
            status = "fail" if share < FACE_FAIL or cut else "warn" if share < FACE_WARN else "pass"
            msg = f"face is {share:.0%} of frame height" + ("; face cut off by the frame edge" if cut else "")
            if eyes is not None and not (EYES_LOW <= eyes <= EYES_HIGH):
                msg += f"; eye openness {eyes} is unusual, look at the eyes"
                status = "warn" if status == "pass" else status
            results.append(res("face", status, msg, face=face, faces_found=len(faces)))
            results.append(identity(render, results))

    # text checks need the text mask from make_thumbnail
    tmask = alpha_of(helpers.get("text"))
    omask = alpha_of(helpers.get("overlay"))
    smask = alpha_of(helpers.get("subject"))
    if spec is not None:
        words = sum(len(t.split()) for t in visible_words(spec, details=False))
        results.append(res("text-words", "fail" if words > WORDS_FAIL else "warn" if words > WORDS_WARN else "pass",
                           f"{words} headline words (details like file names not counted)", words=words))
        # A baked (model-generated) thumbnail carries its headline in the pixels, not in a text layer. Without
        # plate_text the word count, honesty and spelling checks had nothing to read (the "AI HACKED THIS" final passed
        # with "0 headline words"), so the spec must name the exact headline and Apple Vision must read it back.
        if (subj or {}).get("baked") and not text_layers(spec):
            plate = [t for t in spec.get("plate_text") or [] if str(t).strip()]
            if not plate and not spec.get("no_text_ok"):
                results.append(res("headline-ocr", "fail", "baked thumbnail with no plate_text: list the exact headline the model "
                                   "wrote (plate_text: [\"...\"]), or set no_text_ok: true for a wordless image"))
            elif plate:
                try:
                    from tools.thumbnails.checks import text_ocr
                    got = text_ocr.check(os.path.abspath(render), " ".join(plate))
                    if got["status"] == "skipped_platform_unsupported":
                        results.append(res("headline-ocr", "warn", got["message"], expected=got["expected"], found=[],
                                           status_detail="skipped_platform_unsupported"))
                    else:
                        results.append(res("headline-ocr", got["status"], got["message"], expected=got["expected"], found=got["found"]))
                except Exception as e:      # OCR needs the workspace .venv (pyobjc Vision); never block on tooling
                    results.append(res("headline-ocr", "warn", f"headline OCR could not run: {e}"))
    if tmask is not None and face:
        x, y, w, h = face["box"]
        pad = int(0.08 * w)
        region = tmask[max(0, y - pad):y + h + pad, max(0, x - pad):x + w + pad]
        share = float((region > 0.3).mean()) if region.size else 0.0
        results.append(res("text-face", "fail" if share > 0.005 else "pass",
                           f"text covers {share:.1%} of the face area" if share > 0.005 else "no text over the face"))
    if tmask is not None and smask is not None:
        over = float(((tmask > 0.3) & (smask > 0.5)).sum())
        tot = float((tmask > 0.3).sum()) or 1.0
        results.append(res("text-subject", "warn" if over / tot > 0.02 else "pass",
                           f"{over / tot:.0%} of the text sits on Sid (hair/hands/body)" if over / tot > 0.02 else "text is clear of Sid"))
    zone = omask if omask is not None else tmask
    if zone is not None:
        x0, y0, x1, y1 = BADGE
        hit = float((zone[y0:y1, x0:x1] > 0.3).mean())
        results.append(res("badge", "fail" if hit > 0.01 else "pass",
                           "text or logo sits under YouTube's duration badge (bottom right)" if hit > 0.01 else "badge corner clear"))

    for role in ("headline", "detail"):
        sizes = [(l.get("size", {"chip": 28, "bubble": 34}.get(l["type"], 100)) * (0.72 if l["type"] == "text" and l.get("style", "headline") == "headline" else 0.7) * 168 / 1280, l["text"])
                 for l in text_layers(spec) if (l.get("role") == "detail") == (role == "detail")]
        if not sizes:
            continue
        phone, which = min(sizes)
        status = "fail" if phone < PHONE_FAIL else "warn" if phone < PHONE_WARN else "pass"
        if role == "detail" and status == "fail":
            status = "warn"
        label = "phone-text" if role == "headline" else "phone-detail"
        which = re.sub(r'[\[\]]', '', which).replace('\n', ' ').replace(chr(10), ' ')
        msg = f"smallest {role} text ('{which[:24]}') is {phone:.1f} px tall at phone size"
        if role == "detail" and status != "pass":
            msg += "; fine as a bonus detail, but nobody will read it on a phone"
        results.append(res(label, status, msg))

    base = helpers.get("base")
    if tmask is not None and base and os.path.exists(base):
        m = tmask > 0.6
        L_r, L_b = lum(rgb), lum(np.asarray(Image.open(base).convert("RGB")))
        rows = np.where(m.any(axis=1))[0]
        bands, start = [], None   # one band per run of text rows = roughly one text line
        for i, r in enumerate(rows):
            if start is None:
                start = r
            if i == len(rows) - 1 or rows[i + 1] != r + 1:
                bands.append((start, r + 1))
                start = None
        ratios = []
        for y0, y1 in bands:
            mb = np.zeros_like(m)
            mb[y0:y1] = m[y0:y1]
            if mb.sum() > 50:
                fg, bgl = float(np.median(L_r[mb])), float(np.median(L_b[mb]))
                ratios.append(((max(fg, bgl) + 0.05) / (min(fg, bgl) + 0.05), y0))
        if ratios:
            ratio, y = min(ratios)
            status = "fail" if ratio < 1.8 else "warn" if ratio < 3 else "pass"
            results.append(res("contrast", status, f"weakest text line (y={y}) contrast {ratio:.1f}:1", ratio=round(ratio, 2)))

    # colour theory: a partner colour 120-180 degrees from the main one (references/colour-theory.md)
    cp = colour_pairs.measure(render)
    results.append(res("colour", cp["status"], cp["message"], **{k: cp[k] for k in
                       ("main", "opposite", "main_share", "opposite_share", "colour_share", "colourfulness")}))

    plate = helpers.get("plate")
    if smask is not None and plate and os.path.exists(plate) and (spec or {}).get("subject", {}).get("mode") == "matte":
        # Band just inside Sid's outline (plus soft matte pixels), head and hair only.
        a8 = Image.fromarray((smask * 255).astype("uint8"))
        inner = np.asarray(a8.point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.MinFilter(13))) > 127
        band = ((smask > 0.5) & ~inner) | ((smask > 0.05) & (smask < 0.9))
        if face:  # a white shirt edge against a dark plate is not a halo
            band[int(face["box"][1] + face["box"][3]):, :] = False
        if zone is not None:  # text and logos drawn over the hair are not a halo
            band &= ~(np.asarray(Image.fromarray((zone > 0.05).astype("uint8") * 255).filter(ImageFilter.MaxFilter(15))) > 0)
        luma = np.asarray(img.convert("L")).astype(float) / 255
        sat = np.asarray(img.convert("RGB").convert("HSV"))[..., 1].astype(float) / 255
        pl = np.asarray(Image.open(plate).convert("L")).astype(float) / 255
        dark_behind = band & (pl < 0.2)
        n = int(dark_behind.sum())
        if n > 200:
            # halo = grey/white, desaturated, clearly lighter than the plate (skin is saturated, hair is dark)
            hit = (luma > 0.25) & (luma - pl > 0.12) & (sat < 0.22)
            share = float(hit[dark_behind].mean())
            status = "fail" if share > HALO_FAIL else "warn" if share > HALO_WARN else "pass"
            results.append(res("halo", status, f"{share:.1%} of the hair edge is a light fringe"
                               + (" (halo: use a black-background source, or lighten mode)" if status != "pass" else ""),
                               share=round(share, 4)))

    if spec is not None:
        man = L.logo_manifest()
        bad = [l.get("slug") for l in spec.get("layers", []) if l.get("type") == "logo" and l.get("slug") not in man]
        results.append(res("logos", "fail" if bad else "pass",
                           f"not in the logo kit: {bad}" if bad else "all logos come from the kit"))

        claims = spec.get("claims", [])
        proofs = {c.get("text", "").strip().lower(): c.get("proof", "").strip() for c in claims}
        missing = [t for t in visible_words(spec) if not proofs.get(t.strip().lower())]
        accuse = [t for t in visible_words(spec) + [spec.get("title", "")] if ACCUSE.search(t)]
        if accuse and not spec.get("honesty_signoff"):
            results.append(res("honesty", "fail", f"accusation wording needs Sid's sign-off and proof: {accuse}"))
        elif missing:
            results.append(res("honesty", "fail", f"claims without proof in the video: {missing}. Add them under claims: with a proof."))
        else:
            results.append(res("honesty", "pass", "every visible claim names its proof"))

        title = spec.get("title", "").strip()
        results.append(res("title", "pass" if title and spec.get("title_proof") else "warn",
                           f"title: {title}" if title and spec.get("title_proof") else "pair a title (and title_proof) with this thumbnail"))

    if spec:   # Sid's repeated corrections (ticket #47): no drawer or cabinet prop; no near-black or brown field
        from tools.review import corrections
        import json as _json
        found = corrections.no_drawers(_json.dumps(spec, default=str), "concept")
        field = (spec.get("colours") or {}).get("field") if isinstance(spec.get("colours"), dict) else None
        found += corrections.cover_colours(field) if field else []
        for f in found:
            results.append(res("corrections", f["level"], f"{f['code']}: {f['message']} (Sid: {f['sid_said']})"))
        if not found:
            results.append(res("corrections", "pass", "no drawer or cabinet prop; field colour not near-black or brown"))

    order = {"fail": 2, "warn": 1, "pass": 0}
    overall = max((r["status"] for r in results), key=lambda s: order[s]) if results else "pass"
    return {"render": os.path.abspath(render), "checked": L.now(), "overall": overall, "results": results}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("render")
    ap.add_argument("--spec")
    ap.add_argument("--json")
    a = ap.parse_args()
    spec = None
    if a.spec:
        import yaml
        spec = yaml.safe_load(open(a.spec))
    d, name = os.path.split(os.path.splitext(os.path.abspath(a.render))[0])
    helpers = {}
    for k in ("base", "text", "overlay", "subject", "plate"):
        for cand in (os.path.join(d, ".layers", f"{name}.{k}.png"), os.path.join(d, f"{name}.{k}.png")):
            if os.path.exists(cand):
                helpers[k] = cand
                break
    report = check(a.render, spec, helpers)
    for r in report["results"]:
        print(f"{r['status'].upper():5} {r['check']:13} {r['message']}")
    print("OVERALL", report["overall"].upper())
    if a.json:
        json.dump(report, open(a.json, "w"), indent=1)
    return 1 if report["overall"] == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())
