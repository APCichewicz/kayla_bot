"""Formats data into Discord-friendly messages and embeds."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from models import ReminderType, Todo, TodoStatus


class MessageFormatter:
    """Converts application data into formatted Discord messages."""

    def __init__(self, timezone: str = "UTC") -> None:
        """
        Initialize the message formatter.

        Args:
            timezone: Timezone to use for displaying dates
        """
        self._timezone = ZoneInfo(timezone)

    def format_todo(self, todo: Todo) -> dict[str, Any]:
        """
        Format a single todo as a Discord embed.

        Args:
            todo: Todo to format

        Returns:
            Discord embed dictionary
        """
        status_emoji = self._get_status_emoji(todo.status)
        fields = [
            {
                "name": "Status",
                "value": f"{status_emoji} {todo.status.value}",
                "inline": True,
            },
        ]

        if todo.due_date:
            fields.append(
                {
                    "name": "Due",
                    "value": self._format_datetime(todo.due_date),
                    "inline": True,
                }
            )

        if todo.is_recurring:
            fields.append(
                {
                    "name": "Repeats",
                    "value": todo.get_repeat_description() or "Yes",
                    "inline": True,
                }
            )

        if todo.description:
            fields.append(
                {
                    "name": "Description",
                    "value": todo.description,
                    "inline": False,
                }
            )

        return {
            "title": todo.title,
            "color": self._get_status_color(todo.status),
            "fields": fields,
            "footer": {"text": f"ID: {todo.id}"},
            "timestamp": todo.updated_at.isoformat(),
        }

    def format_todo_list(self, todos: list[Todo]) -> dict[str, Any]:
        """
        Format a list of todos as a Discord embed.

        Args:
            todos: List of todos to format

        Returns:
            Discord embed dictionary with numbered list
        """
        if not todos:
            return {
                "title": "Your Todos",
                "description": "No todos found.",
                "color": 0x95A5A6,
            }

        lines = []
        for i, todo in enumerate(todos, start=1):
            status_emoji = self._get_status_emoji(todo.status)
            due_str = (
                f" - Due: {self._format_datetime(todo.due_date)}"
                if todo.due_date
                else ""
            )
            repeat_str = (
                f" [{todo.get_repeat_description()}]" if todo.is_recurring else ""
            )
            lines.append(f"{i}. {status_emoji} **{todo.title}**{due_str}{repeat_str}")

        return {
            "title": "Your Todos",
            "description": "\n".join(lines),
            "color": 0x3498DB,
            "footer": {"text": f"{len(todos)} todo(s)"},
        }

    def format_reminder(
        self, todos: list[Todo], reminder_type: ReminderType
    ) -> dict[str, Any]:
        """
        Format a reminder notification with multiple todos.

        Args:
            todos: List of todos to include in reminder
            reminder_type: Type of reminder (overdue, upcoming, etc.)

        Returns:
            Discord embed dictionary for reminder
        """
        color, title = self._get_reminder_style(reminder_type)

        lines = []
        for todo in todos:
            due_str = (
                f" (Due: {self._format_datetime(todo.due_date)})"
                if todo.due_date
                else ""
            )
            lines.append(f"• **{todo.title}**{due_str}")

        return {
            "title": title,
            "description": "\n".join(lines) if lines else "No tasks.",
            "color": color,
            "footer": {"text": f"{len(todos)} task(s)"},
        }

    def format_error(self, error_message: str) -> str:
        """
        Format an error message for display.

        Args:
            error_message: Error message to format

        Returns:
            Formatted error message
        """
        return f"❌ {error_message}"

    def format_success(self, success_message: str) -> str:
        """
        Format a success message for display.

        Args:
            success_message: Success message to format

        Returns:
            Formatted success message
        """
        return f"✅ {success_message}"

    def format_help(self) -> dict[str, Any]:
        """
        Generate help message with available commands.

        Returns:
            Discord embed with command documentation
        """
        return {
            "title": "Todo Bot Help",
            "description": "Manage your tasks through a conversational interface.",
            "color": 0x9B59B6,
            "fields": [
                {
                    "name": "Getting Started",
                    "value": "Type `!todo` to start a conversation with the bot.",
                    "inline": False,
                },
                {
                    "name": "Available Actions",
                    "value": (
                        "**create** - Create a new todo\n"
                        "**list** - View all your todos\n"
                        "**update** - Modify an existing todo\n"
                        "**delete** - Remove a todo\n"
                        "**complete** - Mark a todo as done\n"
                        "**cancel** - Cancel the current conversation"
                    ),
                    "inline": False,
                },
                {
                    "name": "Create Flow",
                    "value": (
                        "1. Select **create**\n"
                        "2. Enter the title\n"
                        "3. Enter description (or 'skip')\n"
                        "4. Enter due date (or 'skip')"
                    ),
                    "inline": True,
                },
                {
                    "name": "Update/Delete/Complete Flow",
                    "value": (
                        "1. Select the action\n"
                        "2. Choose a task by number\n"
                        "3. For update: select field and enter new value"
                    ),
                    "inline": True,
                },
                {
                    "name": "Due Date Examples",
                    "value": (
                        "`tomorrow 2pm`\n`in 3 hours`\n`2024-12-25`\n`next monday`"
                    ),
                    "inline": False,
                },
            ],
            "footer": {"text": "Type 'cancel' at any time to abort."},
        }

    def _format_datetime(self, dt: datetime | None) -> str:
        """
        Format a datetime in a human-readable way.

        Args:
            dt: Datetime to format

        Returns:
            Formatted string (e.g., "Today at 2:00 PM", "Tomorrow at 9:00 AM")
        """
        if dt is None:
            return "No date"

        local_dt = dt.astimezone(self._timezone)
        now = datetime.now(self._timezone)
        today = now.date()
        dt_date = local_dt.date()

        time_str = local_dt.strftime("%-I:%M %p")

        if dt_date == today:
            return f"Today at {time_str}"

        tomorrow = today.replace(day=today.day + 1)
        if dt_date == tomorrow:
            return f"Tomorrow at {time_str}"

        yesterday = today.replace(day=today.day - 1)
        if dt_date == yesterday:
            return f"Yesterday at {time_str}"

        if (dt_date - today).days <= 7 and (dt_date - today).days > 0:
            return f"{local_dt.strftime('%A')} at {time_str}"

        return local_dt.strftime("%b %d, %Y at %-I:%M %p")

    def _get_status_emoji(self, status: TodoStatus) -> str:
        """
        Get emoji representation of todo status.

        Args:
            status: Todo status

        Returns:
            Emoji string
        """
        emoji_map = {
            TodoStatus.TODO: "☐",
            TodoStatus.IN_PROGRESS: "◐",
            TodoStatus.DONE: "☑",
        }
        return emoji_map.get(status, "☐")

    def _get_status_color(self, status: TodoStatus) -> int:
        """
        Get embed color based on todo status.

        Args:
            status: Todo status

        Returns:
            Color as integer
        """
        color_map = {
            TodoStatus.TODO: 0x3498DB,
            TodoStatus.IN_PROGRESS: 0xF1C40F,
            TodoStatus.DONE: 0x2ECC71,
        }
        return color_map.get(status, 0x3498DB)

    def _get_reminder_style(self, reminder_type: ReminderType) -> tuple[int, str]:
        """
        Get color and title for reminder type.

        Args:
            reminder_type: Type of reminder

        Returns:
            Tuple of (color, title)
        """
        styles = {
            ReminderType.OVERDUE_TODAY: (0xE74C3C, "⚠️ Overdue Tasks"),
            ReminderType.OVERDUE_YESTERDAY: (
                0xC0392B,
                "🚨 Tasks Overdue Since Yesterday",
            ),
            ReminderType.DUE_IN_5MIN: (0xE67E22, "⏰ Due in 5 Minutes!"),
            ReminderType.DUE_IN_HOUR: (0xF1C40F, "📢 Due in 1 Hour"),
            ReminderType.DUE_IN_DAY: (0x3498DB, "📅 Due Tomorrow"),
        }
        return styles.get(reminder_type, (0x95A5A6, "Reminder"))
