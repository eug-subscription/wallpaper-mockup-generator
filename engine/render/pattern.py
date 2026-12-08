"""Pattern tiling at the true repeat size (RENDER_ENGINE §4.3).

One design file is one repeat. It spans the panel width (default 28 in), its height follows the file's aspect, and
it repeats down the wall and across into the neighbouring panels. Tiles start at the wallpaper area's top-left. With
several walls, they start at the top-left of the unfolded wall, so the pattern carries on round each corner.
"""

import cv2
import numpy as np

from engine.template import Template

DEFAULT_REPEAT_IN = 28.0


def strip_to_image(tpl: Template) -> list[np.ndarray]:
    """Per plane, the matrix from unfolded-wall inches to image pixels."""
    return [
        p.homography() @ np.array([[1, 0, -p.origin_in[0]], [0, 1, -p.origin_in[1]], [0, 0, 1]]) for p in tpl.planes()
    ]


def warp_planes(tpl: Template, warp) -> np.ndarray:
    """warp(matrix from unfolded-wall inches to image pixels) for each plane, each kept on its own pixels."""
    D = None
    for Q, mask in zip(strip_to_image(tpl), tpl.plane_masks(), strict=True):
        d = warp(Q)
        if D is None:
            D = d
        else:
            D[mask] = d[mask]
    return D


def tile_pattern(design, tpl: Template, repeat_w_in=DEFAULT_REPEAT_IN):
    """Tile the design across the wall (every plane). Returns (warped design, placement, M on the main wall)."""
    W, H = tpl.size
    dh, dw = design.shape[:2]
    rep_w = repeat_w_in
    ppi_max = max(p.px_per_in_max for p in tpl.planes())
    target_w = max(8, min(dw, int(round(rep_w * ppi_max))))  # never upscale the source
    tile = cv2.resize(design, (target_w, int(round(target_w * dh / dw))), interpolation=cv2.INTER_AREA)
    k = rep_w / tile.shape[1]  # inches per tile pixel
    rep_h = tile.shape[0] * k
    x0, y0, _, y1 = tpl.strip_area()
    # one tile anchored at the area's top-left, repeated across the whole wall, wherever the wall goes
    T = np.array([[k, 0, x0], [0, k, y0], [0, 0, 1]])
    D = warp_planes(tpl, lambda Q: warp_tiled(tile, Q @ T, (W, H)))
    placement = dict(
        repeat_w_in=rep_w,
        repeat_h_in=round(rep_h, 2),
        repeats_down_wall=round((y1 - y0) / rep_h, 1),
    )
    return D, placement, strip_to_image(tpl)[0] @ T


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
