"""Tests for ReminderScheduler."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

from models import ReminderType, Todo, TodoStatus
from reminder_scheduler import ReminderScheduler
from reminder_service import ReminderService


@pytest.fixture
def mock_reminder_service() -> MagicMock:
    service = MagicMock(spec=ReminderService)
    service.get_tasks_due_in_5_minutes = AsyncMock(return_value=[])
    service.get_tasks_for_hourly_reminder = AsyncMock(return_value=[])
    service.get_tasks_for_daily_reminder = AsyncMock(return_value=[])
    service.get_overdue_tasks = AsyncMock(return_value=[])
    service.is_quiet_hours = MagicMock(return_value=False)
    return service


@pytest.fixture
def mock_send_callback() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def scheduler(
    mock_reminder_service: MagicMock, mock_send_callback: AsyncMock
) -> ReminderScheduler:
    return ReminderScheduler(
        reminder_service=mock_reminder_service,
        send_callback=mock_send_callback,
        quiet_hours_start=22,
        quiet_hours_end=8,
    )


@pytest.fixture
def sample_todo() -> Todo:
    now = datetime.now(ZoneInfo("UTC"))
    return Todo(
        id="1",
        title="Test Task",
        description="Test description",
        due_date=now + timedelta(minutes=3),
        status=TodoStatus.TODO,
        project_id="123",
        created_at=now,
        updated_at=now,
    )


class TestReminderSchedulerInit:
    def test_init_stores_dependencies(
        self, mock_reminder_service: MagicMock, mock_send_callback: AsyncMock
    ) -> None:
        scheduler = ReminderScheduler(
            reminder_service=mock_reminder_service,
            send_callback=mock_send_callback,
            quiet_hours_start=22,
            quiet_hours_end=8,
            cron_5min="*/5 * * * *",
            cron_1hour="0 * * * *",
            cron_1day="0 9 * * *",
            cron_overdue="0 0 * * *",
        )

        assert scheduler._reminder_service is mock_reminder_service
        assert scheduler._send_callback is mock_send_callback
        assert scheduler._quiet_hours_start == 22
        assert scheduler._quiet_hours_end == 8
        assert scheduler._cron_5min == "*/5 * * * *"


class TestSchedulerStartStop:
    @pytest.mark.asyncio
    async def test_start_schedules_jobs(self, scheduler: ReminderScheduler) -> None:
        await scheduler.start()

        jobs = scheduler.get_jobs()
        job_ids = [job["id"] for job in jobs]

        assert "5min_reminder" in job_ids
        assert "1hour_reminder" in job_ids
        assert "1day_reminder" in job_ids
        assert "overdue_reminder" in job_ids

        await scheduler.stop()

    @pytest.mark.asyncio
    async def test_stop_can_be_called(self, scheduler: ReminderScheduler) -> None:
        await scheduler.start()
        assert scheduler.is_running

        # stop() should complete without error
        await scheduler.stop()


class TestCheck5MinReminders:
    @pytest.mark.asyncio
    async def test_sends_callback_when_tasks_exist(
        self,
        scheduler: ReminderScheduler,
        mock_reminder_service: MagicMock,
        mock_send_callback: AsyncMock,
        sample_todo: Todo,
    ) -> None:
        mock_reminder_service.get_tasks_due_in_5_minutes.return_value = [sample_todo]

        await scheduler._check_5min_reminders()

        mock_send_callback.assert_called_once_with(
            [sample_todo], ReminderType.DUE_IN_5MIN
        )

    @pytest.mark.asyncio
    async def test_skips_when_no_tasks(
        self,
        scheduler: ReminderScheduler,
        mock_reminder_service: MagicMock,
        mock_send_callback: AsyncMock,
    ) -> None:
        mock_reminder_service.get_tasks_due_in_5_minutes.return_value = []

        await scheduler._check_5min_reminders()

        mock_send_callback.assert_not_called()

    @pytest.mark.asyncio
    async def test_skips_during_quiet_hours(
        self,
        scheduler: ReminderScheduler,
        mock_reminder_service: MagicMock,
        mock_send_callback: AsyncMock,
        sample_todo: Todo,
    ) -> None:
        mock_reminder_service.is_quiet_hours.return_value = True
        mock_reminder_service.get_tasks_due_in_5_minutes.return_value = [sample_todo]

        await scheduler._check_5min_reminders()

        mock_send_callback.assert_not_called()
        mock_reminder_service.get_tasks_due_in_5_minutes.assert_not_called()


class TestCheck1HourReminders:
    @pytest.mark.asyncio
    async def test_sends_callback_when_tasks_exist(
        self,
        scheduler: ReminderScheduler,
        mock_reminder_service: MagicMock,
        mock_send_callback: AsyncMock,
        sample_todo: Todo,
    ) -> None:
        mock_reminder_service.get_tasks_for_hourly_reminder.return_value = [sample_todo]

        await scheduler._check_1hour_reminders()

        mock_send_callback.assert_called_once_with(
            [sample_todo], ReminderType.DUE_IN_HOUR
        )

    @pytest.mark.asyncio
    async def test_skips_during_quiet_hours(
        self,
        scheduler: ReminderScheduler,
        mock_reminder_service: MagicMock,
        mock_send_callback: AsyncMock,
    ) -> None:
        mock_reminder_service.is_quiet_hours.return_value = True

        await scheduler._check_1hour_reminders()

        mock_send_callback.assert_not_called()


class TestCheck1DayReminders:
    @pytest.mark.asyncio
    async def test_sends_callback_when_tasks_exist(
        self,
        scheduler: ReminderScheduler,
        mock_reminder_service: MagicMock,
        mock_send_callback: AsyncMock,
        sample_todo: Todo,
    ) -> None:
        mock_reminder_service.get_tasks_for_daily_reminder.return_value = [sample_todo]

        await scheduler._check_1day_reminders()

        mock_send_callback.assert_called_once_with(
            [sample_todo], ReminderType.DUE_IN_DAY
        )

    @pytest.mark.asyncio
    async def test_skips_during_quiet_hours(
        self,
        scheduler: ReminderScheduler,
        mock_reminder_service: MagicMock,
        mock_send_callback: AsyncMock,
    ) -> None:
        mock_reminder_service.is_quiet_hours.return_value = True

        await scheduler._check_1day_reminders()

        mock_send_callback.assert_not_called()


class TestCheckOverdueReminders:
    @pytest.mark.asyncio
    async def test_sends_callback_when_tasks_exist(
        self,
        scheduler: ReminderScheduler,
        mock_reminder_service: MagicMock,
        mock_send_callback: AsyncMock,
        sample_todo: Todo,
    ) -> None:
        mock_reminder_service.get_overdue_tasks.return_value = [sample_todo]

        await scheduler._check_overdue_reminders()

        mock_send_callback.assert_called_once_with(
            [sample_todo], ReminderType.OVERDUE_TODAY
        )

    @pytest.mark.asyncio
    async def test_skips_during_quiet_hours(
        self,
        scheduler: ReminderScheduler,
        mock_reminder_service: MagicMock,
        mock_send_callback: AsyncMock,
    ) -> None:
        mock_reminder_service.is_quiet_hours.return_value = True

        await scheduler._check_overdue_reminders()

        mock_send_callback.assert_not_called()


class TestScheduleJob:
    @pytest.mark.asyncio
    async def test_schedule_job_adds_to_scheduler(
        self, scheduler: ReminderScheduler
    ) -> None:
        async def test_job() -> None:
            pass

        scheduler.schedule_job("*/10 * * * *", test_job, "test_job")
        await scheduler.start()

        jobs = scheduler.get_jobs()
        job_ids = [job["id"] for job in jobs]
        assert "test_job" in job_ids

        await scheduler.stop()


class TestRemoveJob:
    def test_remove_job_returns_true_on_success(
        self, scheduler: ReminderScheduler
    ) -> None:
        async def test_job() -> None:
            pass

        scheduler.schedule_job("*/10 * * * *", test_job, "test_job")
        result = scheduler.remove_job("test_job")

        assert result is True
        jobs = scheduler.get_jobs()
        job_ids = [job["id"] for job in jobs]
        assert "test_job" not in job_ids

    def test_remove_job_returns_false_on_failure(
        self, scheduler: ReminderScheduler
    ) -> None:
        result = scheduler.remove_job("nonexistent_job")

        assert result is False


class TestIsQuietHours:
    def test_delegates_to_reminder_service(
        self, scheduler: ReminderScheduler, mock_reminder_service: MagicMock
    ) -> None:
        mock_reminder_service.is_quiet_hours.return_value = True

        result = scheduler._is_quiet_hours()

        assert result is True
        mock_reminder_service.is_quiet_hours.assert_called_once_with(22, 8)
