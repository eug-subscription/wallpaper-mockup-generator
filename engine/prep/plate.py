"""Room plate: clean plate and 4K upscale with the image model, then verification (RENDER_ENGINE §3.2).

The image model returns the room at 4K. Before use, it's compared with the original at low resolution, where
invented fine texture disappears but an added, moved or removed object does not. Then the original's colours and
shapes are restored outside the target wall, keeping only the model's fine detail there. The model may have moved
things by a few pixels, which the check lets through: a stretch of the whole picture is taken out first
(find_stretch), then the original is lined up with what still differs (align).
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
ALIGN_SIDE = 1024  # the drift is measured at this size, to a fraction of a pixel
ALIGN_FROM, ALIGN_FULL = 1.0, 2.0  # plate px: less drift than this is left alone, from this on it's all followed
ALIGN_MAX = 0.01  # of the long side: what seems to have moved further is something else, and isn't followed
STRETCH_EDGES = 0.002  # at least this share of the picture must be clear edges to fit the model's stretch on
STRETCH_CELLS = 12  # the picture in 12 x 12 parts, each counting the same from this many edge pixels on
STRETCH_FEW = 100
STRETCH_AGREE = 0.7  # this share of the parts must agree with the stretch, to half a pixel at ALIGN_SIDE
STRETCH_ROUNDS = 30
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


def _movement(original: np.ndarray, edited: np.ndarray, keep: np.ndarray) -> tuple[np.ndarray, ...]:
    """How things moved from the edited plate to the original, at ALIGN_SIDE: movement shows only at edges, and only
    across them (along a straight one, the flow slides freely). Returns each pixel's direction across the edge (x, y),
    the movement in that direction, and how far it can be trusted (0-1; 0 away from edges and outside `keep`)."""
    h, w = original.shape[:2]
    k = ALIGN_SIDE / max(h, w)
    size = (round(w * k), round(h * k))
    a = gray(cv2.resize(edited, size, interpolation=cv2.INTER_AREA))
    b = gray(cv2.resize(original, size, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC))
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    dis.setFinestScale(0)
    flow = dis.calc(a, b, None)
    gx, gy = cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1)
    edge = np.hypot(gx, gy)
    nx, ny = gx / (edge + 1e-6), gy / (edge + 1e-6)
    across = flow[..., 0] * nx + flow[..., 1] * ny
    trust = np.minimum(edge / 60, 1) * cv2.resize(keep.astype(np.float32), size)
    trust[np.abs(across) > ALIGN_MAX * ALIGN_SIDE] = 0
    return nx, ny, across, trust


def find_stretch(original: np.ndarray, edited: np.ndarray, keep: np.ndarray) -> np.ndarray | None:
    """The stretch of the whole picture the image model gave its copy, or None if there's none worth undoing: a 2 x 3
    matrix from a place in the original to the same thing's place in the plate, both as shares of width and height.

    The model answers in its own sizes: for photos of exactly 4:3 (2336 x 1752), its copy came back 0.45% wider, the
    difference to its 4800 x 3584, so things sat up to 18 px too far right at 4096 (Kitchen in California, Bedroom in
    Miami). One scale and shift per axis, fitted on all edges at once, so things the model moved by themselves don't
    count; `keep` as in align."""
    nx, ny, across, trust = _movement(original, edited, keep)
    h, w = trust.shape
    on = trust > 0.5
    if on.sum() < STRETCH_EDGES * trust.size:
        return None
    yy, xx = np.nonzero(on)
    x, y, nx, ny, d = (xx + 0.5) / w, (yy + 0.5) / h, nx[on], ny[on], across[on]
    A = np.stack([nx * x, nx, ny * y, ny], 1).astype(np.float64)
    # each part of the picture counts the same, so one busy thing (a rug) that moved by itself can't pass for the whole
    cell = (yy * STRETCH_CELLS // h) * STRETCH_CELLS + xx * STRETCH_CELLS // w
    each = np.bincount(cell, trust[on], minlength=STRETCH_CELLS**2)
    base = trust[on] / np.maximum(each, STRETCH_FEW)[cell]
    # the stretch starts at the left and top edges, as in every copy measured so far, unless the edges say otherwise: in
    # one part of the picture alone, a stretch and a shift look the same
    prior = np.diag([1e-4, 0.05, 1e-4, 0.05])
    weight = base
    for _ in range(STRETCH_ROUNDS):  # robust: what doesn't follow the one stretch counts less and less
        Aw = A * weight[:, None]
        p = np.linalg.solve(Aw.T @ A + prior, Aw.T @ d)
        off = np.abs(A @ p - d)
        weight = base / (1 + (off / 0.3) ** 2)
    ends = np.abs([p[1], p[0] + p[1], p[3], p[2] + p[3]]).max()  # the most anything moved, px at ALIGN_SIDE
    if ends * max(edited.shape[:2]) / ALIGN_SIDE < ALIGN_FULL or ends > ALIGN_MAX * ALIGN_SIDE:
        return None
    if np.average(off < 0.5, weights=base) < STRETCH_AGREE:
        return None
    # the fit goes from the plate to the original, x + p0 x/w + p1: turned round, and as shares
    sx, sy = 1 + p[0] / w, 1 + p[2] / h
    return np.float64([[1 / sx, 0, -p[1] / w / sx], [0, 1 / sy, -p[3] / h / sy]])


def unstretch(image: np.ndarray, stretch: np.ndarray, flags: int = cv2.INTER_CUBIC) -> np.ndarray:
    """An image or mask of the plate (any size) with the stretch taken out, so things are where the original has them.
    What falls outside the plate repeats its last row or column."""
    h, w = image.shape[:2]
    (a, _, c), (_, e, f) = stretch
    M = np.float64([[a, 0, c * w + (a - 1) / 2], [0, e, f * h + (e - 1) / 2]])  # pixel centres at half a pixel
    return cv2.warpAffine(image, M, (w, h), flags=flags | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def straighten(edited: np.ndarray, original: np.ndarray, keep: np.ndarray, stretch: np.ndarray) -> np.ndarray:
    """The plate with the model's stretch taken out. The strip its copy had cut off at an edge (up to 18 px) comes
    from the original, except on the wall, where the original may show the old wallpaper."""
    h, w = edited.shape[:2]
    out = unstretch(edited, stretch)
    (a, _, c), (_, e, f) = stretch
    x, y = a * (np.arange(w) + 0.5) / w + c, e * (np.arange(h) + 0.5) / h + f
    cut = ((x < 0) | (x > 1))[None, :] | ((y < 0) | (y > 1))[:, None]
    cut = cut & cv2.resize(keep.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST).astype(bool)
    if cut.any():
        out[cut] = cv2.resize(original, (w, h), interpolation=cv2.INTER_CUBIC)[cut]
    return out


def align(original: np.ndarray, edited: np.ndarray, keep: np.ndarray) -> tuple[np.ndarray, float]:
    """The original with each thing moved to where the edited plate has it, and the drift there was (plate px, the
    95th percentile along edges: past it, foliage and fine texture read up to 4 px with nothing moved). The image
    model can shift furniture by some pixels, differently across the room; the original's colours put back in their old
    place then give everything a second, blurred outline. `keep` (original size, bool) as in verify: where the wall was
    repainted, there's nothing to follow."""
    h, w = original.shape[:2]
    k, to_plate = ALIGN_SIDE / max(h, w), max(edited.shape[:2]) / ALIGN_SIDE
    nx, ny, across, trust = _movement(original, edited, keep)
    # around each pixel, the shift that best explains the movement across the edges near it, and none in a direction
    # no edge shows
    blur = lambda x: cv2.GaussianBlur(x * trust, (0, 0), 6)  # noqa: E731
    xx, xy, yy, bx, by = blur(nx * nx), blur(nx * ny), blur(ny * ny), blur(nx * across), blur(ny * across)
    damp = 0.02 * (xx + yy) + 1e-3
    xx, yy = xx + damp, yy + damp
    flow = np.dstack([yy * bx - xy * by, xx * by - xy * bx]) / (xx * yy - xy * xy)[..., None]
    drift = np.hypot(flow[..., 0], flow[..., 1]) * to_plate
    edges = trust > 0.5
    measured = float(np.percentile(drift[edges], 95)) if edges.any() else 0.0
    flow *= np.clip((drift - ALIGN_FROM) / (ALIGN_FULL - ALIGN_FROM), 0, 1)[..., None]
    if not flow.any():
        return original, round(measured, 1)
    at = cv2.resize(flow, (w, h), interpolation=cv2.INTER_LINEAR) / k
    at[..., 0] += np.arange(w, dtype=np.float32)
    at[..., 1] += np.arange(h, dtype=np.float32)[:, None]
    moved = cv2.remap(original, at, None, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return moved, round(measured, 1)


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
