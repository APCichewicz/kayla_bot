"""Tests for MessageFormatter."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from message_formatter import MessageFormatter
from models import ReminderType, Todo, TodoStatus


@pytest.fixture
def formatter() -> MessageFormatter:
    return MessageFormatter(timezone="UTC")


@pytest.fixture
def sample_todo() -> Todo:
    now = datetime.now(ZoneInfo("UTC"))
    return Todo(
        id="123",
        title="Test Task",
        description="Test description",
        due_date=now + timedelta(hours=2),
        status=TodoStatus.TODO,
        project_id="1",
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def sample_todo_no_description() -> Todo:
    now = datetime.now(ZoneInfo("UTC"))
    return Todo(
        id="456",
        title="Task Without Description",
        description=None,
        due_date=None,
        status=TodoStatus.IN_PROGRESS,
        project_id="1",
        created_at=now,
        updated_at=now,
    )


class TestMessageFormatterInit:
    def test_init_with_valid_timezone(self) -> None:
        formatter = MessageFormatter(timezone="America/New_York")
        assert formatter._timezone == ZoneInfo("America/New_York")

    def test_init_with_default_timezone(self) -> None:
        formatter = MessageFormatter()
        assert formatter._timezone == ZoneInfo("UTC")

    def test_init_with_invalid_timezone_raises(self) -> None:
        with pytest.raises(Exception):
            MessageFormatter(timezone="Invalid/Timezone")


class TestFormatTodo:
    def test_format_todo_with_all_fields(
        self, formatter: MessageFormatter, sample_todo: Todo
    ) -> None:
        result = formatter.format_todo(sample_todo)

        assert result["title"] == "Test Task"
        assert result["color"] == 0x3498DB
        assert result["footer"] == {"text": "ID: 123"}
        assert "timestamp" in result

        field_names = [f["name"] for f in result["fields"]]
        assert "Status" in field_names
        assert "Due" in field_names
        assert "Description" in field_names

    def test_format_todo_without_optional_fields(
        self, formatter: MessageFormatter, sample_todo_no_description: Todo
    ) -> None:
        result = formatter.format_todo(sample_todo_no_description)

        assert result["title"] == "Task Without Description"
        assert result["color"] == 0xF1C40F

        field_names = [f["name"] for f in result["fields"]]
        assert "Status" in field_names
        assert "Due" not in field_names
        assert "Description" not in field_names

    @pytest.mark.parametrize(
        "status,expected_color",
        [
            (TodoStatus.TODO, 0x3498DB),
            (TodoStatus.IN_PROGRESS, 0xF1C40F),
            (TodoStatus.DONE, 0x2ECC71),
        ],
    )
    def test_format_todo_status_colors(
        self, formatter: MessageFormatter, status: TodoStatus, expected_color: int
    ) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        todo = Todo(
            id="1",
            title="Test",
            description=None,
            due_date=None,
            status=status,
            project_id="1",
            created_at=now,
            updated_at=now,
        )
        result = formatter.format_todo(todo)
        assert result["color"] == expected_color


class TestFormatTodoList:
    def test_format_empty_list(self, formatter: MessageFormatter) -> None:
        result = formatter.format_todo_list([])

        assert result == {
            "title": "Your Todos",
            "description": "No todos found.",
            "color": 0x95A5A6,
        }

    def test_format_list_with_todos(
        self, formatter: MessageFormatter, sample_todo: Todo
    ) -> None:
        result = formatter.format_todo_list([sample_todo])

        assert result["title"] == "Your Todos"
        assert result["color"] == 0x3498DB
        assert result["footer"] == {"text": "1 todo(s)"}
        assert "1. ☐ **Test Task**" in result["description"]
        assert "Due:" in result["description"]

    def test_format_list_shows_status_emojis(self, formatter: MessageFormatter) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        todos = [
            Todo(
                id="1",
                title="Todo Task",
                description=None,
                due_date=None,
                status=TodoStatus.TODO,
                project_id="1",
                created_at=now,
                updated_at=now,
            ),
            Todo(
                id="2",
                title="In Progress Task",
                description=None,
                due_date=None,
                status=TodoStatus.IN_PROGRESS,
                project_id="1",
                created_at=now,
                updated_at=now,
            ),
            Todo(
                id="3",
                title="Done Task",
                description=None,
                due_date=None,
                status=TodoStatus.DONE,
                project_id="1",
                created_at=now,
                updated_at=now,
            ),
        ]

        result = formatter.format_todo_list(todos)

        assert "1. ☐ **Todo Task**" in result["description"]
        assert "2. ◐ **In Progress Task**" in result["description"]
        assert "3. ☑ **Done Task**" in result["description"]
        assert result["footer"] == {"text": "3 todo(s)"}


class TestFormatReminder:
    @pytest.mark.parametrize(
        "reminder_type,expected_color,expected_title_substr",
        [
            (ReminderType.OVERDUE_TODAY, 0xE74C3C, "Overdue"),
            (ReminderType.OVERDUE_YESTERDAY, 0xC0392B, "Yesterday"),
            (ReminderType.DUE_IN_5MIN, 0xE67E22, "5 Minutes"),
            (ReminderType.DUE_IN_HOUR, 0xF1C40F, "1 Hour"),
            (ReminderType.DUE_IN_DAY, 0x3498DB, "Tomorrow"),
        ],
    )
    def test_format_reminder_styles(
        self,
        formatter: MessageFormatter,
        sample_todo: Todo,
        reminder_type: ReminderType,
        expected_color: int,
        expected_title_substr: str,
    ) -> None:
        result = formatter.format_reminder([sample_todo], reminder_type)

        assert result["color"] == expected_color
        assert expected_title_substr in result["title"]
        assert result["footer"] == {"text": "1 task(s)"}

    def test_format_reminder_with_multiple_todos(
        self, formatter: MessageFormatter, sample_todo: Todo
    ) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        todo2 = Todo(
            id="789",
            title="Another Task",
            description=None,
            due_date=now + timedelta(hours=1),
            status=TodoStatus.TODO,
            project_id="1",
            created_at=now,
            updated_at=now,
        )

        result = formatter.format_reminder(
            [sample_todo, todo2], ReminderType.DUE_IN_HOUR
        )

        assert "**Test Task**" in result["description"]
        assert "**Another Task**" in result["description"]
        assert result["footer"] == {"text": "2 task(s)"}

    def test_format_reminder_empty_list(self, formatter: MessageFormatter) -> None:
        result = formatter.format_reminder([], ReminderType.DUE_IN_DAY)

        assert result["description"] == "No tasks."
        assert result["footer"] == {"text": "0 task(s)"}


class TestFormatErrorAndSuccess:
    def test_format_error(self, formatter: MessageFormatter) -> None:
        result = formatter.format_error("Something went wrong")
        assert result == "❌ Something went wrong"

    def test_format_success(self, formatter: MessageFormatter) -> None:
        result = formatter.format_success("Task created")
        assert result == "✅ Task created"


class TestFormatHelp:
    def test_format_help_structure(self, formatter: MessageFormatter) -> None:
        result = formatter.format_help()

        assert result["title"] == "Todo Bot Help"
        assert result["color"] == 0x9B59B6
        assert "footer" in result
        assert len(result["fields"]) >= 4

    def test_format_help_contains_actions(self, formatter: MessageFormatter) -> None:
        result = formatter.format_help()

        actions_field = next(
            f for f in result["fields"] if f["name"] == "Available Actions"
        )
        assert "create" in actions_field["value"]
        assert "list" in actions_field["value"]
        assert "update" in actions_field["value"]
        assert "delete" in actions_field["value"]
        assert "complete" in actions_field["value"]
        assert "cancel" in actions_field["value"]


class TestFormatDatetime:
    def test_format_datetime_none(self, formatter: MessageFormatter) -> None:
        result = formatter._format_datetime(None)
        assert result == "No date"

    def test_format_datetime_today(self, formatter: MessageFormatter) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        result = formatter._format_datetime(now)
        assert result.startswith("Today at ")

    def test_format_datetime_tomorrow(self, formatter: MessageFormatter) -> None:
        tomorrow = datetime.now(ZoneInfo("UTC")) + timedelta(days=1)
        result = formatter._format_datetime(tomorrow)
        assert result.startswith("Tomorrow at ")

    def test_format_datetime_yesterday(self, formatter: MessageFormatter) -> None:
        yesterday = datetime.now(ZoneInfo("UTC")) - timedelta(days=1)
        result = formatter._format_datetime(yesterday)
        assert result.startswith("Yesterday at ")

    def test_format_datetime_within_week(self, formatter: MessageFormatter) -> None:
        in_3_days = datetime.now(ZoneInfo("UTC")) + timedelta(days=3)
        result = formatter._format_datetime(in_3_days)
        assert " at " in result
        assert any(
            day in result
            for day in [
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
            ]
        )

    def test_format_datetime_far_future(self, formatter: MessageFormatter) -> None:
        far_future = datetime.now(ZoneInfo("UTC")) + timedelta(days=30)
        result = formatter._format_datetime(far_future)
        assert ", " in result
        assert " at " in result


class TestGetStatusEmoji:
    @pytest.mark.parametrize(
        "status,expected_emoji",
        [
            (TodoStatus.TODO, "☐"),
            (TodoStatus.IN_PROGRESS, "◐"),
            (TodoStatus.DONE, "☑"),
        ],
    )
    def test_status_emojis(
        self, formatter: MessageFormatter, status: TodoStatus, expected_emoji: str
    ) -> None:
        result = formatter._get_status_emoji(status)
        assert result == expected_emoji
