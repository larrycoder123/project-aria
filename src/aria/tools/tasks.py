"""Task management tools."""

from aria.models import ToolCall, ToolResult, ToolSchema
from aria.storage.models import Task
from aria.storage.protocol import Store
from aria.tools.arguments import ArgumentError, ToolArgs
from aria.tools.protocol import ToolPermission
from aria.tools.results import invalid_arguments, tool_error, tool_ok


def _format_task(task: Task) -> str:
    due = f"  due: {task.due_date}" if task.due_date else ""
    desc = f"\n  {task.description}" if task.description else ""
    return f"[{task.id}] {task.title} ({task.status}, {task.priority}){due}{desc}"


class CreateTask:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="create_task",
        description="Create a new task and save it persistently.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short task title."},
                "description": {"type": "string", "description": "Optional details."},
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                    "description": "Priority level (default: medium).",
                },
                "due_date": {
                    "type": "string",
                    "description": "Optional due date in YYYY-MM-DD format.",
                },
            },
            "required": ["title"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            title = args.required_string("title")
            description = args.optional_string("description") or ""
            priority = args.optional_string("priority") or "medium"
            due_date = args.optional_string("due_date")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        if priority not in ("low", "medium", "high"):
            return invalid_arguments(
                call, ArgumentError(f"priority must be low, medium, or high, got {priority!r}")
            )
        try:
            task = await self._store.create_task(
                title=title, description=description, priority=priority, due_date=due_date
            )
        except Exception as exc:
            return tool_error(call, f"create_task failed: {exc}")
        return tool_ok(call, f"Task created:\n{_format_task(task)}")


class ListTasks:
    permission: ToolPermission = "readonly"
    schema: ToolSchema = ToolSchema(
        name="list_tasks",
        description="List tasks, optionally filtered by status or priority.",
        parameters={
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["todo", "in_progress", "done"],
                    "description": "Filter by status.",
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                    "description": "Filter by priority.",
                },
            },
            "required": [],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            status = args.optional_string("status")
            priority = args.optional_string("priority")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            tasks = await self._store.list_tasks(status=status, priority=priority)
        except Exception as exc:
            return tool_error(call, f"list_tasks failed: {exc}")
        if not tasks:
            return tool_ok(call, "No tasks found.")
        lines = [f"{len(tasks)} task(s):"] + [_format_task(t) for t in tasks]
        return tool_ok(call, "\n".join(lines))


class UpdateTask:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="update_task",
        description="Update one or more fields of an existing task by its ID.",
        parameters={
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "Task ID to update."},
                "status": {
                    "type": "string",
                    "enum": ["todo", "in_progress", "done"],
                    "description": "New status.",
                },
                "title": {"type": "string", "description": "New title."},
                "description": {"type": "string", "description": "New description."},
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                    "description": "New priority.",
                },
                "due_date": {"type": "string", "description": "New due date (YYYY-MM-DD)."},
            },
            "required": ["id"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            id_val = args.optional_int("id", minimum=1)
            if id_val is None:
                return invalid_arguments(call, ArgumentError("missing required argument: id"))
            status = args.optional_string("status")
            title = args.optional_string("title")
            description = args.optional_string("description")
            priority = args.optional_string("priority")
            due_date = args.optional_string("due_date")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            task = await self._store.update_task(
                id_val,
                status=status,
                title=title,
                description=description,
                priority=priority,
                due_date=due_date,
            )
        except Exception as exc:
            return tool_error(call, f"update_task failed: {exc}")
        if task is None:
            return tool_error(call, f"task {id_val} not found")
        return tool_ok(call, f"Task updated:\n{_format_task(task)}")


class DeleteTask:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="delete_task",
        description="Permanently delete a task by its ID.",
        parameters={
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "Task ID to delete."},
            },
            "required": ["id"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            id_val = args.optional_int("id", minimum=1)
            if id_val is None:
                return invalid_arguments(call, ArgumentError("missing required argument: id"))
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            deleted = await self._store.delete_task(id_val)
        except Exception as exc:
            return tool_error(call, f"delete_task failed: {exc}")
        if not deleted:
            return tool_error(call, f"task {id_val} not found")
        return tool_ok(call, f"Task {id_val} deleted.")
