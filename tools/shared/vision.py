"""macOS-first Apple Vision adapter with structured non-darwin skips.

Wraps OCR (``VNRecognizeTextRequest``), face detection/landmarks
(``VNDetectFaceRectanglesRequest`` / ``VNDetectFaceLandmarksRequest``), and
person segmentation (``VNGeneratePersonSegmentationRequest``) behind lazy
platform-guarded helpers so non-macOS callers never crash on missing PyObjC
frameworks.
"""
from __future__ import annotations

from dataclasses import dataclass
import importlib
import sys
from pathlib import Path
from typing import Any, Literal

VisionStatus = Literal["ok", "skipped_platform_unsupported", "error"]
_SKIP_PREFIX = "macOS Apple Vision required"


@dataclass(frozen=True)
class VisionResult:
    """Structured result returned by every adapter operation."""

    status: VisionStatus
    items: list[dict[str, Any]]
    output_path: Path | None = None
    reason: str | None = None


def _load_frameworks() -> tuple[Any, Any, Any] | None:
    if sys.platform != "darwin":
        return None
    try:
        vision = importlib.import_module("Vision")
        quartz = importlib.import_module("Quartz")
        foundation = importlib.import_module("Foundation")
    except ImportError:
        return None
    if vision is None or quartz is None or foundation is None:
        return None
    if not hasattr(foundation, "NSURL"):
        return None
    return vision, quartz, foundation


def _skip_result() -> VisionResult:
    if sys.platform != "darwin":
        reason = f"{_SKIP_PREFIX} (current platform: {sys.platform})"
    else:
        reason = f"{_SKIP_PREFIX} (pyobjc Vision/Quartz/Foundation not installed)"
    return VisionResult(status="skipped_platform_unsupported", items=[], output_path=None, reason=reason)


def vision_available() -> bool:
    """Return True when running on macOS with PyObjC Vision/Quartz/Foundation available."""
    return _load_frameworks() is not None


def _load_cgimage(image_path: Path, quartz: Any, foundation: Any) -> tuple[Any, int, int] | None:
    url = foundation.NSURL.fileURLWithPath_(str(image_path.resolve()))
    src = quartz.CGImageSourceCreateWithURL(url, None)
    if src is None:
        return None
    img = quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
    if img is None:
        return None
    return img, int(quartz.CGImageGetWidth(img)), int(quartz.CGImageGetHeight(img))


def _eye_openness(region: Any) -> float | None:
    if region is None or region.pointCount() < 4:
        return None
    pts = region.normalizedPoints()
    xs = [pts[i].x for i in range(region.pointCount())]
    ys = [pts[i].y for i in range(region.pointCount())]
    width = max(xs) - min(xs)
    return round(float((max(ys) - min(ys)) / width), 3) if width > 0 else None


def _pupil_eye_y(bb: Any, landmarks: Any) -> float | None:
    if landmarks is None:
        return None
    ys: list[float] = []
    for region in (landmarks.leftPupil(), landmarks.rightPupil()):
        if region is not None and region.pointCount():
            pts = region.normalizedPoints()
            ys.extend(
                1.0 - (bb.origin.y + pts[i].y * bb.size.height)
                for i in range(region.pointCount())
            )
    return float(sum(ys) / len(ys)) if ys else None


def ocr_text_boxes(image_path: Path, *, accurate: bool = True) -> VisionResult:
    """Recognize text lines and normalized bounding boxes in an image."""
    frameworks = _load_frameworks()
    if frameworks is None:
        return _skip_result()
    vision, quartz, foundation = frameworks
    path = Path(image_path)
    if not path.is_file():
        return VisionResult(status="error", items=[], output_path=None, reason=f"image not found: {path}")
    loaded = _load_cgimage(path, quartz, foundation)
    if loaded is None:
        return VisionResult(status="error", items=[], output_path=None, reason=f"could not decode image: {path}")
    img, iw, ih = loaded
    req = vision.VNRecognizeTextRequest.alloc().init()
    level = (
        vision.VNRequestTextRecognitionLevelAccurate
        if accurate
        else vision.VNRequestTextRecognitionLevelFast
    )
    req.setRecognitionLevel_(level)
    req.setUsesLanguageCorrection_(False)
    handler = vision.VNImageRequestHandler.alloc().initWithCGImage_options_(img, None)
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        return VisionResult(status="error", items=[], output_path=None, reason=str(err))
    items: list[dict[str, Any]] = []
    for obs in req.results() or []:
        cands = obs.topCandidates_(1)
        if not cands:
            continue
        cand = cands[0]
        bb = obs.boundingBox()
        x = float(bb.origin.x)
        y_top = float(1.0 - bb.origin.y - bb.size.height)
        w = float(bb.size.width)
        h = float(bb.size.height)
        items.append(
            {
                "text": str(cand.string()),
                "confidence": round(float(cand.confidence()), 4),
                "x": round(x, 4),
                "y": round(y_top, 4),
                "w": round(w, 4),
                "h": round(h, 4),
                "bbox": [round(x, 6), round(y_top, 6), round(w, 6), round(h, 6)],
                "vision_bbox": [
                    round(float(bb.origin.x), 6),
                    round(float(bb.origin.y), 6),
                    round(float(bb.size.width), 6),
                    round(float(bb.size.height), 6),
                ],
                "image_size": [iw, ih],
            }
        )
    items.sort(key=lambda item: (item["y"], item["x"]))
    return VisionResult(status="ok", items=items, output_path=None, reason=None)


def detect_faces(image_path: Path, *, landmarks: bool = False) -> VisionResult:
    """Detect faces (and optional eye landmarks/openness) in normalized coordinates."""
    frameworks = _load_frameworks()
    if frameworks is None:
        return _skip_result()
    vision, quartz, foundation = frameworks
    path = Path(image_path)
    if not path.is_file():
        return VisionResult(status="error", items=[], output_path=None, reason=f"image not found: {path}")
    loaded = _load_cgimage(path, quartz, foundation)
    if loaded is None:
        return VisionResult(status="error", items=[], output_path=None, reason=f"could not decode image: {path}")
    img, iw, ih = loaded
    handler = vision.VNImageRequestHandler.alloc().initWithCGImage_options_(img, None)
    rect_req = vision.VNDetectFaceRectanglesRequest.alloc().init()
    ok, err = handler.performRequests_error_([rect_req], None)
    if not ok:
        return VisionResult(status="error", items=[], output_path=None, reason=str(err))
    observations = list(rect_req.results() or [])
    if landmarks and observations:
        lm_req = vision.VNDetectFaceLandmarksRequest.alloc().init()
        lm_req.setInputFaceObservations_(observations)
        ok, err = handler.performRequests_error_([lm_req], None)
        if not ok:
            return VisionResult(status="error", items=[], output_path=None, reason=str(err))
        if lm_req.results():
            observations = list(lm_req.results())
    items: list[dict[str, Any]] = []
    for obs in observations:
        bb = obs.boundingBox()
        x = float(bb.origin.x)
        y_top = float(1.0 - bb.origin.y - bb.size.height)
        w = float(bb.size.width)
        h = float(bb.size.height)
        entry: dict[str, Any] = {
            "x": round(x, 6),
            "y": round(y_top, 6),
            "w": round(w, 6),
            "h": round(h, 6),
            "bbox": [round(x, 6), round(y_top, 6), round(w, 6), round(h, 6)],
            "vision_bbox": [
                round(float(bb.origin.x), 6),
                round(float(bb.origin.y), 6),
                round(float(bb.size.width), 6),
                round(float(bb.size.height), 6),
            ],
            "height_share": round(h, 3),
            "confidence": round(float(obs.confidence()), 3),
            "image_size": [iw, ih],
        }
        if landmarks:
            lm = obs.landmarks() if hasattr(obs, "landmarks") else None
            le = _eye_openness(lm.leftEye()) if lm is not None else None
            re_ = _eye_openness(lm.rightEye()) if lm is not None else None
            opens = [v for v in (le, re_) if v is not None]
            entry["eye_y"] = _pupil_eye_y(bb, lm)
            entry["eye_openness"] = {
                "left": le,
                "right": re_,
                "mean": round(sum(opens) / len(opens), 3) if opens else None,
            }
            entry["cx"] = float(bb.origin.x + bb.size.width / 2)
            entry["cy"] = float(bb.origin.y + bb.size.height / 2)
            nose = _region_points(lm.noseCrest()) if lm is not None else None
            l_eye = _region_points(lm.leftEye()) if lm is not None else None
            r_eye = _region_points(lm.rightEye()) if lm is not None else None
            l_pup = _region_points(lm.leftPupil()) if lm is not None else None
            r_pup = _region_points(lm.rightPupil()) if lm is not None else None
            entry["turn"] = (
                float(sum(p[0] for p in nose) / len(nose) - 0.5)
                if nose
                else None
            )
            gaze_pairs = []
            for eye, pup in ((l_eye, l_pup), (r_eye, r_pup)):
                if eye and pup:
                    xs = [p[0] for p in eye]
                    ys = [p[1] for p in eye]
                    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
                    if x1 > x0 and y1 > y0:
                        px = sum(p[0] for p in pup) / len(pup)
                        py = sum(p[1] for p in pup) / len(pup)
                        gaze_pairs.append(((px - x0) / (x1 - x0), (py - y0) / (y1 - y0)))
            if gaze_pairs:
                entry["gx"] = float(sum(v[0] for v in gaze_pairs) / len(gaze_pairs))
                entry["gy"] = float(sum(v[1] for v in gaze_pairs) / len(gaze_pairs))
            else:
                entry["gx"] = None
                entry["gy"] = None
        items.append(entry)
    items.sort(key=lambda item: -(item["w"] * item["h"]))
    return VisionResult(status="ok", items=items, output_path=None, reason=None)


def _region_points(region: Any) -> list[tuple[float, float]] | None:
    if region is None or region.pointCount() == 0:
        return None
    pts = region.normalizedPoints()
    return [(float(pts[i].x), float(pts[i].y)) for i in range(region.pointCount())]


def _nth_index(index_set: Any, n: int) -> int:
    idx = index_set.firstIndex()
    for _ in range(n):
        idx = index_set.indexGreaterThanIndex_(idx)
    return idx


def _read_float32_mask(buf: Any, quartz: Any) -> Any:
    import numpy as np

    quartz.CVPixelBufferLockBaseAddress(buf, 0)
    try:
        h = int(quartz.CVPixelBufferGetHeight(buf))
        w = int(quartz.CVPixelBufferGetWidth(buf))
        stride = int(quartz.CVPixelBufferGetBytesPerRow(buf))
        raw = quartz.CVPixelBufferGetBaseAddress(buf).as_buffer(stride * h)
        return np.frombuffer(raw, dtype=np.float32).reshape(h, stride // 4)[:, :w].copy()
    finally:
        quartz.CVPixelBufferUnlockBaseAddress(buf, 0)


def foreground_mask(
    image_path: Path,
    out_path: Path | None = None,
    *,
    largest: bool = False,
) -> VisionResult:
    """Compute a foreground instance mask PNG via Apple Vision (macOS 14+)."""
    frameworks = _load_frameworks()
    if frameworks is None:
        return _skip_result()
    vision, quartz, foundation = frameworks
    path = Path(image_path)
    if not path.is_file():
        return VisionResult(status="error", items=[], output_path=None, reason=f"image not found: {path}")
    if not hasattr(vision, "VNGenerateForegroundInstanceMaskRequest"):
        return VisionResult(
            status="skipped_platform_unsupported",
            items=[],
            output_path=None,
            reason=f"{_SKIP_PREFIX} (VNGenerateForegroundInstanceMaskRequest unavailable)",
        )
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        return VisionResult(status="error", items=[], output_path=None, reason=f"numpy and Pillow required: {exc}")
    url = foundation.NSURL.fileURLWithPath_(str(path.resolve()))
    handler = vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
    req = vision.VNGenerateForegroundInstanceMaskRequest.alloc().init()
    ok, err = handler.performRequests_error_([req], None)
    if not ok or not req.results():
        return VisionResult(status="error", items=[], output_path=None, reason=f"no subject found in {path} ({err})")
    obs = req.results()[0]
    instances = obs.allInstances()
    if largest and instances.count() > 1:
        best, best_n = None, -1
        for i in range(instances.count()):
            one = foundation.NSIndexSet.indexSetWithIndex_(
                instances.firstIndex() if i == 0 else _nth_index(instances, i)
            )
            buf_i, _ = obs.generateScaledMaskForImageForInstances_fromRequestHandler_error_(one, handler, None)
            if buf_i is None:
                continue
            m = _read_float32_mask(buf_i, quartz)
            score = int((m > 0.5).sum())
            if score > best_n:
                best, best_n = m, score
        if best is None:
            return VisionResult(status="error", items=[], output_path=None, reason="mask failed")
        mask = np.clip(best, 0.0, 1.0)
    else:
        buf, err = obs.generateScaledMaskForImageForInstances_fromRequestHandler_error_(instances, handler, None)
        if buf is None:
            return VisionResult(status="error", items=[], output_path=None, reason=f"mask failed: {err}")
        mask = np.clip(_read_float32_mask(buf, quartz), 0.0, 1.0)
    target = Path(out_path) if out_path is not None else None
    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((mask * 255.0).astype(np.uint8), mode="L").save(target)
    return VisionResult(
        status="ok",
        items=[{"width": int(mask.shape[1]), "height": int(mask.shape[0]), "coverage": round(float((mask > 0.5).mean()), 4)}],
        output_path=target,
        reason=None,
    )


def ocr_tiled_lines(
    image_path: Path,
    *,
    tile: int = 2400,
    overlap: int = 300,
    phrases: list[str] | None = None,
    width: float = 1080.0,
    pad: float = 6.0,
) -> VisionResult:
    """Read tall captures in overlapping vertical slices, with optional phrase-range boxes."""
    import difflib
    import re

    frameworks = _load_frameworks()
    if frameworks is None:
        return _skip_result()
    vision, quartz, foundation = frameworks
    path = Path(image_path)
    if not path.is_file():
        return VisionResult(status="error", items=[], output_path=None, reason=f"image not found: {path}")
    loaded = _load_cgimage(path, quartz, foundation)
    if loaded is None:
        return VisionResult(status="error", items=[], output_path=None, reason=f"could not decode image: {path}")
    img, iw, ih = loaded
    raw_lines: list[tuple[Any, int, int, int]] = []
    seen: set[tuple[str, int]] = set()
    y0 = 0
    while True:
        th = min(tile, ih - y0)
        tile_img = quartz.CGImageCreateWithImageInRect(img, quartz.CGRectMake(0, y0, iw, th))
        req = vision.VNRecognizeTextRequest.alloc().init()
        req.setRecognitionLevel_(vision.VNRequestTextRecognitionLevelAccurate)
        req.setUsesLanguageCorrection_(False)
        handler = vision.VNImageRequestHandler.alloc().initWithCGImage_options_(tile_img, None)
        ok, err = handler.performRequests_error_([req], None)
        if not ok:
            return VisionResult(status="error", items=[], output_path=None, reason=str(err))
        for obs in req.results() or []:
            cand = obs.topCandidates_(1)[0]
            bb = obs.boundingBox()
            top = round(y0 + (1 - bb.origin.y - bb.size.height) * th)
            key = (str(cand.string()), top // 20)
            if key not in seen:
                seen.add(key)
                raw_lines.append((cand, y0, th, top))
        if y0 + th >= ih:
            break
        y0 += tile - overlap
    raw_lines.sort(key=lambda r: r[3])
    cands = [(c, y, t) for c, y, t, _ in raw_lines]
    scale = width / iw

    def _box(line: tuple[Any, int, int], start: int, end: int) -> tuple[float, float, float, float] | None:
        cand, ly0, lth = line
        rect, _ = cand.boundingBoxForRange_error_((start, end - start), None)
        if rect is None:
            return None
        bb = rect.boundingBox()
        return bb.origin.x * iw, ly0 + (1 - bb.origin.y - bb.size.height) * lth, bb.size.width * iw, bb.size.height * lth

    if phrases is None:
        items = []
        for c in cands:
            txt = str(c[0].string())
            b = _box(c, 0, len(txt))
            if b:
                items.append({"text": txt, "rect": [round(v * scale) for v in b], "image_size": [iw, ih]})
        return VisionResult(status="ok", items=items, output_path=None, reason=None)

    def _finds(text: str, phrase: str) -> list[tuple[int, int]]:
        pat = r"(?<!\w)" + r"\s+".join(re.escape(w) for w in phrase.split()) + r"(?!\w)"
        return [(m.start(), m.end()) for m in re.finditer(pat, text, re.I)]

    results: list[dict[str, Any]] = []
    for ph in phrases:
        hits: list[tuple[tuple[Any, int, int], int, int]] = []
        words = ph.split()
        for c in cands:
            hits += [(c, i, j) for i, j in _finds(str(c[0].string()), ph)]
        if not hits and len(words) > 1:
            for idx, c in enumerate(cands[:-1]):
                line_text = str(c[0].string()).rstrip()
                nxt_text = str(cands[idx + 1][0].string())
                for cut in range(len(words) - 1, 0, -1):
                    head = _finds(line_text, " ".join(words[:cut]))
                    tail = _finds(nxt_text, " ".join(words[cut:]))
                    if head and head[-1][1] == len(line_text) and tail and tail[0][0] == 0:
                        hits += [(c, *head[-1]), (cands[idx + 1], *tail[0])]
                        break
        if not hits:
            def _fit(line_text: str, q: str = ph.lower()) -> float:
                low = line_text.lower()
                return max(
                    (difflib.SequenceMatcher(None, q, low[i:i + len(q)]).ratio()
                     for i in range(max(1, len(low) - len(q) + 1))),
                    default=0.0,
                )
            best = max(cands, key=lambda c: _fit(str(c[0].string())), default=None)
            results.append({
                "phrase": ph,
                "rect": None,
                "note": "not found (OCR may misread letters, e.g. API as APl); fix the phrase to match nearest_line",
                "nearest_line": str(best[0].string()) if best is not None else None,
            })
            continue
        for occ, (c, i, j) in enumerate(hits):
            b = _box(c, i, j)
            if b is None:
                results.append({"phrase": ph, "rect": None, "line": str(c[0].string()), "note": "Vision could not box this range"})
                continue
            bx, by, bw, bh = b
            results.append({
                "phrase": ph,
                "occurrence": occ,
                "rect": [round(bx * scale - pad), round(by * scale - pad), round(bw * scale + 2 * pad), round(bh * scale + 2 * pad)],
                "line": str(c[0].string()),
            })
    return VisionResult(status="ok", items=results, output_path=None, reason=None)


def person_matte(image_path: Path, out_path: Path) -> VisionResult:
    """Write a grayscale person segmentation matte PNG using Apple Vision."""
    frameworks = _load_frameworks()
    if frameworks is None:
        return _skip_result()
    vision, quartz, foundation = frameworks
    path = Path(image_path)
    target = Path(out_path)
    if not path.is_file():
        return VisionResult(status="error", items=[], output_path=None, reason=f"image not found: {path}")
    loaded = _load_cgimage(path, quartz, foundation)
    if loaded is None:
        return VisionResult(status="error", items=[], output_path=None, reason=f"could not decode image: {path}")
    img, iw, ih = loaded
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        return VisionResult(
            status="error",
            items=[],
            output_path=None,
            reason=f"numpy and Pillow required to write matte PNG: {exc}",
        )
    # VNGeneratePersonSegmentationRequest subclasses VNStatefulRequest, where init() is NS_UNAVAILABLE in PyObjC.
    req = vision.VNGeneratePersonSegmentationRequest.alloc().initWithCompletionHandler_(None)
    if hasattr(vision, "VNGeneratePersonSegmentationRequestQualityLevelAccurate"):
        req.setQualityLevel_(vision.VNGeneratePersonSegmentationRequestQualityLevelAccurate)
    if hasattr(quartz, "kCVPixelFormatType_OneComponent8"):
        req.setOutputPixelFormat_(quartz.kCVPixelFormatType_OneComponent8)
    handler = vision.VNImageRequestHandler.alloc().initWithCGImage_options_(img, None)
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        return VisionResult(status="error", items=[], output_path=None, reason=str(err))
    results = list(req.results() or [])
    if not results:
        return VisionResult(status="error", items=[], output_path=None, reason="no person matte returned")
    buf = results[0].pixelBuffer()
    if buf is None:
        return VisionResult(status="error", items=[], output_path=None, reason="person matte pixel buffer was empty")
    quartz.CVPixelBufferLockBaseAddress(buf, 0)
    try:
        mh = int(quartz.CVPixelBufferGetHeight(buf))
        mw = int(quartz.CVPixelBufferGetWidth(buf))
        stride = int(quartz.CVPixelBufferGetBytesPerRow(buf))
        fmt = quartz.CVPixelBufferGetPixelFormatType(buf)
        raw = quartz.CVPixelBufferGetBaseAddress(buf).as_buffer(stride * mh)
        one_ch8 = getattr(quartz, "kCVPixelFormatType_OneComponent8", None)
        if fmt == one_ch8 or stride // max(mw, 1) < 4:
            mask = np.frombuffer(raw, dtype=np.uint8).reshape(mh, stride)[:, :mw].copy()
        else:
            arr = np.frombuffer(raw, dtype=np.float32).reshape(mh, stride // 4)[:, :mw]
            mask = (np.clip(arr, 0.0, 1.0) * 255.0).astype(np.uint8)
    finally:
        quartz.CVPixelBufferUnlockBaseAddress(buf, 0)
    alpha = Image.fromarray(mask, mode="L")
    if alpha.size != (iw, ih):
        alpha = alpha.resize((iw, ih), Image.BILINEAR)
    target.parent.mkdir(parents=True, exist_ok=True)
    alpha.save(target)
    coverage = float((np.asarray(alpha) > 127).mean())
    return VisionResult(
        status="ok",
        items=[{"width": iw, "height": ih, "coverage": round(coverage, 4)}],
        output_path=target,
        reason=None,
    )
