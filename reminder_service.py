"""Service for determining which reminders to send."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from models import Todo, TodoStatus
from vikunja_client import VikunjaClient


class ReminderService:
    """Determines which reminders should be sent based on todo due dates."""

    def __init__(
        self,
        vikunja_client: VikunjaClient,
        vikunja_token: str,
        project_id: str,
        timezone: str,
    ) -> None:
        """
        Initialize the reminder service.

        Args:
            vikunja_client: Client for Vikunja API
            vikunja_token: Pre-authenticated Vikunja API token
            project_id: Default project ID for task queries
            timezone: Timezone for date calculations
        """
        self._client = vikunja_client
        self._token = vikunja_token
        self._project_id = project_id
        self._timezone = ZoneInfo(timezone)

    async def get_tasks_due_in_5_minutes(self) -> list[Todo]:
        """
        Get tasks due in the next 5 minutes (exclusive of past/future ranges).

        Returns:
            List of Todo objects due in 0-5 minutes from now
        """
        now = datetime.now(self._timezone)
        end = now + timedelta(minutes=5)
        tasks = await self._client.get_tasks_due_between(
            self._token, self._project_id, now, end
        )
        return self._filter_incomplete(tasks)

    async def get_tasks_for_hourly_reminder(self) -> list[Todo]:
        """
        Get tasks for hourly reminder:
        - Due in next hour but MORE than 5 minutes away

        Returns:
            List of Todo objects
        """
        now = datetime.now(self._timezone)
        start = now + timedelta(minutes=5)
        end = now + timedelta(hours=1)
        tasks = await self._client.get_tasks_due_between(
            self._token, self._project_id, start, end
        )
        return self._filter_incomplete(tasks)

    async def get_tasks_for_daily_reminder(self) -> list[Todo]:
        """
        Get tasks for daily reminder:
        - Due today (same calendar day, more than 1 hour away), OR
        - Due tomorrow (next calendar day)

        Returns:
            List of Todo objects
        """
        now = datetime.now(self._timezone)
        today = now.date()
        tomorrow = today + timedelta(days=1)

        one_hour_from_now = now + timedelta(hours=1)
        end_of_today = self._get_end_of_day(now)
        start_of_tomorrow = self._get_start_of_day(
            datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=self._timezone)
        )
        end_of_tomorrow = self._get_end_of_day(start_of_tomorrow)

        tasks_today = await self._client.get_tasks_due_between(
            self._token, self._project_id, one_hour_from_now, end_of_today
        )
        tasks_tomorrow = await self._client.get_tasks_due_between(
            self._token, self._project_id, start_of_tomorrow, end_of_tomorrow
        )

        all_tasks = tasks_today + tasks_tomorrow
        seen_ids: set[str] = set()
        unique_tasks = []
        for task in all_tasks:
            if task.id not in seen_ids:
                seen_ids.add(task.id)
                unique_tasks.append(task)

        return self._filter_incomplete(unique_tasks)

    async def get_overdue_tasks(self) -> list[Todo]:
        """
        Get all overdue tasks.

        Returns:
            List of overdue Todo objects
        """
        tasks = await self._client.get_overdue_tasks(self._token, self._project_id)
        return self._filter_incomplete(tasks)

    def is_quiet_hours(self, quiet_start: int, quiet_end: int) -> bool:
        """
        Check if current time is within quiet hours (no reminders sent).

        Quiet hours wrap around midnight. For example:
        - quiet_start=22, quiet_end=8 means quiet from 10 PM to 8 AM

        Args:
            quiet_start: Hour to start quiet period (0-23)
            quiet_end: Hour to end quiet period (0-23)

        Returns:
            True if currently in quiet hours
        """
        current_hour = datetime.now(self._timezone).hour

        if quiet_start <= quiet_end:
            return quiet_start <= current_hour < quiet_end
        else:
            return current_hour >= quiet_start or current_hour < quiet_end

    def _get_start_of_day(self, date: datetime) -> datetime:
        """
        Get the start of a calendar day (midnight).

        Args:
            date: Any datetime within the day

        Returns:
            Datetime at midnight of that day
        """
        return date.replace(hour=0, minute=0, second=0, microsecond=0)

    def _get_end_of_day(self, date: datetime) -> datetime:
        """
        Get the end of a calendar day (23:59:59).

        Args:
            date: Any datetime within the day

        Returns:
            Datetime at end of that day
        """
        return date.replace(hour=23, minute=59, second=59, microsecond=999999)

    def _filter_incomplete(self, tasks: list[Todo]) -> list[Todo]:
        """
        Filter out completed tasks.

        Args:
            tasks: List of tasks to filter

        Returns:
            List of incomplete tasks only
        """
        return [t for t in tasks if t.status != TodoStatus.DONE]
