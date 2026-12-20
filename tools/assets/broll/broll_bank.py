#!/usr/bin/env python3
"""B-roll bank: one searchable index of every found item (official clips, screenshots, screen recordings, scroll pans)
captured for any video, so a later video can find and reuse it instead of capturing it again. Follows the bank
contract (studio-plugin/references/bank-contract.md): an append-only history.jsonl is the source of truth; catalog.md,
catalog.json and broll-bank.db are generated from it.

The files themselves stay where gather-broll captured them (<episode>/assets/broll/, gitignored). Each episode's
broll-manifest.json stays the provenance record; this bank only indexes it and logs reuse. Logos are not indexed here:
the logo kit (workspace/4-Resources/third-party-logos/) is already their shared home.

Standard library only. Run from the workspace root:

  K=tools/assets/broll/broll_bank.py
  python3 $K index                                   # scan every episode's broll-manifest.json; logs new, changed, missing items
  python3 $K find openai pricing [--kind video-clip] [--cleared]   # every term must match
  python3 $K find "a launch demo of a coding agent" --semantic [--limit 10]   # by meaning (tools.shared.semantic)
  python3 $K reuse <VID>/<item-id> --into <VID> [--because "what the new video says about it"] [--sid-said "his words"]
  python3 $K status
  python3 $K catalog                                 # regenerate catalog.md, catalog.json, broll-bank.db

Reuse copies the file into the new episode's assets/broll/ (never moves it), registers it in that episode's manifest
with the original provenance, and logs a `reuse` event. Rights travel with the item:
- reference-only items are never reused for a cut;
- third-party or unclear items need Sid's OK: the original OK carries over only for the video he gave it for, so a
  new use needs --sid-said with his exact words;
- news-commentary items are fair use only when the new video comments on the item itself, so --because is required.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.workspace_layout import resolve_layout

import argparse, json, os, re, shutil, sqlite3, sys
from pathlib import Path

SKIP_KINDS = {"logo"}
SUBDIR = {"video-clip": "clips", "screenshot": "shots", "screen-recording": "screen", "scroll-pan": "pans"}
FIELDS = ("kind", "source_url", "publisher", "official", "attributed_to", "captured_at", "usage_basis", "attribution_text",
          "local_path", "sha256", "duration_s", "width", "height", "time_range", "derived_from", "notes", "sid_ok_required", "sid_ok")

from tools.assets.broll import broll_manifest as bm  # noqa: E402
from tools.shared.io import now_local_seconds as now  # noqa: E402
try:
    from tools.shared import semantic  # noqa: E402
except (ImportError, ModuleNotFoundError):
    semantic = None
_SEMANTIC_UNAVAILABLE = "semantic search unavailable (optional local embedding module not installed); using keyword search"


def root_dir() -> str:
    if "ROOT" in globals():
        return str(globals()["ROOT"])
    layout = resolve_layout()
    return str(layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root)


def projects_dir() -> str:
    if "PROJECTS" in globals():
        return str(globals()["PROJECTS"])
    env = os.environ.get("BROLL_BANK_PROJECTS")
    return env or str(resolve_layout().projects_dir)


def bank_dir() -> str:
    if "BANK" in globals():
        return str(globals()["BANK"])
    env = os.environ.get("BROLL_BANK_DIR")
    return env or str(resolve_layout().banks_dir / "broll-bank")


def history_path() -> str:
    if "HISTORY" in globals():
        return str(globals()["HISTORY"])
    return os.path.join(bank_dir(), "history.jsonl")


def __getattr__(name: str):
    loaders = {"ROOT": root_dir, "PROJECTS": projects_dir, "BANK": bank_dir, "HISTORY": history_path}
    if name in loaders:
        return loaders[name]()
    raise AttributeError(name)


def load():
    hp = history_path()
    if not os.path.exists(hp):
        return []
    return [json.loads(l) for l in open(hp, encoding="utf-8") if l.strip()]


def append(ev):
    os.makedirs(bank_dir(), exist_ok=True)
    ev = {"at": now(), **ev}
    with open(history_path(), "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def state():
    ev = load()
    items = {}
    for e in ev:
        k = e.get("key")
        if e["event"] == "item":
            prev = items.get(k, {})
            items[k] = dict(e, versions=prev.get("versions", 0) + 1, present=True, reuses=prev.get("reuses", []))
        elif e["event"] == "missing" and k in items:
            items[k]["present"] = False
        elif e["event"] == "present" and k in items:
            items[k]["present"] = True
        elif e["event"] == "reuse" and k in items:
            items[k]["reuses"].append(dict(at=e["at"], into=e["into"], new_id=e.get("new_id"), because=e.get("because"), sid_said=e.get("sid_said")))
    for i in items.values():
        i["rights"] = rights(i)
    return ev, items


def rights(i):
    """cleared | needs-sid | needs-context | reference-only, for reuse in a new video"""
    if i.get("usage_basis") == "reference-only":
        return "reference-only"
    if i.get("sid_ok_required"):
        return "needs-sid"
    if i.get("usage_basis") == "news-commentary":
        return "needs-context"
    return "cleared"


def manifests():
    layout = resolve_layout()
    roots = [projects_dir()]
    if layout.mode == "split":
        if layout.archive_dir.is_dir():
            roots.append(str(layout.archive_dir))
    elif os.path.basename(roots[0]) == "1-Projects":
        roots.append(os.path.join(os.path.dirname(roots[0]), "5-Archive"))
    for root in roots:
        for vid in sorted(os.listdir(root)) if os.path.isdir(root) else []:
            p = os.path.join(root, vid, bm.MANIFEST_REL)
            if os.path.isfile(p):
                yield vid, os.path.join(root, vid), p


def c_index(a):
    _, items = state()
    new = changed = missing = back = 0
    seen = set()
    for vid, ep, mp in manifests():
        for it in json.load(open(mp, encoding="utf-8")).get("items", []):
            if it.get("kind") in SKIP_KINDS:
                continue
            k = f"{vid}/{it['id']}"
            seen.add(k)
            path = os.path.normpath(os.path.join(ep, it.get("local_path") or ""))
            rec = {f: it.get(f) for f in FIELDS}
            rec["path"] = os.path.relpath(path, root_dir())
            m = re.match(r"reused from (VID-[^/\s;|]+/[^\s;|]+)", rec.get("notes") or "")  # written by `reuse`
            rec["copy_of"] = m.group(1) if m else None
            old = items.get(k)
            if old is None or any(old.get(f) != rec.get(f) for f in FIELDS + ("copy_of",)):
                append(dict(event="item", key=k, episode=vid, id=it["id"], **rec))
                if old is None:
                    new += 1
                else:
                    changed += 1
                old = dict(rec, present=True)
            exists = os.path.isfile(path)
            if old.get("present", True) and not exists:
                append(dict(event="missing", key=k, path=rec["path"])); missing += 1
            elif not old.get("present", True) and exists:
                append(dict(event="present", key=k, path=rec["path"])); back += 1
    for k, i in items.items():  # an item removed from its manifest is reported, never deleted from history
        if k not in seen and i.get("present"):
            append(dict(event="missing", key=k, path=i.get("path"), reason="no longer in its episode manifest")); missing += 1
    print(f"indexed: {new} new, {changed} changed, {missing} missing, {back} back")


TEXT_FIELDS = ("key", "kind", "publisher", "attributed_to", "source_url", "notes", "attribution_text", "usage_basis")


def match(i, terms, kind=None, cleared=False, copies=False):
    if i.get("copy_of") and not copies:
        return False
    if kind and i.get("kind") != kind:
        return False
    if cleared and i["rights"] != "cleared":
        return False
    hay = " ".join(str(i.get(f) or "") for f in TEXT_FIELDS).lower()
    return all(t.lower() in hay for t in terms)


def show(i):
    dims = f"{i.get('width')}x{i.get('height')}" if i.get("width") else ""
    dur = f" {i['duration_s']}s" if i.get("duration_s") else ""
    gone = ("" if i.get("present") else "  [FILE MISSING]") + (f"  (copy of {i['copy_of']})" if i.get("copy_of") else "")
    reused = f"  reused {len(i['reuses'])}x" if i["reuses"] else ""
    print(f"{i['rights']:15s} {i['kind']:16s} {i['key']}  {i.get('publisher') or ''}  {dims}{dur}{reused}{gone}")
    if i.get("notes"):
        print(f"{'':16s} {i['notes'][:160]}")


def c_find(a):
    _, items = state()
    if a.semantic and a.terms:
        pool = [i for i in items.values() if match(i, [], a.kind, a.cleared, a.copies)]
        ranked = semantic.rank(" ".join(a.terms), [(i["key"], " ".join(str(i.get(f) or "") for f in TEXT_FIELDS if f != "source_url"))
                                                   for i in pool], "broll-bank") if semantic is not None else None
        if ranked is not None:
            by_key = {i["key"]: i for i in pool}
            for key, score in ranked[:a.limit]:
                print(f"{score:.3f} ", end="")
                show(by_key[key])
            print(f"{min(len(ranked), a.limit)} by meaning (of {len(pool)}); scores rank, they are not a cut-off")
            return
        print(semantic.NOTE if semantic is not None else _SEMANTIC_UNAVAILABLE)
    hits = [i for i in items.values() if match(i, a.terms, a.kind, a.cleared, a.copies)]
    for i in sorted(hits, key=lambda i: i.get("captured_at") or ""):
        show(i)
    print(f"{len(hits)} match(es)")


def c_reuse(a):
    _, items = state()
    i = items.get(a.item)
    if i is None:
        sys.exit(f"no item {a.item}; run `index`, then `find`")
    if not i.get("present"):
        sys.exit(f"{a.item}: the file is missing at {i.get('path')}")
    if a.into == i["episode"]:
        sys.exit("the item already belongs to that video")
    target = os.path.join(projects_dir(), a.into)
    if not os.path.isdir(target):
        sys.exit(f"no project folder {a.into}")
    r = i["rights"]
    if r == "reference-only":
        sys.exit(f"{a.item} is reference-only: never cleared for a cut")
    if r == "needs-sid" and not (a.sid_said and a.sid_said.strip()):
        sys.exit(f"{a.item} is third-party or unclear: Sid's OK for {i['episode']} does not carry over; ask him and pass --sid-said with his exact words")
    if r == "needs-context" and not (a.because and a.because.strip()):
        sys.exit(f"{a.item} is used as news commentary: pass --because saying what {a.into} says about this item")
    base_root = root_dir()
    src = os.path.join(base_root, i["path"])
    if bm.sha256(src) != i.get("sha256"):
        sys.exit(f"{a.item}: the file changed since capture; re-capture instead of reusing")
    new_id = a.id or i["id"]
    if any(x["id"] == new_id for x in bm.load(target)["items"]):
        sys.exit(f"{a.into} already has an item {new_id}; pass --id")
    dest_dir = os.path.join(target, "assets", "broll", SUBDIR.get(i["kind"], "other"))
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, new_id + os.path.splitext(src)[1])
    if os.path.exists(dest):
        sys.exit(f"{os.path.relpath(dest, base_root)} already exists; pass --id")
    shutil.copy2(src, dest)
    note = f"reused from {a.item}" + (f"; {a.because}" if a.because else "") + (f" | {i['notes']}" if i.get("notes") else "")
    bm.add_item(target, dest, i["kind"], i.get("source_url"), i.get("publisher"), i.get("official"), i.get("usage_basis"),
                i.get("attribution_text"), i.get("attributed_to"), i.get("time_range"), None, new_id, note, i.get("captured_at"), None)
    if a.sid_said:
        data = bm.load(target)
        for x in data["items"]:
            if x["id"] == new_id:
                x["sid_ok"] = {"sid_said": a.sid_said, "at": bm.now()}
        bm.save(target, data)
    append(dict(event="reuse", key=a.item, into=a.into, new_id=new_id, because=a.because, sid_said=a.sid_said))
    print(f"reused {a.item} -> {a.into}/{new_id} ({os.path.relpath(dest, base_root)}); run broll_manifest.py verify {os.path.relpath(target, base_root)}")


def c_status(a):
    _, items = state()
    by = {}
    for i in items.values():
        by.setdefault(i["episode"], []).append(i)
    for vid, xs in sorted(by.items()):
        rs = {}
        for i in xs:
            rs[i["rights"]] = rs.get(i["rights"], 0) + 1
        gone = sum(1 for i in xs if not i.get("present"))
        cp = sum(1 for i in xs if i.get("copy_of"))
        print(f"{vid}: {len(xs)} items{f' ({cp} reused copies)' if cp else ''} ({', '.join(f'{v} {k}' for k, v in sorted(rs.items()))})" + (f", {gone} missing" if gone else ""))
    print(f"total {len(items)} items; {sum(len(i['reuses']) for i in items.values())} reuses")


def c_catalog(a):
    ev, items = state()
    xs = sorted(items.values(), key=lambda i: (i["episode"], i.get("captured_at") or ""))
    bdir = bank_dir()
    os.makedirs(bdir, exist_ok=True)
    json.dump(dict(generated=now(), items=xs), open(os.path.join(bdir, "catalog.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    db = os.path.join(bdir, "broll-bank.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE events(at TEXT, event TEXT, key TEXT, data TEXT)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?)", [(e["at"], e["event"], e.get("key"), json.dumps(e, ensure_ascii=False)) for e in ev])
    con.execute("CREATE TABLE items(key TEXT PRIMARY KEY, episode TEXT, id TEXT, kind TEXT, publisher TEXT, attributed_to TEXT, official INTEGER, "
                "usage_basis TEXT, rights TEXT, source_url TEXT, path TEXT, present INTEGER, width INTEGER, height INTEGER, duration_s REAL, "
                "time_range TEXT, captured_at TEXT, notes TEXT, reuses INTEGER, copy_of TEXT)")
    con.executemany("INSERT INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(i["key"], i["episode"], i["id"], i["kind"], i.get("publisher"), i.get("attributed_to"), int(bool(i.get("official"))), i.get("usage_basis"),
                      i["rights"], i.get("source_url"), i.get("path"), int(bool(i.get("present"))), i.get("width"), i.get("height"), i.get("duration_s"),
                      i.get("time_range"), i.get("captured_at"), i.get("notes"), len(i["reuses"]), i.get("copy_of")) for i in xs])
    con.execute("CREATE TABLE reuses(key TEXT, at TEXT, into_video TEXT, new_id TEXT, because TEXT, sid_said TEXT)")
    con.executemany("INSERT INTO reuses VALUES (?,?,?,?,?,?)", [(i["key"], r["at"], r["into"], r.get("new_id"), r.get("because"), r.get("sid_said")) for i in xs for r in i["reuses"]])
    con.commit(); con.close()
    L = ["---", "type: catalog", "description: Generated by broll_bank.py catalog from history.jsonl. Do not edit by hand.", "---", "",
         "# B-roll bank catalog", "", f"Generated {now()}. {len(xs)} items from {len({i['episode'] for i in xs})} videos; "
         f"{sum(len(i['reuses']) for i in xs)} reuses. Rights for reuse: cleared (use it), needs-context (news commentary: the new video must "
         "comment on it), needs-sid (third-party or unclear: ask Sid again), reference-only (never in a cut).", ""]
    for vid in sorted({i["episode"] for i in xs}):
        L += [f"## {vid}", "", "| Rights | Kind | Item | Publisher | Size | Source | Notes |", "|---|---|---|---|---|---|---|"]
        for i in [i for i in xs if i["episode"] == vid]:
            size = (f"{i.get('width')}x{i.get('height')}" if i.get("width") else "") + (f", {i['duration_s']}s" if i.get("duration_s") else "")
            flag = (" (missing)" if not i.get("present") else "") + (f" (copy of `{i['copy_of']}`)" if i.get("copy_of") else "")
            reused = f" reused into {', '.join(r['into'] for r in i['reuses'])}." if i["reuses"] else ""
            notes = ((i.get("notes") or "")[:120] + reused).replace("|", "/")
            L.append(f"| {i['rights']} | {i['kind']} | `{i['id']}`{flag} | {i.get('publisher') or ''} | {size} | {i.get('source_url') or ''} | {notes} |")
        L.append("")
    open(os.path.join(bdir, "catalog.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("catalog:", len(xs), "items")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("index")
    s = sp.add_parser("find"); s.add_argument("terms", nargs="*"); s.add_argument("--kind", choices=[k for k in bm.KINDS if k not in SKIP_KINDS]); s.add_argument("--cleared", action="store_true")
    s.add_argument("--copies", action="store_true", help="also list reused copies (hidden by default; the original is listed)")
    s.add_argument("--semantic", action="store_true", help="rank by meaning (EmbeddingGemma 2) instead of every-term-must-match")
    s.add_argument("--limit", type=int, default=10, help="with --semantic: how many to list")
    s = sp.add_parser("reuse"); s.add_argument("item", help="<VID>/<item-id>"); s.add_argument("--into", required=True); s.add_argument("--because")
    s.add_argument("--sid-said"); s.add_argument("--id")
    sp.add_parser("status")
    sp.add_parser("catalog")
    a = p.parse_args()
    {"index": c_index, "find": c_find, "reuse": c_reuse, "status": c_status, "catalog": c_catalog}[a.cmd](a)


if __name__ == "__main__":
    main()
