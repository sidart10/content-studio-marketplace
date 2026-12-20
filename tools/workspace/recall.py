#!/usr/bin/env python3
"""Progressive-disclosure recall over the workspace (OKF): frontmatter, then index.md, then file bodies.

Layer 1 reads only the frontmatter catalog (.state/okf/catalog.jsonl, written by /reindex and kept fresh by the
okf_regen Stop hook): type, title, description, hand tags and tags derived from where each note lives. No note is
opened. Layer 2 prints the index.md of the folders the best hits sit in, so the reader sees what else is there.
Layer 3 searches file bodies (markdown, YAML and JSON, git-ignored files skipped) only when layers 1-2 found fewer
than --min-strong strong hits, or with --deep, and prints matching lines, never whole files.

Then open only the files you chose with Read. Bank searches (footage, sounds, b-roll, ideas, graphics) are printed
as next steps, never run.

  recall.py search "memory video hooks" [--limit 15] [--deep] [--json] [--min-strong 3]
  recall.py --self-test
Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

def _paths():
    from tools.shared.workspace_layout import resolve_layout

    layout = resolve_layout()
    root = layout.workspace_root if layout.mode == "split" else layout.workspace_root.parent
    return root, layout.workspace_root, layout.state_dir / "okf/catalog.jsonl"


REINDEX = Path(__file__).resolve().with_name("okf-index.mjs")


def __getattr__(name: str):
    root, ws, catalog = _paths()
    mapping = {"ROOT": root, "WS": ws, "CATALOG": catalog}
    if name in mapping:
        return mapping[name]
    raise AttributeError(name)

STOPWORDS = set("""a an and any anything about are as at be by can did do does done for from get got had has have how i
in is it know me my notes note of on or our saved search show that the there this to was we what where which who with
you your find files file stuff things thing""".split())

# Field weights for layer 1: hand tags say what a note is about, so they weigh most; tags derived from the path
# (project id, concept folders) say where it lives and weigh like the type.
WEIGHTS = {"tags": 4, "title": 3, "description": 3, "derived": 2, "type": 2, "path": 1}

# Next-step bank searches, by words in the query. Printed, never run.
BANKS = [
    (("footage", "clip", "clips", "shot", "shots", "video of", "photo", "photos", "filmed", "shoot"),
     'python3 -m tools.footage.footage_bank search "{q}"'),
    (("b-roll", "broll", "cutaway", "stock"), 'python3 -m tools.assets.broll.broll_bank find {q}'),
    (("sound", "sounds", "sfx", "music", "song", "beat", "whoosh", "audio"),
     "python3 -m tools.audio.catalog.sound_bank shortlist --tag {first}"),
    (("idea", "ideas", "topic", "topics"), 'python3 -m tools.research.ideas.idea_bank find "{q}" --semantic'),
    (("graphic", "graphics", "template", "motion", "animation"),
     'python3 tools/motion/explainer/graphics_bank.py find "{q}" --semantic'),
    (("hook", "hooks"), "python3 -m tools.writing.scripts.hook_bank patterns"),
    (("title", "titles"), "python3 -m tools.packaging.title_bank patterns"),
]


def tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", str(text).lower()) if t]


def query_terms(query: str) -> list[str]:
    terms = [t for t in tokens(query) if t not in STOPWORDS and len(t) > 1]
    return list(dict.fromkeys(terms or tokens(query)))


def term_hits(term: str, words: set[str]) -> bool:
    """A term matches a word exactly, or as a prefix either way when both are 4+ letters (hook/hooks, edit/editing)."""
    if term in words:
        return True
    if len(term) < 4:
        return False
    return any(len(w) >= 4 and (w.startswith(term) or term.startswith(w)) for w in words)


def load_catalog(path: Path | None = None) -> list[dict]:
    if path is None:
        path = _paths()[2]
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def row_fields(row: dict) -> dict[str, set[str]]:
    return {
        "tags": set(t for tag in row.get("tags", []) for t in tokens(tag)),
        "derived": set(t for tag in row.get("derived_tags", []) for t in tokens(tag)),
        "title": set(tokens(row.get("title", ""))),
        "description": set(tokens(row.get("description", ""))),
        "type": set(tokens(row.get("type", ""))),
        "path": set(tokens(row.get("path", ""))),
    }


def score_row(fields: dict, row: dict, terms: list[str], idf: dict, phrase: str, today: date) -> tuple[float, list[str], bool]:
    """(score, fields matched, strong). Each term scores its best field weight times its rarity across the catalog.
    Strong = every term matched and at least one match in hand tags, title or description."""
    score, matched, why = 0.0, 0, set()
    for term in terms:
        hit = [f for f, words in fields.items() if term_hits(term, words)]
        if hit:
            matched += 1
            score += max(WEIGHTS[f] for f in hit) * idf[term]
            why.update(hit)
    if not matched:
        return 0.0, [], False
    strong = matched == len(terms) and bool(why & {"tags", "title", "description"})
    score *= (matched / len(terms)) ** 2  # a note matching every term beats one matching many times on one term
    text = f"{row.get('title', '')} {row.get('description', '')}".lower()
    if len(terms) > 1 and phrase and phrase in text:
        score += 3
    try:
        if date.fromisoformat(row.get("modified", "")) >= today - timedelta(days=30):
            score += 0.5
    except ValueError:
        pass
    path = row.get("path", "")
    if path.startswith("5-Archive/") or row.get("parked"):
        score -= 1
    return score, sorted(why), strong


def find_scope(rows: list[dict], terms: list[str]) -> tuple[str | None, list[str]]:
    """When 2+ query terms name one bundle (memory + video -> VID-2026-07-claude-memory-video), that bundle is the
    scope and the other terms are what to look for inside it. Returns (bundle path or None, covered terms)."""
    best, covered_best = None, []
    for b in sorted({"/".join(r["path"].split("/")[:2]) for r in rows if r["path"].count("/") >= 2}):
        words = set(tokens(b.split("/")[1]))
        covered = [t for t in terms if term_hits(t, words)]
        if len(covered) >= 2 and len(covered) > len(covered_best):
            best, covered_best = b, covered
    return best, covered_best


def layer1(rows: list[dict], query: str, limit: int, terms: list[str] | None = None) -> list[dict]:
    terms = terms or query_terms(query)
    phrase = " ".join(terms)
    today = date.today()
    fields = [row_fields(r) for r in rows]
    # Rarity: a term found in few notes (hooks) says more than one found everywhere (video).
    idf = {}
    for t in terms:
        df = sum(1 for f in fields if any(term_hits(t, w) for w in f.values()))
        idf[t] = math.log(1 + len(rows) / (1 + df))
    hits = []
    for row, f in zip(rows, fields):
        score, why, strong = score_row(f, row, terms, idf, phrase, today)
        if score > 0:
            hits.append({**row, "score": round(score, 2), "matched_on": why, "strong": strong})
    hits.sort(key=lambda h: (-h["score"], h["path"]))
    return hits[:limit]


def layer2(hits: list[dict], ws: Path | None = None, max_folders: int = 3, max_lines: int = 12) -> list[dict]:
    if ws is None:
        ws = _paths()[1]
    """The index.md of the folders the best hits sit in: its counts line, subfolders and notes (trimmed)."""
    seen, out = [], []
    for h in hits:
        idx = h.get("folder_index")
        if idx and idx not in seen:
            seen.append(idx)
        if len(seen) >= max_folders:
            break
    for idx in seen:
        p = ws / idx
        if not p.is_file():
            continue
        keep = [l for l in p.read_text(encoding="utf-8").splitlines()
                if l.startswith(("_", "- [", "| [")) and not l.startswith("|---")]
        out.append({"index": idx, "lines": keep[:max_lines], "more": max(0, len(keep) - max_lines)})
    return out


USE_RG = True  # False forces the pure-Python body search (used by the self-test)
BODY_SUFFIXES = (".md", ".yaml", ".yml", ".json", ".jsonl")
_TEXT: dict[str, list[str]] = {}


def _rg() -> bool:
    return USE_RG and shutil.which("rg") is not None


def _py_candidates(roots: list[Path]) -> list[str]:
    """What rg would search when it is not installed: body files under the roots, git-ignored files skipped."""
    out = []
    for root in roots:
        root = Path(root)
        if root.is_file():  # layer3 passes ranked file paths, not folders
            if root.suffix in BODY_SUFFIXES and root.stat().st_size <= 5_000_000:
                out.append(str(root))
            continue
        done = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "-z"],
                              capture_output=True, text=True)
        rels = done.stdout.split("\0") if done.returncode == 0 else [str(p.relative_to(root)) for p in root.rglob("*")]
        for rel in rels:
            f = root / rel
            if rel and f.name != "index.md" and f.suffix in BODY_SUFFIXES and f.is_file() and f.stat().st_size <= 5_000_000:
                out.append(str(f))
    return out


def _lines(f: str) -> list[str]:
    if f not in _TEXT:
        try:
            _TEXT[f] = Path(f).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            _TEXT[f] = []
    return _TEXT[f]


def _matching(term: str, f: str) -> list[tuple[int, str]]:
    t = term.lower()
    return [(i, l) for i, l in enumerate(_lines(f), 1) if t in l.lower()]


def rg_files(term: str, roots: list[Path]) -> set[str]:
    if not _rg():
        return {f for f in _py_candidates(roots) if _matching(term, f)}
    cmd = ["rg", "-l", "-i", "-F", "--max-filesize", "5M", "-g", "*.md", "-g", "*.yaml", "-g", "*.yml",
           "-g", "*.json", "-g", "*.jsonl", "-g", "!index.md", term, *map(str, roots)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    return set(done.stdout.split("\n")) - {""}


def layer3(query: str, exclude: set[str], limit: int, ws: Path | None = None, terms: list[str] | None = None,
           scope: str | None = None) -> list[dict]:
    """Body search: files containing every term, ranked by term hits, with up to two matching lines each."""
    terms = terms or query_terms(query)
    if ws is None:
        ws = _paths()[1]
    if scope:
        roots = [ws / scope]
    else:
        cand = ("4-Resources", "1-Projects", "2-Areas", "5-Archive", "0-Inbox", "banks", "projects", "brand", "calendar", "archive", "inbox")
        roots = [ws / b for b in cand if (ws / b).is_dir()]
    found: set[str] | None = None
    for term in sorted(terms, key=len, reverse=True):  # longer terms are rarer: narrow first
        files = rg_files(term, roots)
        found = files if found is None else found & files
        if not found:
            break
    found = sorted(f for f in (found or []) if str(Path(f).resolve().relative_to(ws.resolve())) not in exclude)
    if not found:
        return []
    # Rank by how often the terms occur (each capped at 5), notes before data files on ties.
    counts = {f: 0 for f in found}
    if len(terms) > 1:  # the exact phrase beats the words scattered through a file
        for f in rg_files(query.strip(), roots) & set(found):
            counts[f] += 10
    for term in terms:
        if not _rg():
            for f in found:
                counts[f] += min(len(_matching(term, f)), 5)
            continue
        done = subprocess.run(["rg", "-c", "-i", "-F", term, *found], capture_output=True, text=True)
        for line in done.stdout.splitlines():
            f, _, n = line.rpartition(":")
            if f in counts and n.isdigit():
                counts[f] += min(int(n), 5)
    ranked = sorted(found, key=lambda f: (-counts[f], not f.endswith(".md"), f))[:limit]
    rarest = min(terms, key=lambda t: len(rg_files(t, ranked))) if len(terms) > 1 else (terms[0] if terms else query)
    out = []
    for f in ranked:
        if _rg():
            done = subprocess.run(["rg", "-i", "-n", "-m", "2", "-F", rarest, f], capture_output=True, text=True)
            lines = done.stdout.splitlines()[:2]
        else:
            lines = [f"{i}:{l}" for i, l in _matching(rarest, f)[:2]]
        out.append({"path": str(Path(f).resolve().relative_to(ws.resolve())), "kind": Path(f).suffix.lstrip("."),
                    "hits": counts[f], "lines": [l.strip()[:160] for l in lines]})
    return out


def bank_hints(query: str) -> list[str]:
    q = query.lower()
    words = query_terms(query)
    hints = []
    for keys, cmd in BANKS:
        if any(re.search(rf"\b{re.escape(k)}\b", q) for k in keys):
            first = next((w for w in words if w not in keys), words[0] if words else q)
            hints.append(cmd.format(q=query.replace('"', ""), first=first))
    return hints


def recall(query: str, limit: int = 15, deep: bool = False, min_strong: int = 3, catalog: Path | None = None, ws: Path | None = None) -> dict:
    if catalog is None or ws is None:
        _, def_ws, def_cat = _paths()
        catalog = def_cat if catalog is None else catalog
        ws = def_ws if ws is None else ws
    rows = load_catalog(catalog)
    terms = query_terms(query)
    scope, covered = find_scope(rows, terms) if rows else (None, [])
    rest = [t for t in terms if t not in covered]
    hits = []
    if scope:
        inside = [r for r in rows if r["path"].startswith(scope + "/")]
        if rest:
            hits = layer1(inside, query, limit, rest)
        else:  # the query only names the bundle: its context files first, then current notes, newest first
            first = {"project-context": 0, "decision-log": 1, "readme": 2}
            hits = sorted(inside, key=lambda r: (r["parked"], first.get(r["type"], 3), r["path"].count("/"),
                                                 "".join(chr(0x10FFFF - ord(c)) for c in r["modified"]), r["path"]))[:limit]
        if not rest:
            hits = [{**r, "score": 0, "matched_on": ["scope"], "strong": True} for r in hits]
    if len(hits) < limit and rows:
        # Pad with hits from the whole catalog: strong ones first; partial ones only while the list is short.
        seen = {h["path"] for h in hits}
        rest_hits = [h for h in layer1(rows, query, limit * 3) if h["path"] not in seen]
        hits += [h for h in rest_hits if h["strong"]][: limit - len(hits)]
        if len(hits) < 5:
            hits += [h for h in rest_hits if not h["strong"]][: 5 - len(hits)]
    strong = [h for h in hits if h["strong"]]
    result = {
        "query": query, "terms": terms, "scope": {"bundle": scope, "named_by": covered, "looking_for": rest} if scope else None,
        "catalog": {"path": str(catalog), "notes": len(rows), "present": bool(rows)},
        "frontmatter": hits, "index": layer2(hits, ws) if hits else [], "body": [], "banks": bank_hints(query),
        "body_searched": False,
    }
    if deep or len(strong) < min_strong:
        shown = {h["path"] for h in hits if h["strong"]}  # a partial hit's body may hold the missing terms
        body = layer3(query, shown, limit, ws, rest, scope) if scope and rest else []
        if len(body) < limit:
            seen = shown | {b.get("path") for b in body}
            body += layer3(query, seen, limit - len(body), ws)
        result["body"] = body
        result["body_searched"] = True
    return result


def print_human(r: dict) -> None:
    if not r["catalog"]["present"]:
        print("No frontmatter catalog yet: run /reindex (bash tools/workspace/reindex.sh). Body search only.\n")
    print(f'Recall "{r["query"]}"  terms: {", ".join(r["terms"])}  ({r["catalog"]["notes"]} notes in catalog)')
    if r.get("scope"):
        sc = r["scope"]
        look = ", ".join(sc["looking_for"]) or "everything"
        print(f'Scope: {sc["bundle"]} (named by {", ".join(sc["named_by"])}); looking for {look} inside it first')
    print()
    print("Layer 1 - frontmatter (no files opened)")
    if not r["frontmatter"]:
        print("  no matches")
    for i, h in enumerate(r["frontmatter"], 1):
        tags = ", ".join(h["tags"]) or "-"
        mark = "*" if h["strong"] else " "
        print(f"  {i:>2}{mark} {h['path']}  [{h['type'] or 'no type'}]  {h['modified']}  score {h['score']}")
        print(f"      {h['description'] or h['title'] or '-'}")
        print(f"      tags: {tags} | matched on: {', '.join(h['matched_on'])}")
    if r["frontmatter"]:
        names = {"1-Projects": "projects", "4-Resources": "resources", "2-Areas": "areas", "5-Archive": "archive", "0-Inbox": "inbox"}
        counts = {}
        for h in r["frontmatter"]:
            k = names.get(h["path"].split("/")[0], "other")
            counts[k] = counts.get(k, 0) + 1
        print("  Breakdown: " + " · ".join(f"{n} {k}" for k, n in counts.items()))
        if set(counts) == {"archive"}:
            print("  Note: only archived matches — nothing live.")
    if r["index"]:
        print("\nLayer 2 - folder indexes (what else is there)")
        for idx in r["index"]:
            print(f"  {idx['index']}")
            for line in idx["lines"]:
                print(f"    {line[:170]}")
            if idx["more"]:
                print(f"    … {idx['more']} more rows")
    if r["body_searched"]:
        print("\nLayer 3 - file bodies (markdown, YAML, JSON; matching lines only)")
        if not r["body"]:
            print("  no matches")
        for b in r["body"]:
            if "error" in b:
                print(f"  {b['error']}")
                continue
            print(f"  {b['path']}  ({b['hits']} term hits)")
            for line in b["lines"]:
                print(f"    {line}")
    else:
        print("\nLayer 3 - skipped (enough strong frontmatter hits; --deep to search bodies)")
    if r["banks"]:
        print("\nBank searches to run next (not run):")
        for cmd in r["banks"]:
            print(f"  {cmd}")
    print("\nNext: Read only the files you need. * = every query term matched.")


def self_test() -> int:
    checks = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        ws = root / "workspace"
        def put(rel, body):
            p = ws / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=root)
        put("1-Projects/VID-2026-10-demo/AGENTS.md", "---\nparent_hq: content-creation\n---\n# Demo\n")
        put("1-Projects/VID-2026-10-demo/content-manifest.yaml", 'format: "youtube-short"\n')
        put("1-Projects/VID-2026-10-demo/publish/social/post.md",
            "---\ntype: social-draft\ndescription: A post about the border collie puppy.\ntags: [pixel, dogs]\n---\n# Post\n")
        put("1-Projects/VID-2026-10-demo/hooks.md", "---\ntype: brief\ndescription: Hook options for the demo Short.\n---\n# Hooks\n")
        put("4-Resources/research/notes.md", "---\ntype: research\ndescription: Unrelated research.\n---\nBody mentions zebrafish only here.\n")
        put("4-Resources/research/data.yaml", "animal: zebrafish\n")
        built = subprocess.run(["node", str(REINDEX), "--workspace", str(ws)], capture_output=True, text=True)
        checks["catalog_built"] = built.returncode == 0 and (root / ".state/okf/catalog.jsonl").is_file()
        cat = root / ".state/okf/catalog.jsonl"

        r = recall("do I have anything on pixel", catalog=cat, ws=ws, min_strong=1)
        top = r["frontmatter"][0]["path"] if r["frontmatter"] else ""
        checks["tag_hit_ranks_first"] = top.endswith("publish/social/post.md")
        checks["strong_hit_skips_body"] = r["body_searched"] is False
        checks["index_layer_shown"] = any(i["index"].endswith("publish/social/index.md") for i in r["index"])

        r = recall("demo short hooks", catalog=cat, ws=ws, min_strong=1)
        checks["derived_tags_route"] = bool(r["frontmatter"]) and r["frontmatter"][0]["path"].endswith("hooks.md")
        checks["bank_hint_printed"] = any("tools.writing.scripts.hook_bank" in c for c in r["banks"])

        put("1-Projects/VID-2026-10-demo/script.md", "---\ntype: script\n---\n# Script\nThe hook line goes here.\n")
        subprocess.run(["node", str(REINDEX), "--workspace", str(ws)], capture_output=True, text=True)
        r = recall("demo hook line", catalog=cat, ws=ws, min_strong=5)
        checks["scope_from_bundle_name"] = (r["scope"] or {}).get("bundle") is None  # one word naming a bundle is not a scope
        put("1-Projects/VID-2026-10-zebra-demo/AGENTS.md", "# Zebra demo\n")
        put("1-Projects/VID-2026-10-zebra-demo/notes/a.md", "---\ntype: research\n---\n# A\nThe pricing table lives here.\n")
        subprocess.run(["node", str(REINDEX), "--workspace", str(ws)], capture_output=True, text=True)
        r = recall("zebra demo pricing", catalog=cat, ws=ws)
        checks["scope_two_words_name_bundle"] = (r["scope"] or {}).get("bundle") == "1-Projects/VID-2026-10-zebra-demo"
        checks["scope_body_search_inside"] = bool(r["body"]) and r["body"][0]["path"] == "1-Projects/VID-2026-10-zebra-demo/notes/a.md"

        r = recall("zebrafish", catalog=cat, ws=ws)
        body_paths = [b["path"] for b in r["body"]]
        checks["body_fallback_when_frontmatter_misses"] = r["body_searched"] and "4-Resources/research/notes.md" in body_paths
        checks["body_includes_yaml"] = "4-Resources/research/data.yaml" in body_paths
        checks["body_skips_index_md"] = not any(p.endswith("index.md") for p in body_paths)

        r = recall("pixel", catalog=root / "missing.jsonl", ws=ws)
        checks["missing_catalog_falls_back"] = r["catalog"]["present"] is False and r["body_searched"]

        global USE_RG
        saved, USE_RG = USE_RG, False  # without ripgrep the body layer still answers, in pure Python
        try:
            r = recall("zebrafish", catalog=cat, ws=ws)
            py_paths = [b["path"] for b in r["body"]]
            checks["body_search_without_rg"] = "4-Resources/research/notes.md" in py_paths and all("error" not in b for b in r["body"])
        finally:
            USE_RG = saved
    failed = [k for k, v in checks.items() if not v]
    print(json.dumps({"passed": not failed, "checks": checks, "failed": failed}))
    return 1 if failed else 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="recall a topic: frontmatter, then index.md, then bodies")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=15)
    s.add_argument("--deep", action="store_true", help="always search file bodies too")
    s.add_argument("--min-strong", type=int, default=3, help="search bodies when fewer strong frontmatter hits than this")
    s.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = recall(a.query, a.limit, a.deep, a.min_strong)
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        print_human(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())


def _ws_layout_dirs(ws: Path) -> tuple[Path, Path, Path]:
    """Return (projects_dir, banks_dir, brand_dir) for split, embedded, or temp workspaces."""
    resolved = Path(ws).expanduser().resolve()
    if (resolved / "creator.json").is_file():
        from tools.shared.workspace_layout import resolve_layout

        layout = resolve_layout(resolved)
        return layout.projects_dir, layout.banks_dir, layout.brand_dir
    if (resolved / "workspace" / "1-Projects").is_dir() or (resolved / "workspace" / "4-Resources").is_dir():
        try:
            from tools.shared.workspace_layout import resolve_layout

            layout = resolve_layout(resolved)
            if layout.mode == "embedded" and layout.workspace_root.resolve() == (resolved / "workspace").resolve():
                return layout.projects_dir, layout.banks_dir, layout.brand_dir
        except Exception:
            pass
        emb = resolved / "workspace"
        return emb / "1-Projects", emb / "4-Resources", emb / "4-Resources" / "design-systems"
    if (resolved / "1-Projects").is_dir() or (resolved / "4-Resources").is_dir():
        return resolved / "1-Projects", resolved / "4-Resources", resolved / "4-Resources" / "design-systems"
    return resolved / "projects", resolved / "banks", resolved / "brand"


def recall_workspace(workspace: Path, query: str, *, limit: int = 20) -> dict:
    """Search across project manifests, briefs, scripts, social drafts, and banks."""
    ws = Path(workspace).expanduser().resolve()
    terms = [t.lower() for t in query.split() if t.strip()]
    if not terms:
        return {"ok": True, "query": query, "count": 0, "matches": []}

    p_root, banks_root, brand_root = _ws_layout_dirs(ws)
    search_roots = [p_root, banks_root, brand_root]
    matches: list[dict] = []
    exts = {".md", ".yaml", ".yml", ".json", ".txt"}

    for root in search_roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in exts:
                continue
            if any(part.startswith(".") for part in path.relative_to(ws).parts):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = path.relative_to(ws).as_posix()
            haystack = f"{rel}\n{text}".lower()
            if not all(term in haystack for term in terms):
                continue
            score = sum(haystack.count(term) for term in terms)
            if any(term in rel.lower() for term in terms):
                score += 5
            snippet = ""
            for line in text.splitlines():
                low = line.lower()
                if any(term in low for term in terms):
                    snippet = line.strip()[:180]
                    break
            matches.append({"path": rel, "score": score, "snippet": snippet})

    matches.sort(key=lambda m: (-m["score"], m["path"]))
    limited = matches[: max(1, limit)]
    return {"ok": True, "query": query, "count": len(limited), "total_matches": len(matches), "matches": limited}


def reindex_workspace(workspace: Path, *, dry_run: bool = False) -> dict:
    """Rebuild `projects/index.json` (or embedded `1-Projects/index.json`) and refresh bank catalog timestamps."""
    from datetime import datetime, timezone

    ws = Path(workspace).expanduser().resolve()
    p_root, banks_root, _brand_root = _ws_layout_dirs(ws)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    indexed_projects: list[dict] = []
    if p_root.is_dir():
        import yaml

        for child in sorted(p_root.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            manifest = child / "content-manifest.yaml"
            if not manifest.is_file():
                continue
            try:
                mf = yaml.safe_load(manifest.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(mf, dict):
                continue
            indexed_projects.append({
                "project_id": str(mf.get("project_id") or child.name),
                "working_title": str(mf.get("working_title") or child.name),
                "format": str(mf.get("format") or "unknown"),
                "phase": str(mf.get("phase") or "unknown"),
                "path": child.relative_to(ws).as_posix(),
            })

    index_path = p_root / "index.json"
    updated_banks: list[str] = []

    if not dry_run:
        p_root.mkdir(parents=True, exist_ok=True)
        index_path.write_text(
            json.dumps({"generated": now, "count": len(indexed_projects), "projects": indexed_projects}, indent=2) + "\n",
            encoding="utf-8",
        )
        if banks_root.is_dir():
            for bdir in sorted(banks_root.iterdir()):
                if not bdir.is_dir() or bdir.name.startswith("."):
                    continue
                cat = bdir / "catalog.json"
                if cat.is_file():
                    try:
                        data = json.loads(cat.read_text(encoding="utf-8"))
                        if isinstance(data, dict):
                            data["generated"] = now
                            cat.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
                            updated_banks.append(bdir.name)
                    except Exception:
                        continue

    return {
        "ok": True,
        "dry_run": dry_run,
        "index_path": index_path.relative_to(ws).as_posix(),
        "project_count": len(indexed_projects),
        "updated_banks": updated_banks,
        "generated": now,
    }
