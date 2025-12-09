"""Tests for ConversationHandler."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from conversation_handler import (
    Action,
    ConversationContext,
    ConversationHandler,
    ConversationState,
)
from models import Todo, TodoStatus


@pytest.fixture
def handler() -> ConversationHandler:
    return ConversationHandler(command_prefix="!todo", timeout_seconds=300)


@pytest.fixture
def sample_todo() -> Todo:
    now = datetime.now(ZoneInfo("UTC"))
    return Todo(
        id="1",
        title="Test Task",
        description="Test description",
        due_date=now + timedelta(hours=1),
        status=TodoStatus.TODO,
        project_id="123",
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def sample_todos() -> list[Todo]:
    now = datetime.now(ZoneInfo("UTC"))
    return [
        Todo(
            id="1",
            title="First Task",
            description=None,
            due_date=now + timedelta(hours=1),
            status=TodoStatus.TODO,
            project_id="123",
            created_at=now,
            updated_at=now,
        ),
        Todo(
            id="2",
            title="Second Task",
            description="Description",
            due_date=now + timedelta(days=1),
            status=TodoStatus.IN_PROGRESS,
            project_id="123",
            created_at=now,
            updated_at=now,
        ),
    ]


class TestConversationContextExpiry:
    def test_not_expired_within_timeout(self) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        ctx = ConversationContext(
            user_id="123",
            state=ConversationState.AWAITING_ACTION,
            action=None,
            data={},
            started_at=now,
            last_activity=now,
        )

        assert ctx.is_expired(timeout_seconds=60) is False

    def test_expired_after_timeout(self) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        past = now - timedelta(seconds=120)
        ctx = ConversationContext(
            user_id="123",
            state=ConversationState.AWAITING_ACTION,
            action=None,
            data={},
            started_at=past,
            last_activity=past,
        )

        assert ctx.is_expired(timeout_seconds=60) is True

    def test_update_activity_refreshes_timestamp(self) -> None:
        past = datetime.now(ZoneInfo("UTC")) - timedelta(seconds=120)
        ctx = ConversationContext(
            user_id="123",
            state=ConversationState.AWAITING_ACTION,
            action=None,
            data={},
            started_at=past,
            last_activity=past,
        )

        ctx.update_activity()

        assert ctx.is_expired(timeout_seconds=60) is False


class TestConversationHandlerInit:
    def test_init_stores_config(self) -> None:
        handler = ConversationHandler(command_prefix="!test", timeout_seconds=120)

        assert handler._command_prefix == "!test"
        assert handler._timeout_seconds == 120
        assert handler._conversations == {}


class TestStartConversation:
    def test_creates_context_and_returns_menu(
        self, handler: ConversationHandler
    ) -> None:
        result = handler.start_conversation("user123")

        assert "What would you like to do?" in result
        assert "create" in result
        assert "list" in result

        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.state == ConversationState.AWAITING_ACTION


class TestHandleMessageNoConversation:
    def test_returns_error_when_no_conversation(
        self, handler: ConversationHandler
    ) -> None:
        response, is_complete = handler.handle_message("user123", "hello")

        assert "No active conversation" in response
        assert is_complete is False


class TestHandleMessageTimeout:
    def test_returns_timeout_when_expired(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        ctx.last_activity = datetime.now(ZoneInfo("UTC")) - timedelta(seconds=600)

        response, is_complete = handler.handle_message("user123", "hello")

        assert "timed out" in response
        assert is_complete is True
        assert handler.get_conversation("user123") is None


class TestHandleMessageCancel:
    def test_cancel_ends_conversation(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")

        response, is_complete = handler.handle_message("user123", "cancel")

        assert "cancelled" in response
        assert is_complete is True
        assert handler.get_conversation("user123") is None


class TestActionSelection:
    @pytest.mark.parametrize(
        "input_msg,expected_action",
        [
            ("1", Action.CREATE),
            ("create", Action.CREATE),
            ("2", Action.LIST),
            ("list", Action.LIST),
            ("3", Action.UPDATE),
            ("update", Action.UPDATE),
            ("4", Action.DELETE),
            ("delete", Action.DELETE),
            ("5", Action.COMPLETE),
            ("complete", Action.COMPLETE),
        ],
    )
    def test_valid_action_selection(
        self, handler: ConversationHandler, input_msg: str, expected_action: str
    ) -> None:
        handler.start_conversation("user123")

        handler.handle_message("user123", input_msg)

        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.action == expected_action

    def test_invalid_action_reprompts(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")

        response, is_complete = handler.handle_message("user123", "invalid")

        assert "Invalid action" in response
        assert is_complete is False

    def test_list_action_completes_immediately(
        self, handler: ConversationHandler
    ) -> None:
        handler.start_conversation("user123")

        response, is_complete = handler.handle_message("user123", "list")

        assert "Fetching" in response
        assert is_complete is True


class TestCreateFlow:
    def test_create_prompts_for_title(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")

        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.state == ConversationState.AWAITING_TITLE

    def test_empty_title_reprompts(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")

        response, is_complete = handler.handle_message("user123", "   ")

        assert "cannot be empty" in response
        assert is_complete is False

    def test_long_title_reprompts(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")

        response, is_complete = handler.handle_message("user123", "x" * 300)

        assert "too long" in response
        assert is_complete is False

    def test_title_moves_to_description(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")

        response, is_complete = handler.handle_message("user123", "My Task")

        assert "description" in response.lower()
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.data["title"] == "My Task"
        assert ctx.state == ConversationState.AWAITING_DESCRIPTION

    def test_description_skip_moves_to_due_date(
        self, handler: ConversationHandler
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")

        response, is_complete = handler.handle_message("user123", "skip")

        assert "due" in response.lower()
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.data["description"] is None
        assert ctx.state == ConversationState.AWAITING_DUE_DATE

    def test_due_date_skip_moves_to_recurrence(
        self, handler: ConversationHandler
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")
        handler.handle_message("user123", "skip")

        response, is_complete = handler.handle_message("user123", "skip")

        assert "repeat" in response.lower()
        assert is_complete is False
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.state == ConversationState.AWAITING_RECURRENCE

    def test_due_date_parses_tomorrow_moves_to_recurrence(
        self, handler: ConversationHandler
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")
        handler.handle_message("user123", "A description")

        response, is_complete = handler.handle_message("user123", "tomorrow")

        assert "repeat" in response.lower()
        assert is_complete is False
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.data["due_date"] is not None
        assert ctx.state == ConversationState.AWAITING_RECURRENCE

    def test_invalid_due_date_reprompts(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")
        handler.handle_message("user123", "skip")

        response, is_complete = handler.handle_message("user123", "not a date")

        assert "Could not parse" in response
        assert is_complete is False

    def test_recurrence_skip_completes(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")
        handler.handle_message("user123", "skip")
        handler.handle_message("user123", "skip")

        response, is_complete = handler.handle_message("user123", "no")

        assert "created" in response.lower()
        assert is_complete is True
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.data["repeat_after"] == 0

    def test_recurrence_daily_completes(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")
        handler.handle_message("user123", "skip")
        handler.handle_message("user123", "tomorrow")

        response, is_complete = handler.handle_message("user123", "daily")

        assert "created" in response.lower()
        assert is_complete is True
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.data["repeat_after"] == 86400
        assert ctx.data["repeat_mode"] == 0

    def test_recurrence_weekly_completes(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")
        handler.handle_message("user123", "skip")
        handler.handle_message("user123", "tomorrow")

        response, is_complete = handler.handle_message("user123", "weekly")

        assert "created" in response.lower()
        assert is_complete is True
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.data["repeat_after"] == 86400 * 7

    def test_recurrence_monthly_completes(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")
        handler.handle_message("user123", "skip")
        handler.handle_message("user123", "tomorrow")

        response, is_complete = handler.handle_message("user123", "monthly")

        assert "created" in response.lower()
        assert is_complete is True
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.data["repeat_mode"] == 1

    def test_recurrence_every_n_days(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")
        handler.handle_message("user123", "skip")
        handler.handle_message("user123", "tomorrow")

        response, is_complete = handler.handle_message("user123", "every 3 days")

        assert "created" in response.lower()
        assert is_complete is True
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.data["repeat_after"] == 86400 * 3

    def test_invalid_recurrence_reprompts(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "create")
        handler.handle_message("user123", "My Task")
        handler.handle_message("user123", "skip")
        handler.handle_message("user123", "tomorrow")

        response, is_complete = handler.handle_message("user123", "not valid")

        assert "Could not parse" in response
        assert is_complete is False


class TestUpdateFlow:
    def test_update_needs_task_list(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")

        response, is_complete = handler.handle_message("user123", "update")

        assert response == "NEEDS_TASK_LIST"
        assert is_complete is False

    def test_task_selection_invalid_reprompts(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "update")
        handler.set_task_list("user123", sample_todos)

        response, is_complete = handler.handle_message("user123", "99")

        assert "Invalid selection" in response
        assert is_complete is False

    def test_task_selection_valid_moves_to_field(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "update")
        handler.set_task_list("user123", sample_todos)

        response, is_complete = handler.handle_message("user123", "1")

        assert "title" in response.lower()
        assert "description" in response.lower()
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.state == ConversationState.AWAITING_UPDATE_FIELD

    def test_field_selection_moves_to_value(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "update")
        handler.set_task_list("user123", sample_todos)
        handler.handle_message("user123", "1")

        response, is_complete = handler.handle_message("user123", "title")

        assert "Enter the new title" in response
        ctx = handler.get_conversation("user123")
        assert ctx is not None
        assert ctx.state == ConversationState.AWAITING_UPDATE_VALUE

    def test_update_value_completes(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "update")
        handler.set_task_list("user123", sample_todos)
        handler.handle_message("user123", "1")
        handler.handle_message("user123", "title")

        response, is_complete = handler.handle_message("user123", "New Title")

        assert "updated" in response.lower()
        assert is_complete is True


class TestDeleteFlow:
    def test_delete_needs_task_list(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")

        response, is_complete = handler.handle_message("user123", "delete")

        assert response == "NEEDS_TASK_LIST"

    def test_delete_selection_asks_confirmation(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "delete")
        handler.set_task_list("user123", sample_todos)

        response, is_complete = handler.handle_message("user123", "1")

        assert "Are you sure" in response
        assert is_complete is False

    def test_delete_confirmation_yes_completes(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "delete")
        handler.set_task_list("user123", sample_todos)
        handler.handle_message("user123", "1")

        response, is_complete = handler.handle_message("user123", "yes")

        assert "deleted" in response.lower()
        assert is_complete is True

    def test_delete_confirmation_no_cancels(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "delete")
        handler.set_task_list("user123", sample_todos)
        handler.handle_message("user123", "1")

        response, is_complete = handler.handle_message("user123", "no")

        assert "cancelled" in response.lower()
        assert is_complete is True


class TestCompleteFlow:
    def test_complete_needs_task_list(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")

        response, is_complete = handler.handle_message("user123", "complete")

        assert response == "NEEDS_TASK_LIST"

    def test_complete_selection_finishes(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        handler.start_conversation("user123")
        handler.handle_message("user123", "complete")
        handler.set_task_list("user123", sample_todos)

        response, is_complete = handler.handle_message("user123", "1")

        assert "complete" in response.lower()
        assert is_complete is True


class TestParseDueDate:
    def test_parse_today(self, handler: ConversationHandler) -> None:
        result = handler._parse_due_date("today")

        assert result is not None
        assert result.hour == 23
        assert result.minute == 59

    def test_parse_tomorrow(self, handler: ConversationHandler) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        result = handler._parse_due_date("tomorrow")

        assert result is not None
        assert result.date() == (now + timedelta(days=1)).date()

    def test_parse_in_hours(self, handler: ConversationHandler) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        result = handler._parse_due_date("in 3 hours")

        assert result is not None
        diff = (result - now).total_seconds()
        assert 10700 < diff < 10900

    def test_parse_in_days(self, handler: ConversationHandler) -> None:
        now = datetime.now(ZoneInfo("UTC"))
        result = handler._parse_due_date("in 2 days")

        assert result is not None
        diff = (result - now).total_seconds()
        assert 172700 < diff < 172900

    def test_parse_tomorrow_with_time(self, handler: ConversationHandler) -> None:
        result = handler._parse_due_date("tomorrow 2pm")

        assert result is not None
        assert result.hour == 14

    def test_parse_iso_date(self, handler: ConversationHandler) -> None:
        result = handler._parse_due_date("2025-06-15")

        assert result is not None
        assert result.year == 2025
        assert result.month == 6
        assert result.day == 15

    def test_parse_iso_datetime(self, handler: ConversationHandler) -> None:
        result = handler._parse_due_date("2025-06-15 14:30")

        assert result is not None
        assert result.hour == 14
        assert result.minute == 30

    def test_parse_invalid_returns_none(self, handler: ConversationHandler) -> None:
        result = handler._parse_due_date("not a date")

        assert result is None


class TestSetTaskList:
    def test_set_task_list_returns_formatted(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        handler.start_conversation("user123")

        result = handler.set_task_list("user123", sample_todos)

        assert "Select a task" in result
        assert "1. First Task" in result
        assert "2. Second Task" in result

    def test_set_task_list_empty_returns_message(
        self, handler: ConversationHandler
    ) -> None:
        handler.start_conversation("user123")

        result = handler.set_task_list("user123", [])

        assert "No tasks found" in result

    def test_set_task_list_no_conversation(
        self, handler: ConversationHandler, sample_todos: list[Todo]
    ) -> None:
        result = handler.set_task_list("user123", sample_todos)

        assert "No active conversation" in result


class TestCleanupExpiredConversations:
    def test_removes_expired_conversations(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user1")
        handler.start_conversation("user2")

        ctx1 = handler.get_conversation("user1")
        assert ctx1 is not None
        ctx1.last_activity = datetime.now(ZoneInfo("UTC")) - timedelta(seconds=600)

        handler.cleanup_expired_conversations()

        assert handler.get_conversation("user1") is None
        assert handler.get_conversation("user2") is not None


class TestEndConversation:
    def test_end_removes_conversation(self, handler: ConversationHandler) -> None:
        handler.start_conversation("user123")

        handler.end_conversation("user123")

        assert handler.get_conversation("user123") is None

    def test_end_nonexistent_is_safe(self, handler: ConversationHandler) -> None:
        handler.end_conversation("nonexistent")


class TestGetActionMenu:
    def test_contains_all_actions(self, handler: ConversationHandler) -> None:
        menu = handler.get_action_menu()

        assert "create" in menu
        assert "list" in menu
        assert "update" in menu
        assert "delete" in menu
        assert "complete" in menu
        assert "cancel" in menu
