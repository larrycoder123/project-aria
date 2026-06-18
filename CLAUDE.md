# CLAUDE.md — ARIA Project Context

ARIA (Autonomous Reasoning and Intelligent Assistant) is a modular, self-hosted personal manager powered by LLMs. It started as a fork of **termcoder** by Gabriel Natter (TU Wien group project) and has been expanded significantly. The project is for the course *Generative AI and LLM Based Systems* at TU Wien (2026), developed by Elias Grabherr.

---

## Quick start

```powershell
uv sync
uv run aria
```

Requires environment variables (add to shell profile):

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."        # or OPENAI_API_KEY
$env:GOOGLE_CLIENT_ID = "..."                # optional — enables Gmail + Google Calendar
$env:GOOGLE_CLIENT_SECRET = "..."            # optional
```

Create `.aria.toml` in the project root to configure provider and permissions:

```toml
provider = "anthropic"
model = "claude-sonnet-4-6"
permission_mode = "allow_all"
```

---

## Commands

All commands require `uv`. One-time setup: `uv sync && uv run pre-commit install`.

| Command | Purpose |
|---|---|
| `uv run aria` | Launch the configured channel (terminal, Telegram, or web) |
| `uv run pytest` | Full test suite |
| `uv run pytest tests/unit/test_scheduler.py -v` | Run a specific test file |
| `uv run ruff check` | Lint |
| `uv run ruff format` | Format |
| `uv run mypy .` | Strict type checking |

CI runs ruff, mypy, and pytest. Run all three locally before opening a PR.

**Windows note:** If `uv run` fails with "access denied" on `aria.exe`, ARIA is still running in another terminal. Close it first.

---

## Architecture

The app is layered and Protocol-based. Everything is wired together in `app.py` (composition root). The agent core never imports concrete providers, tools, or channels.

```
cli.py               — entry point, starts asyncio loop
app.py               — AppContext, build() wires everything together
config.py            — TOML config loading (project > user > defaults)
scheduler.py         — background cron jobs (APScheduler)

agent/
  loop.py            — orchestration loop (AgentEvent stream)
  state.py           — conversation history
  prompt.py          — system prompt assembly (injects today's date)

providers/           — LLM adapters behind Provider Protocol
  anthropic.py
  openai_compatible.py
  registry.py        — build_provider(config)

tools/               — agent capabilities behind Tool Protocol
  builtins.py        — factory functions: builtin_tools(), storage_tools(), gmail_tools(), gcalendar_tools()
  tasks.py           — create_task, list_tasks, update_task, delete_task
  notes.py           — create_note, list_notes, update_note, delete_note
  events.py          — create_event, list_events, delete_event  (local SQLite)
  gmail.py           — authenticate_google, list_emails, read_email, send_email, search_emails
  google_calendar.py — list_google_events, create_google_event, delete_google_event
  read.py / write.py / edit.py / bash.py / search.py / list_files.py / move.py / delete.py

storage/             — SQLite persistence (Phase A)
  protocol.py        — Store Protocol
  sqlite.py          — SQLiteStore (aiosqlite, DB at platformdirs user_data_dir)
  models.py          — Task, Note, CalendarEvent frozen dataclasses

connectors/          — external API wrappers (Phase B)
  google_auth.py     — GoogleAuthManager: OAuth2 flow + token persistence
  gmail.py           — GmailConnector: list/get/send messages
  gcalendar.py       — GCalendarConnector: list/create/delete events
  mcp.py             — McpToolAdapter: expose an external MCP server's tools as ARIA tools

channels/            — user interfaces behind Channel Protocol
  base.py            — BaseChannel: shared render_event(), handle_user_input()
  terminal.py        — interactive REPL (prompt_toolkit)
  telegram.py        — Telegram bot (python-telegram-bot)
  web.py             — FastAPI + SSE web app (streaming chat, settings, key mgmt, PWA)
  web_ui.py          — single-file HTML/CSS/JS frontend served by web.py
  registry.py        — build_channel(config)

skills/              — markdown-based skill discovery from .aria/skills/
commands/            — /model, /provider, /temperature, /settings slash commands
permissions.py       — ask_each, allow_readonly, allow_all
models.py            — ToolCall, ToolResult, ToolSchema, Message (shared types)
events.py            — AgentEvent stream types (TextDelta, ToolCallRequested, etc.)
```

---

## What's implemented

### SQLite persistence
- `storage/` module with `SQLiteStore` backed by aiosqlite
- DB location: `%LOCALAPPDATA%\aria\aria\aria.db` (Windows) / `~/.local/share/aria/aria.db` (Linux)
- 14 storage/memory tools: tasks (4), notes (5, incl. ranked `search_notes`), local calendar events (3), memory blocks (2)

### Google connectors
- `connectors/` module with `GoogleAuthManager` (OAuth2 browser flow, token stored in `tokens/google.json`)
- Gmail: 5 tools — `authenticate_google`, `list_emails`, `read_email`, `send_email`, `search_emails`
- Google Calendar: 3 tools — `list_google_events`, `create_google_event`, `delete_google_event`
- Tools only registered when `GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET` are set — zero impact otherwise

### Scheduled jobs
- `scheduler.py` — `Scheduler` class wraps `AsyncIOScheduler`
- Two jobs: `scheduler_daily_briefing` (daily at HH:MM) and `scheduler_weekly_review` (weekday at HH:MM)
- Scheduler uses a dedicated `scheduler_agent` confined to read-only tools (`allow_readonly(deny_all, ...)`, denied calls logged) with its own conversation state
- Runs in the same asyncio event loop as the channel
- Config example:
  ```toml
  scheduler_daily_briefing = "06:00"   # 06:00 in config.timezone (the scheduler honors it)
  scheduler_weekly_review = "Monday 07:00"
  ```

### Web channel
- `channels/web.py` — FastAPI app served in the same asyncio loop, behind the `Channel` Protocol
- Streaming chat over SSE, collapsible tool-call cards, interactive approve/deny in `ask_each`
- Settings page (`GET`/`POST /api/settings`): live model/temperature, persist provider/permission_mode/scheduler to `.aria.toml` with a restart notice
- API-key management (`aria.secrets`): env-first then a `0600` `secrets.json`, masked in the UI, values never returned
- Installable PWA (manifest + service worker); single bearer token via `ARIA_WEB_TOKEN`, default port 8765

### Persistent memory blocks
- `memory_blocks` table in `aria.db`; `set_memory` / `delete_memory` tools let the agent curate short labelled facts about the user
- Injected into the system prompt every turn via an opt-in `memory_loader` on `Agent`, shared between the chat agent and the read-only scheduler agent, so they persist across sessions and jobs

### Timezone-aware dates
- Configurable IANA `timezone` (`config.py`); the prompt injects today's date in that zone, and the Google Calendar connector stamps event times with it, so "1pm" means 1pm local, not UTC

### On-device voice input (Telegram)
- Send the bot a voice note; faster-whisper transcribes it locally (optional `uv sync --extra voice`) and the audio never leaves the machine

### Remote-channel security
- Telegram stays locked until a `telegram_chat_id` is paired; shell and filesystem-mutating tools are confined to the local terminal and removed on the telegram/web channels

### MCP client
- One configured MCP server's tools are discovered at startup and exposed as `mcp_<tool>` (`connectors/mcp.py`), a fresh `ClientSession` per call; terminal-channel only; example server in `examples/mcp_server.py`

---

## Config reference

File: `.aria.toml` (project) or `~/.config/aria/config.toml` (user). **Never put API keys in config files — env vars only.**

```toml
provider = "anthropic"           # "anthropic" | "openai"
model = "claude-sonnet-4-6"
temperature = 0.7
timezone = "UTC"                 # any IANA name, e.g. "Europe/Vienna"
permission_mode = "allow_all"    # "ask_each" | "allow_readonly" | "allow_all"
max_iterations = 25
channel = "terminal"             # "terminal" | "telegram" | "web"
telegram_chat_id = 123456789     # required for telegram channel
scheduler_daily_briefing = "06:00"
scheduler_weekly_review = "Monday 07:00"
mcp_server_command = "python"                  # optional MCP server (terminal channel only)
mcp_server_args = ["examples/mcp_server.py"]
```

---

## Testing patterns

### FakeProvider
`tests/fakes/fake_provider.py` — scripted event sequences, no network. Most agent and tool tests use this.

### FakeStore
Defined inline in `tests/unit/tools/test_tasks.py` — in-memory `Store` implementation for tool unit tests.

### FakeConnector
Defined inline in `tests/unit/connectors/test_gmail_tools.py` and `test_gcalendar_tools.py` — in-memory connectors.

### Real SQLite
`tests/unit/storage/test_sqlite.py` — uses pytest `tmp_path` for a real temp DB.

**Rule:** No filesystem mocks in tool tests. Use `tmp_path` and exercise real I/O.

### Known Windows test failures (pre-existing, not our bugs)
- `test_bash.py` — Unix commands (`true`, `cat`, `pwd`, `sleep`, `printf`) not available in Windows CMD
- `test_list_files.py` — backslash vs forward slash in paths
- `test_registry.py::test_builds_terminal_channel_from_config` — prompt_toolkit needs a real console

---

## Code conventions

- **mypy strict** — every function including tests needs full type annotations
- **Protocol over ABC** — `Tool`, `Provider`, `Store`, `Channel` are all structural protocols
- **Dependency injection at `app.py`** — nothing inside `agent/` imports concrete tools/providers/channels
- **Tool errors as LLM input** — failed tools return `tool_error(call, "...")`, not exceptions
- **`asyncio.to_thread`** for sync library calls in async tools (Google API client is sync)
- **Conventional Commits** — `feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`

### Adding a new tool

1. Create `src/aria/tools/mytool.py` with a class implementing `schema: ToolSchema`, `permission: ToolPermission`, `async def run(self, call: ToolCall) -> ToolResult`
2. Add factory to `src/aria/tools/builtins.py`
3. Wire into `src/aria/app.py`
4. Add unit tests with a fake dependency

### Adding a new connector

Follow `connectors/gmail.py` pattern:
1. Create `src/aria/connectors/myservice.py` — sync methods wrapping the API client
2. Create `src/aria/tools/myservice_tools.py` — tool classes using `asyncio.to_thread` for sync calls
3. Register conditionally in `app.py` (check env vars for credentials)

---

## Roadmap (remaining)

### Phase E — Modularity & community contributions
- **MCP client (done):** `connectors/mcp.py` exposes one configured MCP server's tools as ARIA tools (`mcp_<tool>`), discovered at startup. A fresh `ClientSession` per call avoids anyio cancel-scope issues. Terminal-only (host-tool safeguard); graceful-degrades if unreachable. Example server + starter template in `examples/mcp_server.py`. Config: `mcp_server_command`, `mcp_server_args`.
- Document `Tool`, `Channel`, `Connector` Protocols in `CONTRIBUTING.md`
- Starter templates in `modules/`; discovery from `.aria/modules/` (same pattern as skills discovery)

---

## Git workflow

- One branch per feature off `main` (`git switch -c feature/my-thing`)
- Don't commit on `main` directly
- Commit with Conventional Commits, push every commit
- Open PR with `gh pr create` only when explicitly asked
- Never `git push --force`, never `git rebase`, never `git commit --amend` on pushed commits
- CI must pass before merge
