"""Tests for TodoService."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

from models import Todo, TodoStatus
from todo_service import TodoService
from vikunja_client import VikunjaClient


@pytest.fixture
def mock_client() -> MagicMock:
    client = MagicMock(spec=VikunjaClient)
    client.get_tasks = AsyncMock()
    client.create_task = AsyncMock()
    client.update_task = AsyncMock()
    client.delete_task = AsyncMock()
    return client


@pytest.fixture
def service(mock_client: MagicMock) -> TodoService:
    return TodoService(
        vikunja_client=mock_client,
        vikunja_token="test-token",
        default_project_id="123",
    )


@pytest.fixture
def sample_todo() -> Todo:
    now = datetime.now(ZoneInfo("UTC"))
    return Todo(
        id="1",
        title="Test Task",
        description="Test description",
        due_date=now,
        status=TodoStatus.TODO,
        project_id="123",
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def completed_todo() -> Todo:
    now = datetime.now(ZoneInfo("UTC"))
    return Todo(
        id="2",
        title="Completed Task",
        description=None,
        due_date=None,
        status=TodoStatus.DONE,
        project_id="123",
        created_at=now,
        updated_at=now,
    )


class TestTodoServiceInit:
    def test_init_stores_dependencies(self, mock_client: MagicMock) -> None:
        service = TodoService(
            vikunja_client=mock_client,
            vikunja_token="my-token",
            default_project_id="456",
        )

        assert service._client is mock_client
        assert service._token == "my-token"
        assert service._default_project_id == "456"


class TestGetTodo:
    @pytest.mark.asyncio
    async def test_get_todo_found(
        self, service: TodoService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.get_tasks.return_value = [sample_todo]

        result = await service.get_todo("1")

        assert result == sample_todo
        mock_client.get_tasks.assert_called_once_with("test-token", "123")

    @pytest.mark.asyncio
    async def test_get_todo_not_found(
        self, service: TodoService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.get_tasks.return_value = [sample_todo]

        result = await service.get_todo("999")

        assert result is None


class TestCreateTodo:
    @pytest.mark.asyncio
    async def test_create_todo_minimal(
        self, service: TodoService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.create_task.return_value = sample_todo

        result = await service.create_todo(title="New Task")

        assert result == sample_todo
        mock_client.create_task.assert_called_once()
        call_args = mock_client.create_task.call_args
        assert call_args.kwargs["project_id"] == "123"
        assert call_args.kwargs["token"] == "test-token"
        created_todo = call_args.kwargs["todo"]
        assert created_todo.title == "New Task"
        assert created_todo.description is None
        assert created_todo.due_date is None
        assert created_todo.status == TodoStatus.TODO
        assert created_todo.project_id == "123"

    @pytest.mark.asyncio
    async def test_create_todo_with_all_fields(
        self, service: TodoService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.create_task.return_value = sample_todo
        due = datetime.now(ZoneInfo("UTC"))

        result = await service.create_todo(
            title="Full Task",
            description="A detailed description",
            due_date=due,
        )

        assert result == sample_todo
        call_args = mock_client.create_task.call_args
        created_todo = call_args.kwargs["todo"]
        assert created_todo.title == "Full Task"
        assert created_todo.description == "A detailed description"
        assert created_todo.due_date == due


class TestListTodos:
    @pytest.mark.asyncio
    async def test_list_todos_excludes_completed_by_default(
        self,
        service: TodoService,
        mock_client: MagicMock,
        sample_todo: Todo,
        completed_todo: Todo,
    ) -> None:
        mock_client.get_tasks.return_value = [sample_todo, completed_todo]

        result = await service.list_todos()

        assert result == [sample_todo]
        mock_client.get_tasks.assert_called_once_with(
            project_id="123", token="test-token"
        )

    @pytest.mark.asyncio
    async def test_list_todos_includes_completed_when_requested(
        self,
        service: TodoService,
        mock_client: MagicMock,
        sample_todo: Todo,
        completed_todo: Todo,
    ) -> None:
        mock_client.get_tasks.return_value = [sample_todo, completed_todo]

        result = await service.list_todos(include_completed=True)

        assert result == [sample_todo, completed_todo]

    @pytest.mark.asyncio
    async def test_list_todos_empty(
        self, service: TodoService, mock_client: MagicMock
    ) -> None:
        mock_client.get_tasks.return_value = []

        result = await service.list_todos()

        assert result == []


class TestUpdateTodo:
    @pytest.mark.asyncio
    async def test_update_todo_title_only(
        self, service: TodoService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.get_tasks.return_value = [sample_todo]
        updated = Todo(
            id="1",
            title="Updated Title",
            description=sample_todo.description,
            due_date=sample_todo.due_date,
            status=sample_todo.status,
            project_id=sample_todo.project_id,
            created_at=sample_todo.created_at,
            updated_at=datetime.now(),
        )
        mock_client.update_task.return_value = updated

        result = await service.update_todo("1", title="Updated Title")

        assert result.title == "Updated Title"
        call_args = mock_client.update_task.call_args
        updated_todo = call_args[0][2]
        assert updated_todo.title == "Updated Title"
        assert updated_todo.description == sample_todo.description

    @pytest.mark.asyncio
    async def test_update_todo_multiple_fields(
        self, service: TodoService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.get_tasks.return_value = [sample_todo]
        new_due = datetime.now(ZoneInfo("UTC"))
        mock_client.update_task.return_value = sample_todo

        await service.update_todo(
            "1",
            title="New Title",
            description="New Description",
            due_date=new_due,
        )

        call_args = mock_client.update_task.call_args
        updated_todo = call_args[0][2]
        assert updated_todo.title == "New Title"
        assert updated_todo.description == "New Description"
        assert updated_todo.due_date == new_due

    @pytest.mark.asyncio
    async def test_update_todo_not_found(
        self, service: TodoService, mock_client: MagicMock
    ) -> None:
        mock_client.get_tasks.return_value = []

        with pytest.raises(ValueError, match="Task 999 not found"):
            await service.update_todo("999", title="New Title")


class TestCompleteTodo:
    @pytest.mark.asyncio
    async def test_complete_todo_success(
        self, service: TodoService, mock_client: MagicMock, sample_todo: Todo
    ) -> None:
        mock_client.get_tasks.return_value = [sample_todo]
        completed = Todo(
            id="1",
            title=sample_todo.title,
            description=sample_todo.description,
            due_date=sample_todo.due_date,
            status=TodoStatus.DONE,
            project_id=sample_todo.project_id,
            created_at=sample_todo.created_at,
            updated_at=datetime.now(),
        )
        mock_client.update_task.return_value = completed

        result = await service.complete_todo("1")

        assert result.status == TodoStatus.DONE
        call_args = mock_client.update_task.call_args
        updated_todo = call_args[0][2]
        assert updated_todo.status == TodoStatus.DONE

    @pytest.mark.asyncio
    async def test_complete_todo_not_found(
        self, service: TodoService, mock_client: MagicMock
    ) -> None:
        mock_client.get_tasks.return_value = []

        with pytest.raises(ValueError, match="Task 999 not found"):
            await service.complete_todo("999")


class TestDeleteTodo:
    @pytest.mark.asyncio
    async def test_delete_todo_success(
        self, service: TodoService, mock_client: MagicMock
    ) -> None:
        mock_client.delete_task.return_value = True

        result = await service.delete_todo("1")

        assert result is True
        mock_client.delete_task.assert_called_once_with("test-token", "123", "1")

    @pytest.mark.asyncio
    async def test_delete_todo_not_found(
        self, service: TodoService, mock_client: MagicMock
    ) -> None:
        mock_client.delete_task.return_value = False

        result = await service.delete_todo("999")

        assert result is False
