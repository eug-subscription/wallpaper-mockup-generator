"""Background jobs on RQ (HANDOVER §4.6): Drive sync and mockup preparation.

Started with: rq worker-pool -n $WORKERS default prepare   (sync every 15 min: rq cron worker/cron.py)
"""

import logging

from sqlalchemy import update

from api.db import session
from api.drive import DriveReader, load_service_account
from api.library import get_setting, prepare_one, reap_stale, sync_listing
from api.models import Mockup
from api.queue import enqueue_prepare, job_status, prepare_job_id
from api.settings import get_settings
from api.storage import cache_dir
from engine.ai import make_provider
from engine.prep.segment import FalSam3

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
    """List "Mockups for Banana", record new, changed and removed files, and queue what needs preparing."""
    s = get_settings()
    drive = DriveReader(load_service_account(s))
    files = drive.list_files(s.mockups_folder_id)
    with session() as db:
        reaped = reap_stale(db, lambda mid: job_status(prepare_job_id(mid)))
        result = sync_listing(db, files, bool(get_setting(db, "auto_prepare")))
    queued = enqueue_prepare(result.to_prepare)
    mark_preparing(queued)
    counts = result.counts() | {"queued": len(queued), "reaped": reaped}
    log.info("drive sync: %s", counts)
    return counts


def prepare(mockup_id: int) -> str:
    s = get_settings()
    drive = DriveReader(load_service_account(s))
    sam = FalSam3(s.fal_key.get_secret_value(), cache_dir=cache_dir(s.data_dir, "sam3"))
    ai = make_provider(
        s.ai_provider,
        kie_api_key=s.kie_api_key.get_secret_value(),
        vision_model=s.ai_vision_model,
        image_model=s.ai_image_model,
        cache_dir=cache_dir(s.data_dir, "ai"),
    )
    return prepare_one(mockup_id, drive=drive, sam=sam, ai=ai, data_dir=s.data_dir)


def on_prepare_failure(job, connection, exc_type, exc_value, tb) -> None:
    """RQ failure callback, also run when the worker is killed (out of memory) or the job times out."""
    mockup_id = job.args[0]
    with session() as db:
        m = db.get(Mockup, mockup_id)
        if m is not None and m.state == "preparing":
            m.state = "failed"
            m.error = f"{exc_type.__name__ if exc_type else 'Stopped'}: {exc_value}"[:2000]
