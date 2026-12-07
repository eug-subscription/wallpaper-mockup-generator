"""Mural placement (RENDER_ENGINE §4.2)."""

import cv2
import numpy as np

from engine.color import lab_of
from engine.template import Template


def saliency(design):
    """How much each design pixel differs from the artwork's background colour."""
    lab = lab_of(design.astype(np.float32))
    border = np.concatenate(
        [
            lab[:10].reshape(-1, 3),
            lab[-10:].reshape(-1, 3),
            lab[:, :10].reshape(-1, 3),
            lab[:, -10:].reshape(-1, 3),
        ]
    )
    s = np.linalg.norm(lab - np.median(border, 0), axis=2)
    return cv2.GaussianBlur(s, (0, 0), max(design.shape[:2]) / 100)


def place_mural(design, tpl: Template, P, size_in=None):
    """Warp a mural onto the wall. Default: floor to ceiling, width from the artwork's proportions.

    The horizontal offset shows as much of the artwork as possible on visible, unblocked wall.
    """
    W, H = tpl.size
    wall_w, wall_h = tpl.wall_w_in, tpl.wall_h_in
    dh, dw = design.shape[:2]
    mh = size_in[1] if size_in else wall_h
    mw = size_in[0] if size_in else mh * dw / dh
    # pre-scale to output resolution (keeps resampling clean)
    target_w = int(round(mw * tpl.px_per_in))
    d = cv2.resize(design, (target_w, int(round(target_w * dh / dw))), interpolation=cv2.INTER_AREA)
    k = mw / d.shape[1]  # inches per design pixel

    sal = saliency(d)
    small = 4
    a_s = cv2.resize(tpl.alpha, (W // small, H // small), interpolation=cv2.INTER_AREA)
    best, best_x = -1.0, 0.0
    offsets = np.linspace(-(mw - wall_w), 0, 80) if mw > wall_w else [(wall_w - mw) / 2]
    for x0 in offsets:
        M = np.diag([1 / small, 1 / small, 1]) @ P @ np.array([[k, 0, x0], [0, k, 0], [0, 0, 1]])
        ws = cv2.warpPerspective(sal, M, (W // small, H // small))
        score = float((ws * a_s).sum())
        if score > best:
            best, best_x = score, float(x0)
    M = P @ np.array([[k, 0, best_x], [0, k, 0], [0, 0, 1]])
    D = cv2.warpPerspective(d, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    placement = dict(mural_w_in=round(mw, 2), mural_h_in=round(mh, 2), offset_x_in=round(best_x, 2))
    return D, placement
