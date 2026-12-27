"""Errors shown under the bell in the top bar (HANDOVER §2.2; owner, 10 Dec 2026: in the app, not by email).

Recorded from failed background jobs (RQ's failed-job registries, read every minute by worker.jobs.watch, which also
sees a job whose worker was killed for memory or ran past its timeout, and then runs the failure callback RQ didn't,
so its product, slot or mockup isn't left busy), the API's own unhandled errors, the web app's
server errors (POST /alerts), products stuck in a busy state, and low disk space. The same error again within an hour,
while unread, counts up on its row instead of adding one: for a job, the same job with the same arguments failing
the same way (11 Dec 2026).

Each is its workspace's: the one whose job, request or product it was. The same error in two workspaces is two alerts.
Those no workspace caused (low disk, the web app's own errors, the jobs that run for all of them) have none, and only a
platform admin sees them, under the bell until /admin has a place for them (WORKSPACES_PLAN.md, step 3); so too the
traceback, which can name internal ids.
"""

import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from redis import Redis
from rq.job import Job
from rq.registry import FailedJobRegistry
from rq.results import Result
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from api.db import every_workspace
from api.models import FUNKY, Alert, Mockup, Product, Render, now
from api.settings import get_settings
from api.storage import without_folders

REPEAT_WINDOW = timedelta(hours=1)
STUCK_AFTER = timedelta(minutes=30)
JOBS_SINCE = timedelta(hours=24)  # a failure already in the registry for longer isn't news
KEEP = timedelta(days=90)
DISK_LOW_BYTES = 5 * 1024**3
QUEUES = ("default", "prepare", "ai")
# the jobs that are no workspace's own: what they do when they fail
SERVER_JOBS = {
    "watch": "The check for errors failed",
    "sync_all": "Starting the check of Drive for new mockups failed",
    "clean_up_all": "Starting the daily clean-up of old products failed",
}
BUSY = {"selecting": "picking rooms", "rendering": "rendering", "saving": "saving to Drive"}
# RQ's own notes on a failed job for which it ran no failure callback (rq 3.0.1): its process was killed (out of
# memory, or stuck past its timeout), or it never started. worker.jobs.watch runs the callback then.
NO_CALLBACK = ("Work-horse terminated unexpectedly", "Job was stuck in intermediate queue")
# how psycopg words a connection lost while in use, and one it couldn't make
DB_DROPPED = ("server closed the connection", "terminating connection", "connection is lost", "SSL SYSCALL error")
DB_NO_CONNECTION = ("connection failed", "failed to resolve host", "connection timeout expired")


def record(
    db: Session,
    ws: int | None,
    kind: str,
    key: str,
    title: str,
    message: str = "",
    detail: str = "",
    link: str | None = None,
    once: bool = False,
    at: datetime | None = None,
) -> Alert | None:
    """Add an alert of the workspace (None: the platform admin's), or count up the same unread one of its from the last
    hour. With `once`, nothing if the key was ever
    recorded (a state that holds, like a stuck product, is told once). `at`: when it happened, if not now (a job's
    failure, which watch reads up to a minute later)."""
    key = key[:200]
    t = at or now()
    same = Alert.workspace_id == ws, Alert.key == key
    if once and db.scalar(select(Alert.id).where(*same).limit(1)) is not None:
        return None
    a = db.scalar(
        select(Alert)
        .where(*same, Alert.seen_at.is_(None), Alert.last_at >= t - REPEAT_WINDOW)
        .order_by(Alert.id.desc())
        .limit(1)
    )
    if a is not None:
        a.count += 1
        a.last_at = t
        a.message, a.detail = message[:1000], detail[-8000:]
        return a
    a = Alert(
        workspace_id=ws,
        kind=kind,
        key=key,
        title=title[:300],
        message=message[:1000],
        detail=detail[-8000:],  # the end of a traceback says the most
        link=link,
        first_at=t,
        last_at=t,
    )
    db.add(a)
    db.flush()
    return a


def _utc(t: datetime) -> datetime:
    """The database gives back times without a zone; they're UTC."""
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)


def last_line(text: str) -> str:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def job_message(exc: str) -> str:
    """What the bell says went wrong: the error's last line, in plain words where it has them. SQLAlchemy ends every
    database error with a link to its docs, so there it's the line that names the error (27 Dec 2026)."""
    line = last_line(exc)
    if line.startswith("(Background on this error at:"):
        named = [s.strip() for s in exc.splitlines() if s.startswith("sqlalchemy.exc.")]
        line = named[-1].removeprefix("sqlalchemy.exc.") if named else line
        if line.startswith("OperationalError:"):
            if any(words in line for words in DB_NO_CONNECTION):
                return "Couldn't connect to the database"
            if any(words in line for words in DB_DROPPED):
                return "The database connection dropped"
    return line.removeprefix("engine.ai.base.AIUnavailable: ") or "Stopped"  # already plain words


def _product(db: Session, product_id: int | None, number: int | None = None) -> tuple[str, str | None]:
    """A product's name and page. `number`: what its job says it is, for one that's gone."""
    p = db.get(Product, product_id) if product_id is not None else None
    if p is None:
        return f"product #{number}" if number else "a product", None
    return p.sku or f"product #{p.number}", f"/products/{p.number}"


def describe_job(db: Session, func_name: str, args: tuple, meta: dict | None = None) -> tuple[str, str | None]:
    """A failed job's title and the page it's about, by the shop's own numbers: `meta` has them (api/queue.py), so a
    mockup deleted since is still named. A job queued before workspaces has none, and its mockup's id is its number."""
    name = func_name.rsplit(".", 1)[-1]
    if name == "prepare" and args:
        m = db.get(Mockup, args[0])
        number = (meta or {}).get("mockup") or (m.number if m is not None else args[0])
        return f"Preparing mockup #{number} failed", f"/library/{number}"
    of_a_product = {
        "select_product": "Picking the rooms",
        "save_product": "Saving to Drive",
        "write_text": "Writing the Shopify text",  # Save writes it then
        "describe_squares": "Describing the photos for Shopify",
    }
    if name in of_a_product and args:
        label, link = _product(db, args[0], (meta or {}).get("product"))
        return f"{of_a_product[name]} failed for {label}", link
    if name in ("render_slot", "try_room") and args:
        r = db.get(Render, args[0])
        label, link = _product(db, r.product_id if r else None, (meta or {}).get("product"))
        what = "A render" if name == "render_slot" else "A Swap preview"
        return f"{what} failed on {label}", link
    if name == "sync_drive":
        return "The check of Drive for new mockups failed", "/library"
    if name == "thumbnails":
        return "Making the library's thumbnails failed", "/library"
    if name == "describe_rooms":
        return "Describing the rooms for Shopify failed", "/library"
    if name == "clean_up":
        return "The daily clean-up of old products failed", "/products"
    return SERVER_JOBS.get(name, f"A background job failed ({name})"), None


def workspace_of_job(name: str, kwargs: dict | None) -> int | None:
    """The workspace a job ran in (api/queue.py gives it): none for those that are no workspace's own."""
    return None if name in SERVER_JOBS else (kwargs or {}).get("workspace")


def job_key(name: str, args: tuple, exc: str) -> str:
    """What makes two failed jobs the same error (11 Dec 2026, codebase review J3): the job, its arguments and the
    error's last line. Not the job's id: some ids are fixed (`prepare-<id>`), so a second failure looked told already,
    and the scheduled jobs get a new id each run, so a sync failing every 15 minutes added a row each time."""
    return f"job:{name}({', '.join(map(repr, args))}):{last_line(exc) or 'Stopped'}"[:200]


def failed_jobs(db: Session, connection: Redis) -> tuple[int, list[tuple[str, tuple, int | None]]]:
    """An alert for each failure in the failed registries not told before, in its job's workspace. Returns how many
    were added, and those of them RQ ran no failure callback for, as (function name, arguments, workspace): each
    failure is told once, so it's put right once. A failure is told once an alert with its key was recorded at or after
    it ended; alerts are dated by when the job failed. Before 11 Dec 2026 the key was `job:<id>`, which is still read,
    so those aren't told twice."""
    since = now() - JOBS_SINCE
    failures = []
    for name in QUEUES:
        ids = FailedJobRegistry(name, connection=connection).get_job_ids()
        for job in Job.fetch_many(ids, connection=connection) if ids else []:
            if job is None or (job.ended_at is not None and _utc(job.ended_at) < since):
                continue
            result = job.latest_result()
            # RQ leaves a job's entry here when the same job id later succeeds or waits for a retry (rq 3.0.1)
            if result is not None and result.type in (Result.Type.SUCCESSFUL, Result.Type.RETRIED):
                continue
            ended = job.ended_at or (result.created_at if result is not None else None) or job.created_at
            if _utc(ended) < since:
                continue
            exc = (result.exc_string if result is not None else None) or ""
            func_name = job.func_name.rsplit(".", 1)[-1]
            ws = workspace_of_job(func_name, job.kwargs)
            failures.append((_utc(ended), job.id, func_name, tuple(job.args or ()), ws, job.meta, exc))
    keys = {k for _, jid, fn, args, _, _, exc in failures for k in (job_key(fn, args, exc), f"job:{jid}")}
    told = {}
    if keys:
        last = select(Alert.workspace_id, Alert.key, func.max(Alert.last_at)).where(Alert.key.in_(keys))
        told = {(ws, k): _utc(t) for ws, k, t in db.execute(last.group_by(Alert.workspace_id, Alert.key))}
    added, uncalled = 0, []
    for ended, jid, func_name, args, ws, meta, exc in sorted(failures, key=lambda f: f[0]):
        key = job_key(func_name, args, exc)
        # one from before workspaces (27 Dec 2026) has none, and was told as Funky's
        whose = (ws, FUNKY) if ws is None else (ws,)
        if any((w, k) in told and ended <= told[w, k] for w in whose for k in (key, f"job:{jid}")):
            continue
        title, link = describe_job(db, func_name, args, meta)
        record(db, ws, "job", key, title, job_message(exc), exc, link, at=ended)
        added += 1
        if exc.startswith(NO_CALLBACK):
            uncalled.append((func_name, args, ws))
    return added, uncalled


def stuck_products(db: Session) -> int:
    cutoff = now() - STUCK_AFTER
    stuck = db.scalars(select(Product).where(Product.status.in_(BUSY), Product.updated_at < cutoff))
    added = 0
    for p in stuck:
        label, link = _product(db, p.id)
        a = record(
            db,
            p.workspace_id,
            "stuck",
            f"stuck:{p.id}:{p.status}:{p.updated_at:%Y%m%d%H%M%S}",
            f"{label} has been {BUSY[p.status]} for over 30 minutes",
            "Its job may have stopped. Open it to check, or try again.",
            link=link,
            once=True,
        )
        added += a is not None
    return added


def disk(db: Session, data_dir: Path) -> bool:
    free = shutil.disk_usage(data_dir).free
    if free >= DISK_LOW_BYTES:
        return False
    gb = free / 1024**3
    a = record(
        db,
        None,
        "disk",
        f"disk:{now():%Y-%m-%d}",  # once a day
        f"Disk space is low: {gb:.1f} GB free",
        "Below 5 GB, preparing mockups and saving products can fail. Old renders can be cleared.",
        once=True,
    )
    return a is not None


def watch(db: Session, connection: Redis, data_dir: Path) -> dict:
    """worker.jobs.watch, every minute, across the workspaces: new failed jobs (and those RQ ran no failure callback
    for, which the worker then puts right), stuck products, low disk; alerts past 90 days go."""
    pruned = db.execute(delete(Alert).where(Alert.last_at < now() - KEEP)).rowcount
    added, uncalled = failed_jobs(db, connection)
    return {
        "jobs": added,
        "uncalled": uncalled,
        "stuck": stuck_products(db),
        "disk_low": disk(db, data_dir),
        "pruned": pruned,
    }


def row(a: Alert, detail: bool) -> dict[str, Any]:
    data_dir = get_settings().data_dir
    message = a.message if detail else a.message.split("\n")[0]  # a database error's next lines have ids in them
    return {
        # one of the platform admin's has no number of its own, so it goes by one that no workspace's can be
        "id": -a.id if a.workspace_id is None else a.number,
        "kind": a.kind,
        "title": without_folders(data_dir, a.title),
        "message": without_folders(data_dir, message),
        "detail": a.detail if detail else "",
        "link": a.link,
        "count": a.count,
        "first_at": a.first_at.isoformat(),
        "last_at": a.last_at.isoformat(),
        "seen": a.seen_at is not None,
    }


def _newest(db: Session, limit: int, *whose) -> tuple[int, list[Alert]]:
    unread = db.scalar(select(func.count()).select_from(Alert).where(*whose, Alert.seen_at.is_(None))) or 0
    newest = select(Alert).where(*whose).order_by(Alert.last_at.desc(), Alert.id.desc()).limit(limit)
    return unread, list(db.scalars(newest)) if limit else []


def listing(db: Session, limit: int = 50, admin: bool = False) -> dict[str, Any]:
    """The bell: the workspace's errors, newest first, and how many are unread. For a platform admin, with those no
    workspace caused, and the details."""
    unread, rows = _newest(db, limit)
    if admin:
        with every_workspace("admin") as server:
            more, theirs = _newest(server, limit, Alert.workspace_id.is_(None))
        unread += more
        rows = sorted(rows + theirs, key=lambda a: (_utc(a.last_at), a.id), reverse=True)[:limit]
    return {"unread": unread, "alerts": [row(a, admin) for a in rows]}


def mark_seen(db: Session, numbers: list[int], admin: bool = False, member: bool = True) -> int:
    """Mark read the alerts the bell's panel showed, by the numbers it has them by (it used to mark every unread one,
    shown or not). The workspace's own only when a `member` looked: a platform admin's look leaves them unread."""

    def mark(on: Session, *which) -> int:
        return on.execute(update(Alert).where(*which, Alert.seen_at.is_(None)).values(seen_at=now())).rowcount

    seen = 0
    if admin and (server_ids := [-n for n in numbers if n < 0]):
        with every_workspace("admin") as server:
            seen += mark(server, Alert.workspace_id.is_(None), Alert.id.in_(server_ids))
    if member and (own := [n for n in numbers if n > 0]):
        seen += mark(db, Alert.number.in_(own))
    return seen
