"""The cache's edited photos that a room has too (/admin › Server, Clear cache; owner, 28 Dec 2026).

A preparation used to save each photo the image model edited twice: in the room's own record, which it's prepared again
from (engine/prep/record.py), and in the workspace's saved AI answers. Since that day it's the record alone
(worker/jobs.py), and this deletes the second ones: only what a room's record has byte for byte. The rest of the cache
stays: it's small, and answers what no record does. Funky's answers are one file under two names (api/workspaces.py),
which go together, or no space would come free and the next start would bring the other name back.

Files alone, across the workspaces: which shop's a photo is makes no difference to whether it's a copy.
"""

import filecmp
import logging
import os
from collections import defaultdict
from pathlib import Path

log = logging.getLogger(__name__)


def _stat(p: Path) -> os.stat_result | None:
    """None for one that has just gone: its room left the library, or it was cleared while the page counts them."""
    try:
        return p.stat()
    except FileNotFoundError:
        return None


def cached_edits(data_dir: Path) -> list[tuple[list[Path], os.stat_result]]:
    """The edited photos in the cache, each once with all the names it has there."""
    found: dict[tuple[int, int], tuple[list[Path], os.stat_result]] = {}
    for pattern in ("cache/ai/*.png", "workspaces/*/cache/ai/*.png"):
        for p in sorted(Path(data_dir).glob(pattern)):
            if s := _stat(p):
                found.setdefault((s.st_dev, s.st_ino), ([], s))[0].append(p)
    return list(found.values())


def edits_size(data_dir: Path) -> int:
    return sum(s.st_size for _, s in cached_edits(data_dir))


def _same(a: Path, b: Path) -> bool:
    try:
        return filecmp.cmp(a, b, shallow=False)
    except FileNotFoundError:
        return False


def clear(data_dir: Path) -> dict[str, int]:
    """Delete them. Returns the bytes that came free, and those left because no room has the photo."""
    in_rooms: dict[int, list[Path]] = defaultdict(list)
    for p in Path(data_dir).glob("mockups/*/record/*.png"):
        if not p.name.endswith(".fp.png") and (s := _stat(p)):  # .fp.png: a fingerprint, not a photo
            in_rooms[s.st_size].append(p)
    freed = kept = 0
    for names, s in cached_edits(data_dir):
        if any(_same(names[0], p) for p in in_rooms[s.st_size]):
            for name in names:
                name.unlink(missing_ok=True)
            freed += s.st_size
        else:
            kept += s.st_size
    log.info("cache cleared: %.1f GB freed, %.1f GB kept as no room has it", freed / 1e9, kept / 1e9)
    return {"freed": freed, "kept": kept}
