"""Real road geometry for route maps: never let a model draw the road.

    driving_route([(lon, lat), ...], name) -> {"coords": [[lon, lat], ...], "miles": float, "legs": [miles...], ...}

Uses the public OSRM demo server (router.project-osrm.org, OpenStreetMap data, ODbL) for the planned driving route
between stops, simplifies it (Douglas-Peucker, ~0.003 deg) and caches it under workspace/4-Resources/geo/routes/.
Credit on screen or in the description: "Route © OpenStreetMap contributors (OSRM)". Sid chose the planned route over
his GPS history on 2026-10-18. Privacy: the trip starts and ends at home in Santa Monica, so stops are city centres,
never street addresses.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.workspace_layout import resolve_layout


import hashlib
import json
import math
import urllib.request
from pathlib import Path

CACHE: Path | None = None
CREDIT = "Route © OpenStreetMap contributors (OSRM)"


def _cache_dir() -> Path:
    if CACHE is not None:
        return CACHE
    return resolve_layout().banks_dir / "geo/routes"


def _simplify(pts, eps):
    if len(pts) < 3:
        return pts
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    dx, dy = x1 - x0, y1 - y0
    n = math.hypot(dx, dy) or 1e-12
    dmax, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        x, y = pts[i]
        d = abs(dy * x - dx * y + x1 * y0 - y1 * x0) / n
        if d > dmax:
            dmax, idx = d, i
    if dmax > eps:
        return _simplify(pts[:idx + 1], eps)[:-1] + _simplify(pts[idx:], eps)
    return [pts[0], pts[-1]]


def driving_route(stops, name: str, eps: float = 0.003) -> dict:
    cache_dir = _cache_dir()
    key = hashlib.sha256(json.dumps([stops, eps]).encode()).hexdigest()[:10]
    out = cache_dir / f"{name}-{key}.json"
    if out.exists():
        return json.loads(out.read_text())
    url = ("https://router.project-osrm.org/route/v1/driving/" + ";".join(f"{lon:.5f},{lat:.5f}" for lon, lat in stops)
           + "?overview=full&geometries=geojson&steps=false")
    req = urllib.request.Request(url, headers={"User-Agent": "content-studio (route maps, low volume)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read())
    if data.get("code") != "Ok":
        raise RuntimeError(f"OSRM: {data.get('code')} {data.get('message')}")
    rt = data["routes"][0]
    coords = _simplify([tuple(c) for c in rt["geometry"]["coordinates"]], eps)
    res = {"name": name, "stops": stops, "coords": [list(c) for c in coords], "miles": round(rt["distance"] / 1609.344, 1),
           "legs": [round(l["distance"] / 1609.344, 1) for l in rt["legs"]], "hours": round(rt["duration"] / 3600, 2),
           "source": "OSRM demo server, OpenStreetMap", "credit": CREDIT, "points_raw": len(rt["geometry"]["coordinates"])}
    cache_dir.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res))
    return res
