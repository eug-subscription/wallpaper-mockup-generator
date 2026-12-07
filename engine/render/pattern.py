"""Pattern tiling at the true repeat size (RENDER_ENGINE §4.3).

One design file is one repeat. It spans the panel width (default 28 in), its height follows the file's aspect, and
it repeats down the wall and across into the neighbouring panels. Tiles start at the wallpaper area's top-left.
"""

import math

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
    # grid origin at the area's top-left, extended back to cover the whole wall plane
    ox = x0 - math.ceil(x0 / rep_w) * rep_w
    oy = y0 - math.ceil(y0 / rep_h) * rep_h
    nx = math.ceil((tpl.wall_w_in - ox) / rep_w) + 1
    ny = math.ceil((tpl.wall_h_in - oy) / rep_h) + 1
    big = np.tile(tile, (ny, nx, 1))
    M = P @ np.array([[k, 0, ox], [0, k, oy], [0, 0, 1]])
    D = cv2.warpPerspective(big, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    placement = dict(
        repeat_w_in=rep_w,
        repeat_h_in=round(rep_h, 2),
        repeats_down_wall=round((tpl.area_in[3] - y0) / rep_h, 1),
    )
    return D, placement, M


def checker_tile(square_px: int = 120) -> np.ndarray:
    """A 2×2 checkerboard tile; rendered as a 24 in pattern it shows 12 in squares (RENDER_ENGINE §2)."""
    t = np.full((2 * square_px, 2 * square_px, 3), 225, np.uint8)
    t[:square_px, :square_px] = t[square_px:, square_px:] = 120
    t[0, :] = t[:, 0] = (40, 40, 200)
    return t
