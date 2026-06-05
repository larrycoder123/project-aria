"""`/provider` command."""

from collections.abc import Sequence

from aria.commands.context import CommandContext
from aria.commands.registry import SlashCommand, SlashCommandError
from aria.providers.registry import provider_names


def provider_command(context: CommandContext) -> SlashCommand:
    async def handle(args: Sequence[str]) -> str:
        names = provider_names()
        if len(args) != 1:
            raise SlashCommandError(f"usage: /provider <{'|'.join(names)}>")
        provider = args[0]
        if provider not in names:
            raise SlashCommandError(f"unknown provider: {provider}")
        context.set_provider(provider)
        return f"provider set to {provider} (persisted to {context.save_path})"

    return SlashCommand(name="provider", handler=handle)
