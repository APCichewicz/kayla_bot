"""HTTP client for interacting with Vikunja API."""

from __future__ import annotations

from datetime import datetime, timezone

import httpx

from models import Todo


class VikunjaError(Exception):
    """Base exception for Vikunja API errors."""

    pass


class VikunjaAuthError(VikunjaError):
    """Raised when authentication fails."""

    pass


class VikunjaAPIError(VikunjaError):
    """Raised when API request fails."""

    pass


class VikunjaNotFoundError(VikunjaError):
    """Raised when a resource is not found."""

    pass


class VikunjaClient:
    """Handles all HTTP communication with the Vikunja API."""

    def __init__(self, api_url: str, timeout: int = 30) -> None:
        """
        Initialize the Vikunja API client.

        Args:
            api_url: Base URL of the Vikunja instance
            timeout: Request timeout in seconds
        """
        self.api_url = api_url.rstrip("/")
        self.timeout = timeout
        self.client = httpx.AsyncClient(timeout=timeout)

    async def authenticate(self, username: str, password: str) -> str:
        """
        Authenticate with Vikunja and return an API token.

        Args:
            username: Vikunja username
            password: Vikunja password

        Returns:
            API authentication token

        Raises:
            VikunjaAuthError: If authentication fails
        """
        try:
            response = await self.client.post(
                f"{self.api_url}/api/v1/login",
                json={"username": username, "password": password},
            )
            if response.status_code == 401:
                raise VikunjaAuthError("Invalid username or password")
            response.raise_for_status()
            data: dict[str, str] = response.json()
            return data["token"]
        except httpx.HTTPStatusError as e:
            raise VikunjaAuthError(
                f"Authentication failed: {e.response.status_code}"
            ) from e
        except (httpx.RequestError, KeyError) as e:
            raise VikunjaAuthError(f"Authentication error: {e}") from e

    async def get_tasks(self, token: str, project_id: str | None = None) -> list[Todo]:
        """
        Retrieve tasks from Vikunja.

        Args:
            token: Authentication token
            project_id: Optional project ID to filter tasks

        Returns:
            List of Todo objects

        Raises:
            VikunjaAPIError: If request fails
        """
        try:
            response = await self._get(
                f"/api/v1/projects/{project_id}/tasks",
                token,
            )
            tasks = (
                response.json()
                if isinstance(response.json(), list)
                else response.json().get("tasks", [])
            )
            return [Todo.from_vikunja(task) for task in tasks]
        except VikunjaError:
            raise
        except Exception as e:
            raise VikunjaAPIError(f"Failed to get tasks: {e}") from e

    async def get_tasks_due_between(
        self, token: str, project_id: str, start: datetime, end: datetime
    ) -> list[Todo]:
        """
        Get tasks due within a specific time range.

        Args:
            token: Authentication token
            project_id: Project ID to filter tasks
            start: Start of time range (should be timezone-aware)
            end: End of time range (should be timezone-aware)

        Returns:
            List of Todo objects due in the range

        Raises:
            VikunjaAPIError: If request fails
        """
        try:
            start_utc = start.astimezone(timezone.utc)
            end_utc = end.astimezone(timezone.utc)
            start_iso = start_utc.isoformat().replace("+00:00", "Z")
            end_iso = end_utc.isoformat().replace("+00:00", "Z")
            params = {
                "filter_by[]": ["due_date", "due_date"],
                "filter_comparator[]": [">=", "<="],
                "filter_value[]": [start_iso, end_iso],
            }
            response = await self._get(
                f"/api/v1/projects/{project_id}/tasks",
                token,
                params=params,
            )
            tasks = (
                response.json()
                if isinstance(response.json(), list)
                else response.json().get("tasks", [])
            )
            todos = [Todo.from_vikunja(task) for task in tasks]
            return [
                t
                for t in todos
                if t.due_date is not None and start_utc <= t.due_date <= end_utc
            ]
        except VikunjaError:
            raise
        except Exception as e:
            raise VikunjaAPIError(
                f"Failed to get tasks due between {start} and {end}: {e}"
            ) from e

    async def get_overdue_tasks(self, token: str, project_id: str) -> list[Todo]:
        """
        Retrieve all overdue tasks.

        Args:
            token: Authentication token
            project_id: Project ID to filter tasks

        Returns:
            List of overdue Todo objects

        Raises:
            VikunjaAPIError: If request fails
        """
        try:
            now = datetime.now(timezone.utc).isoformat()
            params: dict[str, list[str]] = {}
            response = await self._get(
                f"/api/v1/projects/{project_id}/tasks",
                token,
                params=params,
            )
            tasks = (
                response.json()
                if isinstance(response.json(), list)
                else response.json().get("tasks", [])
            )
            # check if the due date is before "now"
            tasks = [
                task
                for task in tasks
                if task.get("due_date")
                and task["due_date"] < now
                and not task.get("completed_at")
            ]
            return [Todo.from_vikunja(task) for task in tasks]
        except VikunjaError:
            raise
        except Exception as e:
            raise VikunjaAPIError(f"Failed to get overdue tasks: {e}") from e

    async def create_task(self, project_id: str, token: str, todo: Todo) -> Todo:
        """
        Create a new task in Vikunja.

        Args:
            token: Authentication token
            todo: Todo object to create

        Returns:
            Created Todo with server-assigned ID

        Raises:
            VikunjaAPIError: If request fails
        """
        try:
            response = await self._put(
                f"/api/v1/projects/{project_id}/tasks",
                token,
                json=todo.to_vikunja(),
            )
            return Todo.from_vikunja(response.json())
        except VikunjaError:
            raise
        except Exception as e:
            raise VikunjaAPIError(f"Failed to create task: {e}") from e

    async def update_task(self, token: str, project_id: str, todo: Todo) -> Todo:
        """
        Update an existing task.

        Args:
            token: Authentication token
            project_id: Project ID containing the task (unused, kept for compatibility)
            todo: Todo object with updated fields

        Returns:
            Updated Todo object

        Raises:
            VikunjaAPIError: If request fails
        """
        try:
            response = await self._post(
                f"/api/v1/tasks/{todo.id}",
                token,
                json=todo.to_vikunja(),
            )
            return Todo.from_vikunja(response.json())
        except VikunjaError:
            raise
        except Exception as e:
            raise VikunjaAPIError(f"Failed to update task {todo.id}: {e}") from e

    async def delete_task(self, token: str, project_id: str, task_id: str) -> bool:
        """
        Delete a task by ID.

        Args:
            token: Authentication token
            project_id: Project ID containing the task (unused, kept for compatibility)
            task_id: ID of task to delete

        Returns:
            True if deletion succeeded

        Raises:
            VikunjaAPIError: If request fails
        """
        try:
            await self._delete(
                f"/api/v1/tasks/{task_id}",
                token,
            )
            return True
        except VikunjaNotFoundError:
            return False
        except VikunjaError:
            raise
        except Exception as e:
            raise VikunjaAPIError(f"Failed to delete task {task_id}: {e}") from e

    async def close(self) -> None:
        """Close the HTTP client and clean up resources."""
        await self.client.aclose()

    async def _get(
        self,
        path: str,
        token: str,
        params: dict[str, list[str]] | None = None,
    ) -> httpx.Response:
        """Make authenticated GET request."""
        headers = {"Authorization": f"Bearer {token}"}
        try:
            response = await self.client.get(
                f"{self.api_url}{path}",
                headers=headers,
                params=params,
            )
            return self._handle_response(response)
        except httpx.RequestError as e:
            raise VikunjaAPIError(f"Request failed: {e}") from e

    async def _post(
        self,
        path: str,
        token: str,
        json: dict[str, str | int | None] | None = None,
    ) -> httpx.Response:
        """Make authenticated POST request."""
        headers = {"Authorization": f"Bearer {token}"}
        try:
            response = await self.client.post(
                f"{self.api_url}{path}",
                headers=headers,
                json=json,
            )
            return self._handle_response(response)
        except httpx.RequestError as e:
            raise VikunjaAPIError(f"Request failed: {e}") from e

    async def _put(
        self,
        path: str,
        token: str,
        json: dict[str, str | int | None] | None = None,
    ) -> httpx.Response:
        """Make authenticated PUT request."""
        headers = {"Authorization": f"Bearer {token}"}
        try:
            response = await self.client.put(
                f"{self.api_url}{path}",
                headers=headers,
                json=json,
            )
            return self._handle_response(response)
        except httpx.RequestError as e:
            raise VikunjaAPIError(f"Request failed: {e}") from e

    async def _delete(
        self,
        path: str,
        token: str,
    ) -> httpx.Response:
        """Make authenticated DELETE request."""
        headers = {"Authorization": f"Bearer {token}"}
        try:
            response = await self.client.delete(
                f"{self.api_url}{path}",
                headers=headers,
            )
            return self._handle_response(response)
        except httpx.RequestError as e:
            raise VikunjaAPIError(f"Request failed: {e}") from e

    @staticmethod
    def _handle_response(response: httpx.Response) -> httpx.Response:
        """Handle HTTP response and raise appropriate errors."""
        if response.status_code == 404:
            raise VikunjaNotFoundError("Resource not found")
        if response.status_code == 401:
            raise VikunjaAuthError("Unauthorized - token may be expired")
        if response.status_code >= 400:
            try:
                error_msg = response.json().get("message", response.text)
            except Exception:
                error_msg = response.text
            raise VikunjaAPIError(f"API error {response.status_code}: {error_msg}")
        return response
