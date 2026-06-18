<h3 align="center">ARIA</h3>

<p align="center">
  An open-source, self-hosted personal manager powered by LLMs.<br>Interact via natural language from any device.
</p>

<p align="center">
  <a href="https://github.com/CodedbyEli/aria/actions/workflows/ci.yml"><img src="https://github.com/CodedbyEli/aria/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/CodedbyEli/aria/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License" /></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.13%2B-blue.svg" alt="Python 3.13+" /></a>
</p>

---

## What it is

ARIA (Autonomous Reasoning and Intelligent Assistant) is a modular, self-hosted personal manager. Interact with it through natural language from any device — terminal, Telegram, or a web interface. It uses LLMs to understand your input and automatically organizes tasks, calendar events, notes, and more into a structured knowledge base. It also manages itself through scheduled jobs like daily briefings, reviews, and maintenance.

The core idea is modularity: the agent core sits behind four Python Protocol seams — channels, tools, providers, and storage — so you can swap or add an implementation without touching the loop. (Connectors like Gmail and Google Calendar are wrapped as tools today; a dedicated connector Protocol is on the roadmap.)

## What's local, what's not

ARIA is **local-first**, not air-gapped. The boundary, stated plainly:

- **Local:** all your data (tasks, notes, events, memory) lives in a local SQLite file, and Telegram voice transcription runs on-device. Nothing is written to a cloud database.
- **Goes to your LLM provider:** your messages, the memory injected into the prompt, and the output of any tool the agent reads (file contents, emails, notes) go to whichever model you configure. With a hosted provider (Anthropic, OpenRouter) that is their cloud; with a **local model (Ollama)** it stays on your machine.
- **Goes to Google:** the Gmail and Calendar tools call Google's APIs with your OAuth token, only when you enable them.

So "private" depends on the provider and connectors you choose, not on ARIA alone. For a fully local setup, use Ollama and skip the Google tools.

## What's working

### Personal manager
- **Tasks** — create, list (with status/priority filters), update, and delete tasks persistently across sessions.
- **Notes** — create, full-text search, update, and delete notes. Tags supported.
- **Calendar events (local)** — create, list (with date range filters), and delete events stored in the local database.
- All local data is stored in a SQLite database (`~/.local/share/aria/aria.db` on Linux/Mac, `%LOCALAPPDATA%\aria\aria\aria.db` on Windows).
- ARIA reasons about dates in your configured local timezone (`timezone = "Europe/Vienna"`), so "this week", "next Monday", or "morgen" resolve correctly even near midnight.

### Google integration
Requires `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` environment variables (from Google Cloud Console). On first use, ARIA opens a browser for OAuth2 consent and stores the token locally.

- **Gmail** — list inbox, read full emails, send emails, search with Gmail query syntax.
- **Google Calendar** — list events (with date range filter), create events (all-day or timed), delete events.

Tools activated automatically when the env vars are set. Call `authenticate_google` once to complete the OAuth flow.

### Web app
A browser UI served by the same process, reachable from any device on your network.

- **Streaming chat** over Server-Sent Events, with collapsible tool-call cards and inline markdown.
- **Interactive approve/deny** of tool calls when running in `ask_each` mode.
- **Settings page** — change provider, model, temperature, permission mode, and scheduler times; changes persist to `.aria.toml`.
- **API-key management** — save provider keys to a `0600` secrets file from the UI (values are never shown back).
- **Installable PWA** behind a single bearer token (`ARIA_WEB_TOKEN`), so you can add it to your phone's home screen.

### Infrastructure
- **Three channels** — terminal (interactive REPL), Telegram bot, and a web app (FastAPI + SSE).
- **Two LLM providers** — Anthropic and OpenAI-compatible. The OpenAI-compatible provider reaches OpenRouter and **local models (Ollama, LM Studio, vLLM) with no API key** via `OPENAI_BASE_URL`.
- **Voice input** — send the Telegram bot a voice note and it transcribes on-device with faster-whisper (optional: `uv sync --extra voice`); the audio never leaves your machine.
- **File & shell tools** — read, write, edit, search, list, move, delete files, and run shell commands. These run **only on the local terminal**; remote channels (Telegram, web) get read-only inspection plus the storage and Google tools, so a remote message can't reach your host.
- **Permission modes** — confirm every action (`ask_each`), auto-allow reads (`allow_readonly`), or fully trusted (`allow_all`).
- **Agent Skills** — reusable markdown-based skills discovered from `.aria/skills/`, activated inline with `/skill-name`.
- **Slash commands** — switch provider, model, or temperature mid-session, or print the current effective config with `/settings`.
- **Project instructions** — `AGENTS.md` files are loaded from the current directory upward and injected into the system prompt.

### Memory

ARIA keeps context across turns and sessions in three tiers, all in `aria.db`:
- **Core** — short labelled facts about you, always injected into the prompt (the agent curates them with `set_memory` / `delete_memory`).
- **Recall** — full-text note search (SQLite FTS5, BM25-ranked).
- **Episodic** — the rolling conversation summary is persisted, so ARIA remembers the gist of past sessions after a restart.

### Evaluation

`evals/` measures real reliability: each scenario runs the real agent loop against the real model and asserts on the final database state, reporting `pass^k` (success on all k runs) and latency. Latest run: **8/8 scenarios pass^3, 24/24 runs, ~3.4s median** on `claude-haiku-4.5`. Run it with `uv run python -m evals`. It lives outside `tests/`, so CI never makes network calls.

## Usage examples

Just talk to ARIA in natural language — German and English both work fine.

### Tasks

```
Erstell eine Aufgabe: "Präsentation vorbereiten", Priorität hoch, fällig am 2026-06-20
Add a task: "Review pull requests", priority medium
Zeig mir alle offenen Aufgaben
Show my high priority tasks
Markier Aufgabe 1 als erledigt
Update task 2: set status to in_progress
Lösch Aufgabe 3
```

### Notes

```
Schreib eine Notiz "Projektideen" mit dem Inhalt: ARIA soll Gmail und Kalender können
Create a note "Meeting summary" with content: Decided to go with FastAPI for the web channel. Tags: work, decisions
Zeig alle Notizen
Search notes for "FastAPI"
Update note 2: add tags "archived"
```

### Calendar (local)

```
Erstell einen Termin: "Team Meeting" am 2026-06-10 um 14:00
Create an event: "Doctor appointment" on 2026-06-15 at 09:00, ends at 09:30, location: "City clinic"
Was steht diese Woche in meinem Kalender?
Show all events in June 2026
Lösch Termin 1
```

### Gmail (requires Google OAuth setup)

```
Zeig mir meine letzten 10 Emails
Show unread emails
Read email <id>
Search emails for "invoice"
Send an email to alice@example.com: subject "Hello", body "How are you?"
```

### Google Calendar (requires Google OAuth setup)

```
Was steht diese Woche in meinem Google Kalender?
Show my Google Calendar events for June 2026
Create a Google Calendar event: "Sprint Review" on 2026-06-15 at 14:00, ends at 15:00
Lösch Google Kalender Termin <id>
```

First-time setup:
1. Create a project in [Google Cloud Console](https://console.cloud.google.com/), enable Gmail API and Google Calendar API, and create an OAuth 2.0 Client ID (Desktop app type).
2. Add to your shell profile: `export GOOGLE_CLIENT_ID="..."` and `export GOOGLE_CLIENT_SECRET="..."`
3. Tell ARIA: `"Please authenticate Google"` → browser opens → grant consent → done.

### Scheduled jobs

ARIA runs agent turns autonomously on a cron schedule and sends the output to the configured channel. Enable in `.aria.toml`:

```toml
scheduler_daily_briefing = "08:00"    # every day at 08:00 in your configured timezone
scheduler_weekly_review = "Monday 09:00"  # every Monday at 09:00, your timezone
```

- **Daily briefing** — lists open tasks and today's calendar events (Google Calendar if authenticated, local otherwise)
- **Weekly review** — lists tasks completed this week, tasks in progress, and overdue tasks
- Jobs run in the background alongside the normal channel loop; if neither key is set, no scheduler is started
- On Telegram, briefings arrive as bot messages; on Terminal, they print to stdout

## Roadmap

ARIA already extends through an external [MCP server](#extending-aria-with-mcp-tools): its tools plug into the agent with no core changes. Next, to make first-class in-repo modules just as easy:
- Document the `Tool`, `Channel`, `Connector` Protocols in `CONTRIBUTING.md`
- Provide starter templates in `modules/`
- Discovery from `.aria/modules/` (same pattern as skills)

## Run from source

ARIA uses [`uv`](https://docs.astral.sh/uv/) (the Python package manager). Install it, then sync dependencies:

```bash
# Install uv (macOS/Linux). Windows + alternatives: https://docs.astral.sh/uv/getting-started/installation/
curl -LsSf https://astral.sh/uv/install.sh | sh

uv sync                 # core install
uv sync --extra voice   # optional: adds on-device Telegram voice input
```

### 1. Pick a model provider

ARIA talks to any OpenAI-compatible or Anthropic endpoint. Copy the env template, then choose **one** setup. The keys in `.env` and the `provider`/`model` in `.aria.toml` must match the **same** row:

```bash
cp .env.example .env    # then edit .env with your key(s)
```

| Provider | In `.env` | In `.aria.toml` |
|---|---|---|
| **OpenRouter** (one key, any model) | `OPENAI_API_KEY=<openrouter key>`<br>`OPENAI_BASE_URL=https://openrouter.ai/api/v1` | `provider = "openai"`<br>`model = "anthropic/claude-haiku-4.5"` |
| **Anthropic** direct | `ANTHROPIC_API_KEY=sk-ant-...` | `provider = "anthropic"`<br>`model = "claude-sonnet-4-6"` |
| **OpenAI** direct | `OPENAI_API_KEY=sk-...` | `provider = "openai"`<br>`model = "gpt-4o-mini"` |
| **Local (Ollama)**, no key | `OPENAI_BASE_URL=http://localhost:11434/v1` | `provider = "openai"`<br>`model = "llama3.2"` |

> **The OpenRouter gotcha:** OpenRouter speaks the OpenAI API, so it uses `provider = "openai"` — the `anthropic/...` is just the model name, *not* the `anthropic` provider. A variable exported in your shell always overrides `.env`.

### 2. Configure and run

`.aria.toml` is **optional** (with no config ARIA runs the terminal channel on `gpt-4o-mini`), but you'll want it to set your provider, model, and channel. Copy the fully-commented template:

```bash
cp .aria.toml.example .aria.toml   # then uncomment what you need
uv run aria
```

On Windows, set environment variables with `$env:NAME = "..."` in PowerShell.

### Telegram

Create a bot with BotFather, set `channel = "telegram"` in `.aria.toml`, and provide the token:

```bash
export TELEGRAM_BOT_TOKEN="..."
uv run aria
```

For security, ARIA stays **locked** until you pair a chat: message the bot once and it replies with your chat id, then set `telegram_chat_id = <that id>` in `.aria.toml` and restart. Only the paired chat can drive the agent.

### Web app

Set `channel = "web"` in `.aria.toml` and start ARIA:

```bash
uv run aria
```

If `ARIA_WEB_TOKEN` is unset, ARIA prints a freshly generated token at startup, so it works out of the box. To keep the same token across restarts (and avoid re-pasting it), set your own:

```bash
export ARIA_WEB_TOKEN="<a long random secret>"
uv run aria
```

Open http://127.0.0.1:8765, paste the token, and optionally add it to your home screen to install the PWA.

### Local model (Ollama)

Run the model fully on your machine, no API key required:

```bash
ollama pull llama3.2
export OPENAI_BASE_URL="http://localhost:11434/v1"
```

Then set `provider = "openai"` and `model = "llama3.2"` in `.aria.toml` and run `uv run aria`. The same works for any OpenAI-compatible server (LM Studio, vLLM).

### Extending ARIA with MCP tools

ARIA can use tools from an external [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server. The server's tools are discovered at startup and exposed to the agent as `mcp_<tool>` with no changes to ARIA's core, so MCP is the supported way to add new capabilities.

A tiny example server ships in `examples/mcp_server.py` (a precise calculator and a word counter). To try it, add to `.aria.toml`:

```toml
mcp_server_command = "python"
mcp_server_args = ["examples/mcp_server.py"]
```

Then, on the terminal channel, ask ARIA to "calculate 1234 * 5678" and it will call the MCP tool. Each call opens its own short-lived session to the server (connect, call, close), so there is no long-lived connection to manage. For safety, MCP tools load only on the terminal channel (your trusted local machine), never on telegram or web, and a missing or broken server is skipped without blocking startup. Point ARIA at your own server the same way to add weather, home automation, or a company API.

## Configuration

Configuration cascades: `.aria.toml` (project) overrides `~/.config/aria/config.toml` (user) overrides built-in defaults. API keys and tokens stay in environment variables only — never in config files.

```toml
provider = "anthropic"
model = "claude-sonnet-4-6"
channel = "terminal"
temperature = 0.7
timezone = "Europe/Vienna"
permission_mode = "ask_each"
max_iterations = 25
```

`permission_mode`: `ask_each` | `allow_readonly` | `allow_all`  
`channel`: `terminal` | `telegram` | `web`  
`timezone`: any IANA name (e.g. `Europe/Vienna`); used for "today" and calendar event times

See [`.aria.toml.example`](.aria.toml.example) for every option with comments.

## Deploying

To run ARIA always-on, as a Telegram bot or the web app (systemd or Docker), see [docs/deploy.md](docs/deploy.md).

## Development

```bash
uv run ruff check
uv run ruff format --check
uv run mypy .
uv run pytest
```

The main contract is the typed `AgentEvent` stream produced by `agent/loop.py` and consumed by channels. Providers, tools, channels, and storage adapters sit at the edges; the agent core works with internal domain types only.

## License

[MIT](LICENSE).
