"""Unit tests for app wiring that isn't covered by integration tests."""

import sys
from pathlib import Path

import pytest

from aria.app import build
from aria.config import Config, load_config
from aria.models import PermissionDecision, ToolCall
from tests.fakes.fake_provider import FakeProvider

_EXAMPLE_MCP_SERVER = Path(__file__).resolve().parents[2] / "examples" / "mcp_server.py"


async def _stub_prompt(_call: ToolCall) -> PermissionDecision:
    return "allow"


def test_max_iterations_flows_from_config_to_agent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Skip the real SDK client construction — we only care that the value lands on Agent.
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    user_path = tmp_path / "config.toml"
    user_path.write_text("max_iterations = 7\n", encoding="utf-8")
    config = load_config(cwd=tmp_path / "elsewhere", user_config_path=user_path)

    ctx = build(config, _stub_prompt)

    assert ctx.agent.max_iterations == 7


def test_history_compaction_settings_flow_from_config_to_agent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    user_path = tmp_path / "config.toml"
    user_path.write_text("history_token_budget = 1234\nkeep_last_turns = 9\n", encoding="utf-8")
    config = load_config(cwd=tmp_path / "elsewhere", user_config_path=user_path)

    ctx = build(config, _stub_prompt)

    assert ctx.agent.history_token_budget == 1234
    assert ctx.agent.keep_last_turns == 9


def test_default_tools_are_registered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)

    ctx = build(Config(), _stub_prompt, cwd=tmp_path / "project")

    assert {schema.name for schema in ctx.agent.registry.schemas()} == {
        # built-ins
        "read",
        "write",
        "edit",
        "bash",
        "search",
        "list_files",
        "move",
        "delete",
        # storage tools (Phase A)
        "create_task",
        "list_tasks",
        "update_task",
        "delete_task",
        "create_note",
        "list_notes",
        "search_notes",
        "update_note",
        "delete_note",
        "create_event",
        "list_events",
        "delete_event",
        "set_memory",
        "delete_memory",
    }


def test_remote_channel_excludes_shell_and_write_builtins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A remote channel (telegram/web) must not expose shell or filesystem-mutating
    tools, so a remote message cannot run commands or write files on the host."""
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)

    ctx = build(Config(channel="telegram"), _stub_prompt, cwd=tmp_path / "project")
    names = {schema.name for schema in ctx.agent.registry.schemas()}

    assert {"bash", "write", "edit", "move", "delete"}.isdisjoint(names)
    # Read-only inspection and the core storage tools stay available.
    assert {"read", "search", "list_files", "create_task", "create_note"} <= names


def test_mcp_tools_register_on_terminal_channel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    config = Config(
        channel="terminal",
        mcp_server_command=sys.executable,
        mcp_server_args=(str(_EXAMPLE_MCP_SERVER),),
    )

    ctx = build(config, _stub_prompt, cwd=tmp_path / "project")
    names = {schema.name for schema in ctx.agent.registry.schemas()}

    assert {"mcp_calculate", "mcp_word_count"} <= names


def test_mcp_tools_skipped_on_remote_channel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """External MCP tools follow the host-tool safeguard: never on remote channels."""
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    config = Config(
        channel="web",
        mcp_server_command=sys.executable,
        mcp_server_args=(str(_EXAMPLE_MCP_SERVER),),
    )

    ctx = build(config, _stub_prompt, cwd=tmp_path / "project")
    names = {schema.name for schema in ctx.agent.registry.schemas()}

    assert not any(name.startswith("mcp_") for name in names)


def test_mcp_unreachable_server_degrades_gracefully(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing or broken MCP server must not block startup."""
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    config = Config(channel="terminal", mcp_server_command="aria-no-such-mcp-command")

    ctx = build(config, _stub_prompt, cwd=tmp_path / "project")
    names = {schema.name for schema in ctx.agent.registry.schemas()}

    assert not any(name.startswith("mcp_") for name in names)
    assert "read" in names  # the rest of the app is intact


def test_activate_skill_tool_is_registered_when_skills_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    skill = tmp_path / "project" / ".aria" / "skills" / "python-testing" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(
        "---\nname: python-testing\ndescription: Write Python tests.\n---\nUse pytest.\n",
        encoding="utf-8",
    )

    ctx = build(Config(), _stub_prompt, cwd=tmp_path / "project")

    assert "activate_skill" in {schema.name for schema in ctx.agent.registry.schemas()}
    assert ctx.skills.names() == ("python-testing",)


async def test_allow_all_permission_mode_bypasses_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    called = False

    async def prompt(_call: ToolCall) -> PermissionDecision:
        nonlocal called
        called = True
        return "deny"

    ctx = build(Config(permission_mode="allow_all"), prompt)
    decision = await ctx.agent.check_permission(ToolCall(id="c1", name="read", arguments="{}"))

    assert decision == "allow"
    assert called is False


async def test_scheduler_agent_stays_readonly_even_when_user_allows_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Scheduled jobs run unattended, so the scheduler agent must allow read-only
    tools and deny writes regardless of the user's permission_mode."""
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    ctx = build(Config(permission_mode="allow_all"), _stub_prompt)

    read = await ctx.scheduler_agent.check_permission(
        ToolCall(id="c1", name="read", arguments="{}")
    )
    write = await ctx.scheduler_agent.check_permission(
        ToolCall(id="c2", name="write", arguments="{}")
    )
    # The scheduler reads memory (via the loader) but must not be able to write it.
    set_memory = await ctx.scheduler_agent.check_permission(
        ToolCall(id="c3", name="set_memory", arguments="{}")
    )
    assert read == "allow"
    assert write == "deny"
    assert set_memory == "deny"


async def test_allow_readonly_permission_mode_skips_read_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    called = False

    async def prompt(_call: ToolCall) -> PermissionDecision:
        nonlocal called
        called = True
        return "deny"

    ctx = build(Config(permission_mode="allow_readonly"), prompt)
    decision = await ctx.agent.check_permission(ToolCall(id="c1", name="read", arguments="{}"))

    assert decision == "allow"
    assert called is False


async def test_ask_each_permission_mode_prompts_for_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    called = False

    async def prompt(_call: ToolCall) -> PermissionDecision:
        nonlocal called
        called = True
        return "deny"

    ctx = build(Config(permission_mode="ask_each"), prompt)
    decision = await ctx.agent.check_permission(ToolCall(id="c1", name="read", arguments="{}"))

    assert decision == "deny"
    assert called is True


def test_agents_md_instructions_flow_to_agent_system_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("aria.app.build_provider", lambda _cfg: FakeProvider(scripts=[]))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    nested = tmp_path / "pkg"
    nested.mkdir()
    (tmp_path / ".git").mkdir()
    (tmp_path / "AGENTS.md").write_text("Root instructions.\n", encoding="utf-8")
    (nested / "AGENTS.md").write_text("Nested instructions.\n", encoding="utf-8")

    ctx = build(Config(system_prompt="User config instructions."), _stub_prompt, cwd=nested)

    assert "Root instructions." in ctx.agent.system_prompt
    assert "Nested instructions." in ctx.agent.system_prompt
    assert ctx.agent.system_prompt.index("Root instructions.") < ctx.agent.system_prompt.index(
        "Nested instructions."
    )
    assert ctx.agent.system_prompt.index("Nested instructions.") < ctx.agent.system_prompt.index(
        "User config instructions."
    )
