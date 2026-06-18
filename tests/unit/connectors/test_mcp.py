"""Tests for the MCP client adapter.

These spawn the in-repo example MCP server over stdio (no network), exercising
the real mcp SDK end to end: discovery, the per-call session, and result
rendering. `_render` is also unit-tested directly.
"""

import sys
from pathlib import Path

from mcp import StdioServerParameters
from mcp.types import CallToolResult, ImageContent, TextContent

from aria.connectors.mcp import _render, discover_mcp_tools
from aria.models import ToolCall

_EXAMPLE_SERVER = Path(__file__).resolve().parents[3] / "examples" / "mcp_server.py"


def _params() -> StdioServerParameters:
    return StdioServerParameters(command=sys.executable, args=[str(_EXAMPLE_SERVER)])


def _call(name: str, arguments: str) -> ToolCall:
    return ToolCall(id="c1", name=name, arguments=arguments)


async def test_discover_maps_server_tools_to_aria_tools() -> None:
    adapters = await discover_mcp_tools(_params())

    names = {a.schema.name for a in adapters}
    assert {"mcp_calculate", "mcp_word_count"} <= names
    for adapter in adapters:
        assert adapter.permission == "readonly"
        assert adapter.schema.parameters["type"] == "object"


async def test_adapter_delegates_precise_math_to_the_server() -> None:
    adapters = await discover_mcp_tools(_params())
    calculate = next(a for a in adapters if a.schema.name == "mcp_calculate")

    result = await calculate.run(_call("mcp_calculate", '{"expression": "1234 * 5678"}'))

    assert not result.is_error
    assert "7006652" in result.content


async def test_adapter_runs_word_count() -> None:
    adapters = await discover_mcp_tools(_params())
    word_count = next(a for a in adapters if a.schema.name == "mcp_word_count")

    result = await word_count.run(_call("mcp_word_count", '{"text": "one two three"}'))

    assert not result.is_error
    assert "3" in result.content


async def test_adapter_reports_invalid_json_arguments() -> None:
    adapters = await discover_mcp_tools(_params())
    calculate = next(a for a in adapters if a.schema.name == "mcp_calculate")

    result = await calculate.run(_call("mcp_calculate", "not json"))

    # Bad arguments are caught before any session opens: a tool error, not a crash.
    assert result.is_error
    assert "invalid arguments" in result.content


def test_render_flattens_text_and_marks_non_text() -> None:
    result = CallToolResult(
        content=[
            TextContent(type="text", text="line one"),
            TextContent(type="text", text="line two"),
            ImageContent(type="image", data="x", mimeType="image/png"),
        ]
    )

    rendered = _render(result)

    assert "line one\nline two" in rendered
    assert "[image content]" in rendered
