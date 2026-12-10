"""Files under DATA_DIR (CLAUDE.md "Stack and conventions"). Per mockup, in mockups/<id>/:

original.<ext>        the file from Drive, untouched
plate.png             the room image the template uses (original, clean plate or 4K upscale)
template.npz, meta.json   the template (engine/template.py)
preview_checker.jpg   12 in checkerboard on the wall, 1600 px (the admin's quality gate)
preview_plate.jpg, preview_original.jpg   1600 px, for the fixer and the before/after flip
preview_mask.png      the wall mask (alpha) at 1600 px, for the fixer's overlay
thumb.jpg             the checkerboard preview at 640 px, for the library grid
thumb_original.jpg    the Drive photo at 640 px, made at sync before any preparation (library grid)
thumb_plate.jpg, thumb_pattern.jpg, thumb_mural.jpg   640 px copies of preview_plate (Swap's strip) and the
                      review renders (the library's cards), made on first request (library.lazy_thumb)
preview_pattern.jpg, preview_mural.jpg   a review design on the wall, 1600 px; render_*.jpg at full size
record/               the mockup's model answers, replayed when it's prepared again (engine/prep/record.py)

Review designs (the test set's Patterns and Murals) live in review_designs/{pattern,mural}/ (scripts/review_designs.py).

Per product (Phase 4): designs/<id>/design.<ext> is the design as uploaded, untouched, and preview.jpg a copy at most
1024 px for the product page; renders/<id>/ holds the review grid's previews (<render id>-v<version>.jpg, 1600 px) and
full-size views (<render id>-v<version>-full.jpg); exports/<id>/{Etsy,Shopify}/ the files written at Save, as
uploaded to Drive. renders/<id>/, exports/<id>/ and the design file go 30 days after the product was last saved
or changed (api/cleanup.py); preview.jpg and thumb.jpg stay.

AI and SAM results are cached by content hash in cache/ai and cache/sam3, so re-preparing (a fix, a template
version bump) repeats no paid call whose input is unchanged.
"""

from pathlib import Path

PREVIEW_SIDE = 1600
THUMB_SIDE = 640
PREVIEWS = (
    "preview_checker.jpg",
    "preview_plate.jpg",
    "preview_original.jpg",
    "preview_mask.png",
    "thumb.jpg",
    "thumb_original.jpg",
    "thumb_plate.jpg",  # made on first request (library.lazy_thumb)
    "thumb_pattern.jpg",
    "thumb_mural.jpg",
    "preview_pattern.jpg",
    "preview_mural.jpg",
    "render_pattern.jpg",
    "render_mural.jpg",
)
DESIGN_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")


def review_designs(data_dir: Path) -> dict[str, list[Path]]:
    """The designs each preparation renders for the admin's review, by kind (pattern, mural), sorted by name."""
    root = Path(data_dir) / "review_designs"
    return {
        kind: sorted(
            p for p in (root / kind).glob("*") if p.suffix.lower() in DESIGN_SUFFIXES and not p.name.startswith(".")
        )
        for kind in ("pattern", "mural")
    }


def thumb_name(directory: Path) -> str | None:
    """The grid picture: the checkerboard once prepared, else the photo itself, else none yet."""
    for name in ("thumb.jpg", "thumb_original.jpg"):
        if (directory / name).is_file():
            return name
    return None


def mockup_dir(data_dir: Path, mockup_id: int) -> Path:
    return Path(data_dir) / "mockups" / str(mockup_id)


def cache_dir(data_dir: Path, kind: str) -> Path:
    return Path(data_dir) / "cache" / kind


def design_dir(data_dir: Path, product_id: int) -> Path:
    return Path(data_dir) / "designs" / str(product_id)


def render_dir(data_dir: Path, product_id: int) -> Path:
    return Path(data_dir) / "renders" / str(product_id)


def export_dir(data_dir: Path, product_id: int) -> Path:
    return Path(data_dir) / "exports" / str(product_id)
