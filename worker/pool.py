"""The workers, WORKERS of them (HANDOVER §4.6): one takes only short jobs (`default`), the others preparations too
(owner, 25 Dec 2026). With 2, as on the server, preparations run one at a time, and a render, a pick or a Save never
waits for one to finish. A single worker takes both.

Started with: python -m worker.pool   (RQ's own `rq worker-pool` gives every worker the same queues)
"""

import os

from redis import Redis
from rq.worker_pool import WorkerPool

from api.settings import get_settings

SHORT = ["default"]
BOTH = ["default", "prepare"]  # a short job first, whenever one waits


class Pool(WorkerPool):
    """RQ's pool, which starts a worker again when one dies: the one it starts has the queues of the one that's gone."""

    def __init__(self, connection: Redis, num_workers: int):
        super().__init__(BOTH, connection=connection, num_workers=num_workers)
        self.short: str | None = None  # the name of the worker that takes only short jobs

    def get_worker_process(self, name: str, *args, **kwargs):
        lacks_short = self.num_workers > 1 and self.short not in self.worker_dict
        self._queue_names = SHORT if lacks_short else BOTH
        if lacks_short:
            self.short = name
        return super().get_worker_process(name, *args, **kwargs)


if __name__ == "__main__":
    Pool(Redis.from_url(get_settings().redis_url), int(os.environ.get("WORKERS") or 1)).start()
