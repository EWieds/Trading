"""APScheduler jobs (US/Eastern). Each job is isolated: an exception is logged and
alerted, never kills the scheduler. Jobs never overlap (max_instances=1)."""
from __future__ import annotations

import threading

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from ..config import Settings
from ..logging_setup import get_logger

log = get_logger("scheduler")
_lock = threading.Lock()


def _guarded(name: str, fn, svc_factory):
    def run():
        if not _lock.acquire(blocking=False):
            log.warning(f"job {name} skipped: another job is running")
            return
        try:
            svc = svc_factory()
            out = fn(svc)
            log.info(f"job {name} done", extra={"data": {"result": str(out)[:500]}})
        except Exception as e:  # noqa: BLE001
            log.exception(f"job {name} failed")
            try:
                svc_factory().alerts.send(f"Scheduled job failed: {name}", str(e)[:1000], "warning")
            except Exception:
                pass
        finally:
            _lock.release()
    return run


def start_scheduler(s: Settings, svc_factory) -> BackgroundScheduler:
    tz = s.timezone
    sch = BackgroundScheduler(timezone=tz, job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 900})

    def hm(x):
        h, m = x.split(":")
        return int(h), int(m)

    h, m = hm(s.schedule.scan_time)
    sch.add_job(_guarded("after_close", lambda svc: svc.after_close(), svc_factory),
                CronTrigger(day_of_week="mon-fri", hour=h, minute=m, timezone=tz), id="after_close")
    h, m = hm(s.schedule.submit_time)
    sch.add_job(_guarded("submit", lambda svc: svc.submit(enforce_fresh=True), svc_factory),
                CronTrigger(day_of_week="mon-fri", hour=h, minute=m, timezone=tz), id="submit")
    h, m = hm(s.schedule.time_exit_time)
    sch.add_job(_guarded("time_exits", lambda svc: svc.time_exits(), svc_factory),
                CronTrigger(day_of_week="mon-fri", hour=h, minute=m, timezone=tz), id="time_exits")
    sch.add_job(_guarded("reconcile", lambda svc: (svc.reconcile(), svc.check_limits()), svc_factory),
                CronTrigger(day_of_week="mon-fri", hour="9-16", minute=f"*/{s.schedule.reconcile_minutes}", timezone=tz),
                id="reconcile")
    sch.start()
    log.info("scheduler started", extra={"data": {"jobs": [j.id for j in sch.get_jobs()]}})
    return sch
