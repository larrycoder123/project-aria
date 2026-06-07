"""Channel protocol."""

from typing import Protocol

from aria.agent.loop import Agent
from aria.commands.context import CommandContext
from aria.commands.registry import SlashCommands
from aria.events import AgentEvent
from aria.models import PermissionDecision, ToolCall
from aria.skills import SkillCatalog


class Channel(Protocol):
    """A user-facing interaction channel."""

    async def confirm_tool(self, call: ToolCall) -> PermissionDecision:
        """Prompt the user for a tool-call permission decision."""
        ...

    async def render_event(self, event: AgentEvent) -> None:
        """Render one agent event as channel output."""
        ...

    async def run(
        self,
        agent: Agent,
        slash_commands: SlashCommands,
        skills: SkillCatalog | None = None,
        *,
        command_context: CommandContext | None = None,
    ) -> None:
        """Run the channel until it exits."""
        ...
