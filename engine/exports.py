"""Export specs and crop maths (HANDOVER §8). Specs move into admin settings in Phase 2.

Etsy shapes are mixed (owner, 7 Dec 2026): each image takes the shape closest to its mockup, and slot 1, the
listing's first photo, is always 4:3 landscape. Shopify is always square.
"""

from dataclasses import dataclass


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
