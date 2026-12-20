#!/usr/bin/env python3
"""Capture one app window to a file for a post or Article (the first Article's Resolve shots, 2026-10-21).

    app_shot.py --list [--app "DaVinci Resolve"]                      windows on screen: id, app, title, size
    app_shot.py --app "DaVinci Resolve" [--title "ZZ-"] --out media/resolve-color-page.png
                [--crop X,Y,W,H] [--scale 2] [--people]
    app_shot.py --self-test

Rules (AGENTS.md, privacy): only an app Sid has allowed for this task, and a test (ZZ-) project unless he says a real
one is fine; open a real project read-only and save nothing. --crop is in captured pixels (Retina windows are
captured at 2x). --scale enlarges a small crop for legibility. --people marks a shot showing people (family, faces):
its file name is added to the folder's .gitignore so it never reaches git (rule 12). Prefer setting a page or view
through the app's own API before the capture (Resolve: resolve.OpenPage) over clicking.
Needs macOS Screen Recording permission for the terminal; the window id comes from a tiny Swift helper compiled
once into .state/bin.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.workspace_layout import resolve_layout


def _bin_path() -> Path:
    return resolve_layout().state_dir / "bin" / "winlist"


def __getattr__(name: str):
    if name == "ROOT":
        layout = resolve_layout()
        return layout.workspace_root
    if name == "BIN":
        return _bin_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
SWIFT = r"""
import CoreGraphics
import Foundation
let opts = CGWindowListOption(arrayLiteral: .optionOnScreenOnly, .excludeDesktopElements)
var out: [[String: Any]] = []
for w in (CGWindowListCopyWindowInfo(opts, kCGNullWindowID) as? [[String: Any]] ?? []) {
    guard let layer = w[kCGWindowLayer as String] as? Int, layer == 0 else { continue }
    let b = w[kCGWindowBounds as String] as? [String: Any] ?? [:]
    out.append(["id": w[kCGWindowNumber as String] as? Int ?? 0, "app": w[kCGWindowOwnerName as String] as? String ?? "",
                "title": w[kCGWindowName as String] as? String ?? "", "w": b["Width"] ?? 0, "h": b["Height"] ?? 0])
}
print(String(data: try! JSONSerialization.data(withJSONObject: out), encoding: .utf8)!)
"""


def helper() -> Path:
    if sys.platform != "darwin":
        raise RuntimeError(f"macOS window capture requires darwin (current platform: {sys.platform})")
    bin_path = _bin_path()
    if not bin_path.exists():
        bin_path.parent.mkdir(parents=True, exist_ok=True)
        src = bin_path.with_suffix(".swift")
        src.write_text(SWIFT, encoding="utf-8")
        subprocess.run(["swiftc", "-O", "-o", str(bin_path), str(src)], check=True, capture_output=True, timeout=300)
    return bin_path


def windows(app: str | None = None, title: str | None = None) -> list[dict]:
    if sys.platform != "darwin":
        return []
    rows = json.loads(subprocess.run([str(helper())], check=True, capture_output=True, text=True).stdout)
    if app:
        rows = [r for r in rows if r["app"].lower() == app.lower()]
    if title:
        rows = [r for r in rows if title.lower() in r["title"].lower()]
    return sorted(rows, key=lambda r: -(r["w"] * r["h"]))


def screen_locked() -> bool:
    if sys.platform != "darwin":
        return False
    out = subprocess.run(["ioreg", "-n", "Root", "-d1"], capture_output=True, text=True).stdout
    return '"CGSSessionScreenIsLocked"=Yes' in out


def ignore(path: Path) -> None:
    gi = path.parent / ".gitignore"
    lines = gi.read_text(encoding="utf-8").splitlines() if gi.is_file() else []
    if path.name not in lines:
        gi.write_text("\n".join(lines + [path.name]) + "\n", encoding="utf-8")


def capture(win: int, out: Path, crop: str | None, scale: float) -> None:
    if sys.platform != "darwin":
        raise SystemExit(f"macOS screencapture requires darwin (current platform: {sys.platform})")
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = out.with_name(out.stem + ".raw.png") if (crop or scale != 1) else out
    if screen_locked():
        raise SystemExit("the screen is locked: macOS won't capture windows until Sid unlocks it")
    done = subprocess.run(["screencapture", "-x", "-o", "-l", str(win), str(raw)], capture_output=True, text=True, timeout=60)
    if done.returncode or not raw.is_file():
        raise SystemExit(f"capture failed ({(done.stderr or done.stdout).strip()}); check Screen Recording permission "
                         "for the terminal, and that the window is on this Space")
    if raw != out:
        vf = []
        if crop:
            x, y, w, h = (int(v) for v in crop.split(","))
            vf.append(f"crop={w}:{h}:{x}:{y}")
        if scale != 1:
            vf.append(f"scale=iw*{scale}:-2:flags=lanczos")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-vf", ",".join(vf), str(out)], check=True)
        raw.unlink()


def self_test() -> int:
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "vlog-frame.png"
        ignore(p); ignore(p)
        gi_ok = (Path(d) / ".gitignore").read_text().splitlines() == ["vlog-frame.png"]
    try:
        rows = windows()
        listed = isinstance(rows, list)
    except Exception as e:  # no swiftc or no permission: report, don't hide
        listed = f"window list failed: {e}"
    checks = {"gitignore once": gi_ok, "window list": listed is True}
    print(json.dumps({"ok": all(v is True for v in checks.values()), "checks": checks,
                      "note": None if listed is True else listed}, indent=1))
    return 0 if all(v is True for v in checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--app")
    ap.add_argument("--title", help="part of the window title (a project name, a dialog title)")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--crop", help="X,Y,W,H in captured pixels")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--people", action="store_true", help="the shot shows people: keep it out of git")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if a.list:
        print(json.dumps(windows(a.app, a.title), indent=1))
        return 0
    if not a.app or not a.out:
        ap.error("--app and --out are required (or --list)")
    rows = windows(a.app, a.title)
    if not rows:
        raise SystemExit(f"no on-screen window for {a.app!r}" + (f" titled like {a.title!r}" if a.title else ""))
    capture(rows[0]["id"], a.out, a.crop, a.scale)
    if a.people:
        ignore(a.out)
    print(json.dumps({"ok": a.out.is_file(), "out": str(a.out), "window": rows[0], "kept_out_of_git": a.people}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
