"""Pattern tiling at the true repeat size (RENDER_ENGINE §4.3)."""

import cv2
import numpy as np

from engine.template import Template

DEFAULT_REPEAT_IN = 28.0


def tile_pattern(design, tpl: Template, P, repeat_w_in=DEFAULT_REPEAT_IN):
    """Tile the design across the wall at repeat_w_in wide (height from the tile's aspect)."""
    W, H = tpl.size
    dh, dw = design.shape[:2]
    rep_w = repeat_w_in
    rep_h = rep_w * dh / dw
    target_w = max(8, int(round(rep_w * tpl.px_per_in)))
    tile = cv2.resize(design, (target_w, int(round(target_w * dh / dw))), interpolation=cv2.INTER_AREA)
    nx, ny = int(np.ceil(tpl.wall_w_in / rep_w)) + 1, int(np.ceil(tpl.wall_h_in / rep_h)) + 1
    big = np.tile(tile, (ny, nx, 1))
    k = rep_w / tile.shape[1]
    M = P @ np.array([[k, 0, 0], [0, k, 0], [0, 0, 1]])
    D = cv2.warpPerspective(big, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    placement = dict(repeat_w_in=rep_w, repeat_h_in=round(rep_h, 3))
    return D, placement
