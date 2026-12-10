"""Export specs, crop maths, file names and WebP or JPEG encoding (HANDOVER §8).

Etsy shapes are mixed (owner, 7 Dec 2026): each image takes the shape closest to its mockup, and slot 1, the
listing's first photo, is always 4:3 landscape. Shopify is always square.

Crops are boxes in shares of the photo's width and height (x, y, w, h), so they apply at any resolution: the review
grid's 1600 px preview and the export render alike (engine/render/view.py).
"""

import io
import math
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageCms


@dataclass(frozen=True)
class ExportSpec:
    platform: str
    width: int
    height: int


ETSY_LANDSCAPE = ExportSpec("etsy", 3000, 2250)
ETSY_PORTRAIT = ExportSpec("etsy", 2250, 3000)
ETSY_SQUARE = ExportSpec("etsy", 2250, 2250)
SHOPIFY = ExportSpec("shopify", 2048, 2048)
ETSY_SHAPES = {"landscape": ETSY_LANDSCAPE, "portrait": ETSY_PORTRAIT, "square": ETSY_SQUARE}
SQUARE_BAND = 0.1  # aspect within ±10% of 1:1 counts as square
JPEG_QUALITY = 88  # start value (HANDOVER §8)
# Etsy notes files over 1 MB can fail to upload on slow connections. At 88, half of a mural's 3000 × 2250 exports
# were over 1 MB (median 1.0, largest 1.8 MB; 9 Dec 2026), so Etsy files step down to 80 at most to fit.
ETSY_MAX_BYTES = 1024 * 1024
ETSY_QUALITIES = (88, 85, 82, 80)
# WebP (owner, 10 Dec 2026, after uploading WebP to both shops): quality 75, about a third of a JPG at 88 (a 3000 ×
# 2250 Etsy file 230-370 KB). Etsy's 1 MB step-down is kept, though no file has come near it.
WEBP_QUALITY = 75
ETSY_WEBP_QUALITIES = (75, 70, 65, 60)
FORMATS = {"webp": "image/webp", "jpg": "image/jpeg"}  # the export format, a setting (default webp), and its MIME type
SAFE_ZONE = 0.7  # the wall's centroid stays inside the crop's middle 70%, so Etsy's thumbnail crops don't cut it
SUBJECT_MARGIN = 0.02  # a person or pet kept whole keeps this share of the photo clear around it

Box = tuple[float, float, float, float]  # x, y, w, h as shares of the photo's width and height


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


def shape_of(spec: ExportSpec) -> str:
    return next(k for k, v in ETSY_SHAPES.items() if v == spec)


def fit_box(box: Box, spec: ExportSpec, width: int, height: int, within: Box = (0.0, 0.0, 1.0, 1.0)) -> Box:
    """The box with the export's exact shape: the largest that fits `within` (the photo, or a close-up), centred
    where `box` is centred, kept inside `within`. Used to turn a stored or dragged crop into the exact export box."""
    wx, wy, ww, wh = within[0] * width, within[1] * height, within[2] * width, within[3] * height
    cw, ch = largest_crop(round(ww), round(wh), spec)
    cx, cy = (box[0] + box[2] / 2) * width, (box[1] + box[3] / 2) * height
    x = min(max(cx - cw / 2, wx), wx + ww - cw)
    y = min(max(cy - ch / 2, wy), wy + wh - ch)
    return x / width, y / height, cw / width, ch / height


def default_crop(
    alpha: np.ndarray, spec: ExportSpec, within: Box = (0.0, 0.0, 1.0, 1.0), keep: list[Box] | None = None
) -> Box:
    """The export crop (HANDOVER §8): the largest box of the export's shape inside `within`, placed to show the most
    wallpaper while the wallpaper's centroid stays inside the crop's middle SAFE_ZONE. Nearest the centroid on a
    tie; centred on it when no placement keeps it in the zone. `keep`, the boxes of the photo's people and pets
    (owner, 9 Dec 2026: a Shopify crop cut the cat), comes first: they stay whole with SUBJECT_MARGIN around them,
    the centroid's zone gives way when both can't hold, and they're let go only when they can't fit the crop."""
    h, w = alpha.shape[:2]
    k = 256 / max(h, w)
    small = cv2.resize(alpha.astype(np.float32), (max(1, round(w * k)), max(1, round(h * k))), cv2.INTER_AREA)
    sh, sw = small.shape
    x0, y0 = round(within[0] * sw), round(within[1] * sh)
    x1, y1 = round((within[0] + within[2]) * sw), round((within[1] + within[3]) * sh)
    region = small[y0:y1, x0:x1]
    cw, ch = largest_crop(x1 - x0, y1 - y0, spec)
    total = float(region.sum())
    if total <= 0:
        mx, my = (x1 - x0) / 2, (y1 - y0) / 2
    else:
        ys, xs = np.mgrid[0 : y1 - y0, 0 : x1 - x0]
        mx, my = float((xs * region).sum() / total), float((ys * region).sum() / total)
    ii = cv2.integral(region)
    margin_x, margin_y = (1 - SAFE_ZONE) / 2 * cw, (1 - SAFE_ZONE) / 2 * ch
    need = _keep_box(keep, sw, sh, (x0, y0, x1, y1))
    if need is not None and (need[2] - need[0] > cw or need[3] - need[1] > ch):
        need = None  # bigger than the crop: it can't stay whole anyway

    def search(zone: bool, hold: bool):
        best = None
        for y in range(0, (y1 - y0) - ch + 1):
            for x in range(0, (x1 - x0) - cw + 1):
                if zone and not (x + margin_x <= mx <= x + cw - margin_x and y + margin_y <= my <= y + ch - margin_y):
                    continue
                if hold and not (x <= need[0] and y <= need[1] and x + cw >= need[2] and y + ch >= need[3]):
                    continue
                area = ii[y + ch, x + cw] - ii[y, x + cw] - ii[y + ch, x] + ii[y, x]
                off = abs(x + cw / 2 - mx) + abs(y + ch / 2 - my)
                key = (-round(float(area), 3), off)
                if best is None or key < best[0]:
                    best = (key, x, y)
        return best

    best = (search(True, True) or search(False, True)) if need is not None else None
    best = best or search(True, False)
    if best is None:
        x = min(max(round(mx - cw / 2), 0), (x1 - x0) - cw)
        y = min(max(round(my - ch / 2), 0), (y1 - y0) - ch)
    else:
        _, x, y = best
    box = ((x0 + x) / sw, (y0 + y) / sh, cw / sw, ch / sh)
    return fit_box(box, spec, w, h, within)


def _keep_box(keep: list[Box] | None, sw: int, sh: int, region: tuple[int, int, int, int]):
    """The union of the boxes to keep, with SUBJECT_MARGIN, in the search grid's region (x0, y0, x1, y1 relative to
    the region's corner, rounded outwards); None when there's nothing to keep inside the region."""
    if not keep:
        return None
    m = SUBJECT_MARGIN
    bx0 = min(b[0] for b in keep) - m
    by0 = min(b[1] for b in keep) - m
    bx1 = max(b[0] + b[2] for b in keep) + m
    by1 = max(b[1] + b[3] for b in keep) + m
    rx0, ry0, rx1, ry1 = region
    gx0, gy0 = max(math.floor(bx0 * sw), rx0), max(math.floor(by0 * sh), ry0)
    gx1, gy1 = min(math.ceil(bx1 * sw), rx1), min(math.ceil(by1 * sh), ry1)
    if gx1 <= gx0 or gy1 <= gy0:
        return None
    return gx0 - rx0, gy0 - ry0, gx1 - rx0, gy1 - ry0


ROOM_WORDS = {
    "living": "living-room",
    "dining": "dining-room",
    "kids": "kids-room",
    "hall": "hallway",
    "other": "room",
    None: "room",
}
SLOT_WORDS = {"wide": "wide", "wide_other": "wide", "detail": "detail", "person": "person", "pet": "pet"}


def export_name(n: int, room_type: str | None, need: str, crop: str | None = None, fmt: str = "webp") -> str:
    """The file name, numbered by slot (decision 2; owner, 10 Dec 2026): 01-living-room-wide.webp,
    03-bedroom-detail.webp, …; `n` is the slot, so a slot's file keeps its number whichever slots are saved, and when.
    """
    kind = "detail" if crop else SLOT_WORDS.get(need, need)
    return f"{n:02d}-{ROOM_WORDS.get(room_type, room_type)}-{kind}.{fmt}"


@lru_cache
def srgb_profile() -> bytes:
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def encode_jpeg(image: np.ndarray, quality: int = JPEG_QUALITY) -> bytes:
    """A BGR uint8 image as an sRGB JPG with the sRGB ICC profile embedded and no other metadata (HANDOVER §8)."""
    out = io.BytesIO()
    Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB)).save(
        out, "JPEG", quality=quality, icc_profile=srgb_profile(), optimize=True
    )
    return out.getvalue()


def encode_webp(image: np.ndarray, quality: int = WEBP_QUALITY) -> bytes:
    """A BGR uint8 image as a lossy WebP with the sRGB ICC profile embedded and no other metadata."""
    out = io.BytesIO()
    Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB)).save(
        out, "WEBP", quality=quality, method=6, icc_profile=srgb_profile()
    )
    return out.getvalue()


def encode_for(spec: ExportSpec, image: np.ndarray, fmt: str = "webp") -> bytes:
    """The export file in `fmt`: Etsy at the highest of its qualities that fits ETSY_MAX_BYTES (else the lowest),
    Shopify at the format's quality (WebP 75, JPG 88)."""
    encode, qualities = (encode_webp, ETSY_WEBP_QUALITIES) if fmt == "webp" else (encode_jpeg, ETSY_QUALITIES)
    if spec.platform != "etsy":
        return encode(image)
    for q in qualities:
        data = encode(image, q)
        if len(data) <= ETSY_MAX_BYTES:
            break
    return data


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
