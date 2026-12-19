"""What Settings shows about how the app is set up (HANDOVER §7.2, screen 8): the live version, the AI models, disk
space, the slot plan and the export sizes. Read-only; the values come from the code and the environment.
"""

import os
import re
import shutil
from pathlib import Path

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


def folder_size(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass  # removed while counting
    return total


def disk(data_dir: Path) -> dict:
    """The disk DATA_DIR is on, and what each of its top-level folders takes (none before it's made)."""
    usage = shutil.disk_usage(next(p for p in (data_dir, *data_dir.parents) if p.exists()))
    folders = {p.name: folder_size(p) for p in sorted(data_dir.iterdir()) if p.is_dir()} if data_dir.is_dir() else {}
    return {"total": usage.total, "free": usage.free, "folders": folders}


def _models(names: str) -> list[str]:
    return [m.strip() for m in names.split(",") if m.strip()]


def about() -> dict:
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
