"""Clean-up (HANDOVER §2.2, owner, 10 Dec 2026): 30 days after a product was last saved or changed, the app deletes
its review images (renders/<id>/), its copies of the exported files (exports/<id>/) and the design file as uploaded.
The product stays in the list, read-only, with its record, the design's preview (at most 1024 px) and thumbnail, and
its Drive link. Nothing in Drive is touched (CLAUDE.md non-negotiable 3). Run daily by worker/cron.py, as one job per
workspace, so a product that can't be cleared is its own shop's error.

A product whose Shopify draft isn't finished is kept, as Save needs its images to finish it, and told once under the
bell (owner, 27 Dec 2026). It goes once the draft is finished, or can't be: Shopify disconnected, or the product no
longer a draft at a Save.
"""

import logging
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from api import alerts, products, shopify_draft
from api.db import workspace_of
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
    preview and thumbnail are made first if missing, as they're made from the design file. The product is marked
    cleared and committed before anything is deleted: a run stopped between the two leaves files on disk, never a
    product whose page lists images that are gone."""
    products.design_thumb(db, data_dir, p.id)  # writes preview.jpg too when it's missing
    design = Path(data_dir) / p.design_file
    targets = [render_dir(data_dir, p.id), export_dir(data_dir, p.id), design]
    freed = sum(_size(t) for t in targets)
    p.cleared_at = now()
    sj = p.shopify_json or {}
    if sj.get("store") and not sj.get("done") and not sj.get("left_alone"):  # Save can't finish it any more
        by_hand = ": finish it by hand in Shopify" if sj.get("product_id") else ""
        p.error = f"The Shopify draft was never finished, and the images are gone from the app{by_hand}."
    products.audit(db, user, "product.cleared", "product", p.id, freed_bytes=freed)
    db.commit()
    for t in targets[:2]:
        shutil.rmtree(t, ignore_errors=True)
    design.unlink(missing_ok=True)
    return freed


def keep_unfinished(db: Session, p: Product) -> None:
    """Say, once, that the product is past its 30 days with a Shopify draft that isn't finished."""
    why = f" The last Save stopped at: {p.shopify_json['error']}." if (p.shopify_json or {}).get("error") else ""
    alerts.record(
        db,
        workspace_of(db),
        "stuck",
        f"draft-unfinished:{p.id}",
        f"{p.sku}'s Shopify draft isn't finished",
        f"Its images are kept past the 30 days so it can be: open it and press Save.{why}",
        link=f"/products/{p.number}",
        once=True,
    )
    db.commit()


def clear_old(db: Session, data_dir: Path, at: datetime | None = None) -> dict:
    """Clear the workspace's every idle product last saved or changed more than KEEP ago, each committed on its own,
    except those with a Shopify draft to finish (keep_unfinished). A product that can't be cleared is skipped, and the
    run fails at the end so it shows under the bell; the rest are cleared."""
    cutoff = (at or now()) - KEEP
    rows = list(
        db.scalars(
            select(Product).where(Product.cleared_at.is_(None), Product.status.in_(IDLE), Product.updated_at < cutoff)
        )
    )
    cleared, kept, failed, freed = [], [], [], 0
    shop = shopify_draft.connection(db)
    for p in rows:
        if last_activity(db, p) < cutoff:
            pid, number = p.id, p.number
            if shopify_draft.unfinished(p, products.renders_of(db, pid), shop):
                keep_unfinished(db, p)
                kept.append(pid)
                continue
            try:
                freed += clear_product(db, data_dir, p)
            except Exception as e:  # noqa: BLE001 - one product mustn't stop the rest
                db.rollback()
                log.exception("clean-up of product %s failed", pid)
                failed.append(f"product #{number} ({e})")
                continue
            cleared.append(pid)
    log.info(
        "clean-up: %d products cleared, %.1f MB freed, %d kept for their Shopify draft",
        len(cleared),
        freed / 2**20,
        len(kept),
    )
    if failed:
        raise RuntimeError(f"couldn't clear {', '.join(failed)}; {len(cleared)} other(s) cleared")
    return {"cleared": cleared, "kept": kept, "freed_mb": round(freed / 2**20, 1)}
