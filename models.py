"""Data models for the todo bot application."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class TodoStatus(Enum):
    """Status of a todo item."""

    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class ReminderType(Enum):
    """Type of reminder to send."""

    OVERDUE_TODAY = "overdue_today"
    OVERDUE_YESTERDAY = "overdue_yesterday"
    DUE_IN_DAY = "due_in_day"
    DUE_IN_HOUR = "due_in_hour"
    DUE_IN_5MIN = "due_in_5min"


class RepeatMode(Enum):
    """How a recurring task repeats when marked complete."""

    DEFAULT = 0
    MONTHLY = 1
    FROM_CURRENT_DATE = 2


@dataclass
class Todo:
    """Represents a todo item from Vikunja."""

    id: str
    title: str
    description: str | None
    due_date: datetime | None
    status: TodoStatus
    project_id: str
    created_at: datetime
    updated_at: datetime
    repeat_after: int = 0
    repeat_mode: RepeatMode = RepeatMode.DEFAULT

    @property
    def is_recurring(self) -> bool:
        """Check if this task is recurring."""
        return self.repeat_after > 0 or self.repeat_mode == RepeatMode.MONTHLY

    def get_repeat_description(self) -> str | None:
        """Get human-readable description of recurrence pattern."""
        if not self.is_recurring:
            return None

        if self.repeat_mode == RepeatMode.MONTHLY:
            return "Monthly"

        seconds = self.repeat_after
        if seconds == 86400:
            return "Daily"
        if seconds == 86400 * 7:
            return "Weekly"
        if seconds % (86400 * 7) == 0:
            weeks = seconds // (86400 * 7)
            return f"Every {weeks} weeks"
        if seconds % 86400 == 0:
            days = seconds // 86400
            return f"Every {days} days"
        if seconds % 3600 == 0:
            hours = seconds // 3600
            return f"Every {hours} hours"

        return f"Every {seconds} seconds"

    @classmethod
    def from_vikunja(cls, data: dict[str, Any]) -> Todo:
        """Create a Todo instance from Vikunja API response data.

        Vikunja returns all timestamps in UTC. This method ensures all parsed
        datetimes are timezone-aware (UTC) for proper timezone conversion later.
        """
        from dateutil import parser as date_parser

        due_date = None
        if data.get("due_date"):
            parsed = date_parser.parse(data["due_date"])
            due_date = parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

        created_at: datetime
        if data.get("created"):
            parsed = date_parser.parse(data["created"])
            created_at = (
                parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            )
        else:
            created_at = datetime.now(timezone.utc)

        updated_at: datetime
        if data.get("updated"):
            parsed = date_parser.parse(data["updated"])
            updated_at = (
                parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            )
        else:
            updated_at = datetime.now(timezone.utc)

        repeat_after = data.get("repeat_after", 0)
        repeat_mode_value = data.get("repeat_mode", 0)
        try:
            repeat_mode = RepeatMode(repeat_mode_value)
        except ValueError:
            repeat_mode = RepeatMode.DEFAULT

        return cls(
            id=str(data["id"]),
            title=data["title"],
            description=data.get("description"),
            due_date=due_date,
            status=TodoStatus(data.get("status", "todo")),
            project_id=str(data.get("project_id", "")),
            created_at=created_at,
            updated_at=updated_at,
            repeat_after=repeat_after,
            repeat_mode=repeat_mode,
        )

    def to_vikunja(self) -> dict[str, Any]:
        """Convert Todo instance to Vikunja API request format."""
        return {
            "title": self.title,
            "description": self.description or "",
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "status": self.status.value,
            "project_id": int(self.project_id),
            "repeat_after": self.repeat_after,
            "repeat_mode": self.repeat_mode.value,
        }
