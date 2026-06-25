<h3 align="center">ARIA</h3>

<p align="center">
  A self-hosted personal manager powered by LLMs.<br>Talk to it in plain language from your terminal, Telegram, or the web.
</p>

<p align="center">
  <a href="https://github.com/larrycoder123/project-aria/actions/workflows/ci.yml"><img src="https://github.com/larrycoder123/project-aria/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/larrycoder123/project-aria/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License" /></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.13%2B-blue.svg" alt="Python 3.13+" /></a>
</p>

---

## What it is

ARIA (Autonomous Reasoning and Intelligent Assistant) keeps your tasks, notes, calendar events, and emails in one place and lets you manage them by talking instead of clicking through forms. Your data lives in a local SQLite file on your machine. You point ARIA at an LLM provider of your choice, a hosted one like Anthropic or OpenRouter, or a local model through Ollama. It can also run jobs on a schedule, like a morning briefing and a weekly review.

The agent core sits behind four Python Protocols: channels, tools, providers, and storage. You can swap or add an implementation without touching the loop. (Gmail and Google Calendar are wrapped as tools today; a dedicated connector Protocol is on the roadmap.)

## What's in this repo

- **Run it:** follow [Quick start](#quick-start) below. This README is the single entry point.
- **Demo video:** [watch on Google Drive](https://drive.google.com/file/d/1d8g99J20lluU42Zb87uc9nvOqC-ug_FW/view?usp=sharing) (also linked from [`demo/`](demo/)).
- **Poster:** [`poster/poster.pdf`](poster/poster.pdf).
- **Feedback from the poster session and what we changed:** [`CHANGES.md`](CHANGES.md).

## Quick start

You need the [uv](https://docs.astral.sh/uv/) package manager, Python 3.13 or newer (uv installs it for you if your system Python is older), and an API key for one LLM provider. If you already have an OpenAI or Anthropic key, use it. If not, [OpenRouter](https://openrouter.ai/keys) gives you one key for many models from a free account.

1. Install uv if you do not have it. On macOS or Linux:
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```
   On Windows, or for other methods, see the [uv install guide](https://docs.astral.sh/uv/getting-started/installation/).

2. Install ARIA and its dependencies. This also downloads Python 3.13 if your system Python is older:
   ```bash
   uv sync
   ```

3. Add your API key. Copy the example file, then open `.env` and paste the key for your provider (see [Choosing a provider](#choosing-a-provider) for which fields each one needs):
   ```bash
   cp .env.example .env        # Windows: copy .env.example .env
   ```

4. Set the model. Copy the example config:
   ```bash
   cp .aria.toml.example .aria.toml   # Windows: copy .aria.toml.example .aria.toml
   ```
   It comes ready for OpenRouter (`provider = "openai"`, `model = "anthropic/claude-haiku-4.5"`), so for the default setup you do not need to edit it. For Anthropic, OpenAI, or a local model, change those two lines using the matching row in [Choosing a provider](#choosing-a-provider). To use the web UI instead of the terminal, uncomment `channel = "web"`.

5. Run it:
   ```bash
   uv run aria
   ```

ARIA starts in the terminal. Try `add a task: buy milk, priority high`, then `show my tasks`. If your first message returns an auth error, re-check the key and model from steps 3 and 4. Press Ctrl-D to exit.

Prefer pip over uv? With Python 3.13 active, `pip install -e .` then `python -m aria` works too. uv is recommended because it also installs the right Python version for you.

### Choosing a provider

ARIA works with any Anthropic or OpenAI-compatible endpoint. Put your key in `.env` and set the matching `provider` and `model` in `.aria.toml`. Both must point at the same row:

| Provider | In `.env` | In `.aria.toml` |
|---|---|---|
| OpenRouter (one key, many models) | `OPENAI_API_KEY=<openrouter key>`<br>`OPENAI_BASE_URL=https://openrouter.ai/api/v1` | `provider = "openai"`<br>`model = "anthropic/claude-haiku-4.5"` |
| Anthropic | `ANTHROPIC_API_KEY=sk-ant-...` | `provider = "anthropic"`<br>`model = "claude-sonnet-4-6"` |
| OpenAI | `OPENAI_API_KEY=sk-...` | `provider = "openai"`<br>`model = "gpt-4o-mini"` |
| Local (Ollama), no key | `OPENAI_BASE_URL=http://localhost:11434/v1` | `provider = "openai"`<br>`model = "llama3.2"` |

OpenRouter speaks the OpenAI API, so it uses `provider = "openai"`; the `anthropic/...` is just the model name, not the Anthropic provider. The `.env` template is set up for OpenRouter, so for the other providers you adjust two things: for Anthropic, uncomment `ANTHROPIC_API_KEY` and delete the `OPENAI_BASE_URL` line; for OpenAI or a local model, change or delete `OPENAI_BASE_URL`. A key exported in your shell always wins over `.env`.

## What's local, what's not

ARIA is local-first, not air-gapped. What stays local and what leaves your machine:

- Your data (tasks, notes, events, memory) stays in a local SQLite file. Telegram voice notes are transcribed on your machine. Nothing is written to a cloud database.
- Your messages, the memory injected into the prompt, and anything a tool reads (file contents, emails, notes) go to whichever model you configure. A hosted provider sees them; a local model through Ollama does not.
- The Gmail and Calendar tools call Google's APIs with your OAuth token, and only when you turn them on.

So how private ARIA is depends on the provider and connectors you pick, not on ARIA alone. For a fully local setup, use Ollama and skip the Google tools.

## What's working

### Personal manager
- Tasks: create, list (filter by status or priority), update, delete. Saved across sessions.
- Notes: create, full-text search, update, delete. Tags supported.
- Local calendar: create, list (filter by date range), and delete events stored in SQLite.
- Dates resolve in your configured timezone, so "this week", "next Monday", and "morgen" work even near midnight.
- Everything lives in one SQLite file in your platform's user-data directory (`~/.local/share/aria/aria.db` on Linux, `~/Library/Application Support/aria/aria.db` on macOS, `%LOCALAPPDATA%\aria\aria\aria.db` on Windows).

### Google integration
Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` (from Google Cloud Console) to turn these on. ARIA opens a browser for consent on first use and stores the token locally.
- Gmail: list the inbox, read full emails, send, and search with Gmail query syntax.
- Google Calendar: list (by date range), create (all-day or timed), and delete events.

### Web app
A browser UI served by the same process.
- Streaming chat over Server-Sent Events, with collapsible tool-call cards and markdown.
- Approve or deny each tool call inline when running in `ask_each` mode.
- Settings page for provider, model, temperature, permission mode, and scheduler times; changes persist to `.aria.toml`.
- Save provider keys from the UI into a `0600` secrets file (values are never shown back).
- Installable as a PWA behind a single bearer token (`ARIA_WEB_TOKEN`).

### Channels and providers
- Three channels: terminal (REPL), Telegram bot, and web app (FastAPI and SSE).
- Two provider types: Anthropic and OpenAI-compatible. The OpenAI-compatible one reaches OpenRouter and local models (Ollama, LM Studio, vLLM) through `OPENAI_BASE_URL`, no API key needed for local.
- Voice input: send the Telegram bot a voice note and faster-whisper transcribes it on your machine (optional: `uv sync --extra voice`).
- File and shell tools: read, write, edit, search, list, move, delete files, and run shell commands. These run only on the local terminal. Remote channels (Telegram, web) get read-only inspection plus the storage and Google tools, so a remote message cannot reach your host.
- Permission modes: confirm every action (`ask_each`), auto-allow reads (`allow_readonly`), or trust everything (`allow_all`).
- Agent Skills: reusable markdown skills from `.aria/skills/`, run inline with `/skill-name`.
- Slash commands: switch provider, model, or temperature mid-session, or print the current config with `/settings`.
- Project instructions: `AGENTS.md` files load from the current directory upward into the system prompt.

### Memory
ARIA keeps context across turns and restarts in three tiers, all in `aria.db`:
- Core: short labelled facts about you, always injected into the prompt. The agent curates them with `set_memory` and `delete_memory`.
- Recall: full-text note search (SQLite FTS5, BM25-ranked).
- Episodic: the rolling conversation summary is saved, so ARIA remembers the gist of past sessions after a restart.

### Evaluation
`evals/` measures real reliability. Each scenario runs the real agent loop against the real model and checks the final database state, then reports `pass^k` (success on all k runs) and latency. Latest run: 8 of 8 scenarios pass on all 3 runs (24 of 24), about 3.4s median, on `claude-haiku-4.5`. Run it with `uv run python -m evals`. It lives outside `tests/`, so CI never makes network calls.

## Talking to ARIA

Just write in plain language. German and English both work.

### Tasks
```
Erstell eine Aufgabe: "Präsentation vorbereiten", Priorität hoch, fällig am 2026-06-20
Add a task: "Review pull requests", priority medium
Show my high priority tasks
Markier Aufgabe 1 als erledigt
Lösch Aufgabe 3
```

### Notes
```
Schreib eine Notiz "Projektideen" mit dem Inhalt: ARIA soll Gmail und Kalender können
Create a note "Meeting summary" with content: Decided to go with FastAPI. Tags: work, decisions
Search notes for "FastAPI"
Update note 2: add tag "archived"
```

### Calendar (local)
```
Erstell einen Termin: "Team Meeting" am 2026-06-10 um 14:00
Create an event: "Doctor appointment" on 2026-06-15 at 09:00, ends 09:30, location "City clinic"
Was steht diese Woche in meinem Kalender?
Lösch Termin 1
```

### Gmail and Google Calendar (need Google setup, below)
```
Zeig mir meine letzten 10 Emails
Search emails for "invoice"
Send an email to alice@example.com: subject "Hello", body "How are you?"
Was steht diese Woche in meinem Google Kalender?
Create a Google Calendar event: "Sprint Review" on 2026-06-15 at 14:00, ends 15:00
```

First-time Google setup:
1. In [Google Cloud Console](https://console.cloud.google.com/), create a project, enable the Gmail API and Google Calendar API, and create an OAuth 2.0 Client ID of type "Desktop app".
2. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env` (or your shell).
3. Tell ARIA "please authenticate Google" (this works in the terminal and the web UI). A consent window opens in a browser on the machine ARIA runs on, you grant access, and the token is saved locally. On a headless remote server there is no browser to open, so authenticate once on a machine with a display and copy `tokens/google.json` across.

## Scheduled jobs

ARIA can run agent turns on a schedule and send the result to your channel. Enable them in `.aria.toml`:

```toml
scheduler_daily_briefing = "08:00"        # every day at 08:00 in your timezone
scheduler_weekly_review = "Monday 09:00"  # every Monday at 09:00 in your timezone
```

- Daily briefing: open tasks plus today's calendar events (Google Calendar if authenticated, local otherwise).
- Weekly review: tasks completed this week, tasks in progress, and overdue tasks.
- Jobs run in the background next to the normal channel. If neither time is set, no scheduler starts.
- The scheduled agent is confined to read-only tools, so a job can read your data but not change files or run shell commands.

## More setup

### Telegram

Create a bot with BotFather, set `channel = "telegram"` in `.aria.toml`, and provide the token:

```bash
export TELEGRAM_BOT_TOKEN="..."     # Windows PowerShell: $env:TELEGRAM_BOT_TOKEN = "..."
uv run aria
```

ARIA stays locked until you pair a chat. Message the bot once, it replies with your chat id, then set `telegram_chat_id = <that id>` in `.aria.toml` and restart. Only the paired chat can drive the agent.

### Web app

Set `channel = "web"` in `.aria.toml` and run `uv run aria`. If `ARIA_WEB_TOKEN` is unset, ARIA generates one and prints it at startup, so it works out of the box. To keep the same token across restarts, set your own:

```bash
export ARIA_WEB_TOKEN="<a long random secret>"   # Windows PowerShell: $env:ARIA_WEB_TOKEN = "..."
```

Open `http://127.0.0.1:8765` and paste the token. The app binds to localhost by default. To reach it from your phone and install the PWA, expose it over your network or a tunnel; see [docs/deploy.md](docs/deploy.md).

### Local model (Ollama)

Run the model fully on your machine, no API key required:

```bash
ollama pull llama3.2
export OPENAI_BASE_URL="http://localhost:11434/v1"   # Windows PowerShell: $env:OPENAI_BASE_URL = "http://localhost:11434/v1"
```

Set `provider = "openai"` and `model = "llama3.2"` in `.aria.toml`, then run `uv run aria`. The same works for any OpenAI-compatible server (LM Studio, vLLM).

### MCP tools

ARIA can use tools from an external [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server. The server's tools are discovered at startup and exposed to the agent as `mcp_<tool>` with no changes to ARIA's core, so MCP is the supported way to add new capabilities.

A small example server ships in `examples/mcp_server.py` (a precise calculator and a word counter). To try it, add to `.aria.toml`:

```toml
mcp_server_command = "python"
mcp_server_args = ["examples/mcp_server.py"]
```

Then, on the terminal channel, ask ARIA to "calculate 1234 * 5678" and it calls the MCP tool. Each call opens its own short-lived session (connect, call, close), so there is no long-lived connection to manage. MCP tools load only on the terminal channel, never on Telegram or web, and a missing or broken server is skipped without blocking startup. Point ARIA at your own server the same way to add weather, home automation, or a company API.

## Configuration

Configuration cascades: `.aria.toml` (project) overrides `~/.config/aria/config.toml` (user) overrides built-in defaults. API keys and tokens stay in environment variables only, never in config files.

```toml
provider = "anthropic"
model = "claude-sonnet-4-6"
channel = "terminal"
temperature = 0.7
timezone = "Europe/Vienna"
permission_mode = "ask_each"
max_iterations = 25
```

- `permission_mode`: `ask_each`, `allow_readonly`, or `allow_all`
- `channel`: `terminal`, `telegram`, or `web`
- `timezone`: any IANA name (e.g. `Europe/Vienna`); used for "today" and calendar event times

See [`.aria.toml.example`](.aria.toml.example) for every option with comments.

## Roadmap

ARIA already extends through an external [MCP server](#mcp-tools): its tools plug into the agent with no core changes. To make first-class in-repo modules just as easy, the next steps are to document the `Tool`, `Channel`, and `Connector` Protocols in `CONTRIBUTING.md`, ship starter templates in `modules/`, and discover them from `.aria/modules/` the same way skills are discovered.

## Deploying

To run ARIA always on, as a Telegram bot or the web app (systemd or Docker), see [docs/deploy.md](docs/deploy.md).

## Development

```bash
uv run ruff check
uv run ruff format --check
uv run mypy .
uv run pytest
```

The main contract is the typed `AgentEvent` stream that `agent/loop.py` produces and channels consume. Providers, tools, channels, and storage adapters sit at the edges; the agent core works with internal domain types only.

## Authors

- **Michael Bösch** — https://github.com/larrycoder123/
- **Elias Grabherr** — https://github.com/CodedbyEli/
- **Gabriel Natter** — https://github.com/nattergabriel

ARIA started as a fork of Gabriel Natter's *termcoder* and was expanded into a self-hosted personal manager for the *Generative AI and LLM Based Systems* course at TU Wien.

## License

[MIT](LICENSE).
