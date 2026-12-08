"""Automatic render QA (RENDER_ENGINE §5). A failure sets qa_failed with the reasons, shown in review.

Design fidelity: the lit design is recovered from the render by undoing the composite and the light map, then
compared with the placed design layer on fully covered wall (SSIM). This catches clipping, lighting extremes and
compositing errors; the design itself is only ever resampled.
"""

import cv2
import numpy as np

from engine.color import to_lin, to_srgb
from engine.imaging import gray, ssim_map
from engine.render import Rendered
from engine.template import Template

MIN_FIDELITY = 0.95  # start values (RENDER_ENGINE §5)
MIN_COVERAGE = 0.15
MAX_CLIPPED = 0.02
SCALE_TOLERANCE = 0.02
QA_SIDE = 1600


def check(plate: np.ndarray, tpl: Template, r: Rendered, kind: str) -> dict:
    H, W = plate.shape[:2]
    k = min(1.0, QA_SIDE / max(H, W))
    size = (max(1, round(W * k)), max(1, round(H * k)))
    small = lambda x: cv2.resize(x, size, interpolation=cv2.INTER_AREA)  # noqa: E731
    out, room, D = small(r.image).astype(np.float32), small(plate).astype(np.float32), small(r.design_layer)
    B, S, alpha = small(tpl.B), small(tpl.S), small(tpl.alpha)

    wall = alpha > 0.95
    lum = 0.0722 * S[..., 0] + 0.7152 * S[..., 1] + 0.2126 * S[..., 2]
    valid = wall & (lum > 0.15)
    recovered = to_srgb(to_lin(np.clip(out - room + B, 0, 255).astype(np.uint8)) / np.maximum(S, 1e-3))
    s = ssim_map(gray(np.clip(recovered, 0, 255).astype(np.uint8)), gray(D))
    fidelity = float(s[valid].mean()) if valid.any() else 0.0

    d_ok = (D > 3) & (D < 252)
    clipped_px = ((out >= 254) | (out <= 1)) & d_ok
    lit = wall & (lum <= 1.0)  # a sun patch (light above 1) may blow out, as in a photo (RENDER_ENGINE §3.6)
    clipped = float(clipped_px.any(axis=2)[lit].mean()) if lit.any() else 0.0
    coverage = float((alpha > 0.5).mean())

    result = {"fidelity": round(fidelity, 3), "coverage": round(coverage, 3), "clipped": round(clipped, 4)}
    reasons = []
    if fidelity < MIN_FIDELITY:
        reasons.append("design_fidelity")
    if coverage < MIN_COVERAGE:
        reasons.append("low_coverage")
    if clipped > MAX_CLIPPED:
        reasons.append("clipping")
    if kind == "pattern":
        ratio = measured_repeat_ratio(r.design_layer, tpl, r.placement["repeat_h_in"])
        result["scale_ratio"] = None if ratio is None else round(ratio, 3)
        if ratio is not None and abs(ratio - 1) > SCALE_TOLERANCE:
            reasons.append("scale")
    result["ok"] = not reasons
    result["reasons"] = reasons
    return result


def measured_repeat_ratio(design_layer: np.ndarray, tpl: Template, repeat_h_in: float) -> float | None:
    """Vertical repeat measured on the rendered design layer, over the expected repeat in pixels.

    Measured by autocorrelation down a strip at the area's centre (verticals aren't foreshortened). None when the
    pattern has no clear vertical repeat there (vertical stripes, for example).
    """
    x0, y0, x1, y1 = tpl.area_in
    xc = (x0 + x1) / 2
    P = tpl.homography()
    (top, bottom) = cv2.perspectiveTransform(np.float64([[[xc, y0], [xc, y1]]]), P)[0]
    expected = repeat_h_in * (bottom[1] - top[1]) / (y1 - y0)
    cx = int(round((top[0] + bottom[0]) / 2))
    ya, yb = int(max(0, top[1])), int(min(design_layer.shape[0], bottom[1]))
    if expected < 8 or yb - ya < 2.2 * expected:
        return None
    strip = gray(design_layer[ya:yb, max(0, cx - 40) : cx + 40]).astype(np.float64)
    profile = strip.mean(axis=1) - strip.mean()
    n = len(profile)
    ac = np.correlate(profile, profile, "full")[n - 1 :] / (np.arange(n, 0, -1) * (profile.var() + 1e-9))
    lo, hi = int(0.7 * expected), min(n - 1, int(1.3 * expected))
    if hi <= lo:
        return None
    lag = lo + int(np.argmax(ac[lo : hi + 1]))
    if ac[lag] < 0.3:
        return None
    if 0 < lag < n - 1:  # sub-pixel peak
        a, b, c = ac[lag - 1], ac[lag], ac[lag + 1]
        lag = lag + 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else lag
    return float(lag / expected)
