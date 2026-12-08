"""Files under DATA_DIR (CLAUDE.md "Stack and conventions"). Per mockup, in mockups/<id>/:

original.<ext>        the file from Drive, untouched
plate.png             the room image the template uses (original, clean plate or 4K upscale)
template.npz, meta.json   the template (engine/template.py)
preview_checker.jpg   12 in checkerboard on the wall, 1600 px (the admin's quality gate)
preview_plate.jpg, preview_original.jpg   1600 px, for the fixer and the before/after flip
preview_mask.png      the wall mask (alpha) at 1600 px, for the fixer's overlay
thumb.jpg             the checkerboard preview at 640 px, for the library grid
thumb_original.jpg    the Drive photo at 640 px, made at sync before any preparation (library grid)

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
)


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
