"""A design file as people see it: which files the app takes, and their pixels as a browser shows them. For a product's
design (api/products.py) and the review designs each prepared room is shown with (api/library.py)."""

import io

import cv2
import numpy as np
from PIL import Image

from engine.imaging import decode

SUFFIXES = {".jpg": ".jpg", ".jpeg": ".jpg", ".png": ".png", ".webp": ".webp"}
MAX_BYTES = 200 * 1024 * 1024

# a file's EXIF orientation (2–8) as the flips and quarter turns that show it upright, as a browser does
EXIF_TURNS = {
    2: lambda a: a[:, ::-1],
    3: lambda a: a[::-1, ::-1],
    4: lambda a: a[::-1],
    5: lambda a: a.swapaxes(0, 1),
    6: lambda a: cv2.rotate(a, cv2.ROTATE_90_CLOCKWISE),
    7: lambda a: a.swapaxes(0, 1)[::-1, ::-1],
    8: lambda a: cv2.rotate(a, cv2.ROTATE_90_COUNTERCLOCKWISE),
}


def read_design(data: bytes) -> np.ndarray:
    """A design file's pixels as 8-bit BGR, as a browser shows the file (11 Dec 2026, codebase review P4, P5): a 16-bit
    PNG brought to 8 bits (every step after assumes 8, so its renders came out white or garbled), grey as colour,
    transparency over white, and the file's EXIF orientation applied (OpenCV ignores it when reading a file as it is,
    so renders used a phone photo unturned while New product showed and measured it turned). Only flips and quarter
    turns, as the browser makes them (non-negotiable 1). Raises ValueError for a file that isn't an image."""
    img = decode(data, cv2.IMREAD_UNCHANGED)
    if img.dtype == np.uint16:
        img = cv2.convertScaleAbs(img, alpha=1 / 257)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:
        a = img[..., 3:].astype(np.float32) / 255
        img = (img[..., :3] * a + 255 * (1 - a)).astype(np.uint8)
    turn = EXIF_TURNS.get(_orientation(data))
    return img if turn is None else np.ascontiguousarray(turn(img))


def _orientation(data: bytes) -> int:
    """The file's EXIF orientation, read from its header only (Pillow's getexif would decode a PNG's pixels to look
    further). 1, shown as stored, when there's none or it can't be read."""
    try:
        raw = Image.open(io.BytesIO(data)).info.get("exif")
        if not raw:
            return 1
        exif = Image.Exif()
        exif.load(raw)
        return int(exif.get(0x0112, 1))
    except Exception:
        return 1
