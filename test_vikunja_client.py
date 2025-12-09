"""Unit tests for VikunjaClient."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models import RepeatMode, Todo, TodoStatus
from vikunja_client import (
    VikunjaAPIError,
    VikunjaAuthError,
    VikunjaClient,
    VikunjaNotFoundError,
)


@pytest.fixture
def client() -> VikunjaClient:
    """Create a VikunjaClient instance."""
    return VikunjaClient("https://vikunja.example.com")


@pytest.fixture
def mock_todo_response() -> dict[str, str | int]:
    """Sample Vikunja API response for a task."""
    return {
        "id": 123,
        "title": "Test Task",
        "description": "A test task",
        "due_date": "2025-12-25T10:00:00Z",
        "status": "todo",
        "project_id": 456,
        "created": "2025-11-24T12:00:00Z",
        "updated": "2025-11-24T12:00:00Z",
    }


class TestAuthenticate:
    """Tests for authenticate method."""

    @pytest.mark.asyncio
    async def test_successful_authentication(self, client: VikunjaClient) -> None:
        """Test successful authentication returns token."""
        with patch.object(client.client, "post", new_callable=AsyncMock) as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"token": "test_token_123"}
            mock_post.return_value = mock_response

            token = await client.authenticate("user", "pass")

            assert token == "test_token_123"
            mock_post.assert_called_once()

    @pytest.mark.asyncio
    async def test_authentication_failure_invalid_credentials(
        self, client: VikunjaClient
    ) -> None:
        """Test authentication fails with invalid credentials."""
        with patch.object(client.client, "post", new_callable=AsyncMock) as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 401
            mock_post.return_value = mock_response

            with pytest.raises(VikunjaAuthError):
                await client.authenticate("user", "wrong_pass")

    @pytest.mark.asyncio
    async def test_authentication_failure_network_error(
        self, client: VikunjaClient
    ) -> None:
        """Test authentication handles network errors."""
        with patch.object(client.client, "post", new_callable=AsyncMock) as mock_post:
            import httpx

            mock_post.side_effect = httpx.RequestError("Network error")

            with pytest.raises(VikunjaAuthError):
                await client.authenticate("user", "pass")


class TestGetTasks:
    """Tests for get_tasks method."""

    @pytest.mark.asyncio
    async def test_get_tasks_success(
        self, client: VikunjaClient, mock_todo_response: dict[str, str | int]
    ) -> None:
        """Test successfully retrieving tasks."""
        with patch.object(client.client, "get", new_callable=AsyncMock) as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = [mock_todo_response]
            mock_get.return_value = mock_response

            tasks = await client.get_tasks("token123", "456")

            assert len(tasks) == 1
            assert tasks[0].title == "Test Task"
            assert tasks[0].id == "123"

    @pytest.mark.asyncio
    async def test_get_tasks_empty_response(self, client: VikunjaClient) -> None:
        """Test handling empty task list."""
        with patch.object(client.client, "get", new_callable=AsyncMock) as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = []
            mock_get.return_value = mock_response

            tasks = await client.get_tasks("token123", "456")

            assert tasks == []

    @pytest.mark.asyncio
    async def test_get_tasks_api_error(self, client: VikunjaClient) -> None:
        """Test handling API errors."""
        with patch.object(client.client, "get", new_callable=AsyncMock) as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 500
            mock_response.json.return_value = {"message": "Internal error"}
            mock_response.text = "Internal error"
            mock_get.return_value = mock_response

            with pytest.raises(VikunjaAPIError):
                await client.get_tasks("token123", "456")


class TestGetTasksDueBetween:
    """Tests for get_tasks_due_between method."""

    @pytest.mark.asyncio
    async def test_get_tasks_due_between_success(
        self, client: VikunjaClient, mock_todo_response: dict[str, str | int]
    ) -> None:
        """Test getting tasks due in a date range."""
        start = datetime(2025, 12, 20)
        end = datetime(2025, 12, 31)

        with patch.object(client.client, "get", new_callable=AsyncMock) as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = [mock_todo_response]
            mock_get.return_value = mock_response

            tasks = await client.get_tasks_due_between("token123", "456", start, end)

            assert len(tasks) == 1
            mock_get.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_tasks_due_between_filters_correctly(
        self, client: VikunjaClient, mock_todo_response: dict[str, str | int]
    ) -> None:
        """Test that date range filters are applied correctly."""
        start = datetime(2025, 12, 20)
        end = datetime(2025, 12, 31)

        with patch.object(client.client, "get", new_callable=AsyncMock) as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = [mock_todo_response]
            mock_get.return_value = mock_response

            await client.get_tasks_due_between("token123", "456", start, end)

            call_kwargs = mock_get.call_args[1]
            params = call_kwargs["params"]
            assert "due_date" in params["filter_by[]"]
            assert ">=" in params["filter_comparator[]"]
            assert "<=" in params["filter_comparator[]"]


class TestGetOverdueTasks:
    """Tests for get_overdue_tasks method."""

    @pytest.mark.asyncio
    async def test_get_overdue_tasks_returns_overdue(
        self, client: VikunjaClient
    ) -> None:
        """Test getting overdue tasks filters by date."""
        overdue_task = {
            "id": 123,
            "title": "Overdue Task",
            "description": "Past due",
            "due_date": "2024-01-01T10:00:00Z",
            "status": "todo",
            "project_id": 456,
            "created": "2023-12-01T12:00:00Z",
            "updated": "2023-12-01T12:00:00Z",
        }
        with patch.object(client.client, "get", new_callable=AsyncMock) as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = [overdue_task]
            mock_get.return_value = mock_response

            tasks = await client.get_overdue_tasks("token123", "456")

            assert len(tasks) == 1
            assert tasks[0].title == "Overdue Task"

    @pytest.mark.asyncio
    async def test_get_overdue_tasks_excludes_future(
        self, client: VikunjaClient, mock_todo_response: dict[str, str | int]
    ) -> None:
        """Test that future tasks are excluded."""
        with patch.object(client.client, "get", new_callable=AsyncMock) as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = [mock_todo_response]
            mock_get.return_value = mock_response

            tasks = await client.get_overdue_tasks("token123", "456")

            assert len(tasks) == 0

    @pytest.mark.asyncio
    async def test_get_overdue_tasks_excludes_completed(
        self, client: VikunjaClient
    ) -> None:
        """Test that completed tasks are excluded even if overdue."""
        completed_overdue_task = {
            "id": 123,
            "title": "Completed Overdue Task",
            "description": "Past due but done",
            "due_date": "2024-01-01T10:00:00Z",
            "completed_at": "2024-01-02T10:00:00Z",
            "status": "done",
            "project_id": 456,
            "created": "2023-12-01T12:00:00Z",
            "updated": "2024-01-02T10:00:00Z",
        }
        with patch.object(client.client, "get", new_callable=AsyncMock) as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = [completed_overdue_task]
            mock_get.return_value = mock_response

            tasks = await client.get_overdue_tasks("token123", "456")

            assert len(tasks) == 0


class TestCreateTask:
    """Tests for create_task method."""

    @pytest.mark.asyncio
    async def test_create_task_success(
        self, client: VikunjaClient, mock_todo_response: dict[str, str | int]
    ) -> None:
        """Test successfully creating a task."""
        todo = Todo(
            id="",
            title="New Task",
            description="A new task",
            due_date=datetime(2025, 12, 25),
            status=TodoStatus.TODO,
            project_id="456",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        with patch.object(client.client, "put", new_callable=AsyncMock) as mock_put:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = mock_todo_response
            mock_put.return_value = mock_response

            created_todo = await client.create_task("456", "token123", todo)

            assert created_todo.id == "123"
            assert created_todo.title == "Test Task"

    @pytest.mark.asyncio
    async def test_create_task_api_error(self, client: VikunjaClient) -> None:
        """Test handling API errors during task creation."""
        todo = Todo(
            id="",
            title="New Task",
            description="A new task",
            due_date=None,
            status=TodoStatus.TODO,
            project_id="456",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        with patch.object(client.client, "put", new_callable=AsyncMock) as mock_put:
            mock_response = MagicMock()
            mock_response.status_code = 400
            mock_response.json.return_value = {"message": "Validation error"}
            mock_response.text = "Validation error"
            mock_put.return_value = mock_response

            with pytest.raises(VikunjaAPIError):
                await client.create_task("456", "token123", todo)


class TestUpdateTask:
    """Tests for update_task method."""

    @pytest.mark.asyncio
    async def test_update_task_success(
        self, client: VikunjaClient, mock_todo_response: dict[str, str | int]
    ) -> None:
        """Test successfully updating a task."""
        todo = Todo(
            id="123",
            title="Updated Task",
            description="Updated description",
            due_date=datetime(2025, 12, 25),
            status=TodoStatus.IN_PROGRESS,
            project_id="456",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        with patch.object(client.client, "post", new_callable=AsyncMock) as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = mock_todo_response
            mock_post.return_value = mock_response

            updated_todo = await client.update_task("token123", "456", todo)

            assert updated_todo.id == "123"

    @pytest.mark.asyncio
    async def test_update_task_not_found(self, client: VikunjaClient) -> None:
        """Test handling task not found error."""
        todo = Todo(
            id="999",
            title="Updated Task",
            description="Updated description",
            due_date=None,
            status=TodoStatus.TODO,
            project_id="456",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        with patch.object(client.client, "post", new_callable=AsyncMock) as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 404
            mock_post.return_value = mock_response

            with pytest.raises(VikunjaNotFoundError):
                await client.update_task("token123", "456", todo)


class TestDeleteTask:
    """Tests for delete_task method."""

    @pytest.mark.asyncio
    async def test_delete_task_success(self, client: VikunjaClient) -> None:
        """Test successfully deleting a task."""
        with patch.object(
            client.client, "delete", new_callable=AsyncMock
        ) as mock_delete:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_delete.return_value = mock_response

            result = await client.delete_task("token123", "456", "123")

            assert result is True

    @pytest.mark.asyncio
    async def test_delete_task_not_found(self, client: VikunjaClient) -> None:
        """Test deleting non-existent task returns False."""
        with patch.object(
            client.client, "delete", new_callable=AsyncMock
        ) as mock_delete:
            mock_response = MagicMock()
            mock_response.status_code = 404
            mock_delete.return_value = mock_response

            result = await client.delete_task("token123", "456", "999")

            assert result is False

    @pytest.mark.asyncio
    async def test_delete_task_api_error(self, client: VikunjaClient) -> None:
        """Test handling API errors during deletion."""
        with patch.object(
            client.client, "delete", new_callable=AsyncMock
        ) as mock_delete:
            mock_response = MagicMock()
            mock_response.status_code = 500
            mock_response.json.return_value = {"message": "Internal error"}
            mock_response.text = "Internal error"
            mock_delete.return_value = mock_response

            with pytest.raises(VikunjaAPIError):
                await client.delete_task("token123", "456", "123")


class TestTodoConversions:
    """Tests for Todo.from_vikunja and to_vikunja methods."""

    def test_todo_from_vikunja_with_all_fields(
        self, mock_todo_response: dict[str, str | int]
    ) -> None:
        """Test parsing Vikunja response with all fields."""
        todo = Todo.from_vikunja(mock_todo_response)

        assert todo.id == "123"
        assert todo.title == "Test Task"
        assert todo.description == "A test task"
        assert todo.status == TodoStatus.TODO
        assert todo.project_id == "456"
        assert todo.due_date is not None

    def test_todo_from_vikunja_dates_are_timezone_aware(
        self, mock_todo_response: dict[str, str | int]
    ) -> None:
        """Test that parsed dates are timezone-aware (UTC)."""
        todo = Todo.from_vikunja(mock_todo_response)

        assert todo.due_date is not None
        assert todo.due_date.tzinfo is not None
        assert todo.created_at.tzinfo is not None
        assert todo.updated_at.tzinfo is not None

    def test_todo_from_vikunja_naive_dates_become_utc(self) -> None:
        """Test that naive datetime strings are interpreted as UTC."""
        response_with_naive_date = {
            "id": 123,
            "title": "Test Task",
            "due_date": "2025-12-25T10:00:00",
            "created": "2025-11-24T12:00:00",
            "updated": "2025-11-24T12:00:00",
        }

        todo = Todo.from_vikunja(response_with_naive_date)

        assert todo.due_date is not None
        assert todo.due_date.tzinfo == timezone.utc
        assert todo.created_at.tzinfo == timezone.utc
        assert todo.updated_at.tzinfo == timezone.utc

    def test_todo_from_vikunja_preserves_existing_timezone(self) -> None:
        """Test that timezone info from Vikunja response is preserved."""
        response_with_tz = {
            "id": 123,
            "title": "Test Task",
            "due_date": "2025-12-25T10:00:00+05:00",
            "created": "2025-11-24T12:00:00Z",
            "updated": "2025-11-24T12:00:00Z",
        }

        todo = Todo.from_vikunja(response_with_tz)

        assert todo.due_date is not None
        assert todo.due_date.tzinfo is not None

    def test_todo_from_vikunja_minimal_fields(self) -> None:
        """Test parsing Vikunja response with minimal fields."""
        minimal_response = {
            "id": 789,
            "title": "Minimal Task",
            "project_id": 456,
        }

        todo = Todo.from_vikunja(minimal_response)

        assert todo.id == "789"
        assert todo.title == "Minimal Task"
        assert todo.description is None
        assert todo.due_date is None
        assert todo.status == TodoStatus.TODO

    def test_todo_to_vikunja(self) -> None:
        """Test serializing Todo to Vikunja format."""
        todo = Todo(
            id="123",
            title="Test Task",
            description="A test task",
            due_date=datetime(2025, 12, 25, 10, 0, 0),
            status=TodoStatus.IN_PROGRESS,
            project_id="456",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        vikunja_dict = todo.to_vikunja()

        assert vikunja_dict["title"] == "Test Task"
        assert vikunja_dict["description"] == "A test task"
        assert vikunja_dict["status"] == "in_progress"
        assert vikunja_dict["project_id"] == 456
        assert vikunja_dict["due_date"] is not None

    def test_todo_to_vikunja_no_description(self) -> None:
        """Test serializing Todo with no description."""
        todo = Todo(
            id="123",
            title="Simple Task",
            description=None,
            due_date=None,
            status=TodoStatus.TODO,
            project_id="456",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        vikunja_dict = todo.to_vikunja()

        assert vikunja_dict["description"] == ""
        assert vikunja_dict["due_date"] is None

    def test_todo_from_vikunja_with_recurrence(self) -> None:
        """Test parsing Vikunja response with recurrence fields."""
        response_with_recurrence = {
            "id": 123,
            "title": "Daily Task",
            "project_id": 456,
            "repeat_after": 86400,
            "repeat_mode": 0,
        }

        todo = Todo.from_vikunja(response_with_recurrence)

        assert todo.repeat_after == 86400
        assert todo.repeat_mode == RepeatMode.DEFAULT
        assert todo.is_recurring is True
        assert todo.get_repeat_description() == "Daily"

    def test_todo_from_vikunja_monthly_recurrence(self) -> None:
        """Test parsing monthly recurrence."""
        response = {
            "id": 123,
            "title": "Monthly Task",
            "project_id": 456,
            "repeat_after": 0,
            "repeat_mode": 1,
        }

        todo = Todo.from_vikunja(response)

        assert todo.repeat_mode == RepeatMode.MONTHLY
        assert todo.is_recurring is True
        assert todo.get_repeat_description() == "Monthly"

    def test_todo_to_vikunja_with_recurrence(self) -> None:
        """Test serializing Todo with recurrence to Vikunja format."""
        todo = Todo(
            id="123",
            title="Weekly Task",
            description=None,
            due_date=None,
            status=TodoStatus.TODO,
            project_id="456",
            created_at=datetime.now(),
            updated_at=datetime.now(),
            repeat_after=86400 * 7,
            repeat_mode=RepeatMode.DEFAULT,
        )

        vikunja_dict = todo.to_vikunja()

        assert vikunja_dict["repeat_after"] == 86400 * 7
        assert vikunja_dict["repeat_mode"] == 0

    def test_get_repeat_description_various_intervals(self) -> None:
        """Test human-readable recurrence descriptions."""
        base_todo = Todo(
            id="1",
            title="Test",
            description=None,
            due_date=None,
            status=TodoStatus.TODO,
            project_id="1",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        daily = Todo(**{**base_todo.__dict__, "repeat_after": 86400})
        assert daily.get_repeat_description() == "Daily"

        weekly = Todo(**{**base_todo.__dict__, "repeat_after": 86400 * 7})
        assert weekly.get_repeat_description() == "Weekly"

        every_2_weeks = Todo(**{**base_todo.__dict__, "repeat_after": 86400 * 14})
        assert every_2_weeks.get_repeat_description() == "Every 2 weeks"

        every_3_days = Todo(**{**base_todo.__dict__, "repeat_after": 86400 * 3})
        assert every_3_days.get_repeat_description() == "Every 3 days"

        monthly = Todo(
            **{
                **base_todo.__dict__,
                "repeat_after": 0,
                "repeat_mode": RepeatMode.MONTHLY,
            }
        )
        assert monthly.get_repeat_description() == "Monthly"


class TestClose:
    """Tests for close method."""

    @pytest.mark.asyncio
    async def test_close_success(self, client: VikunjaClient) -> None:
        """Test closing the client."""
        with patch.object(
            client.client, "aclose", new_callable=AsyncMock
        ) as mock_close:
            await client.close()

            mock_close.assert_called_once()
