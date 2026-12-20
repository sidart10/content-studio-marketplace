#!/usr/bin/env python3
"""B-roll manifest: one provenance record per found item (official clip, screenshot, screen recording, scroll pan,
logo) in <episode>/assets/broll/broll-manifest.json. The edit and review stages trust an item only if `verify` passes.

Standard library only (plus ffprobe on PATH for media probing). Run from anywhere:

  B=tools/assets/broll/broll_manifest.py
  python3 $B add <episode-dir> <file> --kind video-clip --source-url URL --publisher "OpenAI" --official \
      --usage-basis news-commentary --attribution "Video: OpenAI" [--attributed-to "OpenAI"] \
      [--time-range 00:01:05-00:01:12] [--derived-from ID] [--plan-asset off-01] [--id ID] [--notes "..."]
  python3 $B list <episode-dir> [--json]
  python3 $B verify <episode-dir> [--json]          # exit 1 on any blocking problem
  python3 $B sid-ok <episode-dir> <id> --sid-said "his exact words"
  python3 $B --self-test

Items marked --third-party (not the company's own material) get sid_ok_required=true and stay blocked in `verify`
until `sid-ok` records Sid's exact words. usage_basis "reference-only" items are never cleared for the cut.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse, datetime, hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

MANIFEST_REL = os.path.join("assets", "broll", "broll-manifest.json")
KINDS = ["video-clip", "screenshot", "screen-recording", "scroll-pan", "logo", "other"]
USAGE_BASES = {
    "news-commentary": "Fair use: short excerpt used for news reporting or commentary on the item itself",
    "official-press-kit": "Publisher's press or media kit, used under its stated terms",
    "own-capture": "Sid's own capture of a public page or product he uses",
    "open-license": "Openly licensed file (MIT, CC0, CC-BY) with the license recorded",
    "nominative-trademark": "Logo or mark used only to name the product",
    "reference-only": "Not for the cut; kept to inform the edit (third-party creator footage by default)",
    "unclear": "Basis unknown; Sid must decide before use",
}


from tools.shared.hashing import sha256_file as sha256  # noqa: E402


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def probe(path):
    """Return duration_s, width, height via ffprobe; None values when unavailable."""
    out = {"duration_s": None, "width": None, "height": None}
    if not shutil.which("ffprobe"):
        return out
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_type",
                            "-of", "json", path], capture_output=True, text=True, timeout=60)
        data = json.loads(r.stdout or "{}")
    except (subprocess.SubprocessError, ValueError):
        return out
    for s in data.get("streams", []):
        if s.get("codec_type") == "video" and s.get("width"):
            out["width"], out["height"] = s["width"], s["height"]
            break
    dur = data.get("format", {}).get("duration")
    ext = os.path.splitext(path)[1].lower()
    if dur and ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"):
        out["duration_s"] = round(float(dur), 3)
    return out


def manifest_path(episode):
    return os.path.join(os.path.abspath(episode), MANIFEST_REL)


def load(episode):
    p = manifest_path(episode)
    if not os.path.isfile(p):
        return {"schema_version": 1, "episode": os.path.basename(os.path.abspath(episode)), "items": []}
    with open(p) as f:
        return json.load(f)


def save(episode, data):
    p = manifest_path(episode)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, p)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "item"


def add_item(episode, file, kind, source_url, publisher, official, usage_basis, attribution_text,
             attributed_to=None, time_range=None, derived_from=None, item_id=None, notes=None, captured_at=None, plan_asset_id=None):
    """Register one file. Returns the stored record. Raises ValueError on bad input."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if usage_basis not in USAGE_BASES:
        raise ValueError(f"usage_basis must be one of {sorted(USAGE_BASES)}")
    if not publisher:
        raise ValueError("publisher is required")
    path = os.path.abspath(file)
    if not os.path.isfile(path):
        raise ValueError(f"file not found: {file}")
    data = load(episode)
    item_id = item_id or slug(os.path.splitext(os.path.basename(path))[0])
    if any(i["id"] == item_id for i in data["items"]):
        raise ValueError(f"id already in manifest: {item_id} (pass --id to choose another)")
    rec = {
        "id": item_id,
        "kind": kind,
        "source_url": source_url,
        "publisher": publisher,
        "official": bool(official),
        "attributed_to": attributed_to or (publisher if official else None),
        "captured_at": captured_at or now(),
        "usage_basis": usage_basis,
        "attribution_text": attribution_text,
        "local_path": os.path.relpath(path, os.path.abspath(episode)),
        "sha256": sha256(path),
        **probe(path),
        "time_range": time_range,
        "derived_from": derived_from,
        "plan_asset_id": plan_asset_id,
        "notes": notes,
        "sid_ok_required": (not official) or usage_basis == "unclear",
        "sid_ok": None,
    }
    log = os.path.splitext(path)[0] + ".cursor.json"   # click log from screen_record.py, used by cursor_zoom.py
    if kind == "screen-recording" and os.path.isfile(log):
        rec["cursor_log"] = os.path.relpath(log, os.path.abspath(episode))
        rec["cursor_log_sha256"] = sha256(log)
    data["items"].append(rec)
    save(episode, data)
    return rec


def check(episode):
    """Return (errors, warnings) lists of strings."""
    errors, warnings = [], []
    data = load(episode)
    base = os.path.abspath(episode)
    ids = set()
    for it in data["items"]:
        tag = it.get("id", "?")
        if tag in ids:
            errors.append(f"{tag}: duplicate id")
        ids.add(tag)
        p = os.path.normpath(os.path.join(base, it.get("local_path") or ""))
        if not it.get("local_path") or not os.path.isfile(p):
            errors.append(f"{tag}: file missing at {it.get('local_path')}")
        elif sha256(p) != it.get("sha256"):
            errors.append(f"{tag}: sha256 changed since capture (file was modified or replaced)")
        if it.get("usage_basis") not in USAGE_BASES:
            errors.append(f"{tag}: usage_basis missing or unknown")
        if not it.get("publisher"):
            errors.append(f"{tag}: publisher missing")
        if not isinstance(it.get("official"), bool):
            errors.append(f"{tag}: official flag missing")
        if not it.get("source_url") and it.get("kind") != "screen-recording":
            warnings.append(f"{tag}: no source_url")
        if it.get("usage_basis") == "reference-only":
            warnings.append(f"{tag}: reference-only, not cleared for the cut")
        elif it.get("sid_ok_required") and not it.get("sid_ok"):
            why = "third-party material" if not it.get("official") else "usage basis unclear"
            errors.append(f"{tag}: {why} needs Sid's OK (run sid-ok with his exact words) or mark reference-only")
        if it.get("kind") != "logo" and not it.get("attributed_to"):
            warnings.append(f"{tag}: attributed_to empty; confirm which company shipped what is shown")
        if it.get("kind") in ("video-clip", "screenshot", "scroll-pan") and not it.get("attribution_text"):
            warnings.append(f"{tag}: no on-screen attribution_text")
        if it.get("cursor_log"):
            lp = os.path.normpath(os.path.join(base, it["cursor_log"]))
            if not os.path.isfile(lp):
                warnings.append(f"{tag}: cursor log missing at {it['cursor_log']} (no cursor zoom possible)")
            elif sha256(lp) != it.get("cursor_log_sha256"):
                warnings.append(f"{tag}: cursor log changed since registration")
    return errors, warnings


def cmd_add(a):
    rec = add_item(a.episode, a.file, a.kind, a.source_url, a.publisher, a.official, a.usage_basis, a.attribution,
                   a.attributed_to, a.time_range, a.derived_from, a.id, a.notes, a.captured_at, a.plan_asset)
    print(json.dumps(rec, indent=2))
    if rec["sid_ok_required"]:
        print(f"NOTE: {rec['id']} needs Sid's OK before it can be used in the cut.", file=sys.stderr)


def cmd_list(a):
    data = load(a.episode)
    if a.json:
        print(json.dumps(data, indent=2))
        return
    if not data["items"]:
        print("(no items)")
    for it in data["items"]:
        dims = f"{it.get('width')}x{it.get('height')}" if it.get("width") else "-"
        dur = f"{it['duration_s']}s" if it.get("duration_s") else ""
        flag = " [needs Sid OK]" if it.get("sid_ok_required") and not it.get("sid_ok") else ""
        print(f"{it['id']:<32} {it['kind']:<16} {it['publisher']:<18} {it['usage_basis']:<20} {dims:<10} {dur}{flag}")


def cmd_verify(a):
    errors, warnings = check(a.episode)
    n = len(load(a.episode)["items"])
    if a.json:
        print(json.dumps({"items": n, "ok": not errors, "errors": errors, "warnings": warnings}, indent=2))
    else:
        for e in errors:
            print("ERROR  " + e)
        for w in warnings:
            print("WARN   " + w)
        print(f"{n} items, {len(errors)} errors, {len(warnings)} warnings: {'PASS' if not errors else 'FAIL'}")
    sys.exit(1 if errors else 0)


def cmd_sid_ok(a):
    if not a.sid_said.strip():
        sys.exit("--sid-said must carry Sid's exact words")
    data = load(a.episode)
    for it in data["items"]:
        if it["id"] == a.id:
            it["sid_ok"] = {"sid_said": a.sid_said, "at": now()}
            save(a.episode, data)
            print(f"recorded Sid's OK for {a.id}")
            return
    sys.exit(f"no item {a.id}")


def self_test():
    if not shutil.which("ffmpeg"):
        sys.exit("self-test needs ffmpeg")
    with tempfile.TemporaryDirectory() as tmp:
        ep = os.path.join(tmp, "VID-test")
        d = os.path.join(ep, "assets", "broll", "clips")
        os.makedirs(d)
        mp4, png = os.path.join(d, "demo.mp4"), os.path.join(d, "shot.png")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=2",
                        "-pix_fmt", "yuv420p", mp4], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=390x844:duration=1",
                        "-frames:v", "1", png], check=True)
        r = add_item(ep, mp4, "video-clip", "https://www.youtube.com/watch?v=TEST", "Example Co", True,
                     "news-commentary", "Video: Example Co", time_range="00:00:01-00:00:03")
        assert r["width"] == 320 and r["height"] == 180 and abs(r["duration_s"] - 2.0) < 0.1, r
        assert not r["sid_ok_required"]
        s = add_item(ep, png, "screenshot", "https://example.com/blog", "Example Co", True, "own-capture",
                     "Source: example.com")
        assert s["duration_s"] is None and s["height"] == 844, s
        try:
            add_item(ep, png, "screenshot", "x", "Example Co", True, "own-capture", "x")
            raise AssertionError("duplicate id accepted")
        except ValueError:
            pass
        errors, _ = check(ep)
        assert not errors, errors
        rec_mp4 = os.path.join(d, "screen.mp4")
        shutil.copy(mp4, rec_mp4)
        with open(os.path.join(d, "screen.cursor.json"), "w") as f:
            json.dump({"version": 1, "samples": []}, f)
        c = add_item(ep, rec_mp4, "screen-recording", None, "Creator", True, "own-capture", None)
        assert c["cursor_log"].endswith("screen.cursor.json") and c["cursor_log_sha256"], c
        os.remove(os.path.join(d, "screen.cursor.json"))
        assert any("cursor log missing" in w for w in check(ep)[1]), check(ep)
        t = add_item(ep, mp4, "video-clip", "https://www.youtube.com/watch?v=CREATOR", "Some Creator", False,
                     "news-commentary", "Video: Some Creator", item_id="creator-clip")
        assert t["sid_ok_required"]
        errors, _ = check(ep)
        assert any("creator-clip" in e and "Sid's OK" in e for e in errors), errors
        data = load(ep)
        for it in data["items"]:
            if it["id"] == "creator-clip":
                it["sid_ok"] = {"sid_said": "ok use it", "at": now()}
        save(ep, data)
        errors, _ = check(ep)
        assert not errors, errors
        with open(png, "ab") as f:
            f.write(b"tamper")
        errors, _ = check(ep)
        assert any("sha256 changed" in e for e in errors), errors
        os.remove(mp4)
        errors, _ = check(ep)
        assert sum("file missing" in e for e in errors) == 2, errors
    print("broll_manifest self-test: PASS (add+probe, duplicate id, cursor log beside a screen recording, "
          "third-party gate, sid-ok, tamper, missing file)")


def main():
    if "--self-test" in sys.argv:
        self_test()
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add", help="register a file with provenance")
    p.add_argument("episode")
    p.add_argument("file")
    p.add_argument("--kind", required=True, choices=KINDS)
    p.add_argument("--source-url", default=None)
    p.add_argument("--publisher", required=True, help="who published the source (channel, company, site)")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--official", dest="official", action="store_true", help="the company's own material")
    g.add_argument("--third-party", dest="official", action="store_false", help="anyone else; needs Sid's OK")
    p.add_argument("--usage-basis", required=True, choices=sorted(USAGE_BASES))
    p.add_argument("--attribution", default=None, help="on-screen credit text, e.g. 'Video: OpenAI'")
    p.add_argument("--attributed-to", default=None, help="company that actually shipped what is shown (verified)")
    p.add_argument("--time-range", default=None, help="source range, e.g. 00:01:05-00:01:12")
    p.add_argument("--derived-from", default=None, help="id of the item this was cut or reframed from")
    p.add_argument("--captured-at", default=None)
    p.add_argument("--plan-asset", default=None, help="asset_id in short-visual-plan.json this fills")
    p.add_argument("--id", default=None)
    p.add_argument("--notes", default=None)
    p.set_defaults(fn=cmd_add)
    p = sub.add_parser("list")
    p.add_argument("episode")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser("verify")
    p.add_argument("episode")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("sid-ok", help="record Sid's exact words approving a third-party or unclear item")
    p.add_argument("episode")
    p.add_argument("id")
    p.add_argument("--sid-said", required=True)
    p.set_defaults(fn=cmd_sid_ok)
    a = ap.parse_args()
    try:
        a.fn(a)
    except ValueError as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
