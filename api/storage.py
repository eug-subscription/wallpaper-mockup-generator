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

Per product (Phase 4): designs/<id>/design.<ext> is the design as uploaded, untouched, and preview.jpg a copy at most
1024 px for the product page; renders/<id>/ holds the review grid's previews (<render id>-v<version>.jpg, 1600 px) and
full-size views (<render id>-v<version>-full.jpg); exports/<id>/{Etsy,Shopify}/ the files written at Save, as
uploaded to Drive. renders/<id>/, exports/<id>/ and the design file go 30 days after the product was last saved
or changed (api/cleanup.py); preview.jpg and thumb.jpg stay.

The numbers in these folders are internal ids: no two workspaces share one, and none reaches the browser.

What each workspace has of its own is in workspaces/<id>/ (WORKSPACES_PLAN.md):

cache/ai, cache/sam3  AI and SAM results by content hash, so re-preparing (a fix, a template version bump) repeats no
                      paid call whose input is unchanged. Never shared: a free, instant answer would tell a shop that
                      another had the same file
review_designs/{pattern,mural}/   the designs each library card shows its room with (scripts/review_designs.py)
guides/{etsy,shopify}.png         the templates of its "How to measure your wall" images, uploaded on /admin; without
                      one, none are made

Funky's were in cache/ and review_designs/, and its guides in the code (engine/guide/), until workspaces: they were
brought here as the API started (api/workspaces.py), and the originals can go once the copies are checked on the server.
"""

import re
import secrets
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


def workspace_dir(data_dir: Path, ws: int) -> Path:
    return Path(data_dir) / "workspaces" / str(ws)


def review_designs(data_dir: Path, ws: int) -> dict[str, list[Path]]:
    """The designs each preparation renders for the admin's review, by kind (pattern, mural), sorted by name."""
    root = workspace_dir(data_dir, ws) / "review_designs"
    return {
        kind: sorted(
            p for p in (root / kind).glob("*") if p.suffix.lower() in DESIGN_SUFFIXES and not p.name.startswith(".")
        )
        for kind in ("pattern", "mural")
    }


def scratch(path: Path) -> Path:
    """Where to write a file before it's renamed into place: another name at each call, as two requests may make the
    same one at once."""
    return path.with_name(f".{secrets.token_hex(4)}-{path.name}")


def without_folders(data_dir: Path, text: str | None) -> str | None:
    """An error as the browser sees it: a file here by its name alone, as the folders are named by internal ids, and so
    are the previews in renders/."""

    def name(found: re.Match) -> str:
        folders = found[1].strip("/").split("/")
        if folders[-1].isdigit():
            return "a folder"
        return "a preview" if folders[0] == "renders" else folders[-1]

    return re.sub(rf"(?<![\w.-]){re.escape(str(data_dir))}((?:/[\w.-]*\w)+)/?", name, text) if text else text


def thumb_name(directory: Path) -> str | None:
    """The grid picture: the checkerboard once prepared, else the photo itself, else none yet."""
    for name in ("thumb.jpg", "thumb_original.jpg"):
        if (directory / name).is_file():
            return name
    return None


def mockup_dir(data_dir: Path, mockup_id: int) -> Path:
    return Path(data_dir) / "mockups" / str(mockup_id)


def cache_dir(data_dir: Path, ws: int, kind: str) -> Path:
    """The workspace's saved AI answers, by kind: ai or sam3."""
    return workspace_dir(data_dir, ws) / "cache" / kind


def guide_template(data_dir: Path, ws: int, platform: str) -> Path | None:
    """The workspace's measuring-guide template for a platform (etsy, shopify), if it has one."""
    path = workspace_dir(data_dir, ws) / "guides" / f"{platform}.png"
    return path if path.is_file() else None


def design_dir(data_dir: Path, product_id: int) -> Path:
    return Path(data_dir) / "designs" / str(product_id)


def render_dir(data_dir: Path, product_id: int) -> Path:
    return Path(data_dir) / "renders" / str(product_id)


def export_dir(data_dir: Path, product_id: int) -> Path:
    return Path(data_dir) / "exports" / str(product_id)
