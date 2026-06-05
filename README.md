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

The core idea is modularity: all components follow standardized schemas so anyone can easily build and share their own modules — connectors (Gmail, Google Calendar), channels (Telegram, web app), or other extensions.

## Features

- Ask for code changes or codebase explanations from a terminal chat.
- Use the terminal channel by default, or connect through a single Telegram bot chat.
- Watch streamed responses and live tool-call status while the agent works.
- Let the agent read, list, search, create, edit, move, and delete files, and run project commands.
- Choose the approval style that fits the task: confirm every action, auto-allow read-only inspection, or run fully trusted.
- Use OpenAI, Anthropic, or an OpenAI-compatible endpoint such as OpenRouter or a local server.
- Give the agent project-specific guidance with `AGENTS.md` files inherited from parent directories.
- Add reusable local Agent Skills and activate them inline with `/skill-name`.
- Switch provider, model, and temperature during a session with slash commands.

## Run from source

```bash
uv sync
export OPENAI_API_KEY="..."
uv run aria
```

To use Anthropic instead:

```bash
export ANTHROPIC_API_KEY="..."
uv run aria
/provider anthropic
/model <anthropic-model>
```

OpenAI-compatible providers such as OpenRouter or local llama.cpp servers can be used by setting `OPENAI_BASE_URL`.

To use Telegram, create a bot with BotFather, set `channel = "telegram"` in config, and provide the token as an environment variable:

```bash
export TELEGRAM_BOT_TOKEN="..."
uv run aria
```

## Configuration

Configuration starts with built-in defaults, then applies `~/.config/aria/config.toml`, then `.aria.toml` in the project. Project settings override user settings. API keys and base URLs stay in environment variables.

```toml
provider = "openai"
channel = "terminal"
model = "gpt-4o-mini"
temperature = 0.7
permission_mode = "ask_each"
max_iterations = 25
```

Supported `permission_mode` values are `ask_each`, `allow_readonly`, and `allow_all`.
Supported `channel` values are `terminal` and `telegram`.

## Development

```bash
uv run ruff check
uv run ruff format --check
uv run mypy .
uv run pytest
```

The main contract is the typed `AgentEvent` stream produced by `agent/loop.py` and consumed by channels. Providers, tools, and channels adapt at the edges; the agent core works with internal domain types instead of vendor SDK objects.

## License

[MIT](LICENSE).
