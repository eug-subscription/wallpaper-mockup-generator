"""Wall geometry from SAM 3 masks: ceiling and floor lines, wall-plane corners, scale (RENDER_ENGINE §3.4, §3.5).

Assumes vertical lines stay vertical in the photo (no camera tilt or roll), as in architectural photography.
The ceiling line is where the ceiling mask meets the wall; the floor line is where the floor mask meets it,
across a gap of up to MAX_GAP for crown moulding or skirting. Points are fitted with RANSAC.
When a line is out of frame, scale comes from the vision model's estimate of the visible wall width, raised when
more wall shows than its ceiling is high.
"""

from dataclasses import dataclass, field

import numpy as np

DEFAULT_CEILING_IN = 96.0
MAX_GAP = 0.06  # crown moulding or skirting between wall and ceiling/floor, as a share of image height
CEILING_TOLERANCE = 0.15  # the vision model's ceiling estimate overrides 8 ft only beyond ±15%
TALL_MAX = 1.25  # with an estimated scale, a wall this much taller than its ceiling means the scale is wrong
FOCAL = 0.8  # assumed focal length as a share of the image's long side (about 28 mm full-frame)


@dataclass
class Line:
    k: float
    b: float
    support: float  # share of the wall's columns that agree with the line

    def y(self, x):
        return self.k * x + self.b


@dataclass
class WallGeometry:
    corners: np.ndarray  # 4×2 float32 (TL, TR, BR, BL), in the masks' pixels
    wall_w_in: float
    wall_h_in: float
    px_per_in: float  # at the wall's centre
    px_per_in_max: float  # at its nearest point
    top: Line | None
    bottom: Line | None
    scale_source: str  # "ceiling" or "estimate"
    issues: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def fit_line(xs, ys, tol, iters=300, seed=0, max_slope=1.0):
    """RANSAC fit of y = kx + b with |k| ≤ max_slope. Returns (k, b, inlier mask) or None."""
    if len(xs) < 2:
        return None
    rng = np.random.default_rng(seed)
    best = None
    for _ in range(iters):
        i, j = rng.choice(len(xs), 2, replace=False)
        if xs[i] == xs[j]:
            continue
        k = (ys[j] - ys[i]) / (xs[j] - xs[i])
        if abs(k) > max_slope:  # ceiling and floor lines are never steeper than 45°
            continue
        inl = np.abs(ys - (k * xs + ys[i] - k * xs[i])) < tol
        if best is None or inl.sum() > best.sum():
            best = inl
    if best is None or best.sum() < 2:
        return None
    k, b = np.polyfit(xs[best], ys[best], 1)
    inl = np.abs(ys - (k * xs + b)) < tol
    return float(k), float(b), inl


def boundary_points(wall, other, cols, side, max_gap):
    """Points where `other` (ceiling above / floor below) meets the wall, one per column."""
    xs, ys = [], []
    for x in cols:
        rows = np.flatnonzero(wall[:, x])
        if not len(rows):
            continue
        if side == "top":
            t = rows[0]
            if t <= 1:
                continue
            o = np.flatnonzero(other[max(0, t - max_gap) : t, x])
            if len(o):
                xs.append(x)
                ys.append(max(0, t - max_gap) + o[-1] + 1)
        else:
            b = rows[-1]
            o = np.flatnonzero(other[b + 1 : b + 1 + max_gap, x])
            if len(o):
                xs.append(x)
                ys.append(b + 1 + o[0])
    return np.array(xs, float), np.array(ys, float)


def _through(point: tuple[float, float], other: Line, horizon: float) -> Line:
    """The line through `point` that meets `other` on the horizon: with a level camera, a wall's horizontal lines
    (ceiling, floor) vanish at one point on the horizon."""
    px, py = point
    if abs(other.k) < 1e-4:
        return Line(0.0, py, 0.0)
    xv = (horizon - other.b) / other.k
    if abs(xv - px) < 1:
        return Line(0.0, py, 0.0)
    k = (horizon - py) / (xv - px)
    return Line(float(k), float(py - k * px), 0.0)


def _seen(target: np.ndarray, side: str) -> tuple[np.ndarray, np.ndarray]:
    """The wallpaper area's outermost pixel in each column that has any: the lowest ("bottom") or the highest."""
    xs = np.flatnonzero(target.any(0))
    cols = target[:, xs]
    return xs, (len(target) - 1 - cols[::-1].argmax(0) if side == "bottom" else cols.argmax(0)).astype(float)


def _holding(line: Line, xs: np.ndarray, ys: np.ndarray, side: str, horizon: float) -> Line | None:
    """The wall's hidden floor line (side "bottom") or ceiling line, as close to the visible one (`line`) as the
    paper at (xs, ys) allows: the two meet on the horizon, and all the paper lies between them. None if the lines
    would meet within the wall, where that doesn't hold."""
    sign = 1 if side == "bottom" else -1
    if abs(line.k) < 1e-4:
        return Line(0.0, float(np.percentile(sign * ys, 99) * sign), 0.0)
    xv = (horizon - line.b) / line.k
    if xs[0] - 1 <= xv <= xs[-1] + 1:
        return None
    away = np.abs(xs - xv)  # the gap between the lines grows with the distance from where they meet
    rise = float(np.percentile(sign * (ys - horizon) / away, 99))  # 99: a few stray pixels don't count
    k = sign * rise * (1 if xs[0] > xv else -1)
    return Line(k, float(horizon - k * xv), 0.0)


def _width_in(wall_h_in: float, xL: float, xR: float, hL: float, hR: float, H: int, W: int) -> float:
    """Width along the wall, with depth from the projected height (h ∝ 1/Z) and an assumed focal length."""
    f, cx = FOCAL * max(H, W), W / 2
    return wall_h_in * float(np.hypot((xR - cx) / hR - (xL - cx) / hL, f / hR - f / hL))


def from_corners(corners: np.ndarray, wall_h_in: float, shape: tuple[int, int]) -> WallGeometry:
    """The wall plane from four corners set by the admin (TL, TR, BR, BL: ceiling to floor, in pixels of an image of
    `shape`), replacing the detected lines (RENDER_ENGINE §3.8). `wall_h_in` is the ceiling height."""
    H, W = shape
    c = np.float32(corners)
    issues: list[str] = []
    xL, xR = float(c[0, 0] + c[3, 0]) / 2, float(c[1, 0] + c[2, 0]) / 2
    hL, hR = float(c[3, 1] - c[0, 1]), float(c[2, 1] - c[1, 1])
    if xR - xL < 1 or min(hL, hR) <= 0 or max(hL, hR) / min(hL, hR) > 4:
        issues.append("geometry_implausible")
        hL = hR = max(hL, hR, 1.0)
    top = Line(float((c[1, 1] - c[0, 1]) / max(xR - xL, 1)), 0.0, 1.0)
    top.b = float(c[0, 1] - top.k * xL)
    bottom = Line(float((c[2, 1] - c[3, 1]) / max(xR - xL, 1)), 0.0, 1.0)
    bottom.b = float(c[3, 1] - bottom.k * xL)
    xc = (xL + xR) / 2
    return WallGeometry(
        corners=c,
        wall_w_in=_width_in(wall_h_in, xL, xR, hL, hR, H, W),
        wall_h_in=wall_h_in,
        px_per_in=float((bottom.y(xc) - top.y(xc)) / wall_h_in),
        px_per_in_max=float(max(hL, hR) / wall_h_in),
        top=top,
        bottom=bottom,
        scale_source="corners",
        issues=issues,
        metrics={"ceiling_in": round(wall_h_in, 1)},
    )


def wall_geometry(
    target: np.ndarray,
    walls: np.ndarray,
    ceiling: np.ndarray | None,
    floor: np.ndarray | None,
    ceiling_estimate_in: float | None = None,
    visible_width_estimate_in: float | None = None,
    corner: tuple[float, float, float] | None = None,
    ceiling_in: float | None = None,
) -> WallGeometry:
    """Wall plane and scale. `target` is the wallpaper area, `walls` all wall masks; all H×W bool.

    `corner` (x, ceiling y, floor y), for a second wall: where it meets the main wall, whose height there is known.
    A line out of frame is then drawn through the corner so the two lines meet on the horizon (taken as the image's
    middle row), and scale comes from the shared ceiling height.
    `ceiling_in`, the admin's ceiling height (fixer), replaces both the 8 ft default and the vision model's estimate.
    """
    H, W = target.shape
    issues: list[str] = []
    metrics: dict = {}
    ys_t, xs_t = np.nonzero(target)
    xL, xR = np.percentile(xs_t, [0.5, 99.5])
    xL = 0.0 if xL < 0.01 * W else float(xL)
    xR = float(W) if xR > 0.99 * W else float(xR)
    cols = np.arange(int(xL), int(min(xR, W - 1)) + 1, 2)
    gap = int(MAX_GAP * H)
    tol = 0.006 * H

    def line(side, other):
        if other is None or not other.any():
            return None
        xs, ys = boundary_points(walls, other, cols, side, gap)
        if len(xs) < max(20, 0.12 * len(cols)):
            return None
        fit = fit_line(xs, ys, tol)
        if fit is None:
            return None
        k, b, inl = fit
        support = float(inl.sum() / len(cols))
        return Line(k, b, support) if support >= 0.1 else None

    top, bottom = line("top", ceiling), line("bottom", floor)
    metrics["top_support"] = round(top.support, 2) if top else 0.0
    metrics["bottom_support"] = round(bottom.support, 2) if bottom else 0.0

    # ceiling height: the admin's, else 8 ft unless the vision model's estimate differs by more than the tolerance
    if ceiling_in:
        ceiling_in = float(ceiling_in)
    else:
        ceiling_in = DEFAULT_CEILING_IN
        if ceiling_estimate_in and abs(ceiling_estimate_in / DEFAULT_CEILING_IN - 1) > CEILING_TOLERANCE:
            ceiling_in = float(ceiling_estimate_in)
            issues.append("ceiling_estimated")
    metrics["ceiling_in"] = round(ceiling_in, 1)

    target_w_px = xR - xL
    est_ppi = target_w_px / visible_width_estimate_in if visible_width_estimate_in else None

    if corner is not None and not (top and bottom):
        xc_, yt, yb = corner
        if top is None and bottom is None:
            top, bottom = Line(0.0, yt, 0.0), Line(0.0, yb, 0.0)
        elif top is None:
            top = _through((xc_, yt), bottom, H / 2)
        else:
            bottom = _through((xc_, yb), top, H / 2)
        scale_source = "corner"
        wall_h_in = ceiling_in
    elif top and bottom:
        scale_source = "ceiling"
        wall_h_in = ceiling_in
    else:
        scale_source = "estimate"
        if not top:
            issues.append("ceiling_not_visible")
        if not bottom:
            issues.append("floor_not_visible")
        if est_ppi is None:
            issues.append("scale_unknown")
            est_ppi = target_w_px / 120.0  # placeholder so a preview can still be drawn
        if top or bottom:  # one line hidden: parallel to the other, the ceiling height away
            seen, side = (top, "bottom") if top else (bottom, "top")
            off = ceiling_in * est_ppi
            hidden = Line(seen.k, seen.b + (off if top else -off), 0.0)
            xs, ys = _seen(target, side)
            tall = float(np.percentile(np.abs(ys - seen.y(xs)), 99)) / off
            # more wall in the photo than the ceiling is high: the estimate is wrong, and the paper shows by how much
            if tall > TALL_MAX and "scale_unknown" not in issues:
                if held := _holding(seen, xs, ys, side, H / 2):
                    hidden = held
                    metrics["scale_raised"] = round(tall, 2)
            top, bottom = (seen, hidden) if top else (hidden, seen)
            wall_h_in = ceiling_in
        else:
            y0, y1 = np.percentile(ys_t, [0.5, 99.5])
            top, bottom = Line(0.0, float(y0), 0.0), Line(0.0, float(y1), 0.0)
            wall_h_in = (y1 - y0) / est_ppi
            if wall_h_in > TALL_MAX * ceiling_in and "scale_unknown" not in issues:
                metrics["scale_raised"] = round(wall_h_in / ceiling_in, 2)
                wall_h_in = ceiling_in

    hL, hR = bottom.y(xL) - top.y(xL), bottom.y(xR) - top.y(xR)
    if min(hL, hR) <= 0 or max(hL, hR) / min(hL, hR) > 4:
        issues.append("geometry_implausible")
        hL = hR = max(hL, hR, 1.0)
    wall_w_in = _width_in(wall_h_in, xL, xR, hL, hR, H, W)
    xc = (xL + xR) / 2
    px_per_in = (bottom.y(xc) - top.y(xc)) / wall_h_in
    if scale_source == "ceiling" and est_ppi:
        metrics["estimate_vs_ceiling_scale"] = round(est_ppi / px_per_in, 2)
        if abs(est_ppi / px_per_in - 1) > 0.25:
            issues.append("scale_uncertain")

    corners = np.float32([[xL, top.y(xL)], [xR, top.y(xR)], [xR, bottom.y(xR)], [xL, bottom.y(xL)]])
    return WallGeometry(
        corners=corners,
        wall_w_in=wall_w_in,
        wall_h_in=wall_h_in,
        px_per_in=float(px_per_in),
        px_per_in_max=float(max(hL, hR) / wall_h_in),
        top=top,
        bottom=bottom,
        scale_source=scale_source,
        issues=issues,
        metrics=metrics,
    )
