"""Scheduled refresh.

In-process APScheduler is enough for one server. With several API replicas you
would move this to a single worker (Celery beat / a cron job / GitHub Actions
schedule calling `python -m app.scraper`) so the job runs exactly once.
"""
import logging

from apscheduler.schedulers.background import BackgroundScheduler

from ..config import get_settings
from .pipeline import run_pipeline

log = logging.getLogger("quickkart.scheduler")
_scheduler: BackgroundScheduler | None = None


def start_scheduler() -> None:
    global _scheduler
    minutes = get_settings().scrape_interval_minutes
    if minutes <= 0 or _scheduler:
        return
    _scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    # max_instances=1 + coalesce: if a run overruns, skip instead of piling up
    _scheduler.add_job(run_pipeline, "interval", minutes=minutes, id="price-refresh",
                       max_instances=1, coalesce=True, jitter=60)
    _scheduler.start()
    log.info("price refresh scheduled every %s min", minutes)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
