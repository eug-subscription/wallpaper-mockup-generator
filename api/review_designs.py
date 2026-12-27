"""Settings › Review designs: the pattern and the mural each prepared room is shown with on its library card, so the
shop judges real wallpaper before it approves (WORKSPACES_PLAN.md, "Setting up a new workspace" 8). One of each is
enough; with more of a kind, the rooms take them in turn. A change applies to the rooms prepared from then on.

Kept as uploaded in workspaces/<id>/review_designs/{pattern,mural}/, read like a product's design (api/design_files.py).
"""

import re
from pathlib import Path

import cv2
from sqlalchemy.orm import Session

from api.db import tag_of, workspace_of
from api.design_files import MAX_BYTES, SUFFIXES, read_design
from api.storage import THUMB_SIDE, review_designs, scratch, workspace_dir
from engine.imaging import resize_long_side

KINDS = ("pattern", "mural")
MOST = 10  # of a kind


class ReviewDesignError(Exception):
    """A request that can't be done; the message is shown."""


def _folder(data_dir: Path, ws: int, kind: str) -> Path:
    return workspace_dir(data_dir, ws) / "review_designs" / kind


def _file(db: Session, data_dir: Path, kind: str, name: str) -> Path:
    """One of the workspace's own, by its name as listed: a name is never made into a path."""
    found = [p for p in review_designs(data_dir, workspace_of(db)).get(kind, []) if p.name == name]
    if not found:
        raise LookupError("review design not found")
    return found[0]


def view(db: Session, data_dir: Path) -> dict:
    """By kind: each design's name, and when it was put there, for its picture's address (kept for a year)."""
    own = review_designs(data_dir, workspace_of(db))
    listed = {k: [{"name": p.name, "at": p.stat().st_mtime_ns // 1_000_000} for p in own[k]] for k in KINDS}
    return {"tag": tag_of(db), "most": MOST, **listed}


def add(db: Session, data_dir: Path, kind: str, filename: str, data: bytes) -> None:
    """Keep an uploaded design under its own name, beside those there. Nothing there is replaced."""
    if len(data) > MAX_BYTES:
        raise ReviewDesignError(f"the design is over {MAX_BYTES // 2**20} MB")
    named = Path(filename.replace("\\", "/")).name
    suffix = SUFFIXES.get(Path(named).suffix.lower())
    if suffix is None:
        raise ReviewDesignError("the design must be a JPG, PNG or WebP file")
    there = {p.name.casefold() for p in review_designs(data_dir, workspace_of(db))[kind]}
    if len(there) >= MOST:
        raise ReviewDesignError(f"there are {MOST} already: remove one first")
    try:
        read_design(data)
    except ValueError as e:
        raise ReviewDesignError("the design file can't be read as an image") from e
    stem = re.sub(r"[^\w .()-]+", "-", Path(named).stem).strip(" .-")[:100] or kind
    name, n = f"{stem}{suffix}", 2
    while name.casefold() in there:
        name, n = f"{stem} ({n}){suffix}", n + 1
    path = _folder(data_dir, workspace_of(db), kind) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = scratch(path)
    tmp.write_bytes(data)
    tmp.replace(path)


def remove(db: Session, data_dir: Path, kind: str, name: str) -> None:
    """Rooms already prepared keep the picture they were shown with."""
    path = _file(db, data_dir, kind, name)
    _thumb(path).unlink(missing_ok=True)
    path.unlink(missing_ok=True)


def _thumb(path: Path) -> Path:
    return path.with_name(f".thumb-{path.name}.jpg")  # hidden: storage.review_designs lists what isn't


def thumb(db: Session, data_dir: Path, kind: str, name: str) -> Path:
    """The design at most 640 px, made on first request."""
    path = _file(db, data_dir, kind, name)
    small = _thumb(path)
    if not small.is_file() or small.stat().st_mtime_ns < path.stat().st_mtime_ns:
        tmp = scratch(small)
        image = resize_long_side(read_design(path.read_bytes()), THUMB_SIDE)
        cv2.imwrite(str(tmp), image, [cv2.IMWRITE_JPEG_QUALITY, 82])
        tmp.replace(small)
    return small
