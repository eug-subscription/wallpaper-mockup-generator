"""Soft wall mask and local wall colour (RENDER_ENGINE §3.6).

SAM 3 gives the hard wall mask. Its edge is refined in a narrow band with the demo's shadow-tolerant colour distance
to the local wall colour B, so leaves, hair and fabric get clean soft edges.
"""

import cv2
import numpy as np

from engine.color import lab_of, masked_blur, wall_dist


def _disk(r: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def soft_alpha(plate: np.ndarray, core: np.ndarray, protect: np.ndarray, scale: float):
    """Returns (alpha H×W float32, inner H×W bool, B H×W×3 float32). `scale` is the plate's long side / 2048."""
    f = plate.astype(np.float32)
    r = max(2, round(2 * scale))
    core8 = core.astype(np.uint8)
    inner = cv2.erode(core8, _disk(r)).astype(bool)
    B = masked_blur(f, inner, 3.0 * scale)
    band = cv2.dilate(core8, _disk(2 * r)).astype(bool) & ~inner & ~protect
    dE = wall_dist(lab_of(f), lab_of(B))
    soft = np.clip((12.0 - dE) / (12.0 - 4.0), 0, 1).astype(np.float32)
    alpha = np.where(inner, 1.0, np.where(band, soft, 0.0)).astype(np.float32)
    return alpha, inner, B.astype(np.float32)
