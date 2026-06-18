# AGENTS.md

This file provides guidance to AI coding agents when working with code in this repository.

## Project

`ARIA` — an open-source, self-hosted personal manager (tasks, notes, calendar, email) powered by LLMs, in Python 3.13. Started as a fork of the `termcoder` coding agent.

## Commands

All commands assume `uv` is installed. One-time setup after cloning: `uv sync && uv run pre-commit install`.

- `uv sync` — install dependencies (also run after pulling changes to `pyproject.toml` or `uv.lock`).
- `uv run aria` — launch the configured channel.
- `uv run pytest` — run the full test suite.
- `uv run pytest tests/test_smoke.py::test_smoke` — run a single test.
- `uv run pytest -k <pattern>` — run tests matching `<pattern>`.
- `uv run ruff check` / `uv run ruff format` — lint and format.
- `uv run mypy .` — type-check (strict mode).
- `uv run pre-commit run --all-files` — run every pre-commit hook against the whole tree.
- `uv run pre-commit autoupdate` — bump pinned hook versions.

CI (`.github/workflows/ci.yml`) runs `ruff check`, `ruff format --check`, `mypy .`, and `pytest`. Run them locally before opening a PR.

## Architecture

> **Source of truth for structure.** This section is the only place that describes the codebase's organization. Update it whenever you add, rename, move, or remove a file or folder — and only here.

Briefly: layer packages plus cross-cutting root modules.

- **Layer packages:** `providers/` (LLM abstraction), `tools/` (one file per tool behind a Protocol + registry: filesystem/shell tools `read.py`, `write.py`, `edit.py`, `bash.py`, `search.py`, `list_files.py`, `move.py`, `delete.py`; storage tools `tasks.py`, `notes.py`, `events.py`, `memory.py`; Google tools `gmail.py`, `google_calendar.py`; plus `builtins.py` registration, `arguments.py` parsing helpers, `filesystem.py` path/traversal helpers, and `results.py` result helpers), `storage/` (SQLite persistence behind a `Store` Protocol: `sqlite.py`, `models.py`), `connectors/` (external API wrappers: `google_auth.py`, `gmail.py`, `gcalendar.py`, and `mcp.py` which exposes an external MCP server's tools as ARIA tools), `skills/` (Agent Skills discovery, inline slash activation, and the `activate_skill` tool), `agent/` (orchestration loop, event-log state with rolling history compaction and a persisted conversation summary, prompt assembly), `commands/` (registry + one file per `/`-prefixed directive), `channels/` (user interaction channels behind a Protocol + registry: `terminal.py`, `telegram.py` + `transcribe.py` (optional on-device voice-to-text), `web.py` + `web_ui.py`, plus `base.py` shared slash-command / skill-injection / event-rendering flow, and `formatting.py` + `telegram_html.py` output helpers).
- **Cross-cutting at the root:** `models.py` (shared types), `events.py` (typed `AgentEvent` stream), `app.py` (composition root: builds the `AppContext`), `cli.py` (entry point), `config.py`, `scheduler.py` (APScheduler-backed daily-briefing / weekly-review jobs), `secrets.py` (env-first provider-key storage with a `0600` fallback file), `instructions.py` (AGENTS.md discovery and loading), `permissions.py` (policy functions; `ask_each`, `allow_readonly`, and `allow_all`), `errors.py`, `logging.py`.

Two things the loop produces that everything else consumes: `AgentEvent`s (the streaming output of `agent/loop.py`, consumed by channels as an async iterator) and shared domain types (`Message`, `ToolCall`, `ToolResult`). Keep both stable — they are the contract.

The provider seam **must** support a hand-written `FakeProvider` for tests. Design the interface around that constraint, not around any specific vendor's wire format or SDK shape — most tests run against the fake with no network and no API key.

Configuration loads from env (`OPENAI_API_KEY`, `OPENAI_BASE_URL`, `ANTHROPIC_API_KEY`) for secrets and from TOML for settings, with precedence `.aria.toml` (project) > `~/.config/aria/config.toml` (user) > built-in defaults.

## Code style and conventions

- **mypy is strict.** Every function (including tests) needs full type annotations. Don't add `# type: ignore` without a comment explaining why.
- **No filesystem mocks in tool tests.** Use pytest's `tmp_path` fixture and exercise real I/O.
- **Tool errors are LLM input, not exceptions.** When a tool fails (file not found, command exits non-zero), return the error text as the tool result so the agent can react. Only let exceptions escape for genuine system failures (provider unreachable, internal bugs) — those halt the turn and surface to the user.
- **`match` vs `isinstance`.** Use `match` for closed-shape dispatch over internal unions or literals (`Message.role`, `AgentEvent`). Use `isinstance` for simple type narrowing, filters, and validation guards.
- **Comments only when the *why* is non-obvious.** Don't paraphrase what the code already says.
- **Conventional Commits** — `feat:`, `chore:`, `fix:`, `docs:`, `test:`, `refactor:`. Match the style of existing commits.

## Git workflow

One PR per logical change (feature, bug fix, refactor, docs update). The user reviews changes in VSCode's source-control view; the AI agent commits and pushes on approval, and opens the PR on a separate signal when the work is ready to share. Merging stays with the user.

- **Branch per change.** `git switch -c <short-slug>` (e.g. `add-edit-tool`, `fix-bash-stderr`) off the latest `main`. Never work on `main` directly. Pulling on `main` is fine; committing on it is not.
- **Don't auto-commit.** Stop after writing changes and let the user review. When they say to commit ("commit," "ship it," "looks good"), run `git commit` (Conventional Commits per § Code style) and `git push -u origin <branch>`. Push every commit — it keeps the remote branch current and is harmless on a feature branch. Natural milestones (e.g. `feat:` for code + `test:` for tests) get their own commit; a single PR will often contain several.
- **Don't auto-PR.** A branch can hold multiple commits before its PR opens. Wait for an explicit signal ("open PR," "PR it"), then run `gh pr create --title "..." --body "..."` with a real body covering the *whole branch's* work — what changed and why, test plan if relevant. Once the PR is open, additional commits on the branch update it automatically; don't open another.
- **Stop after the PR is open.** Don't run `gh pr merge` — the user merges on GitHub after reviewing the PR and CI.
- **No history rewrites.** No `git commit --amend`, no `git rebase`, no `git reset` past committed work. Write meaningful commit messages and treat review fixes as new commits, not amendments.

## Design principles

- **Isolate I/O at the edges.** `agent/`, `permissions.py`, `models.py`, `events.py`, `errors.py` are pure — no `print`, no file I/O, no network. Side effects live in `tools/`, `providers/`, `channels/`, `config.py`, `instructions.py`, `logging.py`. This is what makes the agent loop testable with a `FakeProvider`.
- **`typing.Protocol` over base classes.** Layer seams (provider, tool, permission policy) are structural. Avoid ABCs and deep inheritance.
- **Domain types over primitives.** Give meaningful concepts their own type (`ToolName`, `PermissionDecision`, `Turn`, …). Avoid `dict[str, Any]` at module boundaries — mypy can't help you there.
- **Flat over nested.** Early returns over `else` ladders; short functions over 50-line bodies. If a function needs scrolling to read, it's doing too much.

## Modularity

Swap a provider, tool, permission policy, or channel without touching the agent core. The mechanisms:

- **Protocols where there's swappability or a test fake.** `Provider` and `Tool` meet that bar — each has multiple implementations and a dedicated fake. Single-impl concepts (`AppContext`, `Config`, `State`, permission functions) use plain classes / plain functions; promote to Protocol when the second implementation actually appears.
- **Dependency injection at the composition root.** `app.py` builds the `AppContext`; `cli.py` builds the configured channel and hands it the runtime objects. The agent receives `provider`, `tools`, and a permission-check callable as constructor args. Nothing inside `agent/` or `permissions.py` imports a concrete provider, tool, or channel — the user-prompt is passed in as a callable at composition time.
- **Stable internal types as the lingua franca.** `Message`, `ToolCall`, `ToolResult` live in `models.py`; `AgentEvent` in `events.py`. Each provider adapts to/from those types at its boundary; the core never sees OpenAI/Anthropic-shaped data.
- **Registry + name lookup for any extensible family.** Anything with — or plausibly with — multiple implementations lives in its own package: one file per implementation, a small registry, config-driven selection. `providers/` and `tools/` are the templates; new families adopt the same shape.
- **Use the family shape from instance #1.** When something *could* grow into a family with peers, put it in its own package with a registry from the start — even if only one implementation exists today. Protocols can wait for the second implementation to land (per above); module structure can't, because moving inlined code later touches every call site. This isn't a speculative abstraction (see § What not to add) — you're using established machinery, just placing code in the right module instead of inlining it at `app.py` or in a cross-cutting root file.
- **No module-level singletons or globals.** State that outlives a single call belongs in an explicit object threaded through constructors.

## What not to add

Keep the foundation clean. Do not introduce:

- Backwards-compatibility shims, feature flags, or stub interfaces for speculative future work.
- Sandboxing or telemetry.
- A docs site (`mkdocs` / `sphinx`). README suffices.

## Roadmap

Shipped: the persistence layer (`storage/`), Google connectors (`connectors/`), scheduled jobs (`scheduler.py`), the web channel (`channels/web.py` + `web_ui.py`), on-device Telegram voice input (`channels/transcribe.py`), timezone-aware date reasoning (`config.timezone`), host tools confined to the local terminal on remote channels, and an MCP client (`connectors/mcp.py`) that exposes an external MCP server's tools as `mcp_<tool>`. Rolling history compaction (`agent/compaction.py`) bounds the context window, and the summary persists to `aria.db` as an episodic-memory tier. An outcome-based eval suite lives in top-level `evals/` (kept out of `tests/` so CI never hits the network).

Remaining:

1. **Module schema** — document `Tool`, `Channel`, `Connector` Protocols in `CONTRIBUTING.md` with templates in `modules/` for community contributions.
