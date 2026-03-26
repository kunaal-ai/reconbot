"""APScheduler wiring for daily pipeline runs (Milestone 7)."""

from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from reconbot.config import Settings
from reconbot.services.pipeline import run_pipeline

logger = logging.getLogger(__name__)

SCHEDULER_JOB_ID = "reconbot-pipeline-daily"


def _zoneinfo(settings: Settings) -> ZoneInfo:
    try:
        return ZoneInfo(settings.schedule_timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Invalid schedule timezone: {settings.schedule_timezone!r}") from exc


def run_scheduled_pipeline(settings: Settings) -> None:
    """Execute one reconciliation run using configured paths (failures logged, not raised)."""

    logger.info("scheduled pipeline tick at %s", datetime.now().astimezone())
    try:
        exports_dir = settings.exports_dir if settings.export_handoff_enabled else None
        result = run_pipeline(
            internal_path=settings.internal_trades_path,
            external_path=settings.external_trades_path,
            quarantine_dir=settings.quarantine_dir,
            database_path=settings.database_path,
            as_of=None,
            exports_dir=exports_dir,
        )
        logger.info(
            "scheduled pipeline ok run_id=%s duration_s=%.3f breaks=%s",
            result.run_id,
            result.duration_seconds,
            result.summary.get("total_breaks"),
        )
    except FileNotFoundError as exc:
        logger.warning("scheduled pipeline skipped (missing inputs): %s", exc)
    except Exception:
        logger.exception("scheduled pipeline failed")


def _add_daily_job(
    scheduler: BackgroundScheduler | BlockingScheduler,
    settings: Settings,
    *,
    tz: ZoneInfo,
) -> None:
    scheduler.add_job(
        run_scheduled_pipeline,
        trigger=CronTrigger(
            hour=settings.schedule_hour,
            minute=settings.schedule_minute,
            timezone=tz,
        ),
        kwargs={"settings": settings},
        id=SCHEDULER_JOB_ID,
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
    )


def create_background_scheduler(settings: Settings) -> BackgroundScheduler:
    """Scheduler for embedding alongside FastAPI (non-blocking)."""

    tz = _zoneinfo(settings)
    scheduler = BackgroundScheduler(timezone=tz)
    _add_daily_job(scheduler, settings, tz=tz)
    return scheduler


def run_blocking_scheduler(settings: Settings) -> None:
    """CLI entry: block until interrupted; one daily job per settings."""

    tz = _zoneinfo(settings)
    scheduler = BlockingScheduler(timezone=tz)
    _add_daily_job(scheduler, settings, tz=tz)
    logger.info(
        "scheduler blocking start daily at %02d:%02d %s",
        settings.schedule_hour,
        settings.schedule_minute,
        settings.schedule_timezone,
    )
    scheduler.start()
