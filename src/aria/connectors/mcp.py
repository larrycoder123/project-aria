"""MCP client: expose tools from one configured MCP server as ARIA tools.

ARIA's `Tool` Protocol (name + description + JSON-schema params + `run`) maps
one-to-one onto an MCP server's `list_tools()` / `call_tool()`, so an external
MCP server becomes a drop-in source of agent tools with no agent-core changes.

De-risked against the known anyio "cancel scope" footgun by opening a fresh
`ClientSession` per operation (connect, do one call, close) all in one task,
rather than holding a long-lived session open across the agent loop.
"""

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.types import CallToolResult, TextContent
from mcp.types import Tool as McpTool

from aria.models import ToolCall, ToolResult, ToolSchema
from aria.tools.protocol import ToolPermission
from aria.tools.results import invalid_arguments, tool_error, tool_ok

_logger = logging.getLogger(__name__)


@asynccontextmanager
async def _open_session(params: StdioServerParameters) -> AsyncIterator[ClientSession]:
    """Open a short-lived MCP session: spawn the server, initialize, then tear down.

    Everything stays in one task, so there is no long-lived session for anyio's
    cross-task cancel-scope check to trip over.
    """
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        yield session


def _render(result: CallToolResult) -> str:
    """Flatten an MCP tool result into text the model can read."""
    parts: list[str] = []
    for block in result.content:
        if isinstance(block, TextContent):
            parts.append(block.text)
        else:
            parts.append(f"[{block.type} content]")
    return "\n".join(parts) if parts else "(no content)"


class McpToolAdapter:
    """Adapts one MCP server tool to ARIA's `Tool` Protocol.

    Named `mcp_<tool>` to avoid colliding with built-in tools. Scoped to a
    read-only server the user configures, so it carries the `readonly`
    permission and is subject to the same tiers as built-in read-only tools.
    """

    permission: ToolPermission = "readonly"

    def __init__(self, params: StdioServerParameters, tool: McpTool) -> None:
        self._params = params
        self._remote_name = tool.name
        self.schema = ToolSchema(
            name=f"mcp_{tool.name}",
            description=tool.description or f"MCP tool '{tool.name}'",
            parameters=tool.inputSchema,
        )

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            arguments = json.loads(call.arguments) if call.arguments.strip() else {}
        except json.JSONDecodeError as exc:
            return invalid_arguments(call, exc)
        try:
            async with _open_session(self._params) as session:
                result = await session.call_tool(self._remote_name, arguments)
        except Exception as exc:
            # Any failure (server crash, unreachable, protocol error) becomes tool
            # input for the model, never an exception that kills the turn.
            _logger.warning("MCP tool %r failed", self._remote_name, exc_info=True)
            return tool_error(call, f"MCP server error: {exc}")
        rendered = _render(result)
        return tool_error(call, rendered) if result.isError else tool_ok(call, rendered)


async def discover_mcp_tools(params: StdioServerParameters) -> list[McpToolAdapter]:
    """Connect once, list the server's tools, and wrap each as an ARIA tool."""
    async with _open_session(params) as session:
        listed = await session.list_tools()
    return [McpToolAdapter(params, tool) for tool in listed.tools]
