"""Skill activation tool."""

from aria.models import ToolCall, ToolResult, ToolSchema
from aria.skills.catalog import SkillCatalog
from aria.tools.arguments import ArgumentError, ToolArgs
from aria.tools.protocol import ToolPermission
from aria.tools.results import invalid_arguments, tool_error, tool_ok


class ActivateSkill:
    """Return body-only instructions for a discovered skill."""

    permission: ToolPermission = "always"

    def __init__(self, catalog: SkillCatalog) -> None:
        self._catalog = catalog
        self.schema = ToolSchema(
            name="activate_skill",
            description=(
                "Load full instructions for one available Agent Skill. "
                "Use this when the task matches a skill description.\n\n"
                f"{catalog.compact_catalog()}"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "The skill name to activate.",
                        "enum": list(catalog.names()),
                    }
                },
                "required": ["name"],
            },
        )

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            name = args.required_string("name")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        content = self._catalog.activation_content(name)
        if content is None:
            return tool_error(call, f"unknown skill: {name}")
        return tool_ok(call, content)
