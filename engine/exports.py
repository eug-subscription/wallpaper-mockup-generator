"""Export specs and crop maths (HANDOVER §8). Specs move into admin settings in Phase 2."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ExportSpec:
    platform: str
    width: int
    height: int


EXPORTS = (ExportSpec("etsy", 3000, 2250), ExportSpec("shopify", 2048, 2048))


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
