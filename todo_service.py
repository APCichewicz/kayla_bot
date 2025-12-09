"""Business logic for todo operations."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from models import RepeatMode, Todo, TodoStatus
from vikunja_client import VikunjaClient


class TodoService:
    """Coordinates todo operations between Discord and Vikunja."""

    def __init__(
        self,
        vikunja_client: VikunjaClient,
        vikunja_token: str,
        default_project_id: str,
    ) -> None:
        """
        Initialize the todo service.

        Args:
            vikunja_client: Client for Vikunja API
            vikunja_token: Pre-authenticated Vikunja API token
            default_project_id: Default project ID for new todos
        """
        self._client = vikunja_client
        self._token = vikunja_token
        self._default_project_id = default_project_id

    async def get_todo(self, task_id: str) -> Todo | None:
        """
        Get a single todo by ID.

        Args:
            task_id: ID of task to retrieve

        Returns:
            Todo object or None if not found
        """
        todos = await self._client.get_tasks(self._token, self._default_project_id)
        for todo in todos:
            if todo.id == task_id:
                return todo
        return None

    async def create_todo(
        self,
        title: str,
        description: str | None = None,
        due_date: datetime | None = None,
        repeat_after: int = 0,
        repeat_mode: int = 0,
    ) -> Todo:
        """
        Create a new todo.

        Args:
            title: Todo title
            description: Optional description
            due_date: Optional due date
            repeat_after: Recurrence interval in seconds (0 = no repeat)
            repeat_mode: Recurrence mode (0=default, 1=monthly, 2=from current date)

        Returns:
            Created Todo object
        """
        now = datetime.now()
        try:
            mode = RepeatMode(repeat_mode)
        except ValueError:
            mode = RepeatMode.DEFAULT

        todo = Todo(
            id="0",
            title=title,
            description=description,
            due_date=due_date,
            status=TodoStatus.TODO,
            project_id=self._default_project_id,
            created_at=now,
            updated_at=now,
            repeat_after=repeat_after,
            repeat_mode=mode,
        )
        return await self._client.create_task(
            project_id=self._default_project_id, token=self._token, todo=todo
        )

    async def list_todos(self, include_completed: bool = False) -> list[Todo]:
        """
        List all todos.

        Args:
            include_completed: Whether to include completed todos

        Returns:
            List of Todo objects
        """
        todos = await self._client.get_tasks(
            project_id=self._default_project_id, token=self._token
        )
        if include_completed:
            return todos
        return [t for t in todos if t.status != TodoStatus.DONE]

    async def update_todo(
        self,
        task_id: str,
        title: str | None = None,
        description: str | None = None,
        due_date: datetime | None = None,
    ) -> Todo:
        """
        Update an existing todo.

        Args:
            task_id: ID of task to update
            title: New title (optional)
            description: New description (optional)
            due_date: New due date (optional)

        Returns:
            Updated Todo object

        Raises:
            ValueError: If task not found
        """
        existing = await self.get_todo(task_id)
        if existing is None:
            raise ValueError(f"Task {task_id} not found")

        updated_todo = replace(
            existing,
            title=title if title is not None else existing.title,
            description=description
            if description is not None
            else existing.description,
            due_date=due_date if due_date is not None else existing.due_date,
            updated_at=datetime.now(),
        )
        return await self._client.update_task(
            self._token, self._default_project_id, updated_todo
        )

    async def complete_todo(self, task_id: str) -> Todo:
        """
        Mark a todo as completed.

        Args:
            task_id: ID of task to complete

        Returns:
            Updated Todo object

        Raises:
            ValueError: If task not found
        """
        existing = await self.get_todo(task_id)
        if existing is None:
            raise ValueError(f"Task {task_id} not found")

        completed_todo = replace(
            existing,
            status=TodoStatus.DONE,
            updated_at=datetime.now(),
        )
        return await self._client.update_task(
            self._token, self._default_project_id, completed_todo
        )

    async def delete_todo(self, task_id: str) -> bool:
        """
        Delete a todo.

        Args:
            task_id: ID of task to delete

        Returns:
            True if deleted successfully
        """
        return await self._client.delete_task(
            self._token, self._default_project_id, task_id
        )
