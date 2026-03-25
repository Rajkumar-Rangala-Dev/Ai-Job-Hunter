"""
app/services/scheduler.py
APScheduler-backed cron that runs the job pipeline daily.
Starts when the FastAPI app starts; shuts down cleanly on exit.
"""
from __future__ import annotations
import asyncio
from loguru import logger
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import get_settings

settings = get_settings()
_scheduler: AsyncIOScheduler | None = None


async def _run_pipeline_task():
    """Async task called by APScheduler."""
    from app.services.job_pipeline import run_pipeline
    logger.info("Scheduler triggered pipeline run")
    result = await run_pipeline()
    logger.info(f"Scheduled pipeline result: {result}")


def start_scheduler() -> AsyncIOScheduler:
    global _scheduler
    _scheduler = AsyncIOScheduler(timezone="UTC")
    trigger = CronTrigger(
        hour=settings.cron_hour,
        minute=settings.cron_minute,
        timezone="UTC",
    )
    _scheduler.add_job(
        _run_pipeline_task,
        trigger=trigger,
        id="daily_job_fetch",
        name="Daily AI Job Fetch + Match",
        replace_existing=True,
        misfire_grace_time=3600,  # allow up to 1hr late start
    )
    _scheduler.start()
    logger.info(
        f"Scheduler started — daily pipeline at {settings.cron_hour:02d}:{settings.cron_minute:02d} UTC"
    )
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")


def get_scheduler() -> AsyncIOScheduler | None:
    return _scheduler
