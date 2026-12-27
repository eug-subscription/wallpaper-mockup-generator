"""RQ cron schedule (HANDOVER §4.6): Drive sync every 15 minutes; the errors watch every minute (api/alerts.py);
the clean-up of products last saved or changed over 30 days ago, daily at 03:30 UTC (api/cleanup.py). The sync and the
clean-up start one job per workspace.
Started with: rq cron worker/cron.py"""

from rq import cron

from worker.jobs import clean_up_all, sync_all, watch

cron.register(sync_all, "default", interval=15 * 60)
cron.register(watch, "default", interval=60)
cron.register(clean_up_all, "default", cron="30 3 * * *")
