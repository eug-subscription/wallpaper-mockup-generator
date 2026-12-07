"""Mural placement (RENDER_ENGINE §4.2)."""

import cv2
import numpy as np

from engine.color import lab_of
from engine.template import Template

PROTECT_PENALTY = 0.5  # salient artwork behind a mirror, window or door counts against an offset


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


def place_mural(design, tpl: Template, P, size_in=None, offset_in=None):
    """Warp a mural onto the wallpaper area. Default height: the area's height; width from the artwork.

    The horizontal offset shows as much salient artwork as possible on visible, unblocked wall, unless given.
    Returns (warped design, placement, M) where M maps design pixels to image pixels.
    """
    W, H = tpl.size
    x0, y0, x1, y1 = tpl.area_in
    aw, ah = x1 - x0, y1 - y0
    dh, dw = design.shape[:2]
    mh = size_in[1] if size_in else ah
    mw = size_in[0] if size_in else mh * dw / dh
    # one design pixel ≈ one output pixel at the wall's nearest point; never upscale the source
    target_w = min(dw, int(round(mw * tpl.px_per_in_max)))
    d = cv2.resize(design, (target_w, int(round(target_w * dh / dw))), interpolation=cv2.INTER_AREA)
    k = mw / d.shape[1]  # inches per design pixel

    if offset_in is not None:
        best_x = x0 + offset_in
    elif mw > aw:
        sal = saliency(d)
        small = 4
        size_s = (W // small, H // small)
        a_s = cv2.resize(tpl.alpha, size_s, interpolation=cv2.INTER_AREA)
        p_s = cv2.resize(tpl.protect.astype(np.float32), size_s, interpolation=cv2.INTER_AREA)
        weight = a_s - PROTECT_PENALTY * p_s
        best, best_x = -np.inf, x0
        for off in np.linspace(x0 - (mw - aw), x0, 80):
            M = np.diag([1 / small, 1 / small, 1]) @ P @ np.array([[k, 0, off], [0, k, y0], [0, 0, 1]])
            score = float((cv2.warpPerspective(sal, M, size_s) * weight).sum())
            if score > best:
                best, best_x = score, float(off)
    else:
        best_x = x0 + (aw - mw) / 2
    M = P @ np.array([[k, 0, best_x], [0, k, y0], [0, 0, 1]])
    D = cv2.warpPerspective(d, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    placement = dict(
        mural_w_in=round(mw, 2),
        mural_h_in=round(mh, 2),
        offset_x_in=round(best_x - x0, 2),
        narrower_than_wall=bool(mw < aw - 1),
    )
    return D, placement, M
