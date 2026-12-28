"""Background jobs on RQ (HANDOVER §4.6): Drive sync, mockup preparation, and a product's picks, renders and Save.

Started with: python -m worker.pool, and rq worker ai   (sync every 15 min: rq cron worker/cron.py)

A job runs inside its one workspace (`of_workspace`), its failure callback too: it opens the database there, and uses
that workspace's library folder, saved AI answers, Drive and Shopify connections. Only the launchers (sync_all,
clean_up_all), which start one job per workspace, `watch`, and the platform admin's `clear_cache` work across them
(WORKSPACES_PLAN.md).

In a paused workspace, and at its spending cap for what costs money, a job stops as it starts, without failing, and what
it was for goes back to how it was (api/limits.py). Renders and Swap previews asked for before a pause are still made.
"""

import logging
import shutil
import time
from collections.abc import Callable
from functools import partial, wraps
from types import SimpleNamespace

from rq import Retry, get_current_job
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from api import alerts, alt_tails, cleanup, library, limits, products, saved_twice, shopify_connection, workspaces
from api.choose import ai_provider
from api.costs import meter
from api.db import every_workspace, get_setting, session
from api.drive import DriveReader, load_service_account
from api.library import make_thumbnail, prepare_one, reap_stale, sync_listing
from api.models import Mockup, Product, Render, Workspace
from api.queue import (
    enqueue_clean_up,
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
THUMBNAILS_AT_ONCE = 10  # a job: a Drive download each, so about 20 s, and then whatever waits has its turn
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
    needs preparing. At the spending cap, new and changed photos are left as not prepared, with one alert for them all;
    and the rooms whose update to a newer engine stopped at the cap are left alone until there's budget again."""
    if limits.blocked(ws, paid=False):  # paused since it was queued
        return {}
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
        auto = bool(get_setting(db, "auto_prepare"))
        result = sync_listing(db, files, auto)
    for mid in result.removed_ids:  # gone from Drive: the mockup's files go too (owner, 8 Dec 2026)
        shutil.rmtree(mockup_dir(s.data_dir, mid), ignore_errors=True)
    spent = limits.blocked(ws) == limits.BUDGET  # paused this moment: they're queued, and stop as they start
    with session(ws) as db:
        todo = list(db.scalars(select(Mockup).where(Mockup.id.in_(result.to_prepare)).order_by(Mockup.id)))
        held = [m for m in todo if spent and (not library.replays(m) or m.stopped == limits.BUDGET)]
        queued = library.queue_up(db, [m for m in todo if m not in held], by_hand=False)
        if new := sum(m.state == "new" for m in held):
            limits.tell_new_photos(db, new, auto)
    missing = _without_thumbnail(ws)
    if missing:
        enqueue_thumbnails(ws)
    counts = result.counts() | {"queued": len(queued), "reaped": reaped, "thumbnails_missing": len(missing)}
    counts |= {"over_budget": new}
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


def clear_cache() -> dict:
    """Asked for on /admin › Server: the cached photos that rooms have too go, whichever workspace's they are. Files
    alone: it reads and changes no records."""
    return saved_twice.clear(get_settings().data_dir)


def _without_thumbnail(ws: int) -> list[int]:
    data_dir = get_settings().data_dir
    with session(ws) as db:
        ids = db.scalars(select(Mockup.id).where(Mockup.in_drive).order_by(Mockup.name))
        return [i for i in ids if thumb_name(mockup_dir(data_dir, i)) is None]


@of_workspace
def thumbnails(ws: int, ids: list[int] | None = None, turn: int = 0) -> int:
    """Grid thumbnails of the workspace's Drive photos not prepared yet (a free Drive download each): the first few of
    `ids` (all that lack one, for the first batch), then the next batch is queued for the rest, so that they never hold
    up a render for long. Returns how many were made."""
    if limits.blocked(ws, paid=False):
        return 0
    s = get_settings()
    drive = DriveReader(load_service_account(s))
    ids = _without_thumbnail(ws) if ids is None else ids
    made = 0
    for mid in ids[:THUMBNAILS_AT_ONCE]:
        if thumb_name(mockup_dir(s.data_dir, mid)) is None:
            try:
                made += make_thumbnail(ws, mid, drive=drive, data_dir=s.data_dir)
            except Exception:  # noqa: BLE001 - one unreadable file mustn't stop the rest
                log.exception("thumbnail failed for mockup %s", mid)
    rest = ids[THUMBNAILS_AT_ONCE:]
    log.info("thumbnails: %d made, %d to go", made, len(rest))
    if rest:
        enqueue_thumbnails(ws, rest, 1 - turn)
    return made


@of_workspace
def prepare(
    ws: int, mockup_id: int, new_plate: bool = False, was: dict | None = None, paid: bool = True
) -> str | Retry:
    """Prepare a mockup. With the AI service down, the job goes back to wait (PREPARE_WAITS) and the mockup stays
    "preparing"; the last try raises, because RQ runs no failure callback for a Retry past its maximum.

    `paid`: it needs new AI answers, so the spending cap is checked before anything is touched. Else it replays its
    saved ones, and stops at the first paid call it would need once the cap is reached. Stopped either way, or by a
    pause, the mockup goes back to what it `was` before it was queued (api/library.py `queue_up`)."""
    try:
        if was is not None:  # none: queued before there were limits
            with session(ws) as db:
                limits.check(db, paid)
        return _prepare(ws, mockup_id, new_plate, None if paid else limits.gate(ws))
    except limits.Stopped as e:
        log.info("mockup %s: not prepared (%s)", mockup_id, e.why)
        library.put_back(ws, mockup_id, was, e.why)
        return "stopped"


def _prepare(ws: int, mockup_id: int, new_plate: bool, allow: Callable[[], None] | None) -> str | Retry:
    job = get_current_job()
    will_retry = job is not None and (job.number_of_retries or 0) < len(PREPARE_WAITS)
    s = get_settings()
    drive = DriveReader(load_service_account(s))
    paid = meter(ws, "prepare", mockup_id=mockup_id)
    sam = FalSam3(s.fal_key.get_secret_value(), cache_dir=cache_dir(s.data_dir, ws, "sam3"), meter=paid, allow=allow)
    ai = make_provider(
        s.ai_provider,
        kie_api_key=s.kie_api_key.get_secret_value(),
        vision_model=s.ai_vision_model,
        image_model=s.ai_image_model,
        cache_dir=cache_dir(s.data_dir, ws, "ai"),
        meter=paid,
        allow=allow,
        keep_edits=False,  # each room's record has its own (engine/prep/record.py): a second copy only took disk space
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
            copy_ai=lambda: copy_provider(ws, paid, allow=allow),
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
    """Describe the design (a copy at most 1024 px), pick the 10, and queue their renders and the Shopify text. Stopped
    by the spending cap or a pause, the product says so, and can be tried again."""
    try:
        with session(ws) as db:
            limits.check(db)
    except limits.Stopped as e:
        with session(ws) as db:
            p = db.get(Product, product_id)
            if p is not None and p.status == "selecting":
                p.status, p.error = "failed", f"The rooms weren't picked: {limits.WHY[e.why]}. Try again later."
                limits.tell_pick(db, e.why, p.id, p.number, p.sku)
        return 0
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
    photos has no alt-text ending yet. Nothing reaches Shopify before Save, which writes it itself when it isn't there:
    so it doesn't matter that a pause skips it."""
    if limits.blocked(ws, paid=False):
        return False
    ai = partial(copy_provider, ws, meter(ws, "product", product_id=product_id))
    wrote = products.write_text(ws, product_id, get_settings().data_dir, shopify_connection.client_for, ai)
    if wrote:
        enqueue_squares(ws, product_id, _number(ws, product_id))
    return wrote


@of_workspace
def describe_squares(ws: int, product_id: int) -> int:
    """The alt-text endings the product's Shopify squares still need: one moved by hand, or framed before the room's
    default changed (queue `ai`)."""
    if limits.blocked(ws, paid=False):
        return 0
    ai = partial(copy_provider, ws, meter(ws, "product", product_id=product_id))
    return len(alt_tails.tails(ws, product_id, get_settings().data_dir, ai))


@of_workspace
def describe_rooms(ws: int) -> int:
    """The alt-text endings of the workspace's approved rooms prepared before they existed (queue `ai`; asked for as
    the API starts). No one is waiting for these, so they're left for the next start when the cap is reached, before the
    first or between two."""
    if limits.blocked(ws):
        return 0
    ai = partial(copy_provider, ws, meter(ws, "prepare"), allow=limits.gate(ws))
    return alt_tails.backfill(ws, get_settings().data_dir, ai)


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
    recorded as the product's. It goes through with the spending cap reached (owner, 18 Dec 2026), but not once the
    workspace is paused."""
    if limits.blocked(ws, paid=False):
        _not_saved(ws, product_id, f"Not saved: {limits.WHY[limits.PAUSED]}. Press Save again.")
        return "stopped"
    return products.save_product(
        ws,
        product_id,
        get_settings().data_dir,
        products.writer_for,
        shopify_for=shopify_connection.client_for,
        copy_ai=lambda: copy_provider(ws, meter(ws, "product", product_id=product_id)),
    )


def on_save_failure(job, connection, exc_type, exc_value, tb) -> None:
    why = f"Save failed: {exc_type.__name__ if exc_type else 'Stopped'}: {exc_value}"
    _not_saved(workspace_of_failed(job), job.args[0], why)


def _not_saved(ws: int, product_id: int, why: str) -> None:
    """Back to review, or saved when everything was in Drive already (it stopped in its Shopify step), with why."""
    with session(ws) as db:
        p = db.get(Product, product_id)
        if p is not None and p.status == "saving":
            done = products.drive_done(products.renders_of(db, p.id))
            p.status = "saved" if done else "review"
            p.error = why[:2000]


# the failure callbacks by job, for watch to run when RQ ran none (each leaves alone what has moved on since)
ON_FAILURE = {
    "prepare": on_prepare_failure,
    "select_product": on_select_failure,
    "render_slot": on_render_failure,
    "try_room": on_try_failure,
    "save_product": on_save_failure,
}
