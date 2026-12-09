"""Export specs and crop maths (HANDOVER §8). Specs move into admin settings in Phase 2.

Etsy shapes are mixed (owner, 7 Dec 2026): each image takes the shape closest to its mockup, and slot 1, the
listing's first photo, is always 4:3 landscape. Shopify is always square.
"""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class ExportSpec:
    platform: str
    width: int
    height: int


ETSY_LANDSCAPE = ExportSpec("etsy", 3000, 2250)
ETSY_PORTRAIT = ExportSpec("etsy", 2250, 3000)
ETSY_SQUARE = ExportSpec("etsy", 2250, 2250)
SHOPIFY = ExportSpec("shopify", 2048, 2048)
SQUARE_BAND = 0.1  # aspect within ±10% of 1:1 counts as square


def etsy_spec(width: int, height: int, slot: int | None = None) -> ExportSpec:
    """The Etsy shape for an image: slot 1 is always landscape; otherwise the shape closest to the mockup."""
    if slot == 1:
        return ETSY_LANDSCAPE
    r = width / height
    if abs(r - 1) <= SQUARE_BAND:
        return ETSY_SQUARE
    return ETSY_LANDSCAPE if r > 1 else ETSY_PORTRAIT


def specs_for(width: int, height: int, slot: int | None = None) -> tuple[ExportSpec, ExportSpec]:
    return etsy_spec(width, height, slot), SHOPIFY


def largest_crop(width: int, height: int, spec: ExportSpec) -> tuple[int, int]:
    """Largest crop of a width × height image with the export's aspect ratio."""
    aspect = spec.width / spec.height
    if width / height >= aspect:
        return round(height * aspect), height
    return width, round(width / aspect)


def enlargement(width: int, height: int, spec: ExportSpec) -> float:
    """How much the largest crop must be enlarged to reach the export size (≤ 1 means none)."""
    crop_w, _ = largest_crop(width, height, spec)
    return spec.width / crop_w


CLOSE_UP_SIZE = 0.5  # the close-up's width, as a share of the wallpaper area's width
CLOSE_UP_WALL = 0.75  # aim: three quarters wallpaper, the rest furniture or floor at its lower edge (owner, 9 Dec 2026)
CLOSE_UP_CLEAR = 0.9  # its middle and top half stay wallpaper


def close_up_box(alpha: np.ndarray) -> tuple[int, int, int, int]:
    """A detail close-up of a wide render (HANDOVER §6.3): x, y, w, h in the alpha's pixels, in the photo's own
    orientation (4:3 or 3:4). It shows mostly wallpaper with some of the room at its lower edge: the window nearest
    CLOSE_UP_WALL wallpaper whose middle and top half are clear, nearest the wall's centre on a tie. With nothing
    clear enough, the middle of the wallpaper area."""
    h, w = alpha.shape[:2]
    k = 256 / max(h, w)
    small = cv2.resize(alpha.astype(np.float32), (max(1, round(w * k)), max(1, round(h * k))), cv2.INTER_AREA)
    sh, sw = small.shape
    ys, xs = np.nonzero(small > 0.5)
    if not len(xs):
        raise ValueError("no wallpaper in the template")
    x0, x1, y0 = xs.min(), xs.max(), ys.min()
    aspect = 4 / 3 if w >= h else 3 / 4
    ww = max(4, min(sw, round((x1 - x0 + 1) * CLOSE_UP_SIZE)))
    hh = min(sh, round(ww / aspect))
    ww = min(sw, round(hh * aspect))
    ii = cv2.integral(small)

    def mean(x, y, a, b):
        return (ii[y + b, x + a] - ii[y, x + a] - ii[y + b, x] + ii[y, x]) / (a * b)

    cx, best = (x0 + x1) / 2, None
    for y in range(y0, sh - hh + 1):
        for x in range(0, sw - ww + 1):
            if mean(x + ww // 4, y + hh // 4, ww // 2, hh // 2) < CLOSE_UP_CLEAR:
                continue
            if mean(x, y, ww, hh // 2) < CLOSE_UP_CLEAR:
                continue
            cost = abs(mean(x, y, ww, hh) - CLOSE_UP_WALL) + 0.1 * abs(x + ww / 2 - cx) / sw
            if best is None or cost < best[0]:
                best = (cost, x, y)
    if best is None:  # nothing clear: the middle of the wallpaper area
        y1 = ys.max()
        x, y = round(cx - ww / 2), round((y0 + y1) / 2 - hh / 2)
        best = (0.0, min(max(x, 0), sw - ww), min(max(y, 0), sh - hh))
    _, x, y = best
    X, Y = round(x / k), round(y / k)
    return X, Y, min(w - X, round(ww / k)), min(h - Y, round(hh / k))
