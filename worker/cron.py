"""RQ cron schedule (HANDOVER §4.6): Drive sync every 15 minutes; the errors watch every minute (api/alerts.py).
Started with: rq cron worker/cron.py"""

from rq import cron

from worker.jobs import sync_drive, watch

cron.register(sync_drive, "default", interval=15 * 60)
cron.register(watch, "default", interval=60)
