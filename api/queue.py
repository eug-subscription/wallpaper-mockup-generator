"""Background jobs on RQ (HANDOVER §4.6). Two queues: `default` for short jobs (Drive sync; a product's picks,
renders and Save) and `prepare` for mockup preparation (minutes each), so a long library run never holds up a render.
Jobs are named by import path, so the API needn't load the engine to queue them."""

from functools import lru_cache

from redis import Redis
from rq import Callback, Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job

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


def enqueue_prepare(mockup_ids: list[int]) -> list[int]:
    """Queue preparation; skips mockups that already have a job waiting or running. Returns the ids queued."""
    q = Queue("prepare", connection=redis())
    queued = []
    for mid in mockup_ids:
        if job_status(prepare_job_id(mid)) in LIVE:
            continue
        q.enqueue(
            "worker.jobs.prepare",
            mid,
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


def enqueue_sync() -> str:
    job = Queue("default", connection=redis()).enqueue("worker.jobs.sync_drive", job_timeout=15 * 60)
    return job.id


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
        "worker.jobs.try_room", render_id, mockup_id, job_id=job_id, job_timeout=10 * 60, result_ttl=60
    )


def enqueue_save(product_id: int) -> None:
    """Export the approved renders and upload them to Drive (worker.jobs.save_product)."""
    Queue("default", connection=redis()).enqueue(
        "worker.jobs.save_product", product_id, job_timeout=60 * 60, on_failure=Callback("worker.jobs.on_save_failure")
    )
