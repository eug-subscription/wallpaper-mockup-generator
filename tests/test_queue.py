"""Save and the background Shopify text (api/queue.py settle_text): wait for a job that's running, take over one that
isn't, and never wait for good. RQ is stood in for."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from rq.exceptions import NoSuchJobError

from api import queue


class Rq:
    """The one text job, as Redis has it: each status in turn at each look (the last one stays), None for no job.
    `waiting`: whether it's still on the queue to be taken off."""

    def __init__(self, monkeypatch, *statuses, waiting=True, heartbeat=timedelta(0)):
        self.statuses, self.waiting, self.heartbeat = list(statuses), waiting, heartbeat
        self.looks, self.slept, self.removed, self.deleted = [], [], [], False
        monkeypatch.setattr(queue, "redis", lambda: None)
        monkeypatch.setattr(queue, "Job", SimpleNamespace(fetch=self.fetch))
        monkeypatch.setattr(queue, "Queue", lambda name, connection: SimpleNamespace(remove=self.remove, name=name))

    def fetch(self, job_id, connection):
        self.looks.append(job_id)
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        if status is None:
            raise NoSuchJobError
        return SimpleNamespace(
            get_status=lambda refresh: status,
            last_heartbeat=datetime.now(UTC) - self.heartbeat,
            delete=lambda: setattr(self, "deleted", True),
        )

    def remove(self, job_id) -> int:
        self.removed.append(job_id)
        return int(self.waiting)

    def settle(self) -> None:
        queue.settle_text(7, self.slept.append)


def test_a_running_text_is_waited_for(monkeypatch):
    rq = Rq(monkeypatch, "started", "started", "finished")
    rq.settle()
    assert rq.looks == ["shopify-text-7"] * 3 and len(rq.slept) == 2 and not rq.removed


def test_a_text_not_started_is_taken_off_the_queue(monkeypatch):
    rq = Rq(monkeypatch, "queued")  # the `ai` worker is down, or busy with another product's
    rq.settle()
    assert rq.removed == ["shopify-text-7"] and rq.deleted and not rq.slept


def test_a_text_taken_by_the_worker_this_moment_is_waited_for(monkeypatch):
    rq = Rq(monkeypatch, "queued", "started", "finished", waiting=False)
    rq.settle()
    assert not rq.deleted and len(rq.slept) == 2


@pytest.mark.parametrize("status", ["failed", "stopped", "canceled", "finished", None])
def test_a_text_that_failed_or_never_was_isnt_waited_for(monkeypatch, status):
    rq = Rq(monkeypatch, status)
    rq.settle()
    assert len(rq.looks) == 1 and not rq.slept and not rq.deleted


def test_a_worker_that_was_killed_isnt_waited_for(monkeypatch):
    rq = Rq(monkeypatch, "started", heartbeat=timedelta(minutes=3))  # a deploy: the job still says started
    rq.settle()
    assert not rq.slept


def test_never_longer_than_the_job_may_take(monkeypatch):
    rq = Rq(monkeypatch, "started")
    rq.settle()
    assert sum(rq.slept) == queue.TEXT_TIMEOUT


def test_the_text_is_queued_once_on_the_ai_queue(monkeypatch):
    queued, names = [], []
    monkeypatch.setattr(queue, "redis", lambda: None)

    def q(name, connection):
        names.append(name)
        return SimpleNamespace(enqueue=lambda *a, **kw: queued.append((a, kw)))

    monkeypatch.setattr(queue, "Queue", q)
    monkeypatch.setattr(queue, "job_status", lambda job_id: "started" if queued else None)
    queue.enqueue_text(1, 7, 5)
    queue.enqueue_text(1, 7, 5)
    assert [(a, kw["job_id"]) for a, kw in queued] == [(("worker.jobs.write_text", 7), "shopify-text-7")]
    queue.enqueue_squares(1, 7, 5)
    queue.enqueue_rooms(1)
    assert names == ["ai"] * 3  # never `default`: Save runs there, and on one worker it would wait for itself
