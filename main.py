"""Main entry point for the Discord todo bot."""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from typing import Any

from config import Config
from conversation_handler import ConversationHandler
from discord_bot import DiscordBot
from message_formatter import MessageFormatter
from reminder_scheduler import ReminderScheduler
from reminder_service import ReminderService
from todo_service import TodoService
from vikunja_client import VikunjaClient

logger = logging.getLogger(__name__)


def setup_logging(log_level: str) -> None:
    """Configure logging for the application.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR)
    """
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler()],
    )


async def main() -> None:
    """Initialize and start the Discord bot."""
    config = Config.from_env()
    config.validate()

    setup_logging(config.log_level)
    logger.info("Starting todo bot...")

    vikunja_client = VikunjaClient(
        api_url=config.vikunja_api_url, timeout=config.vikunja_timeout_seconds
    )

    todo_service = TodoService(
        vikunja_client=vikunja_client,
        vikunja_token=config.vikunja_token,
        default_project_id=config.vikunja_default_project_id,
    )

    reminder_service = ReminderService(
        vikunja_client=vikunja_client,
        vikunja_token=config.vikunja_token,
        project_id=config.vikunja_default_project_id,
        timezone=config.timezone,
    )

    conversation_handler = ConversationHandler(
        command_prefix=config.discord_command_prefix,
        timezone=config.timezone,
    )

    message_formatter = MessageFormatter(timezone=config.timezone)

    discord_bot: DiscordBot | None = None
    shutdown_event = asyncio.Event()

    def signal_handler(*_: Any) -> None:
        logger.info("Received shutdown signal")
        shutdown_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)

    async def send_reminder_callback(todos: list[Any], reminder_type: Any) -> None:
        if discord_bot is not None:
            await discord_bot.send_reminder(todos, reminder_type)

    try:
        reminder_scheduler = ReminderScheduler(
            reminder_service=reminder_service,
            send_callback=send_reminder_callback,
            quiet_hours_start=config.quiet_hours_start,
            quiet_hours_end=config.quiet_hours_end,
            cron_5min=config.reminder_5min_cron,
            cron_1hour=config.reminder_1hour_cron,
            cron_1day=config.reminder_1day_cron,
            cron_overdue=config.reminder_overdue_cron,
        )

        discord_bot = DiscordBot(
            config=config,
            todo_service=todo_service,
            conversation_handler=conversation_handler,
            message_formatter=message_formatter,
            reminder_scheduler=reminder_scheduler,
        )

        bot_task = asyncio.create_task(discord_bot.start())
        shutdown_task = asyncio.create_task(shutdown_event.wait())

        done, pending = await asyncio.wait(
            [bot_task, shutdown_task], return_when=asyncio.FIRST_COMPLETED
        )

        for task in pending:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
    except Exception:
        logger.exception("Fatal error in main")
        sys.exit(1)
    finally:
        logger.info("Shutting down...")
        if discord_bot is not None:
            await discord_bot.stop()
        await vikunja_client.close()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())
