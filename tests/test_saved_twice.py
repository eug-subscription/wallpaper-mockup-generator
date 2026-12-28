"""Clear cache on /admin › Server (api/saved_twice.py): only photos a room has too go, whichever shop's; how the page
follows it (api/queue.py); and who may ask."""

import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from rq.results import Result

from api import queue, saved_twice, workspaces
from api.storage import cache_dir
from tests.database import OWNER
from tests.test_library import env  # noqa: F401 - a fixture
from tests.test_workspaces import (
    FUNKY,
    OTHER,
    built,  # noqa: F401 - a fixture
    client,
    room_of,
    two,  # noqa: F401 - a fixture
)
from worker import jobs

PHOTO, SECOND, SECRET, LONELY = (bytes([n]) * 4000 for n in range(1, 5))


def put(path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def saved(data_dir) -> dict:
    return {str(p.relative_to(data_dir)): p.read_bytes() for p in data_dir.rglob("*") if p.is_file()}


def test_only_what_a_room_has_too_goes(tmp_path):
    rooms, funkys, others = tmp_path / "mockups", cache_dir(tmp_path, FUNKY, "ai"), cache_dir(tmp_path, OTHER, "ai")
    put(rooms / "7" / "record" / "k.png", PHOTO)
    put(rooms / "8" / "record" / "k.png", SECOND)
    put(rooms / "7" / "record" / "k.fp.png", LONELY)  # a fingerprint is no copy of a photo
    put(rooms / "7" / "plate.png", LONELY)  # nor is what's made from it: only the record is prepared again from
    old = put(tmp_path / "cache" / "ai" / "a.png", PHOTO)
    funkys.mkdir(parents=True)
    os.link(old, funkys / "a.png")  # Funky's from before workspaces: one file, two names
    copied = put(funkys / "b.png", SECOND)
    put(others / "c.png", SECOND)
    put(others / "d.png", LONELY)
    put(others / "e.png", PHOTO[:-1] + b"x")  # as long as one, and not the same
    put(others / "f.json", b"{}")
    put(cache_dir(tmp_path, OTHER, "sam3") / "m.npz", PHOTO)
    before = saved(tmp_path)

    assert saved_twice.edits_size(tmp_path) == 5 * 4000  # the one with two names counts once
    assert saved_twice.clear(tmp_path) == {"freed": 3 * 4000, "kept": 2 * 4000}
    gone = set(before) - set(saved(tmp_path))
    assert gone == {str(p.relative_to(tmp_path)) for p in (old, funkys / "a.png", copied, others / "c.png")}
    assert saved(tmp_path) == {k: v for k, v in before.items() if k not in gone}

    workspaces.bring_funkys_files(tmp_path)  # as at the next start
    assert not (funkys / "a.png").exists()
    assert saved_twice.clear(tmp_path) == {"freed": 0, "kept": 2 * 4000} and saved_twice.edits_size(tmp_path) == 8000


def test_a_room_that_leaves_meanwhile_is_no_copy(tmp_path, monkeypatch):
    left = put(tmp_path / "mockups" / "7" / "record" / "k.png", PHOTO)
    cached = put(cache_dir(tmp_path, FUNKY, "ai") / "a.png", PHOTO)
    real = saved_twice.cached_edits

    def cached_edits(data_dir):
        left.unlink(missing_ok=True)  # the Drive check deletes the room between the listing and the comparing
        return real(data_dir)

    monkeypatch.setattr(saved_twice, "cached_edits", cached_edits)
    assert saved_twice.clear(tmp_path) == {"freed": 0, "kept": 4000} and cached.is_file()
    assert saved_twice.clear(tmp_path / "nowhere") == {"freed": 0, "kept": 0}


def test_the_page_can_count_them_while_theyre_cleared(tmp_path, monkeypatch):
    for name in "abc":
        put(cache_dir(tmp_path, FUNKY, "ai") / f"{name}.png", name.encode() * 4000)
    real = Path.glob

    def glob(self, pattern):
        for p in list(real(self, pattern)):
            if p.name == "b.png":
                p.unlink()  # cleared between being listed and being measured
            yield p

    monkeypatch.setattr(Path, "glob", glob)
    assert saved_twice.edits_size(tmp_path) == 2 * 4000


def test_the_job_leaves_every_workspaces_records_and_rooms(two):  # noqa: F811
    """It works across the workspaces, so each shop's copies go, and nothing else of either changes."""
    twice = []
    for ws, data in ((FUNKY, PHOTO), (OTHER, SECRET)):
        put(two.data_dir / "mockups" / str(room_of(ws, 1)) / "record" / "k.png", data)
        twice.append(put(cache_dir(two.data_dir, ws, "ai") / "k.png", data))
        put(cache_dir(two.data_dir, ws, "ai") / "lonely.png", LONELY + bytes([ws]))
    before = {ws: two.everything_of(ws) for ws in (FUNKY, OTHER)}
    assert jobs.clear_cache() == {"freed": 8000, "kept": 8002}
    for ws, was in before.items():
        now = two.everything_of(ws)
        assert now["rows"] == was["rows"]
        assert set(was["files"]) - set(now["files"]) == {str(twice[ws - 1])}
        assert now["files"].items() <= was["files"].items()


class Rq:
    """The one job as Redis has it."""

    def __init__(self, monkeypatch):
        self.status, self.result, self.asked = None, None, []
        monkeypatch.setattr(queue, "redis", lambda: None)
        monkeypatch.setattr(queue, "job_status", lambda job_id: self.status)
        job = SimpleNamespace(latest_result=lambda: self.result)
        monkeypatch.setattr(queue, "Job", SimpleNamespace(fetch=lambda job_id, connection: job))
        monkeypatch.setattr(queue, "Queue", lambda name, connection: SimpleNamespace(enqueue=self.enqueue(name)))

    def enqueue(self, name: str):
        def enqueue(function, **options):
            self.asked.append((name, function, options["job_id"], options["at_front"]))
            self.status = "queued"

        return enqueue


@pytest.fixture
def rq(two, monkeypatch) -> Rq:  # noqa: F811
    return Rq(monkeypatch)


def test_it_is_asked_for_and_followed_on_admin(rq):
    boss = client(OWNER)
    clearing = lambda: boss.get("/admin/server").json()["cache"]["clearing"]  # noqa: E731
    assert clearing() is None
    assert boss.post("/admin/cache/clear").json() == {"clearing": {"state": "waiting"}} and clearing() == {
        "state": "waiting"
    }
    boss.post("/admin/cache/clear")  # pressed twice, or in a second tab: still one job
    assert rq.asked == [("prepare", "worker.jobs.clear_cache", "clear-cache", True)]
    rq.status = "started"
    assert clearing() == {"state": "running"}
    boss.post("/admin/cache/clear")
    assert len(rq.asked) == 1
    at = datetime(2026, 12, 28, 11, tzinfo=UTC)
    rq.status = "finished"
    rq.result = SimpleNamespace(type=Result.Type.SUCCESSFUL, created_at=at, return_value={"freed": 5, "kept": 1})
    assert clearing() == {"state": "done", "at": at.isoformat(), "freed": 5, "kept": 1}
    rq.status, rq.result = "failed", SimpleNamespace(type=Result.Type.FAILED, created_at=at, return_value=None)
    assert clearing() == {"state": "failed"}
    boss.post("/admin/cache/clear")  # and it can be asked for again
    assert len(rq.asked) == 2


def test_only_the_platform_admin_can(rq, two):  # noqa: F811
    assert two.member.post("/admin/cache/clear").status_code == 404 and not rq.asked
