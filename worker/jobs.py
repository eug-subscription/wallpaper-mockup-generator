"""Background jobs on RQ (HANDOVER §4.6): Drive sync, mockup preparation, and a product's picks, renders and Save.

Started with: rq worker-pool -n $WORKERS default prepare, and rq worker ai   (sync every 15 min: rq cron worker/cron.py)
"""

import logging
import shutil
import time
from functools import partial
from types import SimpleNamespace

from rq import Retry, get_current_job
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from api import alerts, alt_tails, cleanup, products, shopify_connection
from api.choose import ai_provider
from api.costs import meter
from api.db import session
from api.drive import DriveReader, load_service_account
from api.library import get_setting, make_thumbnail, prepare_one, reap_stale, sync_listing
from api.models import Mockup, Product, Render
from api.queue import (
    enqueue_prepare,
    enqueue_render,
    enqueue_squares,
    enqueue_text,
    enqueue_thumbnails,
    job_status,
    prepare_job_id,
    redis,
)
from api.settings import get_settings
from api.shopify_text import copy_provider
from api.storage import cache_dir, mockup_dir, thumb_name
from engine.ai import AIUnavailable, make_provider
from engine.prep.segment import FalSam3

# while the AI service is down, a preparation is tried again after these waits (seconds), and only then fails
PREPARE_WAITS = [60, 5 * 60, 15 * 60]
# when the database connection drops, watch looks again after these waits (seconds), and only then fails
WATCH_WAITS = [5, 20]

log = logging.getLogger(__name__)
# our modules' INFO lines (paid requests, timings) into the container log; RQ keeps its own handler
for name in ("api", "engine", "worker"):
    logging.getLogger(name).setLevel(logging.INFO)
if not logging.getLogger().handlers:
    logging.basicConfig(format="%(asctime)s %(name)s %(message)s")


def mark_preparing(mockup_ids: list[int]) -> None:
    if mockup_ids:
        with session() as db:
            db.execute(update(Mockup).where(Mockup.id.in_(mockup_ids)).values(state="preparing", error=None))


def sync_drive() -> dict:
    """List "Mockups for Banana", record new and changed files, delete mockups gone from it, and queue what needs
    preparing."""
    s = get_settings()
    drive = DriveReader(load_service_account(s))
    files = drive.list_files(s.mockups_folder_id)
    with session() as db:
        reaped = reap_stale(db, lambda mid: job_status(prepare_job_id(mid)))
        result = sync_listing(db, files, bool(get_setting(db, "auto_prepare")))
    for mid in result.removed_ids:  # gone from Drive: the mockup's files go too (owner, 8 Dec 2026)
        shutil.rmtree(mockup_dir(s.data_dir, mid), ignore_errors=True)
    queued = enqueue_prepare(result.to_prepare)
    mark_preparing(queued)
    with session() as db:
        ids = db.scalars(select(Mockup.id).where(Mockup.in_drive))
        missing = [i for i in ids if thumb_name(mockup_dir(s.data_dir, i)) is None]
    if missing:
        enqueue_thumbnails()
    counts = result.counts() | {"queued": len(queued), "reaped": reaped, "thumbnails_missing": len(missing)}
    log.info("drive sync: %s", counts)
    return counts


def watch() -> dict:
    """Every minute (worker/cron.py): failed jobs, stuck products and low disk become alerts under the bell. RQ runs
    no failure callback for a job whose process was killed (out of memory), so its callback runs here, after the
    alerts are saved, to take its product, slot or mockup out of its busy state with the error. A dropped database
    connection undoes the whole look, so it's safe to look again; it's an error only if the database stays down."""
    for wait in (*WATCH_WAITS, None):
        try:
            with session() as db:
                result = alerts.watch(db, redis(), get_settings().data_dir)
            break
        except OperationalError as e:
            if wait is None:
                raise
            log.warning("watch: no database (%s), trying again in %d s", type(e.orig).__name__, wait)
            time.sleep(wait)
    for name, args in result["uncalled"]:
        callback = ON_FAILURE.get(name)
        if callback is None:
            continue
        try:
            callback(SimpleNamespace(args=args), None, None, "the job's process was killed, likely out of memory", None)
        except Exception:  # each job is told once, so one that can't be put right mustn't stop the rest
            log.exception("putting right killed job %s%s failed", name, args)
    return result


def clean_up() -> dict:
    """Daily (worker/cron.py): products last saved or changed over 30 days ago lose their images and design file."""
    with session() as db:
        return cleanup.clear_old(db, get_settings().data_dir)


def thumbnails() -> int:
    """Grid thumbnails of the Drive photos not prepared yet (a free Drive download each)."""
    s = get_settings()
    drive = DriveReader(load_service_account(s))
    with session() as db:
        ids = list(db.scalars(select(Mockup.id).where(Mockup.in_drive).order_by(Mockup.name)))
    made = 0
    for mid in ids:
        if thumb_name(mockup_dir(s.data_dir, mid)) is None:
            try:
                made += make_thumbnail(mid, drive=drive, data_dir=s.data_dir)
            except Exception:  # noqa: BLE001 - one unreadable file mustn't stop the rest
                log.exception("thumbnail failed for mockup %s", mid)
    log.info("thumbnails: %d made", made)
    return made


def prepare(mockup_id: int, new_plate: bool = False) -> str | Retry:
    """Prepare a mockup. With the AI service down, the job goes back to wait (PREPARE_WAITS) and the mockup stays
    "preparing"; the last try raises, because RQ runs no failure callback for a Retry past its maximum."""
    job = get_current_job()
    will_retry = job is not None and (job.number_of_retries or 0) < len(PREPARE_WAITS)
    s = get_settings()
    drive = DriveReader(load_service_account(s))
    paid = meter("prepare", mockup_id=mockup_id)
    sam = FalSam3(s.fal_key.get_secret_value(), cache_dir=cache_dir(s.data_dir, "sam3"), meter=paid)
    ai = make_provider(
        s.ai_provider,
        kie_api_key=s.kie_api_key.get_secret_value(),
        vision_model=s.ai_vision_model,
        image_model=s.ai_image_model,
        cache_dir=cache_dir(s.data_dir, "ai"),
        meter=paid,
    )
    try:
        return prepare_one(
            mockup_id,
            drive=drive,
            sam=sam,
            ai=ai,
            data_dir=s.data_dir,
            new_plate=new_plate,
            will_retry=will_retry,
            copy_ai=lambda: copy_provider(paid),
        )
    except AIUnavailable:
        if not will_retry:
            raise
        log.warning("mockup %s: the AI service is down, trying again later", mockup_id)
        return Retry(max=len(PREPARE_WAITS), interval=PREPARE_WAITS)


def _why(exc_type, exc_value) -> str:
    """A failed job's error for the page: plain words when the AI service is down, else the error and its type."""
    if exc_type is not None and issubclass(exc_type, AIUnavailable):
        return f"{exc_value}. Try again later."
    return f"{exc_type.__name__ if exc_type else 'Stopped'}: {exc_value}"


def on_prepare_failure(job, connection, exc_type, exc_value, tb) -> None:
    """RQ failure callback, on an error or a timeout; run by watch when the job's process was killed (out of memory)."""
    mockup_id = job.args[0]
    with session() as db:
        m = db.get(Mockup, mockup_id)
        if m is not None and m.state == "preparing":
            m.state = "failed"
            m.error = _why(exc_type, exc_value)[:2000]


def select_product(product_id: int) -> int:
    """Describe the design (a copy at most 1024 px), pick the 10, and queue their renders and the Shopify text."""
    s = get_settings()
    key = s.fal_key.get_secret_value()
    paid = meter("product", product_id=product_id)
    # SAM finds people and pets for the crops
    sam = FalSam3(key, cache_dir=cache_dir(s.data_dir, "sam3"), meter=paid) if key else None
    jobs = products.select_product(product_id, ai_provider(paid), s.data_dir, sam)
    for render_id, version in jobs:
        enqueue_render(render_id, version)
    if jobs:
        enqueue_text(product_id)
    return len(jobs)


def write_text(product_id: int) -> bool:
    """The product's Shopify text, written while its rooms render and are reviewed (queue `ai`), then whatever of its
    photos has no alt-text ending yet. Nothing reaches Shopify before Save."""
    ai = partial(copy_provider, meter("product", product_id=product_id))
    wrote = products.write_text(product_id, get_settings().data_dir, shopify_connection.client_for, ai)
    if wrote:
        enqueue_squares(product_id)
    return wrote


def describe_squares(product_id: int) -> int:
    """The alt-text endings the product's Shopify squares still need: one moved by hand, or framed before the room's
    default changed (queue `ai`)."""
    ai = partial(copy_provider, meter("product", product_id=product_id))
    return len(alt_tails.tails(product_id, get_settings().data_dir, ai))


def describe_rooms() -> int:
    """The alt-text endings of approved rooms prepared before they existed (queue `ai`; asked for as the API starts)."""
    return alt_tails.backfill(get_settings().data_dir, partial(copy_provider, meter("prepare")))


def on_select_failure(job, connection, exc_type, exc_value, tb) -> None:
    with session() as db:
        p = db.get(Product, job.args[0])
        if p is not None and p.status == "selecting":
            p.status = "failed"
            p.error = f"Picking the rooms failed: {_why(exc_type, exc_value)}"[:2000]


def render_slot(render_id: int, version: int, full: bool = False) -> str:
    return products.render_slot(render_id, version, full, get_settings().data_dir)


def try_room(render_id: int, mockup_id: int) -> str:
    return products.try_room(render_id, mockup_id, get_settings().data_dir)


def on_try_failure(job, connection, exc_type, exc_value, tb) -> None:
    """A Swap preview's job that raised or was killed (run by watch then): marked failed, so the page stops waiting."""
    products.try_failed(*job.args, get_settings().data_dir)


def on_render_failure(job, connection, exc_type, exc_value, tb) -> None:
    """Also run by watch when the job's process was killed (out of memory). A full-size view that failed is marked so
    (full_failed), so the page stops waiting for it and it can be asked for again; the slot itself is unchanged."""
    render_id, version, full = job.args
    product_id = None
    with session() as db:
        r = db.get(Render, render_id)
        if r is not None and r.version == version and full:
            r.params_json = r.params_json | {"full_failed": version}
        elif r is not None and r.version == version and not full and r.status in products.BUSY:
            r.status, r.error = "failed", f"{exc_type.__name__ if exc_type else 'Stopped'}: {exc_value}"[:2000]
            product_id = r.product_id
    if product_id:
        products.finish_rendering(product_id)


def save_product(product_id: int) -> str:
    """Save to Drive, then the product's Shopify draft (SHOPIFY_PLAN.md), its text's cost recorded as the product's."""
    return products.save_product(
        product_id,
        get_settings().data_dir,
        products.writer_for,
        shopify_for=shopify_connection.client_for,
        copy_ai=lambda: copy_provider(meter("product", product_id=product_id)),
    )


def on_save_failure(job, connection, exc_type, exc_value, tb) -> None:
    """Back to review, or saved when everything was in Drive already (it stopped in its Shopify step), with why."""
    with session() as db:
        p = db.get(Product, job.args[0])
        if p is not None and p.status == "saving":
            done = products.drive_done(products.renders_of(db, p.id))
            p.status = "saved" if done else "review"
            p.error = f"Save failed: {exc_type.__name__ if exc_type else 'Stopped'}: {exc_value}"[:2000]


# the failure callbacks by job, for watch to run when RQ ran none (each leaves alone what has moved on since)
ON_FAILURE = {
    "prepare": on_prepare_failure,
    "select_product": on_select_failure,
    "render_slot": on_render_failure,
    "try_room": on_try_failure,
    "save_product": on_save_failure,
}
