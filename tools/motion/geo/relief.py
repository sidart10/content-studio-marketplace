#!/usr/bin/env python3
"""Real-ground relief plates for map beats: free satellite imagery over terrain with baked cast shadows.

    relief.py bake --bbox LON1,LAT1,LON2,LAT2 --out PLATE.png [--size 1080x1920] [--imagery s2-2016|landsat|none]
                   [--year 2021] [--sun-az 300 --sun-alt 22] [--exaggerate 1.6] [--grade warm|natural]
    relief.py --self-test            (offline parts only: tile maths, terrarium decode, shadow and shade, compositing)
    from tools.motion.geo.relief import bake

What it makes: a Web Mercator picture of the bbox, widened to the output aspect, built from
  - imagery: Sentinel-2 cloudless 2016 by EOX (CC BY 4.0; the 2016 layer only, never the 2018+ layers, which are
    CC BY-NC-SA) or a Landsat Collection 2 Level-2 scene (USGS, public domain) through the Microsoft Planetary
    Computer STAC and data API (free, no key). Never Esri tiles: their terms are unsafe for a monetised channel.
  - terrain: AWS Terrain Tiles (terrarium PNG; SRTM, GMTED, USGS NED; public domain).
  - light: a hillshade and real cast shadows, ray-marched from every pixel toward a low sun with a penumbra that
    widens with distance, baked once so nothing shimmers when a camera moves over the plate.
Writes PLATE.png and PLATE.json: the exact Mercator bounds (route maps project points with merc_xy()), the sources,
every tile count, and `attribution`: the credit line that must go on screen (CC BY needs it visibly).

Caches: terrain tiles under workspace/4-Resources/geo/terrain-tiles/ (shared with edit-vlog map_base.py, git-ignored);
imagery tiles and Landsat chunks under .state/geo-tiles/ (git-ignored). Every download is logged with its URL, size
and date to .state/geo-tiles/manifest.jsonl. Network is only touched for tiles not in the cache.

Ported 2026-11-14 (Sid approved the port; plan workspace/4-Resources/research/tool-reviews/2026-11-13-oss-port-plan.md,
pick 9). The recipe is restated from Lemo-Opuscar styles/map-explainer/demo/tools/fetch.py (tile maths, mosaic,
download log; lines 21-58), prep.py (terrarium decode, water mask from imagery plus elevation, warm land grade, depth-
shaded sea; lines 20-98) and bake.py (cast-shadow ray march with a widening penumbra; lines 1-50), and the Landsat
search from styles/satellite-briefing/demo/tools/fetch_landsat.py (lines 15-180), commit 3a7132b.
Lemo-Opuscar by Lemomo (LemoLab), https://github.com/lemomo-ai/lemo-opuscar, code under MIT, changed.

    MIT License, Copyright (c) 2026 Lemomo (LemoLab)
    Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
    documentation files (the "Software"), to deal in the Software without restriction, including without limitation
    the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and
    to permit persons to whom the Software is furnished to do so, subject to the following conditions:
    The above copyright notice and this permission notice shall be included in all copies or substantial portions of
    the Software.
    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
    THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
    CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
    IN THE SOFTWARE.

Changes from the originals: one function instead of three demo scripts with a hard-coded strait; the flat 2D plate
instead of a 3D mesh (shadows ray-marched in pixel space with metres per pixel, hillshade added for the lit side);
numpy and PIL only (no scipy: bilinear sampling and the morphology are written here); a shared cache with the vlog
relief tiles; Landsat reduced to one least-cloudy scene per plate, resampled from lon/lat rows to Mercator rows.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import is_split_mode, resolve_layout


import argparse
import datetime
import io
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = engine_root()
PLUGIN = ROOT / "studio-plugin"
if PLUGIN.is_dir() and str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if __name__ == "__main__":
    try:
        from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402
        reexec_in_workspace_venv("numpy")
    except (FileNotFoundError, OSError):
        pass
import numpy as np  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402

TERRAIN_CACHE: Path | None = None
TILE_CACHE: Path | None = None
UA = {"User-Agent": "content-studio-relief/1.0 (documentary maps)"}


def _terrain_cache() -> Path:
    if TERRAIN_CACHE is not None:
        return TERRAIN_CACHE
    if is_split_mode():
        return resolve_layout().banks_dir / "geo/terrain-tiles"
    return ROOT / "workspace/4-Resources/geo/terrain-tiles"


def _tile_cache() -> Path:
    if TILE_CACHE is not None:
        return TILE_CACHE
    if is_split_mode():
        return resolve_layout().state_dir / "geo-tiles"
    return ROOT / ".state/geo-tiles"

TERRAIN_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
LAYERS = {
    # EOX s2cloudless 2016 in Web Mercator (WMTS: {z}/{y}/{x}). CC BY 4.0. The 2018+ layers are CC BY-NC-SA: never.
    "s2-2016": {"url": "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg",
                "ext": "jpg", "max_zoom": 14,
                "credit": "Sentinel-2 cloudless 2016 by EOX IT Services GmbH (CC BY 4.0), contains modified "
                          "Copernicus Sentinel data 2016"},
}
LANDSAT = {"stac": "https://planetarycomputer.microsoft.com/api/stac/v1/search",
           "data": "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox",
           "collection": "landsat-c2-l2",
           "credit": "Landsat imagery courtesy of the U.S. Geological Survey (public domain)"}
TERRAIN_CREDIT = "Elevation: AWS Terrain Tiles (Mapzen; SRTM, GMTED, USGS NED)"
BANNED_HOSTS = ("arcgis", "esri", "arcgisonline")   # licence unsafe for a monetised channel
MAX_TILES = 900


# ---------------------------------------------------------------- tile maths
def merc_xy(lon: float, lat: float) -> tuple[float, float]:
    """Web Mercator in world units 0..1 (x east, y south)."""
    lat = max(-85.05112878, min(85.05112878, lat))
    s = math.sin(math.radians(lat))
    return (lon + 180) / 360, 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)


def merc_lat(y: float) -> float:
    """Inverse of merc_xy's y."""
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y))))


def bounds_for(bbox, W, H):
    """Mercator bounds covering bbox (lon1, lat1, lon2, lat2), widened to the W:H aspect, centred."""
    lon1, lat1, lon2, lat2 = bbox
    x0, y1 = merc_xy(min(lon1, lon2), min(lat1, lat2))
    x1, y0 = merc_xy(max(lon1, lon2), max(lat1, lat2))
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    if w / h < W / H:
        w = h * W / H
    else:
        h = w * H / W
    return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2


def zoom_for(mb, W, max_zoom):
    """The smallest zoom whose tiles give at least one source pixel per output pixel across."""
    return max(1, min(max_zoom, math.ceil(math.log2(W / ((mb[2] - mb[0]) * 256)))))


def tile_range(mb, z):
    n = 2 ** z
    return int(mb[0] * n), int(mb[1] * n), int(min(mb[2] * n, n - 1e-9)), int(min(mb[3] * n, n - 1e-9))


def terrarium(rgb: np.ndarray) -> np.ndarray:
    """Terrarium PNG -> metres: R*256 + G + B/256 - 32768."""
    a = rgb.astype(np.float32)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


# ---------------------------------------------------------------- network + cache
def _log(rec):
    tile_cache = _tile_cache()
    tile_cache.mkdir(parents=True, exist_ok=True)
    with open(tile_cache / "manifest.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")


def http(url, data=None, headers=None, tries=4, timeout=120) -> bytes:
    if any(h in urllib.parse.urlparse(url).netloc.lower() for h in BANNED_HOSTS):
        raise ValueError(f"refusing {url}: Esri imagery is not licence-safe for a monetised channel")
    for k in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
            _log({"url": url, "bytes": len(b), "date": datetime.date.today().isoformat()})
            return b
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(2 + 3 * k)
    raise RuntimeError("unreachable")


def cached_tile(path: Path, url: str) -> bytes:
    if path.exists() and path.stat().st_size > 0:
        return path.read_bytes()
    b = http(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b)
    return b


def mosaic(mb, z, fetch_one, channels=3, dtype=np.uint8):
    """Fetch every tile covering mb at zoom z (threaded), paste into one array, crop to mb exactly.
    fetch_one(z, x, y) -> HxWxC array (256x256)."""
    tx0, ty0, tx1, ty1 = tile_range(mb, z)
    jobs = [(x, y) for y in range(ty0, ty1 + 1) for x in range(tx0, tx1 + 1)]
    if len(jobs) > MAX_TILES:
        raise ValueError(f"{len(jobs)} tiles at z{z} (cap {MAX_TILES}): use a smaller bbox or --zoom")
    big = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256, channels), dtype)
    with ThreadPoolExecutor(8) as ex:
        for (x, y), a in zip(jobs, ex.map(lambda j: fetch_one(z, *j), jobs)):
            big[(y - ty0) * 256:(y - ty0 + 1) * 256, (x - tx0) * 256:(x - tx0 + 1) * 256] = a.reshape(256, 256, channels)
    n = 2 ** z
    crop = ((mb[0] * n - tx0) * 256, (mb[1] * n - ty0) * 256, (mb[2] * n - tx0) * 256, (mb[3] * n - ty0) * 256)
    return big, crop, len(jobs)


def resample(arr: np.ndarray, crop, W, H) -> np.ndarray:
    """Bilinear sample of arr (H0xW0[xC], float) over crop box (px) onto a W x H grid of pixel centres."""
    x0, y0, x1, y1 = crop
    xs = x0 + (np.arange(W) + 0.5) / W * (x1 - x0) - 0.5
    ys = y0 + (np.arange(H) + 0.5) / H * (y1 - y0) - 0.5
    return bilinear(arr, *np.meshgrid(xs, ys))


def bilinear(a: np.ndarray, X: np.ndarray, Y: np.ndarray) -> np.ndarray:
    """Sample a at float coordinates (clamped to the edge), like ndimage.map_coordinates(order=1, mode='nearest')."""
    h, w = a.shape[:2]
    X = np.clip(X, 0, w - 1)
    Y = np.clip(Y, 0, h - 1)
    x0 = np.floor(X).astype(np.int32)
    y0 = np.floor(Y).astype(np.int32)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx, fy = X - x0, Y - y0
    if a.ndim == 3:
        fx, fy = fx[..., None], fy[..., None]
    top = a[y0, x0] * (1 - fx) + a[y0, x1] * fx
    bot = a[y1, x0] * (1 - fx) + a[y1, x1] * fx
    return top * (1 - fy) + bot * fy


def fetch_terrain(mb, W, H, zoom=None):
    z = zoom or min(13, zoom_for(mb, W, 13) - 1)   # elevation is smooth: one zoom under the imagery is plenty

    def one(z, x, y):
        p = _terrain_cache() / str(z) / str(x) / f"{y}.png"
        b = cached_tile(p, TERRAIN_URL.format(z=z, x=x, y=y))
        return terrarium(np.asarray(Image.open(io.BytesIO(b)).convert("RGB")))[..., None]

    big, crop, n = mosaic(mb, z, one, 1, np.float32)
    return resample(big[..., 0], crop, W, H).astype(np.float32), {"z": z, "tiles": n}


def fetch_s2(mb, W, H, zoom=None):
    L = LAYERS["s2-2016"]
    z = zoom or zoom_for(mb, W, L["max_zoom"])

    def one(z, x, y):
        p = _tile_cache() / "s2cloudless-2016" / str(z) / str(x) / f"{y}.{L['ext']}"
        b = cached_tile(p, L["url"].format(z=z, x=x, y=y))
        return np.asarray(Image.open(io.BytesIO(b)).convert("RGB"))

    big, crop, n = mosaic(mb, z, one)
    rgb = resample(big.astype(np.float32) / 255, crop, W, H)
    return np.clip(rgb, 0, 1), {"layer": "s2cloudless_3857 (2016)", "z": z, "tiles": n}


def fetch_landsat(mb, W, H, year=None, max_cloud=15):
    """One least-cloudy Landsat C2 L2 scene covering the plate centre, read through the Planetary Computer data API
    on a lon/lat grid, then resampled to Mercator rows. Surface reflectance -> display RGB with a gentle gamma."""
    lon0, lat0 = mb[0] * 360 - 180, merc_lat(mb[3])
    lon1, lat1 = mb[2] * 360 - 180, merc_lat(mb[1])
    year = year or (datetime.date.today().year - 1)
    body = {"collections": [LANDSAT["collection"]], "bbox": [lon0, lat0, lon1, lat1],
            "datetime": f"{year}-04-01/{year}-10-31", "limit": 100,
            "query": {"eo:cloud_cover": {"lt": max_cloud}, "platform": {"in": ["landsat-8", "landsat-9"]}}}
    feats = json.loads(http(LANDSAT["stac"], json.dumps(body).encode(), {"Content-Type": "application/json"}))["features"]
    cx, cy = (lon0 + lon1) / 2, (lat0 + lat1) / 2
    cover = [f for f in feats if f["bbox"][0] <= lon0 and f["bbox"][2] >= lon1 and f["bbox"][1] <= lat0
             and f["bbox"][3] >= lat1] or [f for f in feats if f["bbox"][0] <= cx <= f["bbox"][2]
                                            and f["bbox"][1] <= cy <= f["bbox"][3]]
    if not cover:
        raise ValueError(f"no Landsat 8/9 scene under {max_cloud}% cloud covers the plate in {year}")
    item = min(cover, key=lambda f: f["properties"].get("eo:cloud_cover", 100))
    # lon/lat grid at roughly the output resolution; rows evenly spaced in latitude
    GW = W                                           # square pixels in metres at the plate's centre latitude
    GH = max(16, int(round((lat1 - lat0) / ((lon1 - lon0) / GW * math.cos(math.radians(cy))))))
    cache = _tile_cache() / "landsat" / f"{item['id']}_{lon0:.4f}_{lat0:.4f}_{lon1:.4f}_{lat1:.4f}_{GW}x{GH}.npy"
    if cache.exists():
        arr = np.load(cache)
    else:
        arr = np.zeros((4, GH, GW), np.float32)
        CH = 1400
        dlon, dlat = (lon1 - lon0) / GW, (lat1 - lat0) / GH
        for r0 in range(0, GH, CH):
            for c0 in range(0, GW, CH):
                cw, ch = min(CH, GW - c0), min(CH, GH - r0)
                bb = (lon0 + c0 * dlon, lat1 - (r0 + ch) * dlat, lon0 + (c0 + cw) * dlon, lat1 - r0 * dlat)
                qs = [("collection", LANDSAT["collection"]), ("item", item["id"]), ("assets", "red"),
                      ("assets", "green"), ("assets", "blue"), ("resampling", "bilinear"), ("reproject", "bilinear")]
                url = (f"{LANDSAT['data']}/{bb[0]:.6f},{bb[1]:.6f},{bb[2]:.6f},{bb[3]:.6f}/{cw}x{ch}.npy?"
                       + urllib.parse.urlencode(qs))
                a = np.load(io.BytesIO(http(url, timeout=240)), allow_pickle=False)
                arr[:, r0:r0 + ch, c0:c0 + cw] = a[:4]
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, arr)
    refl = np.clip(arr[:3] * 2.75e-5 - 0.2, 0, 1)           # USGS C2 L2 surface reflectance scale and offset
    rgb = np.clip(refl.transpose(1, 2, 0) / 0.28, 0, 1) ** (1 / 1.6)
    # lon/lat rows -> Mercator rows (columns are already linear in lon)
    ys = (np.arange(H) + 0.5) / H * (mb[3] - mb[1]) + mb[1]
    lats = np.array([merc_lat(y) for y in ys])
    rows = (lat1 - lats) / (lat1 - lat0) * GH - 0.5
    cols = (np.arange(W) + 0.5) / W * GW - 0.5
    X, Y = np.meshgrid(cols, rows)
    out = bilinear(rgb, X, Y)
    date = item["properties"].get("datetime", "")[:10]
    return np.clip(out, 0, 1), {"item": item["id"], "date": date,
                                "cloud": item["properties"].get("eo:cloud_cover"), "grid": [GW, GH]}


# ---------------------------------------------------------------- light
def metres_per_px(mb, W, lat_c):
    return 40075016.7 * (mb[2] - mb[0]) / W * math.cos(math.radians(lat_c))


def hillshade(elev, mpp, az=300.0, alt=22.0, ex=1.6):
    """Lambert shade 0..1 of the exaggerated surface for a sun at azimuth az (deg clockwise from north), altitude
    alt."""
    gy, gx = np.gradient(elev * ex, mpp)          # gy: down the image = south
    nx, ny, nz = -gx, gy, np.ones_like(elev)      # normal in (east, north, up)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz)
    a, h = math.radians(az), math.radians(alt)
    sx, sy, sz = math.sin(a) * math.cos(h), math.cos(a) * math.cos(h), math.sin(h)
    return np.clip((nx * sx + ny * sy + nz * sz) / norm, 0, 1)


def cast_shadows(elev, mpp, az=300.0, alt=22.0, ex=1.6, reach_m=None):
    """1 = lit, 0 = in shadow. For every pixel march toward the sun; where terrain rises above the ray the pixel is
    occluded, softened by a penumbra that widens with distance (Lemo bake.py: (hs - ray) / (20 m + 0.04 d))."""
    y = np.maximum(elev, 0) * ex                    # sea flat at 0, like the source
    H, W = y.shape
    a, tan = math.radians(az), math.tan(math.radians(alt))
    dcol, drow = math.sin(a), -math.cos(a)          # one pixel step toward the sun (north = up = -row)
    relief = float(y.max() - y.min())
    reach = reach_m or min(relief / max(tan, 1e-3) * 1.1, math.hypot(W, H) * mpp)
    R, C = np.mgrid[0:H, 0:W].astype(np.float32)
    occ = np.zeros_like(y)
    step = 0.75 * mpp
    d = step
    while d < reach:
        hs = bilinear(y, C + dcol * d / mpp, R + drow * d / mpp)
        ray = y + d * tan
        occ = np.maximum(occ, (hs - ray) / (20.0 + d * 0.04))
        d += step * (1 + d / (60 * mpp))           # coarser steps far away
    lit = np.clip(1 - occ, 0, 1)
    return lit * lit * (3 - 2 * lit)


# ---------------------------------------------------------------- picture
def _erode(mask, r):
    return np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(2 * r + 1))) > 127


def _dilate(mask, r):
    return np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * r + 1))) > 127


def _blur(a, r):
    im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255


def water_mask(rgb, elev, mode="auto"):
    """Sea: at or below 1 m, or dark and bluer than red over low ground (Lemo prep.py), opened and closed.
    mode "sea" keeps only the 1 m rule: at city scale the colour rule reads dark roofs and shade as water
    (central London, 2026-11-15). mode "none" grades everything as land."""
    if mode == "none":
        return np.zeros(elev.shape, bool)
    if mode == "sea":
        return _erode(_dilate(_dilate(_erode(elev <= 1.0, 2), 2), 2), 2)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    water = (elev <= 1.0) | ((b > r + 0.015) & (lum < 0.42) & (elev < 12))
    water = _dilate(_erode(water, 2), 2)            # opening
    water = _erode(_dilate(water, 2), 2)            # closing
    return water


def grade(rgb, elev, water, look="warm"):
    """Lemo prep.py grade in linear light: land a little warmer and less saturated with more contrast; sea shaded
    by depth, the shallows keeping the imagery's texture toned teal."""
    lin = rgb ** 2.2
    if look == "natural":
        land = lin
    else:
        l = (lin * np.array([0.2126, 0.7152, 0.0722], np.float32)).sum(-1, keepdims=True)
        land = l + (lin - l) * 0.82
        land = np.clip(land * np.array([1.06, 1.0, 0.88], np.float32) * 0.9, 0, 1) ** 1.12 * 1.08
    depth = np.clip(-elev, 0, 120)
    sh = np.exp(-depth / 9.0)[..., None]
    deep, mid, teal = (np.array(c, np.float32) for c in ([.008, .030, .066], [.014, .055, .095], [.03, .17, .19]))
    dd = np.clip(depth / 90, 0, 1)[..., None]
    sea = mid * (1 - dd) + deep * dd
    shallow = 0.55 * teal + 0.45 * lin * np.array([0.55, 0.95, 1.0], np.float32)
    sea = sea * (1 - sh * 0.85) + shallow * (sh * 0.85)
    wm = _blur(water.astype(np.float32), 1.2)[..., None]
    return land * (1 - wm) + sea * wm, wm


def compose(rgb, elev, mpp, az=300.0, alt=22.0, ex=1.6, look="warm", ambient=0.42, exposure="auto", target=0.46,
            water="auto"):
    """Imagery (0..1 RGB) + elevation (m) on the same grid -> lit plate (0..1 RGB) and the shadow field.
    exposure "auto" lifts the land's median display luminance to `target` (gain capped at 2.4x linear, never darker);
    a number is a plain linear gain; None leaves it."""
    water = water_mask(rgb, elev, water)
    alb, wm = grade(rgb, elev, water, look)
    shade = hillshade(elev, mpp, az, alt, ex)
    lit = cast_shadows(elev, mpp, az, alt, ex)
    flat = math.sin(math.radians(alt))              # what level ground gets: keep it at ~1 so the imagery holds
    light = ambient + (1 - ambient) * np.clip(shade / max(flat, 1e-3), 0, 1.35) * lit
    land = wm[..., 0] < 0.5
    if land.any():                                  # typical ground at 1: the shadows darken, the plate does not
        light = light / max(float(np.median(light[land])), 1e-3)
    light = light * (1 - wm[..., 0]) + wm[..., 0]   # the sea is not hillshaded
    lit_lin = alb * light[..., None]
    if exposure == "auto" and land.any():          # forest and rock imagery is dark: lift land to a set median
        lum = (lit_lin * np.array([0.2126, 0.7152, 0.0722], np.float32)).sum(-1)
        med = float(np.median(lum[land])) ** (1 / 2.2)
        lit_lin = lit_lin * min(2.4, max(1.0, (target / max(med, 1e-3)) ** 2.2))
    elif isinstance(exposure, (int, float)):
        lit_lin = lit_lin * float(exposure)
    out = np.clip(lit_lin, 0, 1) ** (1 / 2.2)
    return out, lit


def bake(bbox, out: Path, W=1080, H=1920, imagery="s2-2016", year=None, az=300.0, alt=22.0, ex=1.6, look="warm",
         zoom=None, water="auto") -> dict:
    mb = bounds_for(bbox, W, H)
    lat_c = merc_lat((mb[1] + mb[3]) / 2)
    mpp = metres_per_px(mb, W, lat_c)
    elev, tmeta = fetch_terrain(mb, W, H)
    credits = []
    if imagery == "s2-2016":
        rgb, imeta = fetch_s2(mb, W, H, zoom)
        credits.append(LAYERS["s2-2016"]["credit"])
    elif imagery == "landsat":
        rgb, imeta = fetch_landsat(mb, W, H, year)
        credits.append(LANDSAT["credit"] + (f", {imeta['date']}" if imeta.get("date") else ""))
    elif imagery == "none":
        rgb, imeta = np.full((H, W, 3), 0.78, np.float32), {}
    else:
        raise ValueError(f"unknown imagery {imagery!r} (s2-2016, landsat, none)")
    credits.append(TERRAIN_CREDIT)
    pic, lit = compose(rgb, elev, mpp, az, alt, ex, look, water=water)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((pic * 255 + 0.5).astype(np.uint8)).save(out)
    meta = {"schema": "relief-plate.v1", "bbox": list(bbox), "merc": list(mb), "size": [W, H],
            "metres_per_px": round(mpp, 3), "imagery": imagery, "imagery_meta": imeta, "terrain_meta": tmeta,
            "sun": {"azimuth": az, "altitude": alt}, "exaggeration": ex, "grade": look,
            "shadowed_share": round(float((lit < 0.5).mean()), 4),
            "attribution": "; ".join(credits), "made": datetime.date.today().isoformat()}
    out.with_suffix(".json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta


# ---------------------------------------------------------------- self-test (offline)
def self_test() -> int:
    fails = []

    def ok(name, cond, info=""):
        print(("PASS " if cond else "FAIL ") + name + (f"  {info}" if info else ""))
        if not cond:
            fails.append(name)

    x, y = merc_xy(-119.6, 37.74)
    ok("mercator round trip", abs(merc_lat(y) - 37.74) < 1e-9 and abs(x * 360 - 180 + 119.6) < 1e-9)
    mb = bounds_for((-119.7, 37.7, -119.5, 37.8), 1080, 1920)
    ok("bounds widened to 9:16", abs((mb[2] - mb[0]) / (mb[3] - mb[1]) - 1080 / 1920) < 1e-9)
    ok("zoom gives >= 1 source px per output px", (mb[2] - mb[0]) * 2 ** zoom_for(mb, 1080, 20) * 256 >= 1080)
    rgb = np.zeros((1, 2, 3), np.uint8)
    rgb[0, 0] = (128, 0, 0)          # 0 m
    rgb[0, 1] = (128, 100, 128)      # 100.5 m
    e = terrarium(rgb)
    ok("terrarium decode", abs(e[0, 0]) < 1e-6 and abs(e[0, 1] - 100.5) < 1e-6, str(e))
    a = np.arange(16, dtype=np.float32).reshape(4, 4)
    ok("bilinear midpoint", abs(float(bilinear(a, np.array([1.5]), np.array([0.5]))[0]) - 3.5) < 1e-6)
    try:
        http("https://server.arcgisonline.com/x")
        ok("Esri refused", False)
    except ValueError:
        ok("Esri refused", True)
    ok("2016 layer only", "s2cloudless_3857" in LAYERS["s2-2016"]["url"] and "2018" not in LAYERS["s2-2016"]["url"])
    # a cone in the middle of a flat plain, sun from the west (az 270), low: the shadow falls east of the peak
    n = 160
    R, C = np.mgrid[0:n, 0:n].astype(np.float32)
    cone = np.clip(800 - 22 * np.hypot(R - 80, C - 80), 0, None) + 5
    lit = cast_shadows(cone, 30.0, az=270, alt=15, ex=1.0)
    ok("shadow falls away from the sun", lit[80, 125] < 0.3 and lit[80, 30] > 0.95,
       f"east {lit[80, 125]:.2f} west {lit[80, 30]:.2f}")
    ok("flat ground far from the cone is lit", lit[5, 5] > 0.99 and lit[150, 150] > 0.99)
    sh = hillshade(cone, 30.0, az=270, alt=15, ex=1.0)
    ok("west slope brighter than east slope", sh[80, 60] > sh[80, 100], f"{sh[80, 60]:.2f} vs {sh[80, 100]:.2f}")
    img = np.full((n, n, 3), 0.5, np.float32)
    img[:, :20] = [0.05, 0.08, 0.15]                 # a dark blue strip at sea level = sea
    elev = cone.copy()
    elev[:, :20] = -10
    pic, _ = compose(img, elev, 30.0, az=270, alt=15, ex=1.0)
    ok("compose shape and range", pic.shape == (n, n, 3) and 0 <= pic.min() and pic.max() <= 1)
    ok("sea darker and bluer than land", pic[80, 5, 2] > pic[80, 5, 0] and pic[80, 5].mean() < pic[10, 140].mean())
    ok("cast shadow visible in the plate", pic[80, 125].mean() < pic[80, 30].mean() * 0.8)
    print(f"\n{'OK' if not fails else 'FAILED'}: {len(fails)} failure(s)")
    return 1 if fails else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("bake", help="bake one relief plate")
    b.add_argument("--bbox", required=True, help="lon1,lat1,lon2,lat2")
    b.add_argument("--out", required=True, type=Path)
    b.add_argument("--size", default="1080x1920")
    b.add_argument("--imagery", default="s2-2016", choices=["s2-2016", "landsat", "none"])
    b.add_argument("--year", type=int, help="Landsat: the year to search (April to October)")
    b.add_argument("--sun-az", type=float, default=300.0, help="degrees clockwise from north (300 = west-north-west)")
    b.add_argument("--sun-alt", type=float, default=22.0)
    b.add_argument("--exaggerate", type=float, default=1.6)
    b.add_argument("--grade", default="warm", choices=["warm", "natural"])
    b.add_argument("--zoom", type=int, help="imagery zoom (default: auto from the output width)")
    b.add_argument("--water", default="auto", choices=["auto", "sea", "none"],
                   help="water mask: auto (elevation + colour), sea (at or below 1 m only; use at city scale), none")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.cmd == "bake":
        bbox = tuple(float(v) for v in a.bbox.split(","))
        W, H = (int(v) for v in a.size.lower().split("x"))
        meta = bake(bbox, a.out, W, H, a.imagery, a.year, a.sun_az, a.sun_alt, a.exaggerate, a.grade, a.zoom, a.water)
        print(json.dumps(meta, indent=1))
        return 0
    ap.error("bake or --self-test")


if __name__ == "__main__":
    sys.exit(main())
