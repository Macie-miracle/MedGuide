"""Scheduler process: the 06:00 Asia/Phnom_Penh daily run and the recall fast lane.

    python -m app.worker

A Redis lock per run kind stops two workers (or a slow run and the next tick) from running
the same pipeline at once. The recall lane polls every 10 minutes so an urgent recall is
fetched, checked and published well inside the 15-minute alert target.
"""

import logging
import signal
import sys
from contextlib import contextmanager

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import get_settings
from app.models.enums import RunKind
from app.pipeline.runner import run_pipeline

log = logging.getLogger("mediguide.worker")
LOCK_TTL = {RunKind.daily: 2 * 60 * 60, RunKind.recall_fast: 9 * 60}


def get_redis():
    import redis

    return redis.Redis.from_url(get_settings().redis_url)


@contextmanager
def run_lock(r, kind: RunKind):
    """Yield True if this process holds the lock for `kind`, else False."""
    key = f"mediguide:pipeline-lock:{kind.value}"
    got = bool(r.set(key, "1", nx=True, ex=LOCK_TTL[kind]))
    try:
        yield got
    finally:
        if got:
            r.delete(key)


def locked_run(kind: RunKind, r=None) -> bool:
    r = r or get_redis()
    with run_lock(r, kind) as got:
        if not got:
            log.info("skip %s run: another run holds the lock", kind.value)
            return False
        run_pipeline(kind, triggered_by="scheduler")
        return True


def build_scheduler() -> BlockingScheduler:
    s = get_settings()
    hour, minute = (int(x) for x in s.daily_run_time.split(":"))
    sched = BlockingScheduler(timezone=s.timezone)
    sched.add_job(
        locked_run,
        CronTrigger(hour=hour, minute=minute, timezone=s.timezone),
        args=[RunKind.daily],
        id="daily",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60 * 60,
    )
    sched.add_job(
        locked_run,
        IntervalTrigger(minutes=s.recall_poll_minutes),
        args=[RunKind.recall_fast],
        id="recall_fast",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=120,
    )
    return sched


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    sched = build_scheduler()
    signal.signal(signal.SIGTERM, lambda *_: sched.shutdown(wait=False))
    for job in sched.get_jobs():
        log.info("scheduled %s: %s", job.id, job.trigger)
    sched.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
