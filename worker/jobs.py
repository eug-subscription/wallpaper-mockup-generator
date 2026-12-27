"""Background jobs on RQ (HANDOVER §4.6): Drive sync, mockup preparation, and a product's picks, renders and Save.

Started with: rq worker-pool -n $WORKERS default prepare, and rq worker ai   (sync every 15 min: rq cron worker/cron.py)

A job runs inside its one workspace (`of_workspace`), its failure callback too: it opens the database there, and uses
that workspace's library folder, saved AI answers, Drive and Shopify connections. Only the launchers (sync_all,
clean_up_all), which start one job per workspace, and `watch` work across them (WORKSPACES_PLAN.md).
"""

import logging
import shutil
import time
from collections.abc import Callable
from functools import partial, wraps
from types import SimpleNamespace

from rq import Retry, get_current_job
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from api import alerts, alt_tails, cleanup, products, shopify_connection, workspaces
from api.choose import ai_provider
from api.costs import meter
from api.db import every_workspace, get_setting, session
from api.drive import DriveReader, load_service_account
from api.library import make_thumbnail, prepare_one, reap_stale, sync_listing
from api.models import Mockup, Product, Render, Workspace
from api.queue import (
    enqueue_clean_up,
    enqueue_prepare,
    enqueue_render,
    enqueue_squares,
    enqueue_sync,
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


def of_workspace(job: Callable) -> Callable:
    """A job that runs inside the workspace api/queue.py gave it, as its first argument. One without is refused."""

    @wraps(job)
    def run(*args, workspace: int, **options):
        return job(workspace, *args, **options)

    run.of_workspace = True  # tests/test_workspaces.py has a two-workspace test for every one
    return run


def workspace_of_failed(job) -> int:
    return job.kwargs["workspace"]


def _number(ws: int, product_id: int) -> int:
    with session(ws) as db:
        return db.get(Product, product_id).number


def mark_preparing(ws: int, mockup_ids: list[int]) -> None:
    if mockup_ids:
        with session(ws) as db:
            db.execute(update(Mockup).where(Mockup.id.in_(mockup_ids)).values(state="preparing", error=None))


def sync_all() -> list[int]:
    """Every 15 minutes (worker/cron.py): one Drive sync per workspace with a library folder, so one shop's unreadable
    folder never stops another's sync, and its error goes to that shop."""
    todo = workspaces.to_sync()
    for ws in todo:
        enqueue_sync(ws)
    return todo


@of_workspace
def sync_drive(ws: int) -> dict:
    """List the workspace's library folder, record new and changed files, delete mockups gone from it, and queue what
    needs preparing."""
    s = get_settings()
    with session(ws) as db:
        folder = db.get(Workspace, ws).library_folder_id
    if not folder:  # none picked yet: nothing to list, and nothing is deleted
        return {}
    drive = DriveReader(load_service_account(s))
    files = drive.list_files(folder)
    with session(ws) as db:
        if db.get(Workspace, ws).library_folder_id != folder:  # another became the library meanwhile: its own sync's
            return {}
        reaped = reap_stale(db, lambda mid: job_status(prepare_job_id(mid)))
        result = sync_listing(db, files, bool(get_setting(db, "auto_prepare")))
    for mid in result.removed_ids:  # gone from Drive: the mockup's files go too (owner, 8 Dec 2026)
        shutil.rmtree(mockup_dir(s.data_dir, mid), ignore_errors=True)
    queued = enqueue_prepare(ws, result.to_prepare)
    mark_preparing(ws, queued)
    with session(ws) as db:
        ids = db.scalars(select(Mockup.id).where(Mockup.in_drive))
        missing = [i for i in ids if thumb_name(mockup_dir(s.data_dir, i)) is None]
    if missing:
        enqueue_thumbnails(ws)
    counts = result.counts() | {"queued": len(queued), "reaped": reaped, "thumbnails_missing": len(missing)}
    log.info("drive sync of workspace %s: %s", ws, counts)
    return counts


def watch() -> dict:
    """Every minute (worker/cron.py), across the workspaces: failed jobs, stuck products and low disk become alerts,
    each in its own workspace. RQ runs
    no failure callback for a job whose process was killed (out of memory), so its callback runs here, after the
    alerts are saved, to take its product, slot or mockup out of its busy state with the error. A dropped database
    connection undoes the whole look, so it's safe to look again; it's an error only if the database stays down."""
    for wait in (*WATCH_WAITS, None):
        try:
            with every_workspace("watch") as db:
                result = alerts.watch(db, redis(), get_settings().data_dir)
            break
        except OperationalError as e:
            if wait is None:
                raise
            log.warning("watch: no database (%s), trying again in %d s", type(e.orig).__name__, wait)
            time.sleep(wait)
    for name, args, ws in result["uncalled"]:
        callback = ON_FAILURE.get(name)
        if callback is None:
            continue
        try:
            job = SimpleNamespace(args=args, kwargs={"workspace": ws})
            callback(job, None, None, "the job's process was killed, likely out of memory", None)
        except Exception:  # each job is told once, so one that can't be put right mustn't stop the rest
            log.exception("putting right killed job %s%s failed", name, args)
    return result


def clean_up_all() -> list[int]:
    """Daily (worker/cron.py): one clean-up per workspace."""
    todo = workspaces.every_id()
    for ws in todo:
        enqueue_clean_up(ws)
    return todo


@of_workspace
def clean_up(ws: int) -> dict:
    """The workspace's products last saved or changed over 30 days ago lose their images and design file."""
    with session(ws) as db:
        return cleanup.clear_old(db, get_settings().data_dir)


@of_workspace
def thumbnails(ws: int) -> int:
    """Grid thumbnails of the workspace's Drive photos not prepared yet (a free Drive download each)."""
    s = get_settings()
    drive = DriveReader(load_service_account(s))
    with session(ws) as db:
        ids = list(db.scalars(select(Mockup.id).where(Mockup.in_drive).order_by(Mockup.name)))
    made = 0
    for mid in ids:
        if thumb_name(mockup_dir(s.data_dir, mid)) is None:
            try:
                made += make_thumbnail(ws, mid, drive=drive, data_dir=s.data_dir)
            except Exception:  # noqa: BLE001 - one unreadable file mustn't stop the rest
                log.exception("thumbnail failed for mockup %s", mid)
    log.info("thumbnails: %d made", made)
    return made


@of_workspace
def prepare(ws: int, mockup_id: int, new_plate: bool = False) -> str | Retry:
    """Prepare a mockup. With the AI service down, the job goes back to wait (PREPARE_WAITS) and the mockup stays
    "preparing"; the last try raises, because RQ runs no failure callback for a Retry past its maximum."""
    job = get_current_job()
    will_retry = job is not None and (job.number_of_retries or 0) < len(PREPARE_WAITS)
    s = get_settings()
    drive = DriveReader(load_service_account(s))
    paid = meter(ws, "prepare", mockup_id=mockup_id)
    sam = FalSam3(s.fal_key.get_secret_value(), cache_dir=cache_dir(s.data_dir, ws, "sam3"), meter=paid)
    ai = make_provider(
        s.ai_provider,
        kie_api_key=s.kie_api_key.get_secret_value(),
        vision_model=s.ai_vision_model,
        image_model=s.ai_image_model,
        cache_dir=cache_dir(s.data_dir, ws, "ai"),
        meter=paid,
    )
    try:
        return prepare_one(
            ws,
            mockup_id,
            drive=drive,
            sam=sam,
            ai=ai,
            data_dir=s.data_dir,
            new_plate=new_plate,
            will_retry=will_retry,
            copy_ai=lambda: copy_provider(ws, paid),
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
    with session(workspace_of_failed(job)) as db:
        m = db.get(Mockup, mockup_id)
        if m is not None and m.state == "preparing":
            m.state = "failed"
            m.error = _why(exc_type, exc_value)[:2000]


@of_workspace
def select_product(ws: int, product_id: int) -> int:
    """Describe the design (a copy at most 1024 px), pick the 10, and queue their renders and the Shopify text."""
    s = get_settings()
    key = s.fal_key.get_secret_value()
    paid = meter(ws, "product", product_id=product_id)
    # SAM finds people and pets for the crops
    sam = FalSam3(key, cache_dir=cache_dir(s.data_dir, ws, "sam3"), meter=paid) if key else None
    jobs = products.select_product(ws, product_id, ai_provider(ws, paid), s.data_dir, sam)
    if jobs:
        number = _number(ws, product_id)
        for render_id, version in jobs:
            enqueue_render(ws, render_id, version, number)
        enqueue_text(ws, product_id, number)
    return len(jobs)


@of_workspace
def write_text(ws: int, product_id: int) -> bool:
    """The product's Shopify text, written while its rooms render and are reviewed (queue `ai`), then whatever of its
    photos has no alt-text ending yet. Nothing reaches Shopify before Save."""
    ai = partial(copy_provider, ws, meter(ws, "product", product_id=product_id))
    wrote = products.write_text(ws, product_id, get_settings().data_dir, shopify_connection.client_for, ai)
    if wrote:
        enqueue_squares(ws, product_id, _number(ws, product_id))
    return wrote


@of_workspace
def describe_squares(ws: int, product_id: int) -> int:
    """The alt-text endings the product's Shopify squares still need: one moved by hand, or framed before the room's
    default changed (queue `ai`)."""
    ai = partial(copy_provider, ws, meter(ws, "product", product_id=product_id))
    return len(alt_tails.tails(ws, product_id, get_settings().data_dir, ai))


@of_workspace
def describe_rooms(ws: int) -> int:
    """The alt-text endings of the workspace's approved rooms prepared before they existed (queue `ai`; asked for as
    the API starts)."""
    return alt_tails.backfill(ws, get_settings().data_dir, partial(copy_provider, ws, meter(ws, "prepare")))


def on_select_failure(job, connection, exc_type, exc_value, tb) -> None:
    with session(workspace_of_failed(job)) as db:
        p = db.get(Product, job.args[0])
        if p is not None and p.status == "selecting":
            p.status = "failed"
            p.error = f"Picking the rooms failed: {_why(exc_type, exc_value)}"[:2000]


@of_workspace
def render_slot(ws: int, render_id: int, version: int, full: bool = False) -> str:
    return products.render_slot(ws, render_id, version, full, get_settings().data_dir)


@of_workspace
def try_room(ws: int, render_id: int, mockup_id: int) -> str:
    return products.try_room(ws, render_id, mockup_id, get_settings().data_dir)


def on_try_failure(job, connection, exc_type, exc_value, tb) -> None:
    """A Swap preview's job that raised or was killed (run by watch then): marked failed, so the page stops waiting."""
    products.try_failed(workspace_of_failed(job), *job.args, get_settings().data_dir)


def on_render_failure(job, connection, exc_type, exc_value, tb) -> None:
    """Also run by watch when the job's process was killed (out of memory). A full-size view that failed is marked so
    (full_failed), so the page stops waiting for it and it can be asked for again; the slot itself is unchanged."""
    ws = workspace_of_failed(job)
    render_id, version, full = job.args
    product_id = None
    with session(ws) as db:
        r = db.get(Render, render_id)
        if r is not None and r.version == version and full:
            r.params_json = r.params_json | {"full_failed": version}
        elif r is not None and r.version == version and not full and r.status in products.BUSY:
            r.status, r.error = "failed", f"{exc_type.__name__ if exc_type else 'Stopped'}: {exc_value}"[:2000]
            product_id = r.product_id
    if product_id:
        products.finish_rendering(ws, product_id)


@of_workspace
def save_product(ws: int, product_id: int) -> str:
    """Save to the workspace's Drive, then the product's draft in its Shopify store (SHOPIFY_PLAN.md), the text's cost
    recorded as the product's."""
    return products.save_product(
        ws,
        product_id,
        get_settings().data_dir,
        products.writer_for,
        shopify_for=shopify_connection.client_for,
        copy_ai=lambda: copy_provider(ws, meter(ws, "product", product_id=product_id)),
    )


def on_save_failure(job, connection, exc_type, exc_value, tb) -> None:
    """Back to review, or saved when everything was in Drive already (it stopped in its Shopify step), with why."""
    with session(workspace_of_failed(job)) as db:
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
