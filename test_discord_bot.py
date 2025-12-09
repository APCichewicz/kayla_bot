"""Tests for DiscordBot."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from config import Config
from conversation_handler import Action, ConversationHandler, ConversationState
from discord_bot import DiscordBot
from message_formatter import MessageFormatter
from models import ReminderType, Todo, TodoStatus
from reminder_scheduler import ReminderScheduler
from todo_service import TodoService


@pytest.fixture
def mock_config() -> Config:
    return Config(
        discord_bot_token="test-token",
        discord_command_prefix="!todo",
        vikunja_api_url="https://vikunja.example.com",
        vikunja_token="test-vikunja-token",
        vikunja_default_project_id="123",
        vikunja_timeout_seconds=30,
        reminder_5min_cron="*/5 * * * *",
        reminder_1hour_cron="0 * * * *",
        reminder_1day_cron="0 9 * * *",
        reminder_overdue_cron="0 0 * * *",
        quiet_hours_start=22,
        quiet_hours_end=8,
        timezone="UTC",
        log_level="INFO",
    )


@pytest.fixture
def mock_todo_service() -> MagicMock:
    service = MagicMock(spec=TodoService)
    service.create_todo = AsyncMock()
    service.list_todos = AsyncMock(return_value=[])
    service.update_todo = AsyncMock()
    service.delete_todo = AsyncMock()
    service.complete_todo = AsyncMock()
    return service


@pytest.fixture
def mock_conversation_handler() -> MagicMock:
    handler = MagicMock(spec=ConversationHandler)
    handler.start_conversation = MagicMock(return_value="Welcome!")
    handler.handle_message = MagicMock(return_value=("Response", False))
    handler.get_conversation = MagicMock(return_value=None)
    handler.end_conversation = MagicMock()
    handler.set_task_list = MagicMock(return_value="Task list")
    return handler


@pytest.fixture
def mock_message_formatter() -> MagicMock:
    formatter = MagicMock(spec=MessageFormatter)
    formatter.format_todo = MagicMock(
        return_value={"title": "Todo", "description": "Test"}
    )
    formatter.format_todo_list = MagicMock(
        return_value={"title": "Todos", "description": "List"}
    )
    formatter.format_reminder = MagicMock(
        return_value={"title": "Reminder", "description": "Test"}
    )
    formatter.format_error = MagicMock(return_value="Error message")
    formatter.format_success = MagicMock(return_value="Success message")
    return formatter


@pytest.fixture
def mock_reminder_scheduler() -> MagicMock:
    scheduler = MagicMock(spec=ReminderScheduler)
    scheduler.start = AsyncMock()
    scheduler.stop = AsyncMock()
    return scheduler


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
def discord_bot(
    mock_config: Config,
    mock_todo_service: MagicMock,
    mock_conversation_handler: MagicMock,
    mock_message_formatter: MagicMock,
    mock_reminder_scheduler: MagicMock,
) -> DiscordBot:
    with patch("discord_bot.discord"):
        with patch("discord_bot.commands"):
            bot = DiscordBot(
                config=mock_config,
                todo_service=mock_todo_service,
                conversation_handler=mock_conversation_handler,
                message_formatter=mock_message_formatter,
                reminder_scheduler=mock_reminder_scheduler,
            )
            return bot


class TestDiscordBotInit:
    def test_init_stores_dependencies(
        self,
        mock_config: Config,
        mock_todo_service: MagicMock,
        mock_conversation_handler: MagicMock,
        mock_message_formatter: MagicMock,
        mock_reminder_scheduler: MagicMock,
    ) -> None:
        with patch("discord_bot.discord"):
            with patch("discord_bot.commands"):
                bot = DiscordBot(
                    config=mock_config,
                    todo_service=mock_todo_service,
                    conversation_handler=mock_conversation_handler,
                    message_formatter=mock_message_formatter,
                    reminder_scheduler=mock_reminder_scheduler,
                )

                assert bot._config is mock_config
                assert bot._todo_service is mock_todo_service
                assert bot._conversation_handler is mock_conversation_handler
                assert bot._message_formatter is mock_message_formatter
                assert bot._reminder_scheduler is mock_reminder_scheduler


class TestOnMessage:
    @pytest.mark.asyncio
    async def test_ignores_bot_messages(self, discord_bot: DiscordBot) -> None:
        message = MagicMock()
        message.author.bot = True

        await discord_bot.on_message(message)

        discord_bot._conversation_handler.start_conversation.assert_not_called()

    @pytest.mark.asyncio
    async def test_starts_conversation_on_command(
        self, discord_bot: DiscordBot
    ) -> None:
        message = MagicMock()
        message.author.bot = False
        message.author.id = 12345
        message.content = "!todo"
        message.channel.send = AsyncMock()

        await discord_bot.on_message(message)

        discord_bot._conversation_handler.start_conversation.assert_called_once_with(
            "12345"
        )
        message.channel.send.assert_called_once_with("Welcome!")

    @pytest.mark.asyncio
    async def test_ignores_message_without_conversation(
        self, discord_bot: DiscordBot
    ) -> None:
        message = MagicMock()
        message.author.bot = False
        message.author.id = 12345
        message.content = "hello"
        message.channel.send = AsyncMock()
        discord_bot._conversation_handler.get_conversation.return_value = None

        await discord_bot.on_message(message)

        message.channel.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_handles_message_in_conversation(
        self, discord_bot: DiscordBot
    ) -> None:
        message = MagicMock()
        message.author.bot = False
        message.author.id = 12345
        message.content = "create"
        message.channel.send = AsyncMock()

        ctx = MagicMock()
        ctx.state = ConversationState.AWAITING_ACTION
        discord_bot._conversation_handler.get_conversation.return_value = ctx
        discord_bot._conversation_handler.handle_message.return_value = (
            "What is the title?",
            False,
        )

        await discord_bot.on_message(message)

        discord_bot._conversation_handler.handle_message.assert_called_once_with(
            "12345", "create"
        )
        message.channel.send.assert_called_once_with("What is the title?")

    @pytest.mark.asyncio
    async def test_fetches_task_list_when_needed(
        self, discord_bot: DiscordBot, sample_todo: Todo
    ) -> None:
        message = MagicMock()
        message.author.bot = False
        message.author.id = 12345
        message.content = "update"
        message.channel.send = AsyncMock()

        ctx = MagicMock()
        ctx.state = ConversationState.AWAITING_ACTION
        discord_bot._conversation_handler.get_conversation.return_value = ctx
        discord_bot._conversation_handler.handle_message.return_value = (
            "NEEDS_TASK_LIST",
            False,
        )
        discord_bot._todo_service.list_todos.return_value = [sample_todo]

        await discord_bot.on_message(message)

        discord_bot._todo_service.list_todos.assert_called_once_with(
            include_completed=False
        )
        discord_bot._conversation_handler.set_task_list.assert_called_once()


class TestExecuteAction:
    @pytest.mark.asyncio
    async def test_execute_create_action(
        self, discord_bot: DiscordBot, sample_todo: Todo
    ) -> None:
        message = MagicMock()
        message.channel.send = AsyncMock()

        ctx = MagicMock()
        ctx.action = Action.CREATE
        ctx.data = {
            "title": "New Task",
            "description": "Description",
            "due_date": datetime.now(ZoneInfo("UTC")),
        }
        ctx.state = ConversationState.COMPLETED

        discord_bot._todo_service.create_todo.return_value = sample_todo

        await discord_bot._execute_action(message, "12345", ctx)

        discord_bot._todo_service.create_todo.assert_called_once()
        discord_bot._message_formatter.format_todo.assert_called_once_with(sample_todo)

    @pytest.mark.asyncio
    async def test_execute_list_action(
        self, discord_bot: DiscordBot, sample_todo: Todo
    ) -> None:
        message = MagicMock()
        message.channel.send = AsyncMock()

        ctx = MagicMock()
        ctx.action = Action.LIST
        ctx.data = {}
        ctx.state = ConversationState.COMPLETED

        discord_bot._todo_service.list_todos.return_value = [sample_todo]

        await discord_bot._execute_action(message, "12345", ctx)

        discord_bot._todo_service.list_todos.assert_called_once()
        discord_bot._message_formatter.format_todo_list.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_list_action_empty(self, discord_bot: DiscordBot) -> None:
        message = MagicMock()
        message.channel.send = AsyncMock()

        ctx = MagicMock()
        ctx.action = Action.LIST
        ctx.data = {}
        ctx.state = ConversationState.COMPLETED

        discord_bot._todo_service.list_todos.return_value = []

        await discord_bot._execute_action(message, "12345", ctx)

        message.channel.send.assert_called_with("No todos found.")

    @pytest.mark.asyncio
    async def test_execute_update_action(
        self, discord_bot: DiscordBot, sample_todo: Todo
    ) -> None:
        message = MagicMock()
        message.channel.send = AsyncMock()

        ctx = MagicMock()
        ctx.action = Action.UPDATE
        ctx.data = {
            "selected_task": sample_todo,
            "update_field": "title",
            "update_value": "Updated Title",
        }
        ctx.state = ConversationState.COMPLETED

        discord_bot._todo_service.update_todo.return_value = sample_todo

        await discord_bot._execute_action(message, "12345", ctx)

        discord_bot._todo_service.update_todo.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_delete_action(
        self, discord_bot: DiscordBot, sample_todo: Todo
    ) -> None:
        message = MagicMock()
        message.channel.send = AsyncMock()

        ctx = MagicMock()
        ctx.action = Action.DELETE
        ctx.data = {"selected_task": sample_todo}
        ctx.state = ConversationState.COMPLETED

        discord_bot._todo_service.delete_todo.return_value = True

        await discord_bot._execute_action(message, "12345", ctx)

        discord_bot._todo_service.delete_todo.assert_called_once_with(sample_todo.id)

    @pytest.mark.asyncio
    async def test_execute_complete_action(
        self, discord_bot: DiscordBot, sample_todo: Todo
    ) -> None:
        message = MagicMock()
        message.channel.send = AsyncMock()

        ctx = MagicMock()
        ctx.action = Action.COMPLETE
        ctx.data = {"selected_task": sample_todo}
        ctx.state = ConversationState.COMPLETED

        discord_bot._todo_service.complete_todo.return_value = sample_todo

        await discord_bot._execute_action(message, "12345", ctx)

        discord_bot._todo_service.complete_todo.assert_called_once_with(sample_todo.id)

    @pytest.mark.asyncio
    async def test_execute_action_handles_error(self, discord_bot: DiscordBot) -> None:
        message = MagicMock()
        message.channel.send = AsyncMock()

        ctx = MagicMock()
        ctx.action = Action.CREATE
        ctx.data = {"title": "New Task"}
        ctx.state = ConversationState.COMPLETED

        discord_bot._todo_service.create_todo.side_effect = Exception("API Error")

        await discord_bot._execute_action(message, "12345", ctx)

        discord_bot._message_formatter.format_error.assert_called_once()


class TestSendReminder:
    @pytest.mark.asyncio
    async def test_send_reminder_empty_list(self, discord_bot: DiscordBot) -> None:
        await discord_bot.send_reminder([], ReminderType.DUE_IN_5MIN)

        discord_bot._message_formatter.format_reminder.assert_not_called()

    @pytest.mark.asyncio
    async def test_send_reminder_formats_message(
        self, discord_bot: DiscordBot, sample_todo: Todo
    ) -> None:
        discord_bot._bot.guilds = []

        await discord_bot.send_reminder([sample_todo], ReminderType.DUE_IN_5MIN)

        discord_bot._message_formatter.format_reminder.assert_called_once_with(
            [sample_todo], ReminderType.DUE_IN_5MIN
        )


class TestStartStop:
    @pytest.mark.asyncio
    async def test_start_starts_scheduler(self, discord_bot: DiscordBot) -> None:
        discord_bot._bot.start = AsyncMock()

        await discord_bot.start()

        discord_bot._reminder_scheduler.start.assert_called_once()

    @pytest.mark.asyncio
    async def test_stop_stops_scheduler(self, discord_bot: DiscordBot) -> None:
        discord_bot._bot.close = AsyncMock()

        await discord_bot.stop()

        discord_bot._reminder_scheduler.stop.assert_called_once()
        discord_bot._bot.close.assert_called_once()
