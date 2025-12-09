"""Manages scheduled cron jobs for sending reminders."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler  # type: ignore[import-untyped]
from apscheduler.triggers.cron import CronTrigger  # type: ignore[import-untyped]

from models import ReminderType, Todo
from reminder_service import ReminderService

logger = logging.getLogger(__name__)


class ReminderScheduler:
    """Manages scheduled jobs for checking and sending reminders."""

    def __init__(
        self,
        reminder_service: ReminderService,
        send_callback: Callable[[list[Todo], ReminderType], Awaitable[None]],
        quiet_hours_start: int,
        quiet_hours_end: int,
        cron_5min: str = "*/5 * * * *",
        cron_1hour: str = "0 * * * *",
        cron_1day: str = "0 9 * * *",
        cron_overdue: str = "* * * * *",
    ) -> None:
        """
        Initialize the reminder scheduler.

        Args:
            reminder_service: Service for determining reminders to send
            send_callback: Async function to call to send reminder to Discord
            quiet_hours_start: Hour to start quiet period (0-23)
            quiet_hours_end: Hour to end quiet period (0-23)
            cron_5min: Cron expression for 5-minute reminders
            cron_1hour: Cron expression for hourly reminders
            cron_1day: Cron expression for daily reminders
            cron_overdue: Cron expression for overdue reminders
        """
        self._reminder_service = reminder_service
        self._send_callback = send_callback
        self._quiet_hours_start = quiet_hours_start
        self._quiet_hours_end = quiet_hours_end
        self._cron_5min = cron_5min
        self._cron_1hour = cron_1hour
        self._cron_1day = cron_1day
        self._cron_overdue = cron_overdue
        self._scheduler = AsyncIOScheduler()

    async def start(self) -> None:
        """Start all scheduled reminder jobs."""
        self.schedule_job(self._cron_5min, self._check_5min_reminders, "5min_reminder")
        self.schedule_job(
            self._cron_1hour, self._check_1hour_reminders, "1hour_reminder"
        )
        self.schedule_job(self._cron_1day, self._check_1day_reminders, "1day_reminder")
        self.schedule_job(
            self._cron_overdue, self._check_overdue_reminders, "overdue_reminder"
        )
        self._scheduler.start()
        logger.info("Reminder scheduler started with jobs: %s", self.get_jobs())

    async def stop(self) -> None:
        """Stop all scheduled jobs and clean up."""
        self._scheduler.shutdown(wait=True)
        logger.info("Reminder scheduler stopped")

    async def _check_5min_reminders(self) -> None:
        """Check and send reminders for tasks due in 5 minutes."""
        if self._is_quiet_hours():
            logger.debug("Skipping 5min reminders during quiet hours")
            return

        tasks = await self._reminder_service.get_tasks_due_in_5_minutes()
        if tasks:
            await self._send_callback(tasks, ReminderType.DUE_IN_5MIN)
            logger.info("Sent 5-minute reminder for %d tasks", len(tasks))

    async def _check_1hour_reminders(self) -> None:
        """Check and send reminders for tasks due in 1 hour."""
        if self._is_quiet_hours():
            logger.debug("Skipping 1hour reminders during quiet hours")
            return

        tasks = await self._reminder_service.get_tasks_for_hourly_reminder()
        if tasks:
            await self._send_callback(tasks, ReminderType.DUE_IN_HOUR)
            logger.info("Sent 1-hour reminder for %d tasks", len(tasks))

    async def _check_1day_reminders(self) -> None:
        """Check and send reminders for tasks due in 1 day."""
        if self._is_quiet_hours():
            logger.debug("Skipping daily reminders during quiet hours")
            return

        tasks = await self._reminder_service.get_tasks_for_daily_reminder()
        if tasks:
            await self._send_callback(tasks, ReminderType.DUE_IN_DAY)
            logger.info("Sent daily reminder for %d tasks", len(tasks))

    async def _check_overdue_reminders(self) -> None:
        """Check and send reminders for overdue tasks."""
        logger.info("Checking overdue reminders...")
        if self._is_quiet_hours():
            logger.debug("Skipping overdue reminders during quiet hours")
            return

        tasks = await self._reminder_service.get_overdue_tasks()
        logger.info("Found %d overdue tasks", len(tasks))
        if tasks:
            await self._send_callback(tasks, ReminderType.OVERDUE_TODAY)
            logger.info("Sent overdue reminder for %d tasks", len(tasks))

    def schedule_job(
        self,
        cron_expression: str,
        job_func: Callable[[], Awaitable[None]],
        job_id: str,
    ) -> None:
        """
        Schedule a cron job.

        Args:
            cron_expression: Cron expression (e.g., "*/5 * * * *")
            job_func: Async function to execute
            job_id: Unique identifier for the job
        """
        trigger = CronTrigger.from_crontab(cron_expression)
        self._scheduler.add_job(
            job_func,
            trigger=trigger,
            id=job_id,
            replace_existing=True,
        )
        logger.debug("Scheduled job %s with cron %s", job_id, cron_expression)

    def remove_job(self, job_id: str) -> bool:
        """
        Remove a scheduled job.

        Args:
            job_id: ID of job to remove

        Returns:
            True if job was removed
        """
        try:
            self._scheduler.remove_job(job_id)
            logger.debug("Removed job %s", job_id)
            return True
        except Exception:
            logger.warning("Failed to remove job %s", job_id)
            return False

    def _is_quiet_hours(self) -> bool:
        """Check if currently in quiet hours."""
        return self._reminder_service.is_quiet_hours(
            self._quiet_hours_start, self._quiet_hours_end
        )

    def get_jobs(self) -> list[dict[str, Any]]:
        """
        Get list of scheduled jobs.

        Returns:
            List of job info dictionaries
        """
        return [
            {"id": job.id, "next_run": job.next_run_time}
            for job in self._scheduler.get_jobs()
        ]

    @property
    def is_running(self) -> bool:
        """Check if scheduler is running."""
        return bool(self._scheduler.running)
