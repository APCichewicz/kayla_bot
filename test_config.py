"""Tests for Config."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from config import Config


@pytest.fixture
def env_vars() -> dict[str, str]:
    return {
        "DISCORD_BOT_TOKEN": "test-discord-token",
        "DISCORD_COMMAND_PREFIX": "!test",
        "VIKUNJA_API_URL": "https://vikunja.example.com",
        "VIKUNJA_TOKEN": "test-vikunja-token",
        "VIKUNJA_DEFAULT_PROJECT_ID": "123",
        "VIKUNJA_TIMEOUT_SECONDS": "60",
        "REMINDER_5MIN_CRON": "*/5 * * * *",
        "REMINDER_1HOUR_CRON": "0 * * * *",
        "REMINDER_1DAY_CRON": "0 9 * * *",
        "REMINDER_OVERDUE_CRON": "0 0 * * *",
        "QUIET_HOURS_START": "22",
        "QUIET_HOURS_END": "8",
        "TIMEZONE": "America/New_York",
        "LOG_LEVEL": "DEBUG",
    }


@pytest.fixture
def minimal_env_vars() -> dict[str, str]:
    return {
        "DISCORD_BOT_TOKEN": "test-discord-token",
        "VIKUNJA_API_URL": "https://vikunja.example.com",
        "VIKUNJA_TOKEN": "test-vikunja-token",
        "VIKUNJA_DEFAULT_PROJECT_ID": "123",
    }


class TestConfigFromEnv:
    def test_from_env_with_all_vars(self, env_vars: dict[str, str]) -> None:
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()

        assert config.discord_bot_token == "test-discord-token"
        assert config.discord_command_prefix == "!test"
        assert config.vikunja_api_url == "https://vikunja.example.com"
        assert config.vikunja_token == "test-vikunja-token"
        assert config.vikunja_default_project_id == "123"
        assert config.vikunja_timeout_seconds == 60
        assert config.quiet_hours_start == 22
        assert config.quiet_hours_end == 8
        assert config.timezone == "America/New_York"
        assert config.log_level == "DEBUG"

    def test_from_env_with_defaults(self, minimal_env_vars: dict[str, str]) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()

        assert config.discord_command_prefix == "!todo"
        assert config.vikunja_timeout_seconds == 30
        assert config.reminder_5min_cron == "*/5 * * * *"
        assert config.reminder_1hour_cron == "0 * * * *"
        assert config.reminder_1day_cron == "0 9 * * *"
        assert config.reminder_overdue_cron == "*/15 * * * *"
        assert config.quiet_hours_start == 0
        assert config.quiet_hours_end == 8
        assert config.timezone == "UTC"
        assert config.log_level == "INFO"

    def test_from_env_missing_required_raises(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(KeyError):
                Config.from_env()


class TestConfigFromFile:
    def test_from_file_loads_dotenv(
        self, tmp_path: Path, minimal_env_vars: dict[str, str]
    ) -> None:
        env_file = tmp_path / ".env"
        env_content = "\n".join(f"{k}={v}" for k, v in minimal_env_vars.items())
        env_file.write_text(env_content)

        with patch.dict(os.environ, {}, clear=True):
            config = Config.from_file(env_file)

        assert config.discord_bot_token == "test-discord-token"
        assert config.vikunja_api_url == "https://vikunja.example.com"


class TestConfigValidate:
    def test_validate_success(self, env_vars: dict[str, str]) -> None:
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()

        assert config.validate() is True

    def test_validate_empty_discord_token(
        self, minimal_env_vars: dict[str, str]
    ) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()
            config.discord_bot_token = ""

        with pytest.raises(ValueError, match="DISCORD_BOT_TOKEN is required"):
            config.validate()

    def test_validate_empty_vikunja_url(self, minimal_env_vars: dict[str, str]) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()
            config.vikunja_api_url = ""

        with pytest.raises(ValueError, match="VIKUNJA_API_URL is required"):
            config.validate()

    def test_validate_empty_vikunja_token(
        self, minimal_env_vars: dict[str, str]
    ) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()
            config.vikunja_token = ""

        with pytest.raises(ValueError, match="VIKUNJA_TOKEN is required"):
            config.validate()

    def test_validate_invalid_timeout(self, minimal_env_vars: dict[str, str]) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()
            config.vikunja_timeout_seconds = 0

        with pytest.raises(
            ValueError, match="VIKUNJA_TIMEOUT_SECONDS must be positive"
        ):
            config.validate()

    def test_validate_invalid_quiet_hours_start(
        self, minimal_env_vars: dict[str, str]
    ) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()
            config.quiet_hours_start = 25

        with pytest.raises(
            ValueError, match="QUIET_HOURS_START must be between 0 and 23"
        ):
            config.validate()

    def test_validate_invalid_quiet_hours_end(
        self, minimal_env_vars: dict[str, str]
    ) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()
            config.quiet_hours_end = -1

        with pytest.raises(
            ValueError, match="QUIET_HOURS_END must be between 0 and 23"
        ):
            config.validate()

    def test_validate_multiple_errors(self, minimal_env_vars: dict[str, str]) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()
            config.discord_bot_token = ""
            config.vikunja_api_url = ""

        with pytest.raises(ValueError) as exc_info:
            config.validate()

        assert "DISCORD_BOT_TOKEN is required" in str(exc_info.value)
        assert "VIKUNJA_API_URL is required" in str(exc_info.value)

    def test_validate_invalid_timezone(self, minimal_env_vars: dict[str, str]) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()
            config.timezone = "Invalid/Timezone"

        with pytest.raises(ValueError, match="not a valid IANA timezone"):
            config.validate()

    def test_validate_valid_timezone(self, minimal_env_vars: dict[str, str]) -> None:
        with patch.dict(os.environ, minimal_env_vars, clear=True):
            config = Config.from_env()
            config.timezone = "America/New_York"

        assert config.validate() is True
