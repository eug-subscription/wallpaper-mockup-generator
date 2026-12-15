"""Room plate: clean plate and 4K upscale with the image model, then verification (RENDER_ENGINE §3.2).

The image model returns the room at 4K. Before use, it's compared with the original at low resolution, where
invented fine texture disappears but an added, moved or removed object does not. Then the original's colours and
shapes are restored outside the target wall, keeping only the model's fine detail there.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from engine.imaging import gray, resize_long_side, ssim_map

PLATE_MAX_SIDE = 4096
VERIFY_SIDE = 384
VERIFY_MIN_SSIM = 0.85  # start values, calibrated on the test set
VERIFY_MIN_TILE = 0.45
VERIFY_MAX_SHIFT = 2.0  # px at VERIFY_SIDE
SHAPE_TOLERANCE = 0.01  # a reply whose aspect ratio differs more is another framing
TILE = 24
PLATE_ASKS = 3  # the plate is asked for at most this often: a reply in another shape doesn't count as a try

UPSCALE_PROMPT = (
    "Reproduce this exact photograph at a higher resolution. Do not change, add, remove or move anything: keep the "
    "identical composition, framing, perspective, colours, lighting, shadows and every object and detail. "
    "Only restore fine detail and sharpness."
)


def clean_prompt(target_wall: str) -> str:
    return (
        f"Edit this interior photograph. On the target wall ({target_wall}), remove any wallpaper, mural, pattern, "
        "paintings, posters, picture frames, text and logos, and show that wall as a plain, smooth, matte painted "
        "wall in a light warm neutral colour. Keep everything else exactly as it is: all furniture and objects in "
        "front of the wall, mouldings, panelling, frames, doors, windows, the floor and ceiling, the lighting and "
        "shadows, the camera angle and the framing. Do not add anything. Return the same photograph at a higher "
        "resolution."
    )


def plate_size(h: int, w: int, max_side: int = PLATE_MAX_SIDE) -> tuple[int, int]:
    """(width, height) of the plate: the original's shape with the long side at max_side."""
    k = max_side / max(h, w)
    return round(w * k), round(h * k)


def same_shape(a: np.ndarray, b: np.ndarray) -> bool:
    """Whether two images have the same aspect ratio. The image model sometimes returns a reframed 16:9 photo
    whatever the input's shape (mockups 348, 158, 194); squeezed back to the photo's shape, it can't be used."""
    return abs(a.shape[1] * b.shape[0] / (a.shape[0] * b.shape[1]) - 1) <= SHAPE_TOLERANCE


@dataclass
class Verification:
    ok: bool
    ssim: float
    worst_tile: float
    shift_px: float


def verify(original: np.ndarray, edited: np.ndarray, keep: np.ndarray) -> Verification:
    """Compare the room outside the target wall. `keep` (original size, bool) marks what must be unchanged."""
    a = gray(resize_long_side(original, VERIFY_SIDE)).astype(np.float32)
    b = gray(cv2.resize(edited, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)).astype(np.float32)
    k = cv2.resize(keep.astype(np.uint8), (a.shape[1], a.shape[0]), interpolation=cv2.INTER_NEAREST).astype(bool)
    (dx, dy), _ = cv2.phaseCorrelate(a, b)
    s = ssim_map(a, b)
    mean = float(s[k].mean()) if k.any() else 1.0
    tiles = []
    for y in range(0, a.shape[0] - TILE + 1, TILE):
        for x in range(0, a.shape[1] - TILE + 1, TILE):
            kk = k[y : y + TILE, x : x + TILE]
            if kk.mean() >= 0.5:
                tiles.append(float(s[y : y + TILE, x : x + TILE][kk].mean()))
    worst = min(tiles) if tiles else 1.0
    shift = float(np.hypot(dx, dy))
    ok = mean >= VERIFY_MIN_SSIM and worst >= VERIFY_MIN_TILE and shift <= VERIFY_MAX_SHIFT
    return Verification(ok, round(mean, 3), round(worst, 3), round(shift, 2))


def restore_colours(edited: np.ndarray, original: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """Replace the edited plate's low frequencies with the original's where weight=1 (plate size, float 0-1)."""
    h, w = edited.shape[:2]
    sigma = 2.0 * max(h, w) / max(original.shape[:2])  # about two original pixels
    up = cv2.resize(original, (w, h), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    e = edited.astype(np.float32)
    low_orig = cv2.GaussianBlur(up, (0, 0), sigma)
    low_edit = cv2.GaussianBlur(e, (0, 0), sigma)
    out = e + weight[..., None] * (low_orig - low_edit)
    return np.clip(out, 0, 255).astype(np.uint8)
