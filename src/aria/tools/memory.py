"""Persistent memory-block tools.

Memory blocks are short, labelled facts ARIA keeps about the user (preferences,
context, ongoing goals). Unlike notes, every block is injected into the system
prompt each turn, so the agent always sees them; it curates them with these
tools. Blocks persist in aria.db and are shared across the chat and scheduler
agents.
"""

from collections.abc import Sequence

from aria.models import ToolCall, ToolResult, ToolSchema
from aria.storage.models import MemoryBlock
from aria.storage.protocol import Store
from aria.tools.arguments import ArgumentError, ToolArgs
from aria.tools.protocol import ToolPermission
from aria.tools.results import invalid_arguments, tool_error, tool_ok


def render_memory_blocks(blocks: Sequence[MemoryBlock]) -> str:
    """Render memory blocks as the text injected into the system prompt."""
    return "\n".join(f"[{block.label}] {block.content}" for block in blocks)


class SetMemory:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="set_memory",
        description=(
            "Save or update a durable memory block about the user, kept across "
            "sessions and always visible to you. Use a short stable label (e.g. "
            "'preferences', 'profile') and store the full new content, which "
            "replaces any prior value under that label."
        ),
        parameters={
            "type": "object",
            "properties": {
                "label": {
                    "type": "string",
                    "description": "Short stable identifier for the block (e.g. 'preferences').",
                },
                "content": {
                    "type": "string",
                    "description": "Full content for this label, replacing any prior value.",
                },
            },
            "required": ["label", "content"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            label = args.required_string("label")
            content = args.required_string("content")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            block = await self._store.set_memory_block(label, content=content)
        except Exception as exc:
            return tool_error(call, f"set_memory failed: {exc}")
        return tool_ok(call, f"Memory '{block.label}' saved.")


class DeleteMemory:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="delete_memory",
        description="Delete a durable memory block by its label.",
        parameters={
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "Label of the block to delete."},
            },
            "required": ["label"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            label = args.required_string("label")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            deleted = await self._store.delete_memory_block(label)
        except Exception as exc:
            return tool_error(call, f"delete_memory failed: {exc}")
        if not deleted:
            return tool_error(call, f"no memory block labelled '{label}'")
        return tool_ok(call, f"Memory '{label}' deleted.")
