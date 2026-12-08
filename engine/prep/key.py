"""Key-colour wall matte (RENDER_ENGINE §3.6; owner's choice, 8 Dec 2026).

The image model repaints the surfaces to be papered on the room plate in a flat chroma-key colour and changes
nothing else. The key colour is turned into an alpha, which is then moved onto the plate's own edges with a small
guided filter. Room photos only: the design never goes near this call (CLAUDE.md non-negotiable 1).

The result is used only if it passes two checks: the room outside the keyed area is unchanged (as for plates,
RENDER_ENGINE §3.2), and the keyed area lies on SAM's walls. Otherwise the pipeline retries once, then falls back to
the colour matte and flags the mockup.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from engine.prep.mask import fill
from engine.prep.plate import Verification, verify

KEYS = {"green": "#00FF00", "magenta": "#FF00FF"}
HUES = {"green": 60, "magenta": 150}  # OpenCV hue (0-180)
SURE = (60, 0.6)  # key colour for certain: keyness (0-255) and keyness as a share of the brightest channel
RAMP = (0.2, 0.8)  # keyness as a share of the local key's: below the first not wall, above the second wall
REACH = 0.03  # the keyed area is only trusted this close to SAM's walls (share of the long side)
SPECK = 0.0002  # keyed islands smaller than this share of the image are dropped
ON_WALLS = 0.97  # at least this share of the keyed area must lie on SAM's walls
MIN_AREA = 0.03  # and the keyed area must be at least this share of the image
GUIDE_R = 0.0015  # guided-filter radius, share of the long side (6 px at 4K)
GUIDE_EPS = 1e-3


def prompt(surfaces: str, key: str, retry: bool = False) -> str:
    text = (
        f"Edit this interior photograph. Paint {surfaces} in a perfectly flat, uniform, pure chroma-key {key} "
        f"({KEYS[key]}), with no shading, texture, shadows, highlights or gradients. Paint every visible part of "
        "those surfaces: around and between objects, in the gaps under and between furniture, between leaves and "
        "inside lamp rings. Do not paint anything in front of the wall or attached to it: furniture, beds, pillows, "
        "lamps, cords, plants, people, pets, toys, curtains, curtain rods, frames, mirrors and their reflections, "
        "windows, doors, sockets, switches, skirting boards, mouldings, trim, panelling, stairs and handrails keep "
        "exactly their current look and outline. Do not paint the ceiling, the floor or any other surface. Keep "
        "everything else exactly as it is, with the same framing."
    )
    if retry:
        text += " Paint only the wall surface itself and leave every other surface untouched."
    return text


def pick_key(plate: np.ndarray) -> str:
    """The key colour least like the room's own saturated colours."""
    hsv = cv2.cvtColor(cv2.resize(plate, (512, 512), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV)
    h, sat = hsv[..., 0].astype(int), hsv[..., 1] > 80
    near = {k: float(((np.abs(h - hue) < 15) & sat).mean()) for k, hue in HUES.items()}
    return min(near, key=near.get)


def keyness(img: np.ndarray, key: str) -> np.ndarray:
    b, g, r = (img[..., i].astype(np.float32) for i in range(3))
    return g - np.maximum(r, b) if key == "green" else np.minimum(r, b) - g


def key_alpha(keyed: np.ndarray, key: str, walls: np.ndarray) -> np.ndarray:
    """Soft alpha from the keyed image (plate size), trusted only near SAM's walls (plate size, bool)."""
    H, W = walls.shape
    long = max(H, W)
    k = keyness(keyed, key)
    # the model's flat colour drifts across the image (duller in places), so keyness is judged against the local key
    sure = (k > SURE[0]) & (k > SURE[1] * keyed.max(axis=2))
    ref = fill(np.repeat(k[..., None], 3, axis=2), sure, [long / 64, long / 16, long / 4])[..., 0]
    lo, hi = RAMP
    a = np.clip((k / np.maximum(ref, 40.0) - lo) / (hi - lo), 0, 1)
    r = max(1, round(REACH * long))
    near = cv2.dilate(walls.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2))
    a[near == 0] = 0
    # drop islands too small to be wall (a stray dot on the ceiling)
    n, lab, stats, _ = cv2.connectedComponentsWithStats((a > 0.5).astype(np.uint8), connectivity=8)
    small = np.flatnonzero(stats[:, cv2.CC_STAT_AREA] < SPECK * H * W)
    small = small[small > 0]
    if len(small):  # with their soft fringe
        a[cv2.dilate(np.isin(lab, small).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)] = 0
    return a.astype(np.float32)


def _guided(img: np.ndarray, p: np.ndarray, r: int, eps: float) -> np.ndarray:
    """Colour guided filter (He et al.): p's edges moved onto img's."""
    box = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))  # noqa: E731
    mI, mp = box(img), box(p)
    cov = np.empty(img.shape[:2] + (3, 3), np.float32)
    for i in range(3):
        for j in range(i, 3):
            cov[..., i, j] = cov[..., j, i] = box(img[..., i] * img[..., j]) - mI[..., i] * mI[..., j]
    cIp = np.stack([box(img[..., i] * p) - mI[..., i] * mp for i in range(3)], -1)
    a = np.linalg.solve(cov + eps * np.eye(3, dtype=np.float32), cIp[..., None])[..., 0]
    b = mp - (a * mI).sum(-1)
    return (box(a) * img).sum(-1) + box(b)


def refine(plate: np.ndarray, a: np.ndarray, tile: int = 512) -> np.ndarray:
    """Guided filter of the alpha by the plate, only along its edge, so it sits on the plate's own edges."""
    H, W = a.shape
    r = max(2, round(GUIDE_R * max(H, W)))
    edge = cv2.morphologyEx((a > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    band = cv2.dilate(((a > 0.02) & (a < 0.98) | edge.astype(bool)).astype(np.uint8), np.ones((2 * r + 1,) * 2))
    band = band.astype(bool)
    out = a.copy()
    guide = plate.astype(np.float32) / 255
    m = 4 * r
    for y in range(0, H, tile):
        for x in range(0, W, tile):
            ys, xs = slice(y, min(H, y + tile)), slice(x, min(W, x + tile))
            if not band[ys, xs].any():
                continue
            y0, x0 = max(0, y - m), max(0, x - m)
            y1, x1 = min(H, y + tile + m), min(W, x + tile + m)
            q = _guided(guide[y0:y1, x0:x1], a[y0:y1, x0:x1], r, GUIDE_EPS)
            q = np.clip(q[y - y0 : y - y0 + (ys.stop - y), x - x0 : x - x0 + (xs.stop - x)], 0, 1)
            out[ys, xs] = np.where(band[ys, xs], q, a[ys, xs])
    return out


@dataclass
class KeyCheck:
    ok: bool
    room: Verification
    on_walls: float  # share of the keyed area on SAM's walls
    area: float  # keyed share of the image


def check(plate: np.ndarray, keyed: np.ndarray, a: np.ndarray, walls: np.ndarray) -> KeyCheck:
    """The room outside the keyed area unchanged, and the keyed area on SAM's walls."""
    H, W = a.shape
    g = max(3, round(0.005 * max(H, W)))
    keep = ~cv2.dilate((a > 0.02).astype(np.uint8), np.ones((2 * g + 1,) * 2)).astype(bool)
    v = verify(plate, keyed, keep)
    on = a > 0.5
    r = max(1, round(0.01 * max(H, W)))
    near = cv2.dilate(walls.astype(np.uint8), np.ones((2 * r + 1,) * 2)).astype(bool)
    on_walls = float((on & near).sum() / max(1, on.sum()))
    area = float(on.mean())
    return KeyCheck(v.ok and on_walls >= ON_WALLS and area >= MIN_AREA, v, round(on_walls, 3), round(area, 3))
