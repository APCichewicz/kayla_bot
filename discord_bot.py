"""Discord bot client and event handlers."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import discord
from discord.ext import commands

from config import Config
from conversation_handler import Action, ConversationHandler, ConversationState
from message_formatter import MessageFormatter
from models import ReminderType, Todo
from reminder_scheduler import ReminderScheduler
from todo_service import TodoService

logger = logging.getLogger(__name__)


class DiscordBot:
    """Main Discord bot that handles messages and coordinates services."""

    def __init__(
        self,
        config: Config,
        todo_service: TodoService,
        conversation_handler: ConversationHandler,
        message_formatter: MessageFormatter,
        reminder_scheduler: ReminderScheduler,
    ) -> None:
        """
        Initialize the Discord bot.

        Args:
            config: Application configuration
            todo_service: Service for todo operations
            conversation_handler: Handler for conversational flows
            message_formatter: Formatter for Discord responses
            reminder_scheduler: Scheduler for reminder jobs
        """
        self._config = config
        self._todo_service = todo_service
        self._conversation_handler = conversation_handler
        self._message_formatter = message_formatter
        self._reminder_scheduler = reminder_scheduler

        intents = discord.Intents.default()
        intents.message_content = True
        intents.dm_messages = True

        self._bot = commands.Bot(
            command_prefix=config.discord_command_prefix,
            intents=intents,
        )

        self._setup_events()

    def _setup_events(self) -> None:
        """Set up Discord event handlers."""

        @self._bot.event
        async def on_ready() -> None:
            await self.on_ready()

        @self._bot.event
        async def on_message(message: discord.Message) -> None:
            await self.on_message(message)

    async def start(self) -> None:
        """Start the Discord bot and connect to Discord."""
        await self._reminder_scheduler.start()
        logger.info("Starting Discord bot")
        await self._bot.start(self._config.discord_bot_token)

    async def stop(self) -> None:
        """Stop the bot and clean up resources."""
        logger.info("Stopping Discord bot")
        await self._reminder_scheduler.stop()
        await self._bot.close()

    async def on_ready(self) -> None:
        """Event handler called when bot successfully connects to Discord."""
        if self._bot.user:
            logger.info("Bot connected as %s", self._bot.user.name)
        logger.info("Connected to %d guilds", len(self._bot.guilds))

    async def on_message(self, message: discord.Message) -> None:
        """
        Event handler for incoming Discord messages.

        Args:
            message: Discord message object
        """
        if message.author.bot:
            return

        user_id = str(message.author.id)
        content = message.content.strip()

        if content.startswith(self._config.discord_command_prefix):
            response = self._conversation_handler.start_conversation(user_id)
            await self._send_message(message, response)
            return

        ctx = self._conversation_handler.get_conversation(user_id)
        if ctx is None:
            return

        response, is_complete = self._conversation_handler.handle_message(
            user_id, content
        )

        if response == "NEEDS_TASK_LIST":
            try:
                tasks = await self._todo_service.list_todos(include_completed=False)
                task_list_msg = self._conversation_handler.set_task_list(user_id, tasks)
                await self._send_message(message, task_list_msg)
            except Exception as e:
                logger.exception("Failed to fetch tasks")
                await self._send_message(
                    message, self._message_formatter.format_error(str(e))
                )
                self._conversation_handler.end_conversation(user_id)
            return

        await self._send_message(message, response)

        if is_complete:
            ctx = self._conversation_handler.get_conversation(user_id)
            if ctx is not None and ctx.state == ConversationState.COMPLETED:
                await self._execute_action(message, user_id, ctx)
            self._conversation_handler.end_conversation(user_id)

    async def _execute_action(
        self,
        message: discord.Message,
        user_id: str,
        ctx: Any,
    ) -> None:
        """
        Execute a completed action from conversation flow.

        Args:
            message: Discord message to reply to
            user_id: Discord user ID
            ctx: Conversation context with action and data
        """
        try:
            action = ctx.action
            data = ctx.data

            if action == Action.CREATE:
                title = str(data.get("title", ""))
                description = data.get("description")
                due_date = data.get("due_date")
                repeat_after = data.get("repeat_after", 0)
                repeat_mode = data.get("repeat_mode", 0)

                todo = await self._todo_service.create_todo(
                    title=title,
                    description=str(description) if description else None,
                    due_date=due_date if isinstance(due_date, datetime) else None,
                    repeat_after=int(repeat_after) if repeat_after else 0,
                    repeat_mode=int(repeat_mode) if repeat_mode else 0,
                )
                embed = self._message_formatter.format_todo(todo)
                await self._send_embed(
                    message, self._message_formatter.format_success("Todo created!")
                )
                await self._send_embed(message, embed)

            elif action == Action.LIST:
                todos = await self._todo_service.list_todos(include_completed=False)
                if not todos:
                    await self._send_message(message, "No todos found.")
                else:
                    embed = self._message_formatter.format_todo_list(todos)
                    await self._send_embed(message, embed)

            elif action == Action.UPDATE:
                selected_task = data.get("selected_task")
                update_field = data.get("update_field")
                update_value = data.get("update_value")

                if not isinstance(selected_task, Todo):
                    await self._send_message(message, "No task selected.")
                    return

                title_val: str | None = None
                desc_val: str | None = None
                due_val: datetime | None = None

                if update_field == "title":
                    title_val = str(update_value) if update_value else None
                elif update_field == "description":
                    desc_val = str(update_value) if update_value else None
                elif update_field == "due_date":
                    due_val = (
                        update_value if isinstance(update_value, datetime) else None
                    )

                updated = await self._todo_service.update_todo(
                    task_id=selected_task.id,
                    title=title_val,
                    description=desc_val,
                    due_date=due_val,
                )
                embed = self._message_formatter.format_todo(updated)
                await self._send_embed(
                    message, self._message_formatter.format_success("Todo updated!")
                )
                await self._send_embed(message, embed)

            elif action == Action.DELETE:
                selected_task = data.get("selected_task")
                if not isinstance(selected_task, Todo):
                    await self._send_message(message, "No task selected.")
                    return

                await self._todo_service.delete_todo(selected_task.id)
                await self._send_message(
                    message,
                    self._message_formatter.format_success(
                        f"Todo '{selected_task.title}' deleted!"
                    ),
                )

            elif action == Action.COMPLETE:
                selected_task = data.get("selected_task")
                if not isinstance(selected_task, Todo):
                    await self._send_message(message, "No task selected.")
                    return

                await self._todo_service.complete_todo(selected_task.id)
                await self._send_message(
                    message,
                    self._message_formatter.format_success(
                        f"Todo '{selected_task.title}' marked as complete!"
                    ),
                )

        except Exception as e:
            logger.exception("Failed to execute action %s", ctx.action)
            await self._send_message(
                message, self._message_formatter.format_error(str(e))
            )

    async def send_reminder(
        self, todos: list[Todo], reminder_type: ReminderType
    ) -> None:
        """
        Send a reminder message to the configured Discord user.

        Args:
            todos: List of todos to remind about
            reminder_type: Type of reminder being sent
        """
        if not todos:
            return

        embed_data = self._message_formatter.format_reminder(todos, reminder_type)
        embed = discord.Embed(
            title=embed_data.get("title", "Reminder"),
            description=embed_data.get("description", ""),
            color=embed_data.get("color", 0x0099FF),
        )

        if embed_data.get("fields"):
            for field_data in embed_data["fields"]:
                embed.add_field(
                    name=field_data.get("name", ""),
                    value=field_data.get("value", ""),
                    inline=field_data.get("inline", False),
                )

        if embed_data.get("footer"):
            embed.set_footer(text=embed_data["footer"].get("text", ""))

        for guild in self._bot.guilds:
            for channel in guild.text_channels:
                try:
                    await channel.send(embed=embed)
                    logger.info(
                        "Sent %s reminder to channel %s",
                        reminder_type.value,
                        channel.name,
                    )
                    return
                except discord.Forbidden:
                    continue

        logger.warning("Could not find a channel to send reminder")

    async def _send_message(self, message: discord.Message, text: str) -> None:
        """
        Send a message in response to a user message.

        Args:
            message: Discord message to reply to
            text: Message text to send
        """
        await message.channel.send(text)

    async def _send_embed(
        self, message: discord.Message, embed_data: dict[str, Any] | str
    ) -> None:
        """
        Send an embed or text message in response to a user message.

        Args:
            message: Discord message to reply to
            embed_data: Embed dictionary or plain text string
        """
        if isinstance(embed_data, str):
            await message.channel.send(embed_data)
            return

        embed = discord.Embed(
            title=embed_data.get("title", ""),
            description=embed_data.get("description", ""),
            color=embed_data.get("color", 0x0099FF),
        )

        if embed_data.get("fields"):
            for field_data in embed_data["fields"]:
                embed.add_field(
                    name=field_data.get("name", ""),
                    value=field_data.get("value", ""),
                    inline=field_data.get("inline", False),
                )

        if embed_data.get("footer"):
            embed.set_footer(text=embed_data["footer"].get("text", ""))

        await message.channel.send(embed=embed)

    @property
    def bot(self) -> commands.Bot:
        """Get the underlying discord.py bot instance."""
        return self._bot
