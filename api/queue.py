"""Background jobs on RQ (HANDOVER §4.6). Three queues: `default` for short jobs (Drive sync; a product's picks,
renders and Save), `prepare` for mockup preparation (minutes each), so a long library run never holds up a render, and
`ai` for the Shopify text and the photos' alt texts, with a worker of its own: Save waits for the text, so on one shared
worker it would wait for a job that can't start until Save ends.
Jobs are named by import path, so the API needn't load the engine to queue them.

Every job is given its workspace (`workspace`, which worker/jobs.py opens the database in), and carries the shop's own
number of its mockup or product (`meta`), so its error names what the shop knows, even once it's deleted. Its other
arguments, and the ids of the jobs themselves, are internal ids: they never leave the server."""

import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from redis import Redis
from rq import Callback, Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job
from rq.registry import ScheduledJobRegistry
from rq.results import Result

from api.settings import get_settings

PREPARE_TIMEOUT = 45 * 60  # a slow kie.ai queue can take 10+ minutes per image task, and there are two or three
LIVE = ("queued", "started", "deferred", "scheduled")
TEXT_TIMEOUT = 10 * 60  # an answer takes 43-138 s (19 Dec 2026), and a text that fails a check is asked for twice
TEXT_POLL = 1.0
LOST_AFTER = timedelta(minutes=2)  # a worker says every 30 s that its job is alive: one silent for longer was killed


@lru_cache
def redis() -> Redis:
    return Redis.from_url(get_settings().redis_url)


def prepare_job_id(mockup_id: int) -> str:
    return f"prepare-{mockup_id}"


def job_status(job_id: str) -> str | None:
    try:
        return Job.fetch(job_id, connection=redis()).get_status(refresh=False)
    except NoSuchJobError:
        return None


def job_started_at(job_id: str) -> datetime | None:
    try:
        return Job.fetch(job_id, connection=redis()).started_at
    except NoSuchJobError:
        return None


def prepare_retry_at(mockup_id: int) -> datetime | None:
    """When a preparation waiting for the AI service to come back is tried again (worker.jobs.prepare)."""
    try:
        return ScheduledJobRegistry("prepare", connection=redis()).get_scheduled_time(prepare_job_id(mockup_id))
    except NoSuchJobError:
        return None


def enqueue_prepare(ws: int, mockups: dict[int, int], new_plate: bool = False) -> list[int]:
    """Queue preparation of these mockups (their numbers, by internal id); skips those that already have a job waiting
    or running. Returns the ids queued. `new_plate`: not from the recorded plate, but from a new one
    (worker.jobs.prepare)."""
    q = Queue("prepare", connection=redis())
    options = {"new_plate": True} if new_plate else {}
    queued = []
    for mid, number in mockups.items():
        if job_status(prepare_job_id(mid)) in LIVE:
            continue
        # RQ keeps the last run's retry count under a reused job id (rq 3.0.1), which would use up this one's retries
        redis().hdel(Job.key_for(prepare_job_id(mid)), "number_of_retries")
        q.enqueue(
            "worker.jobs.prepare",
            mid,
            **options,
            workspace=ws,
            meta={"mockup": number},
            job_id=prepare_job_id(mid),
            job_timeout=PREPARE_TIMEOUT,
            result_ttl=24 * 3600,
            failure_ttl=7 * 24 * 3600,
            on_failure=Callback("worker.jobs.on_prepare_failure"),
        )
        queued.append(mid)
    return queued


def enqueue_thumbnails(ws: int) -> bool:
    """One job makes the workspace's every missing grid thumbnail (worker.jobs.thumbnails); skipped while one is
    waiting or running."""
    job_id = f"thumbnails-{ws}"
    if job_status(job_id) in LIVE:
        return False
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.thumbnails", workspace=ws, job_id=job_id, job_timeout=3 * 3600
    )
    return True


def enqueue_sync(ws: int) -> Job:
    """Check the workspace's own library folder in Drive (worker.jobs.sync_drive)."""
    return Queue("default", connection=redis()).enqueue("worker.jobs.sync_drive", workspace=ws, job_timeout=15 * 60)


def enqueue_clean_up(ws: int) -> None:
    """Clear the workspace's products last saved or changed over 30 days ago (worker.jobs.clean_up)."""
    Queue("default", connection=redis()).enqueue("worker.jobs.clean_up", workspace=ws)


def sync_drive(ws: int, wait: float) -> tuple[str, dict | None]:
    """Queue the workspace's Drive sync and wait up to `wait` seconds for it: ("done", its counts from
    worker.jobs.sync_drive), ("failed", None), or ("waiting", None) while it's still behind other jobs. Polled, not a
    blocking read: redis-py gives up on a read after 5 s, and a sync can take longer."""
    job = enqueue_sync(ws)
    deadline = time.monotonic() + wait
    while (result := job.latest_result()) is None and time.monotonic() < deadline:
        time.sleep(0.5)
    if result is None:
        return "waiting", None
    return ("done", result.return_value) if result.type == Result.Type.SUCCESSFUL else ("failed", None)


def enqueue_select(ws: int, product_id: int, number: int) -> None:
    """Describe the design, pick the 10 and queue their renders (worker.jobs.select_product)."""
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.select_product",
        product_id,
        workspace=ws,
        meta={"product": number},
        job_timeout=15 * 60,
        on_failure=Callback("worker.jobs.on_select_failure"),
    )


def enqueue_render(ws: int, render_id: int, version: int, number: int, full: bool = False) -> None:
    """A slot's 1600 px preview (or, with `full`, its full-size view) for the review grid. `number`: its product's."""
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.render_slot",
        render_id,
        version,
        full,
        workspace=ws,
        meta={"product": number},
        job_timeout=10 * 60,
        on_failure=Callback("worker.jobs.on_render_failure"),
    )


def enqueue_try(ws: int, render_id: int, mockup_id: int, number: int) -> None:
    """A candidate room's preview in a slot's Swap (worker.jobs.try_room); skipped while one is waiting or running.
    `number`: the slot's product's."""
    job_id = f"try-{render_id}-{mockup_id}"
    if job_status(job_id) in LIVE:
        return
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.try_room",
        render_id,
        mockup_id,
        workspace=ws,
        meta={"product": number},
        job_id=job_id,
        job_timeout=10 * 60,
        result_ttl=60,
        on_failure=Callback("worker.jobs.on_try_failure"),  # so Swap stops waiting for it
    )


def text_job_id(product_id: int) -> str:
    return f"shopify-text-{product_id}"


def enqueue_text(ws: int, product_id: int, number: int) -> None:
    """Write a product's Shopify text before Save needs it (worker.jobs.write_text)."""
    if job_status(text_job_id(product_id)) in LIVE:
        return
    Queue("ai", connection=redis()).enqueue(
        "worker.jobs.write_text",
        product_id,
        workspace=ws,
        meta={"product": number},
        job_id=text_job_id(product_id),
        job_timeout=TEXT_TIMEOUT,
    )


def settle_text(product_id: int, sleep: Callable[[float], None] = time.sleep) -> None:
    """Before Save writes a product's text itself: wait for the background job if it's running, for as long as it can
    take, or take it out of the queue if it hasn't started (the `ai` worker is busy or down), so it's never written
    twice. Returns at once when there's no job, or it has finished or failed."""
    job_id, waited = text_job_id(product_id), 0.0
    while waited < TEXT_TIMEOUT:
        try:
            job = Job.fetch(job_id, connection=redis())
        except NoSuchJobError:
            return
        status = job.get_status(refresh=False)
        if status not in LIVE:
            return
        # removing says whether it was still there: the worker may have taken it this moment
        if status == "queued" and Queue("ai", connection=redis()).remove(job_id):
            job.delete()
            return
        if status == "started" and job.last_heartbeat and datetime.now(UTC) - job.last_heartbeat > LOST_AFTER:
            return
        sleep(TEXT_POLL)
        waited += TEXT_POLL


def enqueue_squares(ws: int, product_id: int, number: int) -> None:
    """Describe the product's Shopify squares that have no alt-text ending yet (worker.jobs.describe_squares)."""
    Queue("ai", connection=redis()).enqueue(
        "worker.jobs.describe_squares", product_id, workspace=ws, meta={"product": number}, job_timeout=15 * 60
    )


def enqueue_rooms(ws: int) -> None:
    """Describe the workspace's approved rooms that have no alt-text endings yet (worker.jobs.describe_rooms)."""
    Queue("ai", connection=redis()).enqueue("worker.jobs.describe_rooms", workspace=ws, job_timeout=2 * 3600)


def enqueue_save(ws: int, product_id: int, number: int) -> None:
    """Export the approved renders and upload them to Drive (worker.jobs.save_product)."""
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.save_product",
        product_id,
        workspace=ws,
        meta={"product": number},
        job_timeout=60 * 60,
        on_failure=Callback("worker.jobs.on_save_failure"),
    )


if __name__ == "__main__":  # `python -m api.queue rooms`, run by the API container as it starts (Dockerfile)
    if sys.argv[1:] != ["rooms"]:
        sys.exit("usage: python -m api.queue rooms")
    from api.workspaces import every_id

    for workspace in every_id():
        enqueue_rooms(workspace)
