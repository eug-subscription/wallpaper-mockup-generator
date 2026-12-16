"""Background jobs on RQ (HANDOVER §4.6). Two queues: `default` for short jobs (Drive sync; a product's picks,
renders and Save) and `prepare` for mockup preparation (minutes each), so a long library run never holds up a render.
Jobs are named by import path, so the API needn't load the engine to queue them."""

import time
from datetime import datetime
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


def enqueue_prepare(mockup_ids: list[int], new_plate: bool = False) -> list[int]:
    """Queue preparation; skips mockups that already have a job waiting or running. Returns the ids queued.
    `new_plate`: not from the recorded plate, but from a new one (worker.jobs.prepare)."""
    q = Queue("prepare", connection=redis())
    options = {"new_plate": True} if new_plate else {}
    queued = []
    for mid in mockup_ids:
        if job_status(prepare_job_id(mid)) in LIVE:
            continue
        # RQ keeps the last run's retry count under a reused job id (rq 3.0.1), which would use up this one's retries
        redis().hdel(Job.key_for(prepare_job_id(mid)), "number_of_retries")
        q.enqueue(
            "worker.jobs.prepare",
            mid,
            **options,
            job_id=prepare_job_id(mid),
            job_timeout=PREPARE_TIMEOUT,
            result_ttl=24 * 3600,
            failure_ttl=7 * 24 * 3600,
            on_failure=Callback("worker.jobs.on_prepare_failure"),
        )
        queued.append(mid)
    return queued


def enqueue_thumbnails() -> bool:
    """One job makes every missing grid thumbnail (worker.jobs.thumbnails); skipped while one is waiting or running."""
    if job_status("thumbnails") in LIVE:
        return False
    Queue("default", connection=redis()).enqueue("worker.jobs.thumbnails", job_id="thumbnails", job_timeout=3 * 3600)
    return True


def sync_drive(wait: float) -> tuple[str, dict | None]:
    """Queue a Drive sync and wait up to `wait` seconds for it: ("done", its counts from worker.jobs.sync_drive),
    ("failed", None), or ("waiting", None) while it's still behind other jobs. Polled, not a blocking read: redis-py
    gives up on a read after 5 s, and a sync can take longer."""
    job = Queue("default", connection=redis()).enqueue("worker.jobs.sync_drive", job_timeout=15 * 60)
    deadline = time.monotonic() + wait
    while (result := job.latest_result()) is None and time.monotonic() < deadline:
        time.sleep(0.5)
    if result is None:
        return "waiting", None
    return ("done", result.return_value) if result.type == Result.Type.SUCCESSFUL else ("failed", None)


def enqueue_select(product_id: int) -> None:
    """Describe the design, pick the 10 and queue their renders (worker.jobs.select_product)."""
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.select_product",
        product_id,
        job_timeout=15 * 60,
        on_failure=Callback("worker.jobs.on_select_failure"),
    )


def enqueue_render(render_id: int, version: int, full: bool = False) -> None:
    """A slot's 1600 px preview (or, with `full`, its full-size view) for the review grid."""
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.render_slot",
        render_id,
        version,
        full,
        job_timeout=10 * 60,
        on_failure=Callback("worker.jobs.on_render_failure"),
    )


def enqueue_try(render_id: int, mockup_id: int) -> None:
    """A candidate room's preview in a slot's Swap (worker.jobs.try_room); skipped while one is waiting or running."""
    job_id = f"try-{render_id}-{mockup_id}"
    if job_status(job_id) in LIVE:
        return
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.try_room",
        render_id,
        mockup_id,
        job_id=job_id,
        job_timeout=10 * 60,
        result_ttl=60,
        on_failure=Callback("worker.jobs.on_try_failure"),  # so Swap stops waiting for it
    )


def enqueue_save(product_id: int) -> None:
    """Export the approved renders and upload them to Drive (worker.jobs.save_product)."""
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.save_product", product_id, job_timeout=60 * 60, on_failure=Callback("worker.jobs.on_save_failure")
    )
