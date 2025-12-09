"""Application configuration management."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv


@dataclass
class Config:
    """Application-wide configuration settings."""

    # Discord settings
    discord_bot_token: str
    discord_command_prefix: str

    # Vikunja settings
    vikunja_api_url: str
    vikunja_token: str
    vikunja_default_project_id: str
    vikunja_timeout_seconds: int

    # Reminder settings
    reminder_5min_cron: str
    reminder_1hour_cron: str
    reminder_1day_cron: str
    reminder_overdue_cron: str
    quiet_hours_start: int
    quiet_hours_end: int

    # General settings
    timezone: str
    log_level: str

    @classmethod
    def from_env(cls) -> Config:
        """Load configuration from environment variables."""
        return cls(
            discord_bot_token=os.environ["DISCORD_BOT_TOKEN"],
            discord_command_prefix=os.getenv("DISCORD_COMMAND_PREFIX", "!todo"),
            vikunja_api_url=os.environ["VIKUNJA_API_URL"],
            vikunja_token=os.environ["VIKUNJA_TOKEN"],
            vikunja_default_project_id=os.environ["VIKUNJA_DEFAULT_PROJECT_ID"],
            vikunja_timeout_seconds=int(os.getenv("VIKUNJA_TIMEOUT_SECONDS", "30")),
            reminder_5min_cron=os.getenv("REMINDER_5MIN_CRON", "*/5 * * * *"),
            reminder_1hour_cron=os.getenv("REMINDER_1HOUR_CRON", "0 * * * *"),
            reminder_1day_cron=os.getenv("REMINDER_1DAY_CRON", "0 9 * * *"),
            reminder_overdue_cron=os.getenv("REMINDER_OVERDUE_CRON", "*/15 * * * *"),
            quiet_hours_start=int(os.getenv("QUIET_HOURS_START", "0")),
            quiet_hours_end=int(os.getenv("QUIET_HOURS_END", "8")),
            timezone=os.getenv("TIMEZONE", "UTC"),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
        )

    @classmethod
    def from_file(cls, filepath: str | Path) -> Config:
        """Load configuration from a .env file.

        Args:
            filepath: Path to the .env file

        Returns:
            Config instance with values from file
        """
        load_dotenv(filepath)
        return cls.from_env()

    def validate(self) -> bool:
        """Validate that all required configuration values are present and valid.

        Returns:
            True if configuration is valid

        Raises:
            ValueError: If configuration is invalid
        """
        errors = []

        if not self.discord_bot_token:
            errors.append("DISCORD_BOT_TOKEN is required")

        if not self.vikunja_api_url:
            errors.append("VIKUNJA_API_URL is required")

        if not self.vikunja_token:
            errors.append("VIKUNJA_TOKEN is required")

        if not self.vikunja_default_project_id:
            errors.append("VIKUNJA_DEFAULT_PROJECT_ID is required")

        if self.vikunja_timeout_seconds <= 0:
            errors.append("VIKUNJA_TIMEOUT_SECONDS must be positive")

        if not 0 <= self.quiet_hours_start <= 23:
            errors.append("QUIET_HOURS_START must be between 0 and 23")

        if not 0 <= self.quiet_hours_end <= 23:
            errors.append("QUIET_HOURS_END must be between 0 and 23")

        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError:
            errors.append(
                f"TIMEZONE '{self.timezone}' is not a valid IANA timezone "
                "(e.g., 'America/New_York', 'Europe/London', 'UTC')"
            )

        if errors:
            raise ValueError("Configuration errors: " + "; ".join(errors))

        return True
