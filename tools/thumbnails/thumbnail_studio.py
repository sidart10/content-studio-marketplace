#!/usr/bin/env python3
"""Maintain the thumbnail studio (workspace/4-Resources/thumbnail-studio).

Commands:
  sync                 copy every ledger-"yes" image of Sid into likeness/approved/
  add-compositing PNG --from LEDGER_PATH_OR_KEY [--upscaler TEXT]
                       register a 4x black-background compositing source; refuses
                       unless its ledger item is "yes"
  add-prop PNG --desc TEXT --prompt TEXT --model TEXT [--cost USD]
                       copy a generated prop (no people, no text) into props/ and record how it was made
  final VID CONCEPT --slot a|b|c [--render PNG] [--sid-said "his words"]
                       register a final; refuses if the render's checks fail or
                       Sid has not picked it (review page, or his words in chat)
  result VID --winner SLOT [--note TEXT] [--share 0.41]
                       record YouTube Test & Compare results
  spend USD --what TEXT [--video VID]
                       log paid generation cost
  catalog              regenerate catalog.md, catalog.json and studio.db (SQLite)
  names [--fix]        check every studio path against references/naming.md; --fix renames
                       (lowercases, moves replaced finals to finals/_replaced/) and logs each rename

history.jsonl is append-only and written only through these scripts.
catalog.md / catalog.json / studio.db are generated; never hand-edit them.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.realpath(__file__))
from tools.thumbnails import studio_lib as L  # noqa: E402

def _studio() -> str:
    return L.studio_dir()


def _props_reg() -> str:
    return os.path.join(_studio(), "props", "props.yaml")


IMG = (".png", ".jpg", ".jpeg", ".webp")


def __getattr__(name: str):
    if name == "STUDIO":
        return _studio()
    if name == "PROPS_REG":
        return _props_reg()
    raise AttributeError(name)


def files(rel, top_only=False):
    base = os.path.join(_studio(), rel)
    out = []
    for dirpath, dirs, names in os.walk(base, followlinks=False):
        dirs[:] = [] if top_only else [d for d in dirs if not d.startswith((".", "_"))]
        out += [os.path.relpath(os.path.join(dirpath, n), _studio()) for n in names if n.lower().endswith(IMG)]
    return sorted(out)


# ---------- likeness ----------

def cmd_sync(_):
    d = L.ledger()
    dst_dir = os.path.join(_studio(), "likeness/approved")
    os.makedirs(dst_dir, exist_ok=True)
    added = 0
    for key, item in d["items"].items():
        if item.get("kind") != "generated" or item.get("label") != "yes":
            continue
        if item.get("library_path") and os.path.exists(item["library_path"]):
            continue
        src = item["path"]
        if not os.path.exists(src):
            print("missing source:", src, file=sys.stderr)
            continue
        stem, ext = os.path.splitext(os.path.basename(src))
        dst = os.path.join(dst_dir, f"{stem}--{key[:6]}{ext}")
        shutil.copy2(src, dst)
        item["library_path"] = dst
        added += 1
    import fcntl
    with open(L.LEDGER + ".lock", "w") as lk:   # same lock and atomic replace as likeness_review.py
        fcntl.flock(lk, fcntl.LOCK_EX)
        fresh = L.ledger()                       # re-read so a rating made meanwhile isn't lost
        for key, item in d["items"].items():
            if item.get("library_path") and key in fresh["items"]:
                fresh["items"][key]["library_path"] = item["library_path"]
        tmp = L.LEDGER + ".tmp"
        with open(tmp, "w") as f:
            json.dump(fresh, f, indent=1)
        os.replace(tmp, L.LEDGER)
    print(f"synced {added} new approved image(s)")


def cmd_add_compositing(a):
    items = L.ledger()["items"]
    key = a.src if a.src in items else next((k for k, i in items.items() if os.path.abspath(i["path"]) == os.path.abspath(a.src)), None)
    if not key:
        raise SystemExit(f"{a.src} is not in the likeness ledger. Register it with likeness_review.py add first.")
    if items[key].get("label") != "yes":
        raise SystemExit(f"ledger item {key} is {items[key].get('label')!r}, not 'yes'. Only approved images become compositing sources.")
    stem = os.path.splitext(os.path.basename(items[key]["path"]))[0]
    dst = os.path.join(L.COMPOSITING, f"{stem}-4x.png")
    shutil.copy2(a.png, dst)
    reg = L.comp_sources()
    reg[os.path.basename(dst)] = {"ledger_key": key, "ledger_path": items[key]["path"], "label_at_registration": "yes",
                                  "upscaler": a.upscaler, "sha256": L.sha(dst), "registered": L.now()[:10]}
    json.dump(reg, open(L.COMP_SOURCES, "w"), indent=1)
    L.log_event("compositing", file=L.rel(dst), ledger_key=key)
    print(dst)


# ---------- props ----------

def cmd_add_prop(a):
    props_reg = _props_reg()
    reg = yaml.safe_load(open(props_reg)) if os.path.exists(props_reg) else {"props": {}}
    dst = os.path.join(_studio(), "props", os.path.basename(a.png))
    if os.path.abspath(a.png) != dst:
        shutil.copy2(a.png, dst)
    reg["props"][os.path.basename(dst)] = {"description": a.desc, "prompt": a.prompt, "model": a.model,
                                           "cost_usd": a.cost, "added": L.now()[:10], "sha256": L.sha(dst)}
    yaml.safe_dump(reg, open(props_reg, "w"), sort_keys=False, allow_unicode=True, width=120)
    L.log_event("prop", file=L.rel(dst), model=a.model, cost_usd=a.cost)
    print(dst)


# ---------- finals ----------

def export_upload(src, dst):
    """Strip metadata; keep under YouTube's 2 MB limit."""
    subprocess.run(["magick", src, "-strip", "-define", "png:compression-level=9", dst], check=True)
    if os.path.getsize(dst) > 2 * 1024 * 1024:
        jpg = os.path.splitext(dst)[0] + ".jpg"
        os.remove(dst)
        subprocess.run(["magick", src, "-strip", "-quality", "92", jpg], check=True)
        return jpg
    return dst


def unique_path(path):
    """path, or path with -2, -3 ... so nothing is ever overwritten."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{stem}-{n}{ext}"):
        n += 1
    return f"{stem}-{n}{ext}"


def cmd_final(a):
    import tempfile
    from tools.thumbnails.checks import check_thumbnail
    slot = a.slot.lower()
    if slot not in L.SLOTS:
        raise SystemExit(f"slot must be one of {L.SLOTS}")
    if a.render:
        render = L.rel(a.render if os.path.isabs(a.render) else
                       (os.path.abspath(a.render) if os.path.exists(a.render) else L.studio_path(a.render)))
        ev = L.render_event(a.video, render)
        if ev and ev["concept"] != a.concept:
            raise SystemExit(f"{render} is a render of '{ev['concept']}', not '{a.concept}'")
    else:
        ev = L.latest_renders(a.video).get(a.concept)
        render = ev and ev["render"]
    if not ev:
        raise SystemExit(f"no render of '{a.concept}' for {a.video}. Make it with make_thumbnail.py first.")
    src = os.path.join(_studio(), render)
    if not os.path.exists(src) or L.sha(src) != ev["sha256"]:
        raise SystemExit(f"{render} is missing or changed since it was rendered; re-render it with make_thumbnail.py")

    # Sid's pick must be for this exact image
    dec = L.decisions(a.video).get(render)
    picked = dec and dec["decision"] == "pick" and dec.get("sha256", ev["sha256"]) == ev["sha256"] and dec["at"] >= ev["at"]
    if not picked and not a.sid_said:
        raise SystemExit("Sid has not picked this exact render. Show him the review board "
                         "(review_board.py serve), or pass --sid-said with his exact words.")

    # re-run every check now, against the current ledger and logo kit
    spec = yaml.safe_load(open(os.path.join(_studio(), ev["spec"])))
    if str(spec.get("slot", slot)).lower() != slot:
        print(f"note: spec says slot {spec.get('slot')}, registering as {slot}")
    stem = os.path.splitext(os.path.basename(src))[0]
    layers = os.path.join(os.path.dirname(src), ".layers")
    helpers = {k: os.path.join(layers, f"{stem}.{k}.png") for k in ("base", "text", "overlay", "subject", "plate")}
    checks = check_thumbnail.check(src, spec, {k: p for k, p in helpers.items() if os.path.exists(p)})
    if checks["overall"] == "fail":
        bad = [f"{r['check']}: {r['message']}" for r in checks["results"] if r["status"] == "fail"]
        raise SystemExit("checks fail now, fix these first:\n  " + "\n  ".join(bad))

    vdir = L.video_dir(a.video)
    fdir, udir, rdir = os.path.join(vdir, "finals"), os.path.join(vdir, L.UPLOAD_DIR), os.path.join(vdir, "finals", "_replaced")
    for d in (fdir, udir, rdir):
        os.makedirs(d, exist_ok=True)
    name = f"{slot}-{a.concept}.png"
    today = L.now()[:10]

    # 1. stage the new files first: if export fails, nothing has been touched
    with tempfile.TemporaryDirectory(dir=vdir) as tmp:
        staged_final = os.path.join(tmp, name)
        shutil.copy2(src, staged_final)
        staged_up = export_upload(src, os.path.join(tmp, "upload-" + name))
        # 2. move every earlier file in this slot aside (never delete, never overwrite)
        reg_path = os.path.join(fdir, "finals.json")
        reg = json.load(open(reg_path)) if os.path.exists(reg_path) else {"video": a.video, "finals": []}
        for old in sorted(os.listdir(fdir)):
            if old.startswith(f"{slot}-") and old.endswith((".png", ".jpg")):
                dst = unique_path(os.path.join(rdir, f"{today}-{old}"))
                os.rename(os.path.join(fdir, old), dst)
                for e in reg["finals"]:
                    if e["file"] == old:
                        e["file"] = os.path.relpath(dst, fdir)
                        e["replaced"] = today
                L.log_event("rename", old=L.rel(os.path.join(fdir, old)), new=L.rel(dst), reason=f"slot {slot} replaced")
        # an earlier final in this slot whose file is already gone (lost in a machine move) is still replaced
        for e in reg["finals"]:
            if e.get("slot") == slot and not e.get("replaced") and not os.path.exists(os.path.join(fdir, e["file"])):
                e["replaced"] = today
                e["replaced_note"] = "file was missing when the slot was replaced"
        for old in sorted(os.listdir(udir)):
            if old.startswith(f"{slot}-"):
                dst = unique_path(os.path.join(rdir, f"{today}-upload-{old}"))
                os.rename(os.path.join(udir, old), dst)
                L.log_event("rename", old=L.rel(os.path.join(udir, old)), new=L.rel(dst), reason=f"slot {slot} replaced")
        # 3. swap the staged files in
        final_path = os.path.join(fdir, name)
        up = os.path.join(udir, os.path.basename(staged_up)[len("upload-"):])
        os.rename(staged_final, final_path)
        os.rename(staged_up, up)

    note = f'Sid: "{a.sid_said}"' if a.sid_said else f"picked on the review page {dec['at']}" + (f": {dec['note']}" if dec.get("note") else "")
    reg["finals"].append({"file": name, "slot": slot, "render": render, "sha256": ev["sha256"],
                          "registered": today, "note": note, "checks": checks["overall"]})
    json.dump(reg, open(reg_path, "w"), indent=1)
    L.log_event("final", video=a.video, concept=a.concept, slot=slot, render=render, sha256=ev["sha256"],
                upload=L.rel(up), approval=note, checks=checks["overall"])
    print(up)


def cmd_result(a):
    L.log_event("ab-result", video=a.video, winner=a.winner, share=a.share, note=a.note or "")
    print(f"recorded: {a.video} winner {a.winner}")


def cmd_rename_text(a):
    """Replace provider/tool wording in ledger `method` notes and history `what`/`provider` text.

    Verdicts, labels, paths and hashes are never touched. Needs Sid's words; logs a `rename` event.
    """
    if a.old == a.new or not a.old:
        sys.exit("rename-text: --from must be non-empty and differ from --to")
    import fcntl
    with open(L.LEDGER + ".lock", "w") as lk:   # same lock and atomic replace as likeness_review.py
        fcntl.flock(lk, fcntl.LOCK_EX)
        ledger = json.load(open(L.LEDGER))
        n_ledger = 0
        for item in ledger.get("items", {}).values():
            m = item.get("method")
            if isinstance(m, str) and a.old in m:
                item["method"] = m.replace(a.old, a.new)
                n_ledger += 1
        tmp = L.LEDGER + ".tmp"
        with open(tmp, "w") as f:
            json.dump(ledger, f, indent=1)
        os.replace(tmp, L.LEDGER)
    lines, n_hist = [], 0
    for line in open(L.HISTORY):
        if line.strip():
            ev = json.loads(line)
            hit = False
            for k in ("what", "provider"):
                if isinstance(ev.get(k), str) and a.old in ev[k]:
                    ev[k] = ev[k].replace(a.old, a.new)
                    hit = True
            n_hist += hit
            line = json.dumps(ev, ensure_ascii=False) + "\n"
        lines.append(line)
    tmp = L.HISTORY + ".tmp"
    with open(tmp, "w") as f:
        f.writelines(lines)
    os.replace(tmp, L.HISTORY)
    L.log_event("rename", old=a.old, new=a.new, ledger_methods=n_ledger, history_events=n_hist, sid_said=a.sid_said)
    print(f"renamed '{a.old}' -> '{a.new}': {n_ledger} ledger method notes, {n_hist} history events")


def cmd_spend(a):
    L.log_event("spend", usd=a.usd, what=a.what, video=a.video)
    total = sum(e.get("usd", 0) for e in L.events(kind="spend"))
    print(f"logged ${a.usd:.2f}; studio total ${total:.2f}")


# ---------- catalog ----------

def build_db(path, cat, items, logos):
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    c = db.cursor()
    c.executescript("""
    CREATE TABLE likeness(key TEXT PRIMARY KEY, path TEXT, kind TEXT, method TEXT, label TEXT, note TEXT, library_path TEXT, added TEXT);
    CREATE TABLE compositing(file TEXT PRIMARY KEY, ledger_key TEXT, label TEXT, upscaler TEXT);
    CREATE TABLE refs(path TEXT PRIMARY KEY);
    CREATE TABLE props(file TEXT PRIMARY KEY, description TEXT, model TEXT, prompt TEXT, cost_usd REAL);
    CREATE TABLE logos(slug TEXT PRIMARY KEY, name TEXT, alias_of TEXT, variants TEXT, license TEXT);
    CREATE TABLE concepts(video TEXT, concept TEXT, template TEXT, idea TEXT, title TEXT, spec TEXT, PRIMARY KEY(video, concept));
    CREATE TABLE events(at TEXT, event TEXT, video TEXT, concept TEXT, render TEXT, data TEXT);
    CREATE VIEW renders AS SELECT at, video, concept, json_extract(data,'$.version') AS version, render,
        json_extract(data,'$.checks') AS checks, json_extract(data,'$.template') AS template FROM events WHERE event='render';
    CREATE VIEW decisions AS SELECT at, video, render, json_extract(data,'$.decision') AS decision,
        json_extract(data,'$.note') AS note FROM events WHERE event='decision';
    CREATE VIEW finals AS SELECT at, video, concept, json_extract(data,'$.slot') AS slot, render,
        json_extract(data,'$.approval') AS approval FROM events WHERE event='final';
    CREATE VIEW ab_results AS SELECT at, video, json_extract(data,'$.winner') AS winner,
        json_extract(data,'$.share') AS share, json_extract(data,'$.note') AS note FROM events WHERE event='ab-result';
    """)
    for k, i in items.items():
        c.execute("INSERT INTO likeness VALUES(?,?,?,?,?,?,?,?)", (k, i.get("path"), i.get("kind"), i.get("method"),
                  i.get("label"), i.get("note"), i.get("library_path"), i.get("added")))
    for f, s in L.comp_sources().items():
        c.execute("INSERT INTO compositing VALUES(?,?,?,?)", (f, s["ledger_key"], items.get(s["ledger_key"], {}).get("label"), s.get("upscaler")))
    for p in cat["refs_real"]:
        c.execute("INSERT INTO refs VALUES(?)", (p,))
    props_reg = _props_reg()
    reg = (yaml.safe_load(open(props_reg)) or {}).get("props", {}) if os.path.exists(props_reg) else {}
    for p in cat["props"]:
        r = reg.get(os.path.basename(p), {})
        c.execute("INSERT INTO props VALUES(?,?,?,?,?)", (p, r.get("description"), r.get("model"), r.get("prompt"), r.get("cost_usd")))
    for slug, m in logos.items():
        variants = sorted(f.split(f"{slug}-", 1)[1][:-4] for f in os.listdir(os.path.join(L.LOGOS, slug))
                          if f.startswith(f"{slug}-") and f.endswith(".png")) if os.path.isdir(os.path.join(L.LOGOS, slug)) else []
        c.execute("INSERT INTO logos VALUES(?,?,?,?,?)", (slug, m.get("name"), m.get("alias_of"), ",".join(variants), m.get("license")))
    for v, info in cat["videos"].items():
        for con in info["concepts"]:
            c.execute("INSERT INTO concepts VALUES(?,?,?,?,?,?)", (v, con["concept"], con.get("template"), con.get("idea"), con.get("title"), con["spec"]))
    for ev in L.events():
        c.execute("INSERT INTO events VALUES(?,?,?,?,?,?)", (ev["at"], ev["event"], ev.get("video"), ev.get("concept"), ev.get("render"), json.dumps(ev)))
    db.commit()
    db.close()


def cmd_catalog(_):
    items = L.ledger()["items"]
    approved = [i for i in items.values() if i.get("kind") == "generated" and i.get("label") == "yes"]
    unrated = [i["path"] for i in items.values() if not i.get("label")]
    logos = L.logo_manifest()
    videos = {}
    for v in sorted(os.listdir(L.VIDEOS)) if os.path.isdir(L.VIDEOS) else []:
        vdir = L.video_dir(v)
        if not os.path.isdir(vdir):
            continue
        concepts = []
        for f in sorted(os.listdir(os.path.join(vdir, "concepts"))) if os.path.isdir(os.path.join(vdir, "concepts")) else []:
            if f.endswith(".yaml"):
                s = yaml.safe_load(open(os.path.join(vdir, "concepts", f)))
                concepts.append({"concept": s["concept"], "template": s.get("template"), "idea": s.get("idea"),
                                 "title": s.get("title"), "slot": s.get("slot"), "spec": L.rel(os.path.join(vdir, "concepts", f))})
        latest = L.latest_renders(v)
        decs = L.decisions(v)
        # `final` re-runs the checks against the current spec and ledger; prefer that newer result
        final_checks = {e["render"]: e["checks"] for e in L.events(v, "final") if e.get("checks") and e.get("sha256") == (latest.get(e.get("concept")) or {}).get("sha256")}
        reg = os.path.join(vdir, "finals", "finals.json")
        videos[v] = {
            "concepts": concepts,
            "latest_renders": {k: {"render": e["render"], "checks": final_checks.get(e["render"], e["checks"]), "decision": decs.get(e["render"], {}).get("decision")} for k, e in latest.items()},
            "finals": json.load(open(reg))["finals"] if os.path.exists(reg) else [],
            "upload": sorted(os.listdir(os.path.join(vdir, L.UPLOAD_DIR))) if os.path.isdir(os.path.join(vdir, L.UPLOAD_DIR)) else [],
            "ab_results": [e for e in L.events(v, "ab-result")],
        }
    spend = sum(e.get("usd", 0) for e in L.events(kind="spend"))
    cat = {
        "generated": L.now(),
        "likeness": {
            "ledger": "likeness/ledger.json",
            "rated_generated": sum(1 for i in items.values() if i.get("kind") == "generated" and i.get("label")),
            "approved_generated": len(approved),
            "unrated": unrated,
            "approved_library": files("likeness/approved"),
            "compositing_sources": sorted(L.comp_sources()),
        },
        "refs_real": files("refs/real"),
        "refs_shoot_originals": os.path.realpath(os.path.join(_studio(), "refs/shoot-2026-10-originals")),
        "props": files("props", top_only=True),
        "logos": {"kit": "logos/ (= ../third-party-logos)", "count": len(logos), "slugs": sorted(logos)},
        "templates": sorted(f for f in os.listdir(os.path.join(_studio(), "templates")) if f.endswith(".html")) if os.path.isdir(os.path.join(_studio(), "templates")) else [],
        "research": sorted(os.listdir(os.path.join(_studio(), "research"))) if os.path.isdir(os.path.join(_studio(), "research")) else [],
        "videos": videos,
        "spend_logged_usd": round(spend, 2),
    }
    json.dump(cat, open(os.path.join(_studio(), "catalog.json"), "w"), indent=1)
    build_db(os.path.join(_studio(), "studio.db"), cat, items, logos)

    lk = cat["likeness"]
    M = ["<!-- Generated by thumbnail_studio.py catalog. Do not hand-edit. -->",
         "# Thumbnail studio catalog", "", f"Generated {cat['generated']}. Query everything with `sqlite3 studio.db`.", "",
         "## Likeness (images of Sid)",
         f"- Ledger `likeness/ledger.json`: {lk['approved_generated']} generated images approved of {lk['rated_generated']} rated.",
         f"- Approved library `likeness/approved/`: {len(lk['approved_library'])} images.",
         f"- Compositing sources (black background, 4x, ledger-linked): {len(lk['compositing_sources'])}"]
    M += [f"  - `likeness/compositing/{f}`" for f in lk["compositing_sources"]]
    if unrated:
        M.append(f"- **Waiting for Sid's rating: {len(unrated)}**")
        M += [f"  - `{p}`" for p in unrated]
    M += ["", "## Real reference photos", f"- {len(cat['refs_real'])} curated photos in `refs/real/`.",
          f"- Raw shoot originals: `{cat['refs_shoot_originals']}` (linked, not copied).",
          "", "## Props", *[f"- `{p}`" for p in cat["props"]],
          "", f"## Logos", f"- {len(logos)} brands in `logos/`: " + ", ".join(sorted(logos)),
          "", "## Legacy layouts", *[f"- `templates/{t}`" for t in cat["templates"]],
          "", "## Videos"]
    for v, info in videos.items():
        M.append(f"### {v}")
        for con in info["concepts"]:
            r = info["latest_renders"].get(con["concept"], {})
            M.append(f"- **{con['concept']}** ({con['template']}): {con['idea']}")
            if r:
                M.append(f"  - latest `{r['render']}`: checks {r['checks']}, Sid: {r['decision'] or 'not reviewed'}")
        if info["upload"]:
            M.append("- Upload set: " + ", ".join(f"`{L.UPLOAD_DIR}/{u}`" for u in info["upload"]))
        for e in info["ab_results"]:
            M.append(f"- Test & Compare winner: {e['winner']} {e.get('share') or ''} {e.get('note', '')}")
    M += ["", f"## Spend", f"- Logged paid generation: ${spend:.2f} (see `spend` events in history.jsonl)."]
    bad = []
    try:
        cmd_names(argparse.Namespace(fix=False))
    except SystemExit:
        bad = ["run `thumbnail_studio.py names` for the list"]
    if bad:
        M += ["", "## Naming", "- **Some paths break references/naming.md**: " + bad[0]]
    open(os.path.join(_studio(), "catalog.md"), "w").write("\n".join(M) + "\n")
    print(os.path.join(_studio(), "catalog.md"))


SKIP_NAMES = ("refs/real", "likeness/approved", "_archive", ".layers", ".mattes", "refs/shoot-2026-10-originals")
RENAMES = {"UPLOAD-THESE": L.UPLOAD_DIR, "WORKFLOW.md": "workflow.md"}


def wanted_name(rel, name):
    """The convention-conforming name for a studio path, or None if it already conforms."""
    if os.path.dirname(rel) == "videos":
        return None if not L.check_name(name, "video") else None  # video ids are fixed by the project
    if name in RENAMES:
        return RENAMES[name]
    parts = rel.split("/")
    if len(parts) == 3 and parts[0] == "style-refs":
        return None  # outside thumbnails keep their YouTube video id, which is case-sensitive
    if len(parts) == 4 and parts[0] == "videos" and parts[2] == "finals" and name.lower().endswith((".png", ".jpg")):
        # finals/ root holds only system finals: <slot>-<concept>.png for a concept with a spec
        # system finals are the files `final` registered (their finals.json entry names a render)
        reg_path = os.path.join(L.video_dir(parts[1]), "finals", "finals.json")
        system = {f["file"].lower() for f in json.load(open(reg_path))["finals"] if f.get("render")} if os.path.exists(reg_path) else set()
        if name.lower() in system:
            return None if name == name.lower() else name.lower()
        legacy = name.lower()
        r = __import__("re").match(r"^replaced-(\d{4}-\d{2}-\d{2})-(.*)$", legacy)
        if r:
            return os.path.join("_replaced", f"{r.group(1)}-{r.group(2)}")
        return os.path.join("_legacy", legacy)
    if L.check_name(name) is None:
        return None
    m = __import__("re").match(r"^replaced-(\d{4}-\d{2}-\d{2})-(.*)$", name)
    if m:
        return os.path.join("_replaced", f"{m.group(1)}-{m.group(2).lower()}")
    return name.lower().replace("_", "-")


def cmd_names(a):
    studio = _studio()
    todo = []
    for d, dirs, fs in os.walk(studio, topdown=True):
        reld = os.path.relpath(d, studio)
        if any(reld == s or reld.startswith(s + "/") for s in SKIP_NAMES):
            dirs[:] = []
            continue
        for n in sorted(dirs + fs):
            rel = os.path.normpath(os.path.join(reld, n))
            if os.path.islink(os.path.join(d, n)) and n != "logos":
                continue
            want = wanted_name(rel, n)
            if want and want != n:
                todo.append((rel, os.path.normpath(os.path.join(reld, want))))
    if not todo:
        print("all studio names follow references/naming.md")
        return
    for old, new in todo:
        print(f"{'renamed' if a.fix else 'rename'}  {old}  ->  {new}")
    if not a.fix:
        print(f"{len(todo)} path(s) break the convention; run `names --fix` to rename them")
        raise SystemExit(1)
    # deepest first so folder renames don't invalidate child paths
    for old, new in sorted(todo, key=lambda t: -t[0].count("/")):
        src, dst = os.path.join(studio, old), os.path.join(studio, new)
        if os.path.exists(dst) and not os.path.samefile(src, dst):  # macOS: case-only renames hit the same file
            raise SystemExit(f"stopped: {new} already exists")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".renaming"   # two steps: macOS treats case-only renames as the same file
        os.rename(src, tmp)
        os.rename(tmp, dst)
        L.log_event("rename", old=old, new=new)
    for v in os.listdir(L.VIDEOS):
        reg_path = os.path.join(L.video_dir(v), "finals", "finals.json")
        if os.path.exists(reg_path):
            reg = json.load(open(reg_path))
            fdir = os.path.dirname(reg_path)
            by_sha = {}
            for d, _, fs in os.walk(fdir):
                for n in fs:
                    if n.endswith((".png", ".jpg")):
                        by_sha.setdefault(L.sha(os.path.join(d, n)), os.path.relpath(os.path.join(d, n), fdir))
            for f in reg["finals"]:
                if f.get("sha256") in by_sha:      # follow the exact file, wherever it now lives
                    f["file"] = by_sha[f["sha256"]]
                else:
                    want = wanted_name(f"videos/{v}/finals/{f['file']}", f["file"])
                    if want:
                        f["file"] = want
                if f.get("slot"):
                    f["slot"] = f["slot"].lower()
            json.dump(reg, open(reg_path, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("sync").set_defaults(f=cmd_sync)
    sp.add_parser("catalog").set_defaults(f=cmd_catalog)
    x = sp.add_parser("names")
    x.add_argument("--fix", action="store_true")
    x.set_defaults(f=cmd_names)
    x = sp.add_parser("add-compositing")
    x.add_argument("png")
    x.add_argument("--from", dest="src", required=True)
    x.add_argument("--upscaler", default="fal-ai/esrgan RealESRGAN_x4plus, face=False")
    x.set_defaults(f=cmd_add_compositing)
    x = sp.add_parser("add-prop")
    x.add_argument("png")
    x.add_argument("--desc", required=True)
    x.add_argument("--prompt", required=True)
    x.add_argument("--model", required=True)
    x.add_argument("--cost", type=float)
    x.set_defaults(f=cmd_add_prop)
    x = sp.add_parser("final")
    x.add_argument("video")
    x.add_argument("concept")
    x.add_argument("--slot", required=True)
    x.add_argument("--render")
    x.add_argument("--sid-said")
    x.set_defaults(f=cmd_final)
    x = sp.add_parser("result")
    x.add_argument("video")
    x.add_argument("--winner", required=True)
    x.add_argument("--share", type=float)
    x.add_argument("--note")
    x.set_defaults(f=cmd_result)
    x = sp.add_parser("spend")
    x.add_argument("usd", type=float)
    x.add_argument("--what", required=True)
    x.add_argument("--video")
    x.set_defaults(f=cmd_spend)
    x = sp.add_parser("rename-text", help="rename a provider/tool name in ledger method notes and history text (never verdicts)")
    x.add_argument("--from", dest="old", required=True)
    x.add_argument("--to", dest="new", required=True)
    x.add_argument("--sid-said", required=True)
    x.set_defaults(f=cmd_rename_text)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
