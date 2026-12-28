"""How the app is set up (HANDOVER §7.2). `about` is what Settings shows of it: the slot plan and the export sizes, the
same for every workspace. `server` is for /admin alone: the live version, the AI models and the disk space, which would
tell one shop of the others (WORKSPACES_PLAN.md, "How the separation holds" 8). Read-only; the values come from the code
and the environment.
"""

import os
import re
import shutil
from pathlib import Path

from api import queue, saved_twice
from api.cleanup import KEEP
from api.models import now
from api.settings import get_settings
from engine import choose as ch
from engine.exports import ETSY_MAX_BYTES, ETSY_SHAPES, JPEG_QUALITY, SHOPIFY, WEBP_QUALITY
from engine.prep.geometry import CEILING_TOLERANCE, DEFAULT_CEILING_IN
from engine.prep.segment import ENDPOINT as SAM_ENDPOINT

# The checkout's .git, mounted read-only into the api container (docker-compose.yml): which commit is live.
GIT_DIR = Path("/git")
STARTED_AT = now()  # this process's start: the last deploy or restart
_SHA = re.compile(r"[0-9a-f]{40}")


def commit(git_dir: Path = GIT_DIR) -> str | None:
    """The checked-out commit, read from the files (there's no git in the image): HEAD, then its branch's loose
    ref or packed-refs. None when it can't be told."""
    try:
        head = (git_dir / "HEAD").read_text().strip()
        if not head.startswith("ref: "):
            return head if _SHA.fullmatch(head) else None
        ref = head.removeprefix("ref: ")
        loose = git_dir / ref
        if loose.is_file():
            sha = loose.read_text().strip()
            return sha if _SHA.fullmatch(sha) else None
        for line in (git_dir / "packed-refs").read_text().splitlines():
            sha, _, name = line.partition(" ")
            if name == ref and _SHA.fullmatch(sha):
                return sha
    except OSError:
        pass
    return None


# read once at start: Elestio checks out the next commit before its build finishes, while this code still runs
LIVE_COMMIT = commit()


def folder_size(path: Path, counted: set[int]) -> int:
    """What a folder takes, without the files `counted` in another already: Funky's saved AI answers are one file
    under two names (api/workspaces.py)."""
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                s = os.lstat(os.path.join(root, f))
            except OSError:
                continue  # removed while counting
            if s.st_nlink > 1:
                if s.st_ino in counted:
                    continue
                counted.add(s.st_ino)
            total += s.st_size
    return total


def disk(data_dir: Path) -> dict:
    """The disk DATA_DIR is on, and what each of its top-level folders takes (none before it's made)."""
    usage = shutil.disk_usage(next(p for p in (data_dir, *data_dir.parents) if p.exists()))
    counted: set[int] = set()
    inside = sorted(p for p in data_dir.iterdir() if p.is_dir()) if data_dir.is_dir() else []
    folders = {p.name: folder_size(p, counted) for p in inside}
    return {"total": usage.total, "free": usage.free, "folders": folders}


def _models(names: str) -> list[str]:
    return [m.strip() for m in names.split(",") if m.strip()]


def server() -> dict:
    s = get_settings()
    return {
        "version": {"commit": LIVE_COMMIT, "started_at": STARTED_AT.isoformat()},
        "ai": {
            "provider": s.ai_provider,
            "vision": _models(s.ai_vision_model),
            "copy": _models(s.ai_copy_model or s.ai_vision_model),
            "image": s.ai_image_model,
            "masks": SAM_ENDPOINT.removeprefix("https://fal.run/"),
        },
        "disk": disk(s.data_dir),
        # the edited photos in the saved AI answers, and the last time those that rooms have too were cleared
        "cache": {"edits": saved_twice.edits_size(s.data_dir), "clearing": queue.cache_clearing()},
    }


def about() -> dict:
    return {
        "slots": [{"slot": n, "need": need, "label": label} for n, need, label in ch.SLOTS],
        "suits": ch.SUITS,
        "max_per_room_type": ch.MAX_PER_ROOM_TYPE,
        "exports": {
            "etsy": {shape: [spec.width, spec.height] for shape, spec in ETSY_SHAPES.items()},
            "shopify": [SHOPIFY.width, SHOPIFY.height],
            "etsy_max_bytes": ETSY_MAX_BYTES,
            "quality": {"webp": WEBP_QUALITY, "jpg": JPEG_QUALITY},
        },
        "ceiling_in": DEFAULT_CEILING_IN,
        "ceiling_tolerance": CEILING_TOLERANCE,
        "clear_after_days": KEEP.days,
    }
