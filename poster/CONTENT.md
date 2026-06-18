# ARIA Poster — Source Content

Factual content for the poster, verified against the codebase. Numbers here are the
single source of truth for the HTML. Update here first, then the HTML.

> Test count confirmed via `uv run pytest --collect-only`: **419 tests collected**.

---

## Identity

- **Name:** ARIA — Autonomous Reasoning and Intelligent Assistant
- **Course:** Generative AI and LLM Based Systems · TU Wien · 2026
- **Group:** Group XX (placeholder)
- **Members:** Michael Bösch · Gabriel Natter · Elias Grabherr
- **Origin:** Started as a fork of *termcoder* (Gabriel Natter, TU Wien), expanded into a
  personal-assistant platform.
- **License:** MIT · self-hosted · open source

## One-line hero (the 3-second takeaway)

> A self-hosted, LLM-powered personal manager you talk to in plain language, from any device.

## Abstract

ARIA turns natural language into organized action. Tell it what you need in plain English
or German, from a terminal, Telegram, or the web, and an LLM agent reads your intent and
manages your tasks, notes, calendar, and email in a local, persistent knowledge base. It
also runs itself: scheduled agent turns deliver daily briefings and weekly reviews. Every
part, channels, tools, providers, connectors, follows a small set of Protocols, so the
system is modular by construction and meant to be extended.

## Initial situation / problem

- Personal information (tasks, notes, calendar, email) is **scattered across disconnected apps**.
- Managing it means clicking through forms, not just **saying what you want**.
- Cloud assistants put your data **in someone else's hands**.
- Assistants are **reactive**: they wait to be asked instead of working in the background.

**Questions we set out to answer**
1. Can a single LLM agent manage real personal data (CRUD over tasks/notes/calendar/email)
   reliably enough to trust?
2. Can it be **self-hosted and private**, with data staying on your own machine?
3. Can it be **modular**, so new channels, tools, and connectors plug in without touching
   the core?
4. Can it act **proactively** on a schedule, not only on demand, without write-access risk?

## Approach — how the system works

**Layered, Protocol-based architecture.** The agent core never imports concrete providers,
tools, or channels; everything is wired in one composition root (`app.py`) via dependency
injection. Four structural Protocols are the extension contracts:

- `Provider` — LLM adapters (Anthropic, OpenAI-compatible)
- `Tool` — agent capabilities (30 tools)
- `Store` — SQLite persistence
- `Channel` — user interfaces (terminal, Telegram, web)

**The agent turn (data flow).**
```
User input (Channel) -> Agent.run_turn() -> Provider (LLM)
   -> AgentEvent stream -> Tool dispatch -> Store / Connector / filesystem
   -> result fed back to LLM -> TurnComplete -> rendered by Channel
```
The contract between core and channels is a typed **AgentEvent stream** (5 events:
`TextDelta`, `ToolCallRequested`, `ToolCallStarted`, `ToolCallCompleted`, `TurnComplete`).

**Key design decisions**
- Protocol-over-ABC + a single composition root → core is fully decoupled; new module = a
  contained change.
- **Tool errors are returned to the LLM as input**, not raised, so the agent recovers.
- **Scheduler runs a read-only sandboxed agent** (`allow_readonly`, denied calls logged):
  autonomy without write risk.
- **History auto-compaction** (pure ~4 chars/token heuristic) keeps long chats in budget.
- **Secrets are env-first**, never in config files; optional `0600 secrets.json`.
- Sync Google calls wrapped in `asyncio.to_thread` to stay non-blocking.

**Models / tools used**
- LLMs: Anthropic + any OpenAI-compatible endpoint (OpenAI, OpenRouter, local llama.cpp).
- Stack: Python 3.13, FastAPI + SSE, APScheduler, aiosqlite, prompt_toolkit, rich,
  python-telegram-bot, platformdirs, uv. Quality gate: ruff + mypy (strict) + pytest in CI.

## Results / demo — what the PoC does today

**Capabilities (verified counts)**
- **30 agent tools** across **8 categories**: Tasks (4), Notes (5, incl. ranked search),
  Local calendar (3), Gmail (5), Google Calendar (3), Persistent memory (2),
  File ops (7), Shell (1). Baseline 22 tools; the 8 Google tools register only when
  credentials are set.
- **3 channels:** terminal REPL, Telegram bot, web app.
- **2 LLM providers**, **3 permission modes** (`ask_each`, `allow_readonly`, `allow_all`).
- **2 scheduled jobs:** daily briefing, weekly review.
- **Persistent memory blocks** the agent curates about you, injected every turn.

**Demo surfaces**
- **Web app:** streaming chat (SSE), collapsible tool-call cards, inline approve/deny,
  live settings, masked API-key management, installable PWA (default port 8765).
- **Telegram:** chat with ARIA from your phone; scheduled briefings arrive as messages.
- **Terminal:** interactive REPL with the same tool rendering + slash commands.

**Example flow (natural language → structured action)**
> "Add lunch with Anna next Monday at 12:00" → ARIA calls `create_google_event` →
> event appears in Google Calendar. One sentence in, real change out.

**Quality signals (meaningful, not vanity counts)**
- **Strictly type-checked** end to end (mypy strict), **CI-gated**: ruff + mypy + pytest
  must pass to merge.
- **Runs fully local** — your data lives in SQLite on your own machine, no third-party cloud.
- **Modular by construction** — 4 Protocols mean a new channel/tool/provider is a contained,
  test-covered change, not a core rewrite.

## Learnings & limitations

**What worked**
- The Protocol + composition-root design paid off: channels, tools, and connectors were
  added without touching the agent loop.
- Treating tool failures as LLM input made the agent resilient.
- A test suite larger than the source gave confidence to refactor fast.

**What is incomplete / what we'd do differently**
- **Phase E (community module system)** is architecturally ready but not yet packaged:
  `CONTRIBUTING.md` Protocol docs, starter templates, `.aria/modules/` discovery.
- **Scheduler is pinned to UTC** (job times are not local).
- **Google features need manual OAuth setup** (not zero-config).
- Most dependencies are unpinned (reproducibility caveat).
- Next time: pin dependencies and design the module-distribution story up front.
