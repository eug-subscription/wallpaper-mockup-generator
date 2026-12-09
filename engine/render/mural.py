"""Mural placement (RENDER_ENGINE §4.2)."""

import cv2
import numpy as np

from engine.color import lab_of
from engine.render.pattern import strip_to_image, warp_planes
from engine.template import Template

PROTECT_PENALTY = 0.5  # salient artwork behind a mirror, window or door counts against an offset
OFFSETS = 80  # candidate offsets tried along the free axis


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


def place_mural(design, tpl: Template, size_in=None, offset_in=None, offset_y_in=None):
    """Warp a mural onto the wallpaper area (with several walls, the area on the unfolded wall: it spans them).

    Default size: the area's height, width from the artwork. If that's narrower than the area, the mural takes the
    area's width instead and is cropped top or bottom, so it always covers the whole area, like a made-to-measure
    mural. The offset along the axis with spare artwork shows as much salient artwork as possible on visible,
    unblocked wall, unless given (offset_in: horizontal, offset_y_in: vertical, inches from the area's top-left, as
    `placement` reports them). Returns (warped design, placement, M) where M maps design pixels to image pixels.
    """
    W, H = tpl.size
    x0, y0, x1, y1 = tpl.strip_area()
    aw, ah = x1 - x0, y1 - y0
    Qs = strip_to_image(tpl)
    dh, dw = design.shape[:2]
    if size_in:
        mw, mh = size_in
    else:
        mh = max(ah, aw * dh / dw)
        mw = mh * dw / dh
    # one design pixel ≈ one output pixel at the wall's nearest point; never upscale the source
    target_w = min(dw, int(round(mw * max(p.px_per_in_max for p in tpl.planes()))))
    d = cv2.resize(design, (target_w, int(round(target_w * dh / dw))), interpolation=cv2.INTER_AREA)
    k = mw / d.shape[1]  # inches per design pixel

    # centred by default; searched along the axis where the mural is larger than the area
    ox, oy = x0 + (aw - mw) / 2, y0 + (ah - mh) / 2
    if offset_in is not None:
        ox = x0 + offset_in
    if offset_y_in is not None:
        oy = y0 + offset_y_in
    candidates = []
    if offset_in is None and mw > aw + 0.5:
        candidates = [(off, oy) for off in np.linspace(x0 - (mw - aw), x0, OFFSETS)]
    elif offset_y_in is None and mh > ah + 0.5:
        candidates = [(ox, off) for off in np.linspace(y0 - (mh - ah), y0, OFFSETS)]
    if candidates:
        sal = saliency(d)
        small = 4
        size_s = (W // small, H // small)
        a_s = cv2.resize(tpl.alpha, size_s, interpolation=cv2.INTER_AREA)
        p_s = cv2.resize(tpl.protect.astype(np.float32), size_s, interpolation=cv2.INTER_AREA)
        weight = a_s - PROTECT_PENALTY * p_s
        masks = [
            None if m is None else cv2.resize(m.astype(np.uint8), size_s, interpolation=cv2.INTER_NEAREST) > 0
            for m in tpl.plane_masks()
        ]
        down = np.diag([1 / small, 1 / small, 1])
        best = -np.inf
        for cx, cy in candidates:
            T = np.array([[k, 0, cx], [0, k, cy], [0, 0, 1]])
            seen = None
            for Q, m in zip(Qs, masks, strict=True):
                w = cv2.warpPerspective(sal, down @ Q @ T, size_s)
                seen = w if seen is None else np.where(m, w, seen)
            score = float((seen * weight).sum())
            if score > best:
                best, (ox, oy) = score, (float(cx), float(cy))
    T = np.array([[k, 0, ox], [0, k, oy], [0, 0, 1]])
    # the mural covers the area; reflection only fills the area's outermost fringe (RENDER_ENGINE §4.2)
    D = warp_planes(
        tpl, lambda Q: cv2.warpPerspective(d, Q @ T, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
    )
    M = Qs[0] @ T
    placement = dict(
        mural_w_in=round(mw, 2),
        mural_h_in=round(mh, 2),
        offset_x_in=round(ox - x0, 2),
        offset_y_in=round(oy - y0, 2),
        narrower_than_wall=bool(mw < aw - 1),
    )
    return D, placement, M
