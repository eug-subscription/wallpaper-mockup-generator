"""A view of a template: a box of the plate at an output size (RENDER_ENGINE §4.7, §6).

Rendering a view gives the same picture as rendering the whole plate, then cropping and resizing it, except that the
design is resampled from its own file at the view's resolution. So previews (the whole plate at 1600 px), export
crops (an Etsy or Shopify box at its export size) and a close-up enlarged to export size never enlarge a render.
Placement is in wall inches, so it doesn't change with the view; a mural needs its offset given (both axes) for
that, since its automatic placement is judged on the pixels in view.
"""

import json
from pathlib import Path

import cv2
import numpy as np

from engine.template import Plane, Template

Box = tuple[float, float, float, float]  # x, y, w, h as shares of the plate's width and height
WHOLE: Box = (0.0, 0.0, 1.0, 1.0)


def view_size(plate_size: tuple[int, int], box: Box, long_side: int) -> tuple[int, int]:
    """The output size of a box at `long_side` pixels on its long side, keeping its shape."""
    w, h = plate_size[0] * box[2], plate_size[1] * box[3]
    k = long_side / max(w, h)
    return max(1, round(w * k)), max(1, round(h * k))


def _crop(a: np.ndarray, box: Box, size: tuple[int, int], nearest: bool = False) -> np.ndarray:
    """The box of an array (any resolution of the plate), resized to `size`."""
    H, W = a.shape[:2]
    x0, y0 = round(box[0] * W), round(box[1] * H)
    x1, y1 = max(x0 + 1, round((box[0] + box[2]) * W)), max(y0 + 1, round((box[1] + box[3]) * H))
    part = a[y0:y1, x0:x1]
    if nearest:
        flags = cv2.INTER_NEAREST
    else:
        flags = cv2.INTER_AREA if size[0] < part.shape[1] else cv2.INTER_CUBIC
    return cv2.resize(part, size, interpolation=flags)


def load_view(
    directory: Path, box: Box = WHOLE, size: tuple[int, int] | None = None, plate: np.ndarray | None = None
) -> tuple[np.ndarray, Template]:
    """(plate, template) for a box of a prepared mockup at `size` (default: the box at the plate's resolution).

    `plate` is the room image to crop, at any resolution of the plate (default: plate.png); the preview plate
    (preview_plate.jpg) is enough for 1600 px previews. Loads the template's arrays at their stored resolution and
    resizes only the box, so a view of a 4K template needs far less memory than the template itself.
    """
    directory = Path(directory)
    meta = json.loads((directory / "meta.json").read_text())
    W, H = meta["size"]
    x0, y0 = box[0] * W, box[1] * H
    if size is None:
        size = (max(1, round(box[2] * W)), max(1, round(box[3] * H)))
    kx, ky = size[0] / (box[2] * W), size[1] / (box[3] * H)
    if plate is None:
        plate = cv2.imread(str(directory / "plate.png"), cv2.IMREAD_COLOR)
    with np.load(directory / "template.npz") as t:
        alpha = _crop(t["alpha"].astype(np.float32) / 255.0, box, size)
        B = _crop(t["B"].astype(np.float32), box, size)
        S = _crop(t["S"].astype(np.float32), box, size)
        protect = _crop(t["protect"], box, size, nearest=True).astype(bool)
        plane_map = _crop(t["plane_map"], box, size, nearest=True) if "plane_map" in t.files else None

    def corners(c) -> np.ndarray:
        return np.float32([[(x - x0) * kx, (y - y0) * ky] for x, y in c])

    def plane(d: dict) -> Plane:
        p = Plane.from_dict(d)
        p.corners_px = corners(d["corners_px"])
        p.px_per_in, p.px_per_in_max = p.px_per_in * kx, p.px_per_in_max * kx
        return p

    tpl = Template(
        alpha=np.clip(alpha, 0, 1),
        B=B,
        S=np.maximum(S, 0),
        protect=protect,
        corners_px=corners(meta["corners_px"]),
        wall_w_in=meta["wall_w_in"],
        wall_h_in=meta["wall_h_in"],
        px_per_in=meta["px_per_in"] * kx,
        px_per_in_max=meta["px_per_in_max"] * kx,
        area_in=tuple(meta["area_in"]),
        size=size,
        plate_kind=meta["plate_kind"],
        state=meta["state"],
        confidence=meta["confidence"],
        issues=meta["issues"],
        descriptor=meta["descriptor"],
        metrics=meta["metrics"],
        template_version=meta["template_version"],
        origin_in=tuple(meta.get("origin_in", (0.0, 0.0))),
        extra_planes=[plane(p) for p in meta.get("extra_planes", [])],
        plane_map=plane_map,
    )
    return _crop(plate, box, size), tpl


def whole_alpha(directory: Path, size: tuple[int, int]) -> np.ndarray:
    """The wall mask of the whole view alone, as load_view gives it: for what only needs that (the default crops), at
    a fraction of the memory of a 4K template's lighting."""
    with np.load(Path(directory) / "template.npz") as t:
        return np.clip(_crop(t["alpha"].astype(np.float32) / 255.0, WHOLE, size), 0, 1)
