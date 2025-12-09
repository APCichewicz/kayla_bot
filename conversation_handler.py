"""Handles conversational flows for todo actions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from models import Todo


class Action:
    """Available todo actions."""

    CREATE = "create"
    LIST = "list"
    UPDATE = "update"
    DELETE = "delete"
    COMPLETE = "complete"
    CANCEL = "cancel"


class ConversationState:
    """States in a conversation flow."""

    AWAITING_ACTION = "awaiting_action"
    AWAITING_TITLE = "awaiting_title"
    AWAITING_DESCRIPTION = "awaiting_description"
    AWAITING_DUE_DATE = "awaiting_due_date"
    AWAITING_RECURRENCE = "awaiting_recurrence"
    AWAITING_TASK_SELECTION = "awaiting_task_selection"
    AWAITING_UPDATE_FIELD = "awaiting_update_field"
    AWAITING_UPDATE_VALUE = "awaiting_update_value"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass
class ConversationContext:
    """Context for an active conversation.

    Attributes:
        user_id: Discord user ID
        state: Current state in the conversation
        action: Selected action
        data: Accumulated data from prompts
        started_at: When conversation started
        last_activity: Last message timUTCamp
    """

    user_id: str
    state: str
    action: str | None
    data: dict[str, str | int | datetime | Todo | list[Todo] | None]
    started_at: datetime
    last_activity: datetime

    def is_expired(self, timeout_seconds: int = 60) -> bool:
        """Check if conversation has timed out.

        Args:
            timeout_seconds: Timeout in seconds

        Returns:
            True if conversation is expired
        """
        now = datetime.now(ZoneInfo("UTC"))
        if self.last_activity.tzinfo is None:
            last = self.last_activity.replace(tzinfo=ZoneInfo("UTC"))
        else:
            last = self.last_activity
        return (now - last).total_seconds() > timeout_seconds

    def update_activity(self) -> None:
        """Update last activity timUTCamp to current time."""
        self.last_activity = datetime.now(ZoneInfo("UTC"))


class ConversationHandler:
    """Manages conversational flows for todo actions."""

    def __init__(
        self,
        command_prefix: str = "!todo",
        timeout_seconds: int = 300,
        timezone: str = "UTC",
    ) -> None:
        """
        Initialize conversation handler.

        Args:
            command_prefix: Command that triggers the bot
            timeout_seconds: Conversation timeout in seconds
            timezone: IANA timezone for parsing user input dates
        """
        self._command_prefix = command_prefix
        self._timeout_seconds = timeout_seconds
        self._timezone = ZoneInfo(timezone)
        self._conversations: dict[str, ConversationContext] = {}

    def start_conversation(self, user_id: str) -> str:
        """
        Start a new conversation for a user.

        Args:
            user_id: Discord user ID

        Returns:
            Welcome message with action menu
        """
        now = datetime.now(ZoneInfo("UTC"))
        ctx = ConversationContext(
            user_id=user_id,
            state=ConversationState.AWAITING_ACTION,
            action=None,
            data={},
            started_at=now,
            last_activity=now,
        )
        self._conversations[user_id] = ctx
        return self.get_action_menu()

    def handle_message(self, user_id: str, message: str) -> tuple[str, bool]:
        """
        Handle a user message in the conversation flow.

        Args:
            user_id: Discord user ID
            message: User's message

        Returns:
            Tuple of (bot_response, is_conversation_complete)
        """
        ctx = self._conversations.get(user_id)
        if ctx is None:
            return ("No active conversation. Start one with the command.", False)

        if ctx.is_expired(self._timeout_seconds):
            self.end_conversation(user_id)
            return ("Conversation timed out. Please start a new one.", True)

        message_lower = message.strip().lower()
        if message_lower == "cancel":
            ctx.state = ConversationState.CANCELLED
            self.end_conversation(user_id)
            return ("Conversation cancelled.", True)

        ctx.update_activity()

        if ctx.state == ConversationState.AWAITING_ACTION:
            return self._handle_awaiting_action(ctx, message)

        if ctx.action == Action.CREATE:
            return self._handle_create_flow(ctx, message)

        if ctx.action == Action.UPDATE:
            return self._handle_update_flow(ctx, message)

        if ctx.action == Action.DELETE:
            return self._handle_delete_flow(ctx, message)

        if ctx.action == Action.COMPLETE:
            return self._handle_complete_flow(ctx, message)

        return ("Unknown state. Please try again.", False)

    def _handle_awaiting_action(
        self, ctx: ConversationContext, message: str
    ) -> tuple[str, bool]:
        """
        Handle action selection.

        Args:
            ctx: Conversation context
            message: User's message

        Returns:
            Tuple of (bot_response, is_conversation_complete)
        """
        message_lower = message.strip().lower()

        action_map = {
            "1": Action.CREATE,
            "create": Action.CREATE,
            "2": Action.LIST,
            "list": Action.LIST,
            "3": Action.UPDATE,
            "update": Action.UPDATE,
            "4": Action.DELETE,
            "delete": Action.DELETE,
            "5": Action.COMPLETE,
            "complete": Action.COMPLETE,
        }

        action = action_map.get(message_lower)
        if action is None:
            return (
                "Invalid action. Please select:\n"
                "1. create - Create a new todo\n"
                "2. list - List all todos\n"
                "3. update - Update a todo\n"
                "4. delete - Delete a todo\n"
                "5. complete - Mark a todo as complete",
                False,
            )

        ctx.action = action

        if action == Action.LIST:
            ctx.state = ConversationState.COMPLETED
            return ("Fetching your todos...", True)

        if action == Action.CREATE:
            ctx.state = ConversationState.AWAITING_TITLE
            return ("What is the title of your new todo?", False)

        if action in (Action.UPDATE, Action.DELETE, Action.COMPLETE):
            ctx.state = ConversationState.AWAITING_TASK_SELECTION
            return ("NEEDS_TASK_LIST", False)

        return ("Something went wrong. Please try again.", False)

    def _handle_create_flow(
        self, ctx: ConversationContext, message: str
    ) -> tuple[str, bool]:
        """
        Handle create todo flow.

        Args:
            ctx: Conversation context
            message: User's message

        Returns:
            Tuple of (bot_response, is_conversation_complete)
        """
        if ctx.state == ConversationState.AWAITING_TITLE:
            title = message.strip()
            if not title:
                return ("Title cannot be empty. Please provide a title:", False)
            if len(title) > 250:
                return (
                    "Title is too long (max 250 characters). Please provide a shorter title:",
                    False,
                )
            ctx.data["title"] = title
            ctx.state = ConversationState.AWAITING_DESCRIPTION
            return (
                "Got it! Add a description (or type 'skip' to skip):",
                False,
            )

        if ctx.state == ConversationState.AWAITING_DESCRIPTION:
            desc = message.strip()
            if desc.lower() == "skip":
                ctx.data["description"] = None
            else:
                ctx.data["description"] = desc
            ctx.state = ConversationState.AWAITING_DUE_DATE
            return (
                "When is this due? " + self.get_examples_for_field("due_date"),
                False,
            )

        if ctx.state == ConversationState.AWAITING_DUE_DATE:
            date_str = message.strip()
            if date_str.lower() == "skip":
                ctx.data["due_date"] = None
                ctx.state = ConversationState.AWAITING_RECURRENCE
                return (
                    "Should this task repeat? "
                    + self.get_examples_for_field("recurrence"),
                    False,
                )

            due_date = self._parse_due_date(date_str)
            if due_date is None:
                return (
                    "Could not parse that date. "
                    + self.get_examples_for_field("due_date"),
                    False,
                )
            ctx.data["due_date"] = due_date
            ctx.state = ConversationState.AWAITING_RECURRENCE
            return (
                "Should this task repeat? " + self.get_examples_for_field("recurrence"),
                False,
            )

        if ctx.state == ConversationState.AWAITING_RECURRENCE:
            recurrence_str = message.strip()
            if recurrence_str.lower() in ("skip", "no", "none", "n"):
                ctx.data["repeat_after"] = 0
                ctx.data["repeat_mode"] = 0
                ctx.state = ConversationState.COMPLETED
                return ("Todo ready to be created!", True)

            repeat_after, repeat_mode = self._parse_recurrence(recurrence_str)
            if repeat_after is None:
                return (
                    "Could not parse that recurrence. "
                    + self.get_examples_for_field("recurrence"),
                    False,
                )
            ctx.data["repeat_after"] = repeat_after
            ctx.data["repeat_mode"] = repeat_mode
            ctx.state = ConversationState.COMPLETED
            return ("Todo ready to be created!", True)

        return ("Unknown create state.", False)

    def _handle_update_flow(
        self, ctx: ConversationContext, message: str
    ) -> tuple[str, bool]:
        """
        Handle update todo flow.

        Args:
            ctx: Conversation context
            message: User's message

        Returns:
            Tuple of (bot_response, is_conversation_complete)
        """
        if ctx.state == ConversationState.AWAITING_TASK_SELECTION:
            task_list = ctx.data.get("task_list", [])
            if not isinstance(task_list, list):
                task_list = []
            selected = self._validate_task_selection(message, task_list)
            if selected is None:
                return (
                    "Invalid selection. Please enter a number from the list:",
                    False,
                )
            ctx.data["selected_task"] = selected
            ctx.state = ConversationState.AWAITING_UPDATE_FIELD
            return (
                "What would you like to update?\n1. title\n2. description\n3. due_date",
                False,
            )

        if ctx.state == ConversationState.AWAITING_UPDATE_FIELD:
            field_map = {
                "1": "title",
                "title": "title",
                "2": "description",
                "description": "description",
                "3": "due_date",
                "due_date": "due_date",
                "due date": "due_date",
            }
            field_choice = field_map.get(message.strip().lower())
            if field_choice is None:
                return (
                    "Invalid field. Choose: 1. title, 2. description, 3. due_date",
                    False,
                )
            ctx.data["update_field"] = field_choice
            ctx.state = ConversationState.AWAITING_UPDATE_VALUE
            if field_choice == "due_date":
                return (
                    "Enter the new due date: "
                    + self.get_examples_for_field("due_date"),
                    False,
                )
            return (f"Enter the new {field_choice}:", False)

        if ctx.state == ConversationState.AWAITING_UPDATE_VALUE:
            update_field = ctx.data.get("update_field")
            value = message.strip()

            if update_field == "title":
                if not value:
                    return ("Title cannot be empty. Please provide a title:", False)
                ctx.data["update_value"] = value
            elif update_field == "description":
                ctx.data["update_value"] = value if value.lower() != "skip" else None
            elif update_field == "due_date":
                if value.lower() == "skip" or value.lower() == "none":
                    ctx.data["update_value"] = None
                else:
                    parsed = self._parse_due_date(value)
                    if parsed is None:
                        return (
                            "Could not parse date. "
                            + self.get_examples_for_field("due_date"),
                            False,
                        )
                    ctx.data["update_value"] = parsed
            else:
                ctx.data["update_value"] = value

            ctx.state = ConversationState.COMPLETED
            return ("Todo ready to be updated!", True)

        return ("Unknown update state.", False)

    def _handle_delete_flow(
        self, ctx: ConversationContext, message: str
    ) -> tuple[str, bool]:
        """
        Handle delete todo flow.

        Args:
            ctx: Conversation context
            message: User's message

        Returns:
            Tuple of (bot_response, is_conversation_complete)
        """
        if ctx.state == ConversationState.AWAITING_TASK_SELECTION:
            task_list = ctx.data.get("task_list", [])
            if not isinstance(task_list, list):
                task_list = []
            selected = self._validate_task_selection(message, task_list)
            if selected is None:
                return (
                    "Invalid selection. Please enter a number from the list:",
                    False,
                )
            ctx.data["selected_task"] = selected
            ctx.state = ConversationState.AWAITING_CONFIRMATION
            return (
                f"Are you sure you want to delete '{selected.title}'? (yes/no)",
                False,
            )

        if ctx.state == ConversationState.AWAITING_CONFIRMATION:
            answer = message.strip().lower()
            if answer in ("yes", "y"):
                ctx.state = ConversationState.COMPLETED
                return ("Todo will be deleted.", True)
            if answer in ("no", "n"):
                ctx.state = ConversationState.CANCELLED
                self.end_conversation(ctx.user_id)
                return ("Delete cancelled.", True)
            return ("Please answer 'yes' or 'no':", False)

        return ("Unknown delete state.", False)

    def _handle_complete_flow(
        self, ctx: ConversationContext, message: str
    ) -> tuple[str, bool]:
        """
        Handle complete todo flow (quick action).

        Args:
            ctx: Conversation context
            message: User's message

        Returns:
            Tuple of (bot_response, is_conversation_complete)
        """
        if ctx.state == ConversationState.AWAITING_TASK_SELECTION:
            task_list = ctx.data.get("task_list", [])
            if not isinstance(task_list, list):
                task_list = []
            selected = self._validate_task_selection(message, task_list)
            if selected is None:
                return (
                    "Invalid selection. Please enter a number from the list:",
                    False,
                )
            ctx.data["selected_task"] = selected
            ctx.state = ConversationState.COMPLETED
            return (f"Marking '{selected.title}' as complete!", True)

        return ("Unknown complete state.", False)

    def _parse_due_date(self, date_str: str) -> datetime | None:
        """
        Parse various date formats into datetime.

        User input is interpreted in the configured timezone, then converted
        to UTC for storage.

        Args:
            date_str: User input (e.g., "tomorrow 2pm", "2024-12-25", "in 3 hours")

        Returns:
            Parsed datetime in UTC or None if invalid
        """
        date_str = date_str.strip().lower()
        now = datetime.now(self._timezone)

        if date_str in ("today", "tonight"):
            local_dt = now.replace(hour=23, minute=59, second=0, microsecond=0)
            return local_dt.astimezone(ZoneInfo("UTC"))

        if date_str == "tomorrow":
            tomorrow = now + timedelta(days=1)
            local_dt = tomorrow.replace(hour=9, minute=0, second=0, microsecond=0)
            return local_dt.astimezone(ZoneInfo("UTC"))

        in_hours_match = re.match(r"in (\d+) hours?", date_str)
        if in_hours_match:
            hours = int(in_hours_match.group(1))
            return (now + timedelta(hours=hours)).astimezone(ZoneInfo("UTC"))

        in_days_match = re.match(r"in (\d+) days?", date_str)
        if in_days_match:
            days = int(in_days_match.group(1))
            return (now + timedelta(days=days)).astimezone(ZoneInfo("UTC"))

        in_minutes_match = re.match(r"in (\d+) minutes?", date_str)
        if in_minutes_match:
            minutes = int(in_minutes_match.group(1))
            return (now + timedelta(minutes=minutes)).astimezone(ZoneInfo("UTC"))

        tomorrow_time_match = re.match(
            r"tomorrow (\d{1,2})(?::(\d{2}))?\s*(am|pm)?", date_str
        )
        if tomorrow_time_match:
            hour = int(tomorrow_time_match.group(1))
            minute = int(tomorrow_time_match.group(2) or 0)
            ampm = tomorrow_time_match.group(3)
            if ampm == "pm" and hour < 12:
                hour += 12
            elif ampm == "am" and hour == 12:
                hour = 0
            tomorrow = now + timedelta(days=1)
            local_dt = tomorrow.replace(
                hour=hour, minute=minute, second=0, microsecond=0
            )
            return local_dt.astimezone(ZoneInfo("UTC"))

        iso_match = re.match(
            r"(\d{4})-(\d{2})-(\d{2})(?:\s+(\d{1,2}):(\d{2}))?", date_str
        )
        if iso_match:
            year = int(iso_match.group(1))
            month = int(iso_match.group(2))
            day = int(iso_match.group(3))
            hour = int(iso_match.group(4) or 9)
            minute = int(iso_match.group(5) or 0)
            try:
                local_dt = datetime(
                    year, month, day, hour, minute, tzinfo=self._timezone
                )
                return local_dt.astimezone(ZoneInfo("UTC"))
            except ValueError:
                return None

        return None

    def _parse_recurrence(self, recurrence_str: str) -> tuple[int | None, int]:
        """
        Parse natural language recurrence pattern.

        Args:
            recurrence_str: User input (e.g., "daily", "every 2 weeks", "monthly")

        Returns:
            Tuple of (repeat_after_seconds, repeat_mode) or (None, 0) if invalid
        """
        recurrence_str = recurrence_str.strip().lower()

        if recurrence_str in ("daily", "every day", "each day"):
            return (86400, 0)

        if recurrence_str in ("weekly", "every week", "each week"):
            return (86400 * 7, 0)

        if recurrence_str in ("monthly", "every month", "each month"):
            return (0, 1)

        every_n_days = re.match(r"every (\d+) days?", recurrence_str)
        if every_n_days:
            days = int(every_n_days.group(1))
            return (86400 * days, 0)

        every_n_weeks = re.match(r"every (\d+) weeks?", recurrence_str)
        if every_n_weeks:
            weeks = int(every_n_weeks.group(1))
            return (86400 * 7 * weeks, 0)

        every_n_hours = re.match(r"every (\d+) hours?", recurrence_str)
        if every_n_hours:
            hours = int(every_n_hours.group(1))
            return (3600 * hours, 0)

        return (None, 0)

    def _validate_task_selection(
        self, selection: str, task_list: list[Todo]
    ) -> Todo | None:
        """
        Validate user's task selection from numbered list.

        Args:
            selection: User input (e.g., "1", "3")
            task_list: List of available tasks

        Returns:
            Selected Todo or None if invalid
        """
        try:
            index = int(selection.strip()) - 1
            if 0 <= index < len(task_list):
                return task_list[index]
        except ValueError:
            pass
        return None

    def get_conversation(self, user_id: str) -> ConversationContext | None:
        """
        Get active conversation for a user.

        Args:
            user_id: Discord user ID

        Returns:
            ConversationContext or None if no active conversation
        """
        return self._conversations.get(user_id)

    def end_conversation(self, user_id: str) -> None:
        """
        End and cleanup a user's conversation.

        Args:
            user_id: Discord user ID
        """
        self._conversations.pop(user_id, None)

    def cleanup_expired_conversations(self) -> None:
        """Remove all expired conversations."""
        expired = [
            user_id
            for user_id, ctx in self._conversations.items()
            if ctx.is_expired(self._timeout_seconds)
        ]
        for user_id in expired:
            self._conversations.pop(user_id, None)

    def get_action_menu(self) -> str:
        """
        Get formatted action menu message.

        Returns:
            Formatted menu with available actions
        """
        return (
            "What would you like to do?\n"
            "1. **create** - Create a new todo\n"
            "2. **list** - List all todos\n"
            "3. **update** - Update an existing todo\n"
            "4. **delete** - Delete a todo\n"
            "5. **complete** - Mark a todo as complete\n\n"
            "Type the number or action name (or 'cancel' to quit):"
        )

    def get_examples_for_field(self, field_name: str) -> str:
        """
        Get example inputs for a specific field.

        Args:
            field_name: Field name (due_date, etc.)

        Returns:
            Formatted examples
        """
        if field_name == "due_date":
            return (
                "(Examples: 'tomorrow', 'in 3 hours', 'in 2 days', "
                "'tomorrow 2pm', '2024-12-25', or 'skip')"
            )
        if field_name == "recurrence":
            return (
                "(Examples: 'daily', 'weekly', 'monthly', "
                "'every 2 days', 'every 3 weeks', or 'no')"
            )
        return ""

    def set_task_list(self, user_id: str, tasks: list[Todo]) -> str:
        """
        Set the task list for selection and return formatted list.

        Args:
            user_id: Discord user ID
            tasks: List of tasks to select from

        Returns:
            Formatted task list string
        """
        ctx = self._conversations.get(user_id)
        if ctx is None:
            return "No active conversation."

        ctx.data["task_list"] = tasks

        if not tasks:
            return "No tasks found."

        lines = ["Select a task by number:"]
        for i, task in enumerate(tasks, 1):
            due_str = ""
            if task.due_date:
                due_str = f" (due: {task.due_date.strftime('%Y-%m-%d %H:%M')})"
            lines.append(f"{i}. {task.title}{due_str}")

        return "\n".join(lines)
