"""Application composition root."""

import asyncio
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import assert_never

import platformdirs
from mcp import StdioServerParameters

from aria.agent.loop import Agent
from aria.agent.prompt import assemble_system_prompt
from aria.commands.context import CommandContext
from aria.commands.model import model_command
from aria.commands.provider import provider_command
from aria.commands.registry import SlashCommands
from aria.commands.settings import settings_command
from aria.commands.temperature import temperature_command
from aria.config import ChannelName, Config
from aria.connectors.gcalendar import GCalendarConnector
from aria.connectors.gmail import GmailConnector
from aria.connectors.google_auth import GoogleAuthManager
from aria.connectors.mcp import discover_mcp_tools
from aria.instructions import load_agent_instruction_files
from aria.models import PermissionCheck
from aria.permissions import allow_all, allow_readonly, ask_each, deny_all
from aria.providers.registry import build_provider
from aria.skills import SkillCatalog, discover_skills
from aria.skills.tool import ActivateSkill
from aria.storage.sqlite import SQLiteStore
from aria.tools.builtins import builtin_tools, gcalendar_tools, gmail_tools, storage_tools
from aria.tools.memory import render_memory_blocks
from aria.tools.protocol import Tool
from aria.tools.registry import Registry

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AppContext:
    """Runtime objects for one channel session."""

    agent: Agent
    scheduler_agent: Agent
    config: Config
    slash_commands: SlashCommands
    command_context: CommandContext
    skills: SkillCatalog


def build(
    config: Config,
    prompt_user: PermissionCheck,
    *,
    cwd: Path | None = None,
) -> AppContext:
    provider = build_provider(config)
    skills = discover_skills(cwd)
    db_path = Path(platformdirs.user_data_dir("aria")) / "aria.db"
    store = SQLiteStore(db_path)

    async def load_memory() -> str:
        return render_memory_blocks(await store.list_memory_blocks())

    async def load_summary() -> str:
        return await store.get_conversation_summary()

    async def save_summary(summary: str) -> None:
        await store.set_conversation_summary(summary)

    tools = list(_builtins_for_channel(config.channel)) + list(storage_tools(store))

    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    if client_id and client_secret:
        token_path = Path(platformdirs.user_data_dir("aria")) / "tokens" / "google.json"
        auth = GoogleAuthManager(token_path, client_id, client_secret)
        gmail = GmailConnector(auth)
        gcal = GCalendarConnector(auth, timezone=config.timezone)
        tools += list(gmail_tools(gmail, auth))
        tools += list(gcalendar_tools(gcal))
    tools += _mcp_tools(config)
    if skills.skills:
        tools.append(ActivateSkill(skills))
    registry = Registry(tools)
    instruction_files = load_agent_instruction_files(cwd)
    system_prompt = assemble_system_prompt(
        config.system_prompt,
        instruction_files=instruction_files,
        timezone=config.timezone,
    )
    agent = Agent(
        provider=provider,
        registry=registry,
        check_permission=_permission_check(config, prompt_user, registry),
        system_prompt=system_prompt,
        max_iterations=config.max_iterations,
        history_token_budget=config.history_token_budget,
        keep_last_turns=config.keep_last_turns,
        memory_loader=load_memory,
        summary_loader=load_summary,
        summary_saver=save_summary,
    )
    # Scheduled jobs run unattended, with no human to approve actions. Confine
    # them to read-only tools (denying everything else) so a prompt-injected or
    # misfired job cannot write, delete, or run shell commands. The built-in
    # briefing/review jobs only read.
    scheduler_agent = Agent(
        provider=provider,
        registry=registry,
        check_permission=allow_readonly(
            deny_all,
            always_allowed_tools=registry.names_with_permission("always"),
            readonly_tools=registry.names_with_permission("readonly"),
        ),
        system_prompt=system_prompt,
        max_iterations=config.max_iterations,
        history_token_budget=config.history_token_budget,
        keep_last_turns=config.keep_last_turns,
        memory_loader=load_memory,
    )
    # Persist live setting changes (slash commands + the web settings page) to the
    # project-level .aria.toml: it is highest precedence on reload, so a change written
    # to the user config would be silently overridden by an existing project .aria.toml.
    command_context = CommandContext(
        agent=agent,
        config=config,
        save_path=(cwd or Path.cwd()) / ".aria.toml",
    )
    slash_commands = SlashCommands.from_iterable(
        [
            model_command(command_context),
            provider_command(command_context),
            temperature_command(command_context),
            settings_command(command_context),
        ]
    )
    return AppContext(
        agent=agent,
        scheduler_agent=scheduler_agent,
        config=config,
        slash_commands=slash_commands,
        command_context=command_context,
        skills=skills,
    )


def _mcp_tools(config: Config) -> list[Tool]:
    """Discover the configured MCP server's tools, or none if it is unreachable.

    Terminal-only: MCP tools come from an external process, so they follow the
    same remote-channel safeguard as host tools and are never exposed on the
    telegram or web channels. Discovery failures degrade gracefully (logged, no
    tools), so a broken or missing server never blocks startup.
    """
    if not config.mcp_server_command:
        return []
    if config.channel != "terminal":
        _logger.info(
            "MCP server configured but skipped on the %s channel (terminal only)",
            config.channel,
        )
        return []
    params = StdioServerParameters(
        command=config.mcp_server_command, args=list(config.mcp_server_args)
    )
    try:
        adapters = asyncio.run(discover_mcp_tools(params))
    except Exception:
        _logger.warning(
            "MCP server %r unreachable; continuing without its tools",
            config.mcp_server_command,
            exc_info=True,
        )
        return []
    _logger.info("loaded %d MCP tool(s) from %r", len(adapters), config.mcp_server_command)
    return list(adapters)


def _permission_check(
    config: Config,
    prompt_user: PermissionCheck,
    registry: Registry,
) -> PermissionCheck:
    always_allowed_tools = registry.names_with_permission("always")
    readonly_tools = registry.names_with_permission("readonly")
    match config.permission_mode:
        case "ask_each":
            return ask_each(prompt_user, always_allowed_tools=always_allowed_tools)
        case "allow_readonly":
            return allow_readonly(
                prompt_user,
                always_allowed_tools=always_allowed_tools,
                readonly_tools=readonly_tools,
            )
        case "allow_all":
            return allow_all
    assert_never(config.permission_mode)


def _builtins_for_channel(channel: ChannelName) -> tuple[Tool, ...]:
    """Filesystem and shell tools are local-only.

    Remote or unattended channels (telegram, web) must never run shell commands
    or mutate the host filesystem: a single remote message could otherwise
    compromise the machine. They keep only read-only inspection tools. The
    terminal runs on the user's own trusted machine, so it keeps everything.
    """
    tools = builtin_tools()
    if channel == "terminal":
        return tools
    return tuple(tool for tool in tools if tool.permission == "readonly")
