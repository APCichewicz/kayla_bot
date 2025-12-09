"""Tests for ReminderService."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from models import Todo, TodoStatus
from reminder_service import ReminderService
from vikunja_client import VikunjaClient


@pytest.fixture
def mock_client() -> MagicMock:
    client = MagicMock(spec=VikunjaClient)
    client.get_tasks_due_between = AsyncMock()
    client.get_overdue_tasks = AsyncMock()
    return client


@pytest.fixture
def service(mock_client: MagicMock) -> ReminderService:
    return ReminderService(
        vikunja_client=mock_client,
        vikunja_token="test-token",
        project_id="123",
        timezone="UTC",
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


@pytest.fixture
def completed_todo() -> Todo:
    now = datetime.now(ZoneInfo("UTC"))
    return Todo(
        id="2",
        title="Completed Task",
        description=None,
        due_date=now + timedelta(minutes=3),
        status=TodoStatus.DONE,
        project_id="123",
        created_at=now,
        updated_at=now,
    )


class TestReminderServiceInit:
    def test_init_stores_dependencies(self, mock_client: MagicMock) -> None:
        service = ReminderService(
            vikunja_client=mock_client,
            vikunja_token="my-token",
            project_id="456",
            timezone="America/New_York",
        )

        assert service._client is mock_client
        assert service._token == "my-token"
        assert service._project_id == "456"
        assert service._timezone == ZoneInfo("America/New_York")


class TestGetTasksDueIn5Minutes:
    @pytest.mark.asyncio
    async def test_returns_tasks_due_soon(
        self, service: ReminderService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.get_tasks_due_between.return_value = [sample_todo]

        result = await service.get_tasks_due_in_5_minutes()

        assert result == [sample_todo]
        mock_client.get_tasks_due_between.assert_called_once()
        call_args = mock_client.get_tasks_due_between.call_args[0]
        assert call_args[0] == "test-token"

    @pytest.mark.asyncio
    async def test_filters_completed_tasks(
        self,
        service: ReminderService,
        mock_client: MagicMock,
        sample_todo: Todo,
        completed_todo: Todo,
    ) -> None:
        mock_client.get_tasks_due_between.return_value = [sample_todo, completed_todo]

        result = await service.get_tasks_due_in_5_minutes()

        assert result == [sample_todo]


class TestGetTasksForHourlyReminder:
    @pytest.mark.asyncio
    async def test_returns_tasks_due_in_hour(
        self, service: ReminderService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.get_tasks_due_between.return_value = [sample_todo]

        result = await service.get_tasks_for_hourly_reminder()

        assert result == [sample_todo]
        mock_client.get_tasks_due_between.assert_called_once()

    @pytest.mark.asyncio
    async def test_filters_completed_tasks(
        self,
        service: ReminderService,
        mock_client: MagicMock,
        sample_todo: Todo,
        completed_todo: Todo,
    ) -> None:
        mock_client.get_tasks_due_between.return_value = [sample_todo, completed_todo]

        result = await service.get_tasks_for_hourly_reminder()

        assert result == [sample_todo]


class TestGetTasksForDailyReminder:
    @pytest.mark.asyncio
    async def test_returns_tasks_due_today_and_tomorrow(
        self, service: ReminderService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        tomorrow_todo = Todo(
            id="3",
            title="Tomorrow Task",
            description=None,
            due_date=now + timedelta(days=1),
            status=TodoStatus.TODO,
            project_id="123",
            created_at=now,
            updated_at=now,
        )
        mock_client.get_tasks_due_between.side_effect = [
            [sample_todo],
            [tomorrow_todo],
        ]

        result = await service.get_tasks_for_daily_reminder()

        assert len(result) == 2
        assert sample_todo in result
        assert tomorrow_todo in result

    @pytest.mark.asyncio
    async def test_deduplicates_tasks(
        self, service: ReminderService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.get_tasks_due_between.side_effect = [
            [sample_todo],
            [sample_todo],
        ]

        result = await service.get_tasks_for_daily_reminder()

        assert len(result) == 1
        assert result[0] == sample_todo

    @pytest.mark.asyncio
    async def test_filters_completed_tasks(
        self,
        service: ReminderService,
        mock_client: MagicMock,
        sample_todo: Todo,
        completed_todo: Todo,
    ) -> None:
        mock_client.get_tasks_due_between.side_effect = [
            [sample_todo, completed_todo],
            [],
        ]

        result = await service.get_tasks_for_daily_reminder()

        assert result == [sample_todo]


class TestGetOverdueTasks:
    @pytest.mark.asyncio
    async def test_returns_overdue_tasks(
        self, service: ReminderService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.get_overdue_tasks.return_value = [sample_todo]

        result = await service.get_overdue_tasks()

        assert result == [sample_todo]
        mock_client.get_overdue_tasks.assert_called_once_with("test-token", "123")

    @pytest.mark.asyncio
    async def test_filters_completed_tasks(
        self,
        service: ReminderService,
        mock_client: MagicMock,
        sample_todo: Todo,
        completed_todo: Todo,
    ) -> None:
        mock_client.get_overdue_tasks.return_value = [sample_todo, completed_todo]

        result = await service.get_overdue_tasks()

        assert result == [sample_todo]


class TestIsQuietHours:
    def test_quiet_hours_same_day_inside(self, service: ReminderService) -> None:
        with patch.object(service, "_timezone", ZoneInfo("UTC")):
            with patch("reminder_service.datetime") as mock_datetime:
                mock_datetime.now.return_value = datetime(
                    2024, 1, 1, 10, 0, tzinfo=ZoneInfo("UTC")
                )
                result = service.is_quiet_hours(quiet_start=8, quiet_end=12)

        assert result is True

    def test_quiet_hours_same_day_outside(self, service: ReminderService) -> None:
        with patch.object(service, "_timezone", ZoneInfo("UTC")):
            with patch("reminder_service.datetime") as mock_datetime:
                mock_datetime.now.return_value = datetime(
                    2024, 1, 1, 14, 0, tzinfo=ZoneInfo("UTC")
                )
                result = service.is_quiet_hours(quiet_start=8, quiet_end=12)

        assert result is False

    def test_quiet_hours_wrap_midnight_inside_evening(
        self, service: ReminderService
    ) -> None:
        with patch.object(service, "_timezone", ZoneInfo("UTC")):
            with patch("reminder_service.datetime") as mock_datetime:
                mock_datetime.now.return_value = datetime(
                    2024, 1, 1, 23, 0, tzinfo=ZoneInfo("UTC")
                )
                result = service.is_quiet_hours(quiet_start=22, quiet_end=8)

        assert result is True

    def test_quiet_hours_wrap_midnight_inside_morning(
        self, service: ReminderService
    ) -> None:
        with patch.object(service, "_timezone", ZoneInfo("UTC")):
            with patch("reminder_service.datetime") as mock_datetime:
                mock_datetime.now.return_value = datetime(
                    2024, 1, 1, 5, 0, tzinfo=ZoneInfo("UTC")
                )
                result = service.is_quiet_hours(quiet_start=22, quiet_end=8)

        assert result is True

    def test_quiet_hours_wrap_midnight_outside(self, service: ReminderService) -> None:
        with patch.object(service, "_timezone", ZoneInfo("UTC")):
            with patch("reminder_service.datetime") as mock_datetime:
                mock_datetime.now.return_value = datetime(
                    2024, 1, 1, 14, 0, tzinfo=ZoneInfo("UTC")
                )
                result = service.is_quiet_hours(quiet_start=22, quiet_end=8)

        assert result is False


class TestGetStartOfDay:
    def test_returns_midnight(self, service: ReminderService) -> None:
        dt = datetime(2024, 6, 15, 14, 30, 45, 123456, tzinfo=ZoneInfo("UTC"))

        result = service._get_start_of_day(dt)

        assert result == datetime(2024, 6, 15, 0, 0, 0, 0, tzinfo=ZoneInfo("UTC"))


class TestGetEndOfDay:
    def test_returns_end_of_day(self, service: ReminderService) -> None:
        dt = datetime(2024, 6, 15, 14, 30, 45, 123456, tzinfo=ZoneInfo("UTC"))

        result = service._get_end_of_day(dt)

        assert result == datetime(
            2024, 6, 15, 23, 59, 59, 999999, tzinfo=ZoneInfo("UTC")
        )


class TestFilterIncomplete:
    def test_filters_done_status(
        self, service: ReminderService, sample_todo: Todo, completed_todo: Todo
    ) -> None:
        result = service._filter_incomplete([sample_todo, completed_todo])

        assert result == [sample_todo]

    def test_keeps_todo_and_in_progress(self, service: ReminderService) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        todo_task = Todo(
            id="1",
            title="Todo",
            description=None,
            due_date=now,
            status=TodoStatus.TODO,
            project_id="123",
            created_at=now,
            updated_at=now,
        )
        in_progress_task = Todo(
            id="2",
            title="In Progress",
            description=None,
            due_date=now,
            status=TodoStatus.IN_PROGRESS,
            project_id="123",
            created_at=now,
            updated_at=now,
        )

        result = service._filter_incomplete([todo_task, in_progress_task])

        assert len(result) == 2
        assert todo_task in result
        assert in_progress_task in result
