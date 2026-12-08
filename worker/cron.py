"""RQ cron schedule (HANDOVER §4.6): Drive sync every 15 minutes. Started with: rq cron worker/cron.py"""

from rq import cron

from worker.jobs import sync_drive

cron.register(sync_drive, "default", interval=15 * 60)
