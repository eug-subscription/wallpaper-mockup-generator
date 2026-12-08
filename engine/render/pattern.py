"""Pattern tiling at the true repeat size (RENDER_ENGINE §4.3).

One design file is one repeat. It spans the panel width (default 28 in), its height follows the file's aspect, and
it repeats down the wall and across into the neighbouring panels. Tiles start at the wallpaper area's top-left.
"""

import cv2
import numpy as np

from engine.template import Template

DEFAULT_REPEAT_IN = 28.0


def tile_pattern(design, tpl: Template, P, repeat_w_in=DEFAULT_REPEAT_IN):
    """Tile the design across the wall plane. Returns (warped design, placement, M)."""
    W, H = tpl.size
    dh, dw = design.shape[:2]
    rep_w = repeat_w_in
    target_w = max(8, min(dw, int(round(rep_w * tpl.px_per_in_max))))  # never upscale the source
    tile = cv2.resize(design, (target_w, int(round(target_w * dh / dw))), interpolation=cv2.INTER_AREA)
    k = rep_w / tile.shape[1]  # inches per tile pixel
    rep_h = tile.shape[0] * k
    x0, y0 = tpl.area_in[0], tpl.area_in[1]
    # one tile anchored at the area's top-left, repeated across the whole wall, wherever the wall goes
    M = P @ np.array([[k, 0, x0], [0, k, y0], [0, 0, 1]])
    D = warp_tiled(tile, M, (W, H))
    placement = dict(
        repeat_w_in=rep_w,
        repeat_h_in=round(rep_h, 2),
        repeats_down_wall=round((tpl.area_in[3] - y0) / rep_h, 1),
    )
    return D, placement, M


def warp_tiled(tile: np.ndarray, M: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Warp an endlessly repeated tile: M maps tile pixels to image pixels.

    Each image pixel's tile coordinates are folded into one tile, and remap wraps only at the seams. (OpenCV's
    BORDER_WRAP alone, with cubic interpolation, goes wrong a few repeats away from the tile.)
    """
    W, H = size
    th, tw = tile.shape[:2]
    Minv = np.linalg.inv(M)
    X = np.arange(W, dtype=np.float64)[None, :]
    Y = np.arange(H, dtype=np.float64)[:, None]
    den = Minv[2, 0] * X + Minv[2, 1] * Y + Minv[2, 2]
    u = np.mod((Minv[0, 0] * X + Minv[0, 1] * Y + Minv[0, 2]) / den, tw).astype(np.float32)
    v = np.mod((Minv[1, 0] * X + Minv[1, 1] * Y + Minv[1, 2]) / den, th).astype(np.float32)
    return cv2.remap(tile, u, v, cv2.INTER_CUBIC, borderMode=cv2.BORDER_WRAP)


def checker_tile(square_px: int = 120) -> np.ndarray:
    """A 2×2 checkerboard tile; rendered as a 24 in pattern it shows 12 in squares (RENDER_ENGINE §2)."""
    t = np.full((2 * square_px, 2 * square_px, 3), 225, np.uint8)
    t[:square_px, :square_px] = t[square_px:, square_px:] = 120
    t[0, :] = t[:, 0] = (40, 40, 200)
    return t
