# ARIA · Presenter prep for poster page 3

Michael Bösch · Group 52 · Generative AI & LLM Based Systems, TU Wien 2026

---

## Part 1 · How ARIA works

**Elevator pitch.** ARIA is a self-hosted personal assistant: one LLM agent that manages your tasks, notes, calendar and email through plain conversation, from the terminal, Telegram, or a web app. All data lives in a local SQLite database on your own machine. The model provider is swappable, and every capability plugs in behind a small Python Protocol, so the core never changes when something new is added.

### The architecture: three layers, one composition root

- **Channels (top):** terminal REPL, Telegram bot, web app (FastAPI + Server-Sent Events). All implement the same `Channel` Protocol: take user input, render the agent's event stream.
- **Agent core (middle):** the orchestration loop in `agent/loop.py`. It holds conversation state, assembles the system prompt (today's date and durable memory are injected each turn), gates every tool call through a permission policy, and emits a stream of typed `AgentEvent`s (`TextDelta`, `ToolCallRequested`, `ToolCallStarted`, `ToolCallCompleted`, `TurnComplete`).
- **Capabilities (bottom):** LLM providers (Anthropic, OpenAI-compatible), 30 tools in 8 categories, SQLite storage, Google connectors, and the scheduler. Each sits behind its own Protocol (`Provider`, `Tool`, `Store`).

Everything is wired together in exactly one place, `app.py` (the composition root). The agent core never imports a concrete tool, provider or channel; it only knows the Protocols. That is dependency injection without a framework.

### One agent turn, step by step

1. A channel receives your message and calls `agent.run_turn(text)`.
2. The core loads durable memory, compacts old history if needed, appends your message, and streams the conversation plus all tool schemas to the provider.
3. The LLM answers with text and/or tool calls. Each requested call goes through the permission policy (`ask_each`, `allow_readonly`, or `allow_all`).
4. Allowed tools run; their results (success **or** failure) are appended as tool messages, and the loop calls the provider again. This repeats until the LLM replies without tool calls, capped at 25 rounds per turn.
5. Every step is emitted as a typed event, so each channel renders the same turn its own way: streamed text and collapsible tool-call cards in the web app, plain text in the terminal.

### The capabilities behind the agent

- **Storage:** aiosqlite database in the user data dir. Tasks, notes (with ranked FTS5 full-text search), local calendar events, and memory blocks.
- **Connectors:** `GoogleAuthManager` runs the OAuth2 browser flow once and stores the token locally. Gmail (5 tools) and Google Calendar (3 tools) wrap Google's synchronous client in `asyncio.to_thread`. They register only when credentials are set, zero impact otherwise.
- **Scheduler:** APScheduler cron jobs (daily briefing, weekly review) in the same asyncio event loop, pinned to UTC, run by a separate read-only agent.
- **Memory:** the agent curates short labelled facts via `set_memory`; they are injected into the system prompt every turn and shared with the scheduler agent, so they persist across sessions.

**Stack:** Python 3.13 · FastAPI + SSE · APScheduler · aiosqlite · prompt_toolkit · python-telegram-bot · ruff, strict mypy and pytest in CI.

---

## Part 2 · Page 3 in depth

### The demo: what one message actually does

"Add lunch with Anna next Monday at 12:00" on Telegram:

1. **Channel:** the Telegram bot receives the message and calls `run_turn()`.
2. **Core:** the system prompt already contains today's date, so the model can resolve "next Monday" to a concrete date.
3. **LLM decides:** it emits a `create_google_event` call with title, start and end as arguments.
4. **Dispatch:** the call passes the permission check, the tool hands it to the Google Calendar connector, which calls Google's API (sync client, run in a thread).
5. **Result → reply:** the tool result goes back to the LLM, which confirms in natural language; the answer streams back into the chat. The event is now really in Google Calendar.

The point to make at the poster: **one sentence crossed all three layers** (channel → agent core → connector), and the identical flow works in terminal and web because channels only consume the event stream. The follow-up "remind me that morning" calls `create_task`, and that task surfaces in the next scheduled daily briefing: a reactive request with proactive follow-through.

### The four key design decisions (and the why)

**1 · Protocols + one composition root.** A Python `Protocol` is structural typing: any class with the matching methods satisfies it, no inheritance required. The core depends only on Protocols; `app.py` wires the concrete pieces. Why: extension without modification. The web channel and the Google connectors were added without touching the agent loop, which is the claim tested in practice.

**2 · Tool errors as LLM input.** A failing tool never raises through the loop. It returns a `ToolResult` with `is_error=True`, which is fed back to the model like any other result. Why: the model reads the error and recovers mid-turn (retries, fixes its arguments, or picks another path). War story for Q&A: at one point the error flag was dropped at the provider boundary, so failures looked like successes and the model confidently reported broken actions as done. Threading `is_error` end-to-end fixed it.

**3 · Read-only scheduler agent.** Scheduled jobs run unattended, with nobody there to approve actions. The scheduler therefore gets its own `Agent` with the policy `allow_readonly(deny_all, ...)`: read-only tools pass, everything else is denied and logged for audit. It also keeps separate conversation state. Why: a background agent with write access is a standing risk (runaway actions, prompt injection through data it reads).

**4 · History auto-compaction.** The full history is re-sent on every provider call, so long chats would blow up context and cost. Before each turn the core estimates tokens with a cheap heuristic (about 4 characters per token); above a budget of 8,000 estimated tokens it has the LLM summarize the oldest turns and folds that summary into the system prompt. The last 4 turns always stay verbatim, the cut lands only on turn boundaries (a tool call is never split from its result), and compaction is best-effort: if summarization fails, the turn proceeds uncompacted with a logged warning.

### Learnings (middle column)

- **Decoupled by design** was validated by use, not by argument: new channels, tools and connectors landed with zero changes to the agent loop.
- **Resilience** came from treating failures as data the model can see, not exceptions that kill the turn.
- **Tests as a speed enabler:** the test suite is larger than the source (about 7,100 test lines vs 6,100 source lines; 419 tests, all passing). `FakeProvider` scripts the LLM's behavior with no network; storage tests run real SQLite in temp dirs. That net is what made refactors like compaction safe to do late in the project.

### Limitations → what's next (right column): the background to know

- **Hand-coded connectors → MCP.** The Model Context Protocol is an open standard (introduced by Anthropic, late 2024) in which servers expose tools and resources over JSON-RPC and any client can consume them. Plan: ARIA becomes an MCP *client* via the official Python SDK; an adapter maps each MCP tool 1:1 onto ARIA's existing `Tool` Protocol, so permission gating keeps working unchanged, and thousands of community MCP servers replace hand-written connectors.
- **No place to share modules → community store.** With connectors as MCP servers and the Protocols documented, third-party modules become drop-in (discovery from `.aria/modules/`, same pattern as the existing skills discovery).
- **Flat memory blocks → local semantic search.** Today memory is short labelled text blocks plus FTS5 keyword search over notes. Next: `sqlite-vec`, a SQLite extension for vector search, with embeddings computed locally (e.g. nomic-embed-text via Ollama) and fused with FTS5 keyword results (hybrid search). Key point: it stays inside the same `aria.db` file and never leaves the machine, no external vector database needed.
- **No quantitative eval → ARIA-bench.** Unit tests prove the plumbing, not the agent's judgment. Plan: a stateful benchmark of 30 to 50 tasks where each task runs end-to-end and the assertion is on the final SQLite state, not on the text. Report **pass^k** (from τ-bench): the probability that all k independent runs succeed, which measures reliability rather than one lucky run. The known bottleneck in such agents is argument grounding (right dates, right fields), not tool selection.

### Likely questions, and answers that hold up

- **"100% local? You're calling a cloud LLM API."** Data at rest is 100% local: SQLite, OAuth tokens, config. Inference goes to whichever provider you configure, and because the provider layer is OpenAI-compatible, that can be a local model served by Ollama. Then nothing leaves the machine.
- **"Prompt injection? The agent reads email."** Honest answer: a real, open problem for every tool-using agent. Our mitigations: permission modes (`ask_each` requires human approval per call), the unattended scheduler is hard-sandboxed to read-only, and denied calls are logged. We do not claim to have solved it.
- **"Why no LangChain?"** The course goal is understanding the agent loop, and ours is about 200 lines, fully typed and tested. Frameworks hide exactly the part we wanted to own; the Protocols give us the plug-in benefits without the dependency.
- **"What if the LLM picks the wrong tool or bad arguments?"** Tool schemas constrain the call, failures return as input so the model self-corrects, an iteration cap (25) stops loops, and the permission gate stops anything destructive. What is missing is measurement, which is exactly the ARIA-bench roadmap item.
- **"Why SQLite, not Postgres or a vector DB?"** Single user, single file, zero ops, trivial backup, and the search roadmap (FTS5 + sqlite-vec) stays inside that same file. Heavier infrastructure adds nothing here.
- **"How do long conversations work?"** See design decision 4: estimate, summarize the oldest turns, keep the last 4 verbatim, fold the summary into the system prompt.
- **"Can multiple people use it?"** Single-user by design; the web channel has one bearer token. Multi-user would need per-user state, auth and scoping, deliberately out of scope.
- **"What was the hardest part?"** The failure paths: making errors visible to the model (`is_error` end-to-end) and making background jobs safe (read-only sandbox). The happy path was the easy half.
