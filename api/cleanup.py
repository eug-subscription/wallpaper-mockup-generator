"""Clean-up (HANDOVER §2.2, owner, 10 Dec 2026): 30 days after a product was last saved or changed, the app deletes
its review images (renders/<id>/), its copies of the exported files (exports/<id>/) and the design file as uploaded.
The product stays in the list, read-only, with its record, the design's preview (at most 1024 px) and thumbnail, and
its Drive link. Nothing in Drive is touched (CLAUDE.md non-negotiable 3). Run daily by worker/cron.py.
"""

import logging
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from api import products
from api.models import Product, Render, now
from api.storage import export_dir, render_dir

log = logging.getLogger(__name__)

KEEP = timedelta(days=30)
IDLE = ("review", "saved", "failed")  # never a product the app is working on (picking, rendering, saving)


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=UTC) if dt is not None and dt.tzinfo is None else dt  # SQLite gives naive UTC


def last_activity(db: Session, p: Product) -> datetime:
    """When the product was last saved or changed: the product itself (a Save, a rename) or any of its slots (a
    decision, a swap, a move)."""
    times = [p.updated_at, p.saved_at, *db.scalars(select(Render.updated_at).where(Render.product_id == p.id))]
    return max(_aware(t) for t in times if t is not None)


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.is_dir() else 0


def clear_product(db: Session, data_dir: Path, p: Product, user: str = "clean-up") -> int:
    """Delete the product's review images, export copies and design file; returns the bytes freed. The design's
    preview and thumbnail are made first if missing, as they're made from the design file."""
    products.design_thumb(db, data_dir, p.id)  # writes preview.jpg too when it's missing
    design = Path(data_dir) / p.design_file
    targets = [render_dir(data_dir, p.id), export_dir(data_dir, p.id), design]
    freed = sum(_size(t) for t in targets)
    for t in targets[:2]:
        shutil.rmtree(t, ignore_errors=True)
    design.unlink(missing_ok=True)
    p.cleared_at = now()
    products.audit(db, user, "product.cleared", "product", p.id, freed_bytes=freed)
    return freed


def clear_old(db: Session, data_dir: Path, at: datetime | None = None) -> dict:
    """Clear every idle product last saved or changed more than KEEP ago."""
    cutoff = (at or now()) - KEEP
    rows = db.scalars(
        select(Product).where(Product.cleared_at.is_(None), Product.status.in_(IDLE), Product.updated_at < cutoff)
    )
    cleared, freed = [], 0
    for p in rows:
        if last_activity(db, p) < cutoff:
            freed += clear_product(db, data_dir, p)
            cleared.append(p.id)
    log.info("clean-up: %d products cleared, %.1f MB freed", len(cleared), freed / 2**20)
    return {"cleared": cleared, "freed_mb": round(freed / 2**20, 1)}
