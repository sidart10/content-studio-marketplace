#!/usr/bin/env python3
"""Find (and with --fix, repair) motion-page JS where code follows a // comment on the same line.

    hidden_code_check.py PAGE/index.html [...] [--fix]

The bug recurred on three memory-video pages (P2, P6, P7a): an edit appended a call after a trailing
comment, so a drawing step silently never ran and only showed up in review. Run on every page before
rendering; exit status 1 when anything is found (without --fix).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import re
import sys

CODE = re.compile(r"\s(tl\.(to|set|fromTo)\(|pop\(|show\(|hide\(|draw\(|drawA\(|pulse\(|label\(|path\(|mk\(|layer\(|open\(|close\(|write\(|slide\(|\[)")


def scan(f: str, fix: bool = False) -> int:
    L = open(f).read().split("\n"); n = 0; inscript = False; i = 0
    while i < len(L):
        l = L[i]
        if "<script>" in l: inscript = True
        if inscript:
            s = q = None
            for j, ch in enumerate(l):
                if q:
                    if ch == q and l[j - 1] != "\\": q = None
                elif ch in "\"'`": q = ch
                elif l[j:j + 2] == "//" and l[j - 1:j] != ":": s = j; break
            if s is not None:
                m = CODE.search(l, s + 2)
                if m:
                    n += 1; print(f"{f}:{i + 1}: hidden -> {l[m.start():][:80]}")
                    if fix:
                        code = l[m.start():].strip(); L[i] = l[:m.start()].rstrip(); indent = re.match(r"\s*", l).group(0); L.insert(i + 1, indent + code)
        i += 1
    if fix and n: open(f, "w").write("\n".join(L))
    return n


if __name__ == "__main__":
    fix = "--fix" in sys.argv
    total = sum(scan(f, fix) for f in sys.argv[1:] if f != "--fix")
    sys.exit(1 if total and not fix else 0)
