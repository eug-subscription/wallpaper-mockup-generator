"""Errors under the bell (api/alerts.py): counting repeats, failed jobs from RQ's registries, stuck products, low
disk, the API's own 500s, and the endpoints the web app reads. On SQLite; RQ is stood in for."""

import traceback
import zlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import cv2
import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from rq.registry import FailedJobRegistry
from rq.results import Result
from rq.timeouts import JobTimeoutException
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from api import about, admin, alerts, choose, products
from api import db as dbmod
from api.drive_write import DriveWriteError
from api.main import app
from api.models import Alert, Product, Render
from engine.ai import AIError, AIUnavailable
from engine.ai.base import UNAVAILABLE
from engine.prep.segment import SegmentError
from tests.database import OPEN, OWNER
from tests.test_library import TOKEN, env  # noqa: F401 - env is a fixture

HEADERS = {"Authorization": f"Bearer {TOKEN}", "X-User-Email": OWNER} | OPEN
pytestmark = pytest.mark.usefixtures("env")  # SQLite and DATA_DIR in tmp_path, for every test


def product(db, status="review", sku="TESY-1", updated_at=None) -> Product:
    p = Product(
        workspace_id=1, sku=sku, name="Leaves", kind="mural", design_file="designs/1/d.jpg", design_w=10, design_h=10
    )
    p.status = status
    db.add(p)
    db.flush()
    if updated_at is not None:
        p.updated_at = updated_at
        db.flush()
    return p


def test_repeats_count_up_while_unread():
    with dbmod.session(1) as db:
        a = alerts.record(db, 1, "api", "api:GET /x:KeyError", "Server error", "KeyError: 'a'")
        b = alerts.record(db, 1, "api", "api:GET /x:KeyError", "Server error", "KeyError: 'b'")
        assert a.id == b.id and b.count == 2 and b.message == "KeyError: 'b'"
        alerts.mark_seen(db, [b.id])
        c = alerts.record(db, 1, "api", "api:GET /x:KeyError", "Server error", "KeyError: 'c'")
        assert c.id != a.id and c.count == 1  # once read, the next one is news again
        # an hour after the last one, also a new row
        c.last_at = datetime.now(UTC) - timedelta(hours=2)
        db.flush()
        assert alerts.record(db, 1, "api", "api:GET /x:KeyError", "Server error").id != c.id


def test_once_records_a_key_a_single_time():
    with dbmod.session(1) as db:
        a = alerts.record(db, 1, "disk", "disk:2026-12-10", "Low", once=True)
        assert a is not None
        alerts.mark_seen(db, [a.id])
        assert alerts.record(db, 1, "disk", "disk:2026-12-10", "Low", once=True) is None


def test_job_titles_name_what_failed():
    with dbmod.session(1) as db:
        p = product(db)
        r = Render(product_id=p.id, slot=1, need="wide", label="Living room, wide", status="failed")
        db.add(r)
        db.flush()
        assert alerts.describe_job(db, "worker.jobs.prepare", (12,)) == ("Preparing mockup #12 failed", "/library/12")
        assert alerts.describe_job(db, "worker.jobs.select_product", (p.id,)) == (
            "Picking the rooms failed for TESY-1",
            f"/products/{p.id}",
        )
        assert alerts.describe_job(db, "worker.jobs.save_product", (p.id,))[0] == "Saving to Drive failed for TESY-1"
        assert alerts.describe_job(db, "worker.jobs.render_slot", (r.id, 1, False)) == (
            "A render failed on TESY-1",
            f"/products/{p.id}",
        )
        assert alerts.describe_job(db, "worker.jobs.sync_drive", ())[1] == "/library"
        assert alerts.describe_job(db, "worker.jobs.describe_rooms", ())[1] == "/library"
        assert alerts.describe_job(db, "worker.jobs.clean_up", ())[1] == "/products"
        assert alerts.describe_job(db, "worker.jobs.select_product", (999,)) == (
            "Picking the rooms failed for a product",
            None,
        )
        assert alerts.describe_job(db, "worker.jobs.mystery", ()) == ("A background job failed (mystery)", None)


def fake_rq(monkeypatch, jobs_by_queue: dict[str, list]):
    """FailedJobRegistry and Job.fetch_many over in-memory jobs."""
    every = {j.id: j for js in jobs_by_queue.values() for j in js}
    monkeypatch.setattr(
        alerts,
        "FailedJobRegistry",
        lambda name, connection: SimpleNamespace(get_job_ids=lambda: [j.id for j in jobs_by_queue.get(name, [])]),
    )
    monkeypatch.setattr(alerts.Job, "fetch_many", lambda ids, connection: [every.get(i) for i in ids])


def job(id_, func, args, exc, ended_ago=timedelta(minutes=1), type_=Result.Type.FAILED, workspace=1, meta=None):
    """A failed job, Funky's unless it's another's, or one of those that are no workspace's own."""
    servers = func.rsplit(".", 1)[-1] in alerts.SERVER_JOBS
    result = SimpleNamespace(exc_string=exc, type=type_) if exc is not None else None
    return SimpleNamespace(
        id=id_,
        func_name=func,
        args=args,
        kwargs={} if servers else {"workspace": workspace},
        meta=meta or {},
        ended_at=datetime.now(UTC) - ended_ago,
        latest_result=lambda: result,
    )


TRACE = 'Traceback (most recent call last):\n  File "x.py", line 1\nhttpx.ReadTimeout: timed out\n'


def test_failed_jobs_become_alerts_once(tmp_path, monkeypatch):
    fake_rq(
        monkeypatch,
        {
            "prepare": [job("prepare-7", "worker.jobs.prepare", (7,), TRACE)],
            "default": [
                job("a1", "worker.jobs.sync_drive", (), None),  # killed: no result to read
                job("old", "worker.jobs.sync_drive", (), TRACE, ended_ago=timedelta(days=3)),
            ],
        },
    )
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (2, [])  # both ran their failure callbacks, if any
        assert alerts.failed_jobs(db, None) == (0, [])  # the next minute: nothing new
        rows = {a.key: a for a in db.scalars(select(Alert))}
    prepare, sync = "job:prepare(7):httpx.ReadTimeout: timed out", "job:sync_drive():Stopped"
    assert set(rows) == {prepare, sync}  # three days old isn't news
    assert rows[prepare].message == "httpx.ReadTimeout: timed out"
    assert rows[prepare].detail == TRACE and rows[prepare].link == "/library/7"
    assert rows[sync].message == "Stopped"


def test_failures_on_the_ai_queue_are_told(monkeypatch):
    with dbmod.session(1) as db:
        pid = product(db).id
    failed = [
        job("t", "worker.jobs.write_text", (pid,), TRACE),
        job("s", "worker.jobs.describe_squares", (pid,), TRACE),
    ]
    fake_rq(monkeypatch, {"ai": failed})
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (2, [])
        told = {a.title: a.link for a in db.scalars(select(Alert))}
    assert told == {
        "Writing the Shopify text failed for TESY-1": f"/products/{pid}",
        "Describing the photos for Shopify failed for TESY-1": f"/products/{pid}",
    }


def test_a_job_that_fails_again_is_told_again(monkeypatch):
    # prepare's job id is fixed (prepare-<id>), so a second failure of the same mockup used to look told already: not
    # shown for 90 days, and, if its process was killed, never put right
    first = job("prepare-7", "worker.jobs.prepare", (7,), TRACE, ended_ago=timedelta(minutes=30))
    fake_rq(monkeypatch, {"prepare": [first]})
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (1, [])
    again = job("prepare-7", "worker.jobs.prepare", (7,), KILLED, ended_ago=timedelta(minutes=1))
    fake_rq(monkeypatch, {"prepare": [again]})
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (1, [("prepare", (7,), 1)])
        assert alerts.failed_jobs(db, None) == (0, [])  # told once


def test_a_failure_from_before_workspaces_is_not_told_twice(monkeypatch):
    # it has no workspace, and was told as Funky's: read again within its 24 hours, it isn't the platform admin's news
    old = job("prepare-7", "worker.jobs.prepare", (7,), KILLED)
    fake_rq(monkeypatch, {"prepare": [old]})
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (1, [("prepare", (7,), 1)])
        old.kwargs = {}
        assert alerts.failed_jobs(db, None) == (0, [])


@pytest.mark.parametrize("since", [Result.Type.SUCCESSFUL, Result.Type.RETRIED])
def test_a_job_that_failed_before_but_not_this_time_is_not_told(monkeypatch, since):
    # RQ keeps prepare-7 among the failed after a later run succeeds or waits for a retry: that isn't a new failure
    fake_rq(monkeypatch, {"prepare": [job("prepare-7", "worker.jobs.prepare", (7,), "", type_=since)]})
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (0, [])


def failing(error: Exception | Callable) -> str:
    """A job's error as RQ keeps it (rq.job_lifecycle): raised for real, so its words and lines are the real ones."""
    try:
        if isinstance(error, Exception):
            raise error
        error()
    except Exception as e:  # noqa: BLE001 - whatever it raises
        return "".join(traceback.format_exception(type(e), e, e.__traceback__))
    raise AssertionError("it didn't fail")


def all_models_down():
    try:
        raise AIError("chat failed on every model: gemini-a: kie: code 500")
    except AIError as e:
        raise AIUnavailable(UNAVAILABLE) from e


def test_the_ai_service_being_down_is_told_in_plain_words(monkeypatch):
    trace = failing(all_models_down)
    fake_rq(monkeypatch, {"prepare": [job("prepare-7", "worker.jobs.prepare", (7,), trace)]})
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (1, [])
        a = db.scalars(select(Alert)).one()
        assert a.message == "The AI service is temporarily unavailable" and "code 500" in a.detail


LINK = "(Background on this error at: https://sqlalche.me/e/21/e3q8)"


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (
            "OperationalError: (psycopg.OperationalError) consuming input failed: server closed the connection "
            "unexpectedly\n\tThis probably means the server terminated abnormally\n[SQL: SELECT 1]",
            "The database connection dropped",
        ),
        (
            "OperationalError: (psycopg.errors.AdminShutdown) terminating connection due to administrator command",
            "The database connection dropped",
        ),
        (
            'OperationalError: (psycopg.OperationalError) connection failed: connection to server at "db", port 1 '
            "failed: Connection refused\n\tIs the server running on that host?",
            "Couldn't connect to the database",
        ),
        (
            "IntegrityError: (psycopg.errors.UniqueViolation) duplicate key value\n[SQL: INSERT]",
            "IntegrityError: (psycopg.errors.UniqueViolation) duplicate key value",
        ),
    ],
)
def test_a_database_error_is_named_not_linked(monkeypatch, error, message):
    # SQLAlchemy ends its errors with a link to its docs, which was all the bell said (27 Dec 2026)
    trace = f"Traceback (most recent call last):\nsqlalchemy.exc.{error}\n{LINK}\n"
    fake_rq(monkeypatch, {"default": [job("w1", "worker.jobs.watch", (), trace)]})
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (1, [])
        a = db.scalars(select(Alert)).one()
        assert a.message == message and a.detail == trace
        assert a.key == f"job:watch():{LINK}"  # as before, so one told already isn't told again on deploy


def dropping(monkeypatch, times: int) -> list[int]:
    """The database connection drops in watch's stuck-products check the first `times` times. Returns the waits."""
    from worker import jobs

    waits, real, left = [], alerts.stuck_products, [times]

    def stuck_products(db):
        if left[0]:
            left[0] -= 1
            raise OperationalError("SELECT 1", {}, Exception("server closed the connection unexpectedly"))
        return real(db)

    monkeypatch.setattr(alerts, "stuck_products", stuck_products)
    monkeypatch.setattr(alerts.shutil, "disk_usage", lambda p: SimpleNamespace(free=50 * 1024**3))
    monkeypatch.setattr(jobs.time, "sleep", waits.append)
    return waits


def test_watch_looks_again_after_a_dropped_connection(monkeypatch):
    # what the dropped look had found is undone with it, so the next one tells it, once, and puts it right
    from worker import jobs

    with dbmod.session(1) as db:
        pid = product(db, "saving", "SAVE-1").id
    fake_rq(monkeypatch, {"default": [job("k1", "worker.jobs.save_product", (pid,), KILLED)]})
    waits = dropping(monkeypatch, 1)
    assert jobs.watch()["uncalled"] == [("save_product", (pid,), 1)]
    assert waits == jobs.WATCH_WAITS[:1]
    with dbmod.session(1) as db:
        assert db.scalars(select(Alert)).one().count == 1
        assert db.get(Product, pid).status == "review"


def test_watch_fails_when_the_database_stays_down(monkeypatch):
    from worker import jobs

    fake_rq(monkeypatch, {})
    waits = dropping(monkeypatch, 99)
    with pytest.raises(OperationalError):
        jobs.watch()
    assert waits == jobs.WATCH_WAITS


def test_a_recurring_failure_counts_up_on_one_row(monkeypatch):
    # the scheduled sync gets a new job id each run, so a broken Drive key added a row every 15 minutes (96 a day)
    runs = [
        job(f"s{i}", "worker.jobs.sync_drive", (), TRACE, ended_ago=timedelta(minutes=m))
        for i, m in enumerate((50, 35))
    ]
    fake_rq(monkeypatch, {"default": runs})
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (2, [])
    runs.append(job("s2", "worker.jobs.sync_drive", (), TRACE, ended_ago=timedelta(minutes=20)))
    fake_rq(monkeypatch, {"default": runs})
    with dbmod.every_workspace("watch") as db:
        assert alerts.failed_jobs(db, None) == (1, [])
        rows = list(db.scalars(select(Alert)))
    assert len(rows) == 1 and rows[0].count == 3 and rows[0].title == "The check of Drive for new mockups failed"


def test_failures_told_before_the_new_keys_arent_told_again(monkeypatch):
    # alerts were keyed by job id until 11 Dec 2026: a failure told then isn't told (or put right) again on deploy
    fake_rq(monkeypatch, {"default": [job("k1", "worker.jobs.save_product", (3,), KILLED)]})
    with dbmod.every_workspace("watch") as db:
        alerts.record(db, 1, "job", "job:k1", "Saving to Drive failed for a product", "Work-horse terminated")
        assert alerts.failed_jobs(db, None) == (0, [])


def test_stuck_products_are_told_once():
    long_ago = datetime.now(UTC) - timedelta(minutes=45)
    with dbmod.every_workspace("watch") as db:
        stuck = product(db, "rendering", "STUCK-1", long_ago)
        product(db, "rendering", "FRESH-1")  # just started
        product(db, "review", "DONE-1", long_ago)  # not busy
        assert alerts.stuck_products(db) == 1
        assert alerts.stuck_products(db) == 0
        a = db.scalar(select(Alert))
    assert a.title == "STUCK-1 has been rendering for over 30 minutes" and a.link == f"/products/{stuck.id}"


def test_low_disk_once_a_day(tmp_path, monkeypatch):
    monkeypatch.setattr(alerts.shutil, "disk_usage", lambda p: SimpleNamespace(free=2 * 1024**3))
    with dbmod.every_workspace("watch") as db:
        assert alerts.disk(db, tmp_path) is True
        assert alerts.disk(db, tmp_path) is False
        assert db.scalar(select(Alert)).title == "Disk space is low: 2.0 GB free"
    monkeypatch.setattr(alerts.shutil, "disk_usage", lambda p: SimpleNamespace(free=50 * 1024**3))
    with dbmod.every_workspace("watch") as db:
        assert alerts.disk(db, tmp_path) is False


def test_watch_prunes_old_alerts(tmp_path, monkeypatch):
    fake_rq(monkeypatch, {})
    monkeypatch.setattr(alerts.shutil, "disk_usage", lambda p: SimpleNamespace(free=50 * 1024**3))
    with dbmod.every_workspace("watch") as db:
        old = alerts.record(db, 1, "api", "api:old", "Old")
        old.last_at = datetime.now(UTC) - timedelta(days=100)
        alerts.record(db, 1, "api", "api:new", "New")
        db.flush()
        assert alerts.watch(db, None, tmp_path) == {
            "jobs": 0,
            "uncalled": [],
            "stuck": 0,
            "disk_low": False,
            "pruned": 1,
        }
        assert [a.key for a in db.scalars(select(Alert))] == ["api:new"]


KILLED = "Work-horse terminated unexpectedly; waitpid returned 9 (signal 9); "


def test_killed_jobs_are_put_right(monkeypatch):
    # RQ runs no failure callback when a job's process is killed (out of memory), which left products saving or
    # picking and slots rendering for good. watch runs the callback, once; a job that raised had its own run already.
    from worker import jobs

    monkeypatch.setattr(alerts.shutil, "disk_usage", lambda p: SimpleNamespace(free=50 * 1024**3))
    with dbmod.session(1) as db:
        saving, picking = product(db, "saving", "SAVE-1"), product(db, "selecting", "PICK-1")
        again = product(db, "saving", "SAVE-2")  # its first Save raised (callback run); this is the next one, running
        rendering = product(db, "rendering", "REND-1")
        r = Render(product_id=rendering.id, slot=1, need="wide", label="Living room", status="rendering", version=2)
        db.add(r)
        db.flush()
        ids = {"saving": saving.id, "picking": picking.id, "again": again.id, "rendering": rendering.id, "r": r.id}
    fake_rq(
        monkeypatch,
        {
            "default": [
                job("k1", "worker.jobs.save_product", (ids["saving"],), KILLED),
                job("k2", "worker.jobs.select_product", (ids["picking"],), KILLED),
                job("k3", "worker.jobs.render_slot", (ids["r"], 2, False), KILLED),
                job("e1", "worker.jobs.save_product", (ids["again"],), TRACE),
            ]
        },
    )
    result = jobs.watch()
    assert result["jobs"] == 4 and [name for name, *_ in result["uncalled"]] == [
        "save_product",
        "select_product",
        "render_slot",
    ]
    with dbmod.session(1) as db:
        saved = db.get(Product, ids["saving"])
        assert saved.status == "review" and saved.error.startswith("Save failed: Stopped: the job's process was killed")
        assert db.get(Product, ids["picking"]).status == "failed"
        assert db.get(Render, ids["r"]).status == "failed"
        assert db.get(Product, ids["rendering"]).status == "review"  # no slot busy now
        assert db.get(Product, ids["again"]).status == "saving"  # left alone
        db.get(Product, ids["saving"]).status = "saving"  # Saved again
    assert jobs.watch()["uncalled"] == []  # once only
    with dbmod.session(1) as db:
        assert db.get(Product, ids["saving"]).status == "saving"


def test_a_killed_job_that_cant_be_put_right_leaves_the_rest(monkeypatch):
    # watch tells each killed job once, so a callback that raised (a database error, say) used to drop every job after
    # it for good: their products stayed busy
    from worker import jobs

    def broken(*args):
        raise RuntimeError("the database went away")

    monkeypatch.setattr(alerts.shutil, "disk_usage", lambda p: SimpleNamespace(free=50 * 1024**3))
    monkeypatch.setitem(jobs.ON_FAILURE, "save_product", broken)
    with dbmod.session(1) as db:
        saving, picking = product(db, "saving", "SAVE-1").id, product(db, "selecting", "PICK-1").id
    fake_rq(
        monkeypatch,
        {
            "default": [
                job("k1", "worker.jobs.save_product", (saving,), KILLED),
                job("k2", "worker.jobs.select_product", (picking,), KILLED),
            ]
        },
    )
    assert len(jobs.watch()["uncalled"]) == 2
    with dbmod.session(1) as db:
        assert db.get(Product, picking).status == "failed"


@pytest.fixture
def client():
    return TestClient(app, headers=HEADERS, raise_server_exceptions=False)


def broken(monkeypatch, *routes: str) -> None:
    """These GET routes' own functions raise."""

    def fails(*a, **kw):
        raise RuntimeError("disk on fire")

    for module, name in ((about, "about"), (choose, "gaps")):
        if name in routes:
            monkeypatch.setattr(module, name, fails)


def test_endpoints_list_count_and_mark_read(client, monkeypatch):
    assert client.get("/alerts").json() == {"unread": 0, "alerts": []}
    broken(monkeypatch, "about")
    client.get("/about"), client.get("/about")
    listed = client.get("/alerts").json()
    assert listed["unread"] == 1 and listed["alerts"][0]["count"] == 2 and listed["alerts"][0]["kind"] == "api"
    assert client.get("/alerts?limit=0").json() == {"unread": 1, "alerts": []}
    admin.add_member("funkytag", OWNER, OWNER)  # a look counts only from one of the workspace's own
    assert client.post("/alerts/seen", json={"ids": [listed["alerts"][0]["id"]]}).json() == {"seen": 1}
    assert client.get("/alerts").json()["alerts"][0]["seen"] is True


def test_only_the_alerts_shown_are_marked_read(client, monkeypatch):
    # the panel shows the newest 50, but opening it marked every unread alert read, shown or not
    broken(monkeypatch, "about", "gaps")
    client.get("/about"), client.get("/library/gaps")
    older, newer = sorted(client.get("/alerts").json()["alerts"], key=lambda a: a["id"])
    admin.add_member("funkytag", OWNER, OWNER)
    assert client.post("/alerts/seen", json={"ids": [newer["id"]]}).json() == {"seen": 1}
    assert client.get("/alerts?limit=0").json()["unread"] == 1
    assert TestClient(app).get("/alerts").status_code == 401  # the internal token, as everywhere


def test_an_unhandled_api_error_shows_under_the_bell(client, monkeypatch):
    broken(monkeypatch, "about")
    res = client.get("/about")
    assert res.status_code == 500 and res.json() == {"detail": "Internal Server Error"}
    client.get("/about")
    (a,) = client.get("/alerts").json()["alerts"]
    assert (a["title"], a["message"], a["count"]) == ("Something went wrong in the app", alerts.UNSURE, 2)
    assert "detail" not in a
    (full,) = client.get("/admin/errors").json()["errors"]  # as it was raised
    assert full["title"] == "Server error on GET /about" and full["message"] == "RuntimeError: disk on fire"
    assert full["count"] == 2 and "Traceback" in full["detail"]


def test_an_api_error_links_to_what_it_was_about(client, monkeypatch):
    monkeypatch.setattr(products, "product_view", lambda *a: 1 / 0)
    with dbmod.session(1) as db:
        number = product(db).number
    assert client.get(f"/products/{number}").status_code == 500
    (a,) = client.get("/alerts").json()["alerts"]
    assert (a["title"], a["link"]) == ("Something went wrong with a product", f"/products/{number}")


def drive_answers(status: int) -> Callable:
    """Drive's answer to the listing of a folder, as api/drive.py raises it: httpx adds a line with a link to docs."""
    asked = httpx.Request("GET", "https://www.googleapis.com/drive/v3/files?q=x")
    return httpx.Response(status, request=asked).raise_for_status


CREDITS = "chat failed on every model: gemini-4: kie /chat: HTTP 200 code 402: no credits"
ANSWERED = "Google Drive answered with an error. Try again in a few minutes."


@pytest.mark.parametrize(
    ("job", "error", "said"),
    [
        ("prepare", httpx.ReadTimeout("timed out"), alerts.NO_ANSWER),
        ("prepare", httpx.ReadTimeout(""), alerts.NO_ANSWER),  # the name alone, with no message
        ("prepare", TimeoutError(), alerts.NO_ANSWER),
        ("prepare", MemoryError(), alerts.UNSURE),
        ("prepare", LookupError(), alerts.UNSURE),  # its own words are for people, but it has none
        ("prepare", lambda: np.zeros((10**9, 10**6)), alerts.UNSURE),  # numpy's _ArrayMemoryError
        ("render_slot", lambda: cv2.resize(np.zeros((0, 0, 3), np.uint8), (5, 5)), alerts.UNSURE),  # cv2.error
        ("prepare", lambda: zlib.decompress(b"no"), alerts.UNSURE),  # zlib.error
        ("prepare", ValueError("cannot reshape array of size 3\ninto shape (2, 2)"), alerts.UNSURE),
        ("prepare", all_models_down, UNAVAILABLE),
        ("prepare", AIUnavailable("kie /jobs: HTTP 500 code 500: busy (after 3 attempts)"), UNAVAILABLE),
        ("prepare", AIError(CREDITS), alerts.AI_FAILED),  # says how the shared account is
        ("prepare", AIError(f"{CREDITS}\nask for more"), alerts.AI_FAILED),
        ("prepare", SegmentError("fal sam-3: HTTP 403"), alerts.AI_FAILED),
        ("prepare", LookupError("the mockup has left the library"), "the mockup has left the library"),
        ("render_slot", JobTimeoutException("Task exceeded maximum timeout value"), alerts.TOO_LONG),
        ("save_product", DriveWriteError("Drive answered 403"), "Drive answered 403"),
        ("sync_drive", drive_answers(404), alerts.NOT_SHARED),
        ("sync_drive", drive_answers(403), alerts.NOT_SHARED),
        ("sync_drive", drive_answers(500), ANSWERED),
        ("prepare", drive_answers(404), ANSWERED),
        (
            "sync_drive",
            OperationalError("SELECT 1", {}, Exception("server closed the connection\n\tThis probably means")),
            alerts.DB_LOST,
        ),
        # RQ's own notes, which are no traceback
        ("prepare", "Work-horse terminated unexpectedly; waitpid returned 9", alerts.STOPPED),
        (
            "prepare",
            f"Moved to {FailedJobRegistry.__name__}, due to AbandonedJobError, at 2026-12-28 10:00:00",
            alerts.STOPPED,
        ),
        ("prepare", "", alerts.STOPPED),
        ("prepare", "For more information check: https://example.com/404", alerts.UNSURE),  # one told before 28 Dec
    ],
)
def test_the_bell_says_it_in_plain_words(job, error, said):
    exc = error if isinstance(error, str) else failing(error)
    with dbmod.session(1) as db:
        a = alerts.record(db, 1, "job", f"job:{job}(7):{exc}", "It failed", alerts.job_message(exc), exc)
        assert alerts.plain(a) == ("It failed", said)
        assert alerts.in_full(a)["message"] == alerts.job_message(exc)


def test_the_admin_sees_the_line_that_names_the_error():
    said = "httpx.HTTPStatusError: Client error '404 Not Found' for url 'https://www.googleapis.com/drive/v3/files?q=x'"
    assert alerts.job_message(failing(drive_answers(404))) == said
    assert alerts.job_message(failing(ValueError("one\ntwo"))) == "ValueError: one"
    assert alerts.job_message(failing(TimeoutError())) == "TimeoutError"
