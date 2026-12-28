"""The "How to measure your wall" image: a product's design inside the four walls of a ready-made template.

One template per shop name, drawn once by `scripts/guide_template.py` and uploaded on /admin; each workspace has its own
(api/storage.py guide_template). The two here (`etsy.png`, Lotus Wallpapers; `shopify.png`, Funky Designs) are what
Funky's workspace started with. Each is complete except for the wallpaper, which is transparent, so the design is laid
under it. No AI: the design is only resized, tiled and cropped.
"""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from engine.prep.geometry import DEFAULT_CEILING_IN
from engine.render.pattern import DEFAULT_REPEAT_IN, warp_tiled

PLATFORMS = ("etsy", "shopify")
FUNKYS = {platform: Path(__file__).parent / f"{platform}.png" for platform in PLATFORMS}
# Each wall's wallpaper in the template, as x0, y0, x1, y1 px: standard, multiple, door and window, sloped
WALLS = ((177, 652, 1052, 1185), (1380, 654, 2214, 1253), (175, 1620, 1051, 2153), (1430, 1620, 2307, 2154))
# The standard wall is drawn 8 ft high (the app's default ceiling), so about 13 ft wide; patterns use its scale
PX_PER_IN = (WALLS[0][3] - WALLS[0][1]) / DEFAULT_CEILING_IN
SIZE = 2500  # each side of a template, px
SEE_THROUGH = 0.5  # of each wall's box at least: 74% in the one with a door and a window


@lru_cache(maxsize=2)  # 25 MB each
def _read(path: Path, _changed: int) -> np.ndarray:
    img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise FileNotFoundError(f"no measuring guide template at {path.name}")
    return img


def template(path: Path) -> np.ndarray:
    """A shop's template, BGRA."""
    return _read(path, path.stat().st_mtime_ns)


def check(data: bytes) -> None:
    """Whether a file is a template a design can be laid under; raises ValueError with what's wrong. An opening away
    from the walls would show black, as no design is laid there."""
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED) if data else None
    if img is None:
        raise ValueError("the file can't be read as an image")
    h, w = img.shape[:2]
    if (w, h) != (SIZE, SIZE):
        raise ValueError(f"the template must be {SIZE} × {SIZE} px: this one is {w} × {h}")
    if img.ndim != 3 or img.shape[2] != 4 or img.dtype != np.uint8:
        raise ValueError("the template must be an 8-bit PNG with see-through walls: this one has no transparency")
    clear, elsewhere = img[..., 3] == 0, img[..., 3] < 255
    for n, (x0, y0, x1, y1) in enumerate(WALLS, 1):
        if clear[y0:y1, x0:x1].mean() < SEE_THROUGH:
            raise ValueError(f"wall {n} of {len(WALLS)} isn't see-through, or isn't where the app lays the design")
        elsewhere[y0:y1, x0:x1] = False
    if elsewhere.any():
        raise ValueError("the template is see-through outside its walls too")


def cover(design: np.ndarray, w: int, h: int) -> np.ndarray:
    """A mural on a w × h wall: scaled to cover it, centred, never stretched."""
    dh, dw = design.shape[:2]
    k = max(w / dw, h / dh)
    sw, sh = max(w, round(dw * k)), max(h, round(dh * k))
    img = cv2.resize(design, (sw, sh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    x, y = (sw - w) // 2, (sh - h) // 2
    return img[y : y + h, x : x + w]


def tiled(design: np.ndarray, w: int, h: int, repeat_in: float) -> np.ndarray:
    """A pattern on a w × h wall at its true repeat, from the wall's top-left corner."""
    dh, dw = design.shape[:2]
    rep = repeat_in * PX_PER_IN
    tw = max(8, min(dw, round(rep)))
    tile = cv2.resize(design, (tw, max(1, round(tw * dh / dw))), interpolation=cv2.INTER_AREA)
    return warp_tiled(tile, np.diag([rep / tw, rep / tw, 1.0]), (w, h))


def measure_guide(path: Path, design: np.ndarray, kind: str, repeat_in: float | None, side: int) -> np.ndarray:
    """The guide of the shop whose template is at `path`, with this design on its walls, side × side px, BGR."""
    tpl = template(path)
    under = np.zeros((*tpl.shape[:2], 3), np.uint8)
    for x0, y0, x1, y1 in WALLS:
        w, h = x1 - x0, y1 - y0
        wall = cover(design, w, h) if kind == "mural" else tiled(design, w, h, repeat_in or DEFAULT_REPEAT_IN)
        under[y0:y1, x0:x1] = wall
    a = tpl[..., 3:].astype(np.float32) / 255
    out = tpl[..., :3] * a + under * (1 - a)
    return cv2.resize(np.round(out).astype(np.uint8), (side, side), interpolation=cv2.INTER_AREA)
