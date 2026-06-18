# ARIA demo video — recording guide (~4 minutes)

A complete, step-by-step guide for recording the submission screencast. It is
written so someone who did **not** build ARIA can record it without guessing.
Goal of the video: show that **one LLM agent manages real personal data
conversationally, across channels, local-first, and reliably** (with a number).

## How to use this guide

You will record on two channels, so you prepare **two `.aria.toml` files** and
switch between them at the marked points. Switching means: stop ARIA with
**Ctrl-D**, edit `.aria.toml`, then run `uv run aria` again. There is no `/quit`
command; Ctrl-D (or Ctrl-C) exits the terminal app.

Each scene below lists: which config to use, exactly what to run/type, what
should appear on screen, and what to say.

## One-time setup (do this off camera)

1. **Install**, from the repo root:
   ```bash
   uv sync                 # core install
   uv sync --extra voice   # adds on-device voice (needed for the Telegram scene)
   ```
2. **Secrets:** `cp .env.example .env`, then fill in (at minimum):
   - an LLM key: `OPENAI_API_KEY` **+** `OPENAI_BASE_URL` (e.g. OpenRouter) **or** `ANTHROPIC_API_KEY`
   - `TELEGRAM_BOT_TOKEN` (scene 4)
   - `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` (scene 4 calendar)
3. **Config template:** `cp .aria.toml.example .aria.toml`. You'll edit it per the two configs below.
4. **Pair Telegram (scene 4):** with config B active, run `uv run aria`, message your bot once; it replies with your chat id. Put that id in `telegram_chat_id` and restart. (See the README "Telegram bot" section.)
5. **Authenticate Google (scene 4):** in a terminal run, ask ARIA "Please authenticate Google", complete the browser consent once. The token is cached afterward.
6. **Pre-warm so nothing cold-starts on camera:** send one Telegram voice note, run `uv run python -m evals --only create_task --k 1` once, and ask ARIA once to "calculate 2 + 2" (first MCP call spawns a subprocess).
7. **Seed a little data** so lists aren't empty (create two tasks and a note).

### The two configs

**Config A — terminal (scenes 2, 3, 5, 6).** MCP is set up here so the calculator
is ready in scene 6; it's simply unused until then.
```toml
provider = "openai"                 # or "anthropic"
model = "anthropic/claude-haiku-4.5"  # your model
channel = "terminal"
permission_mode = "allow_all"       # so you aren't approving every tool on camera
timezone = "Europe/Vienna"          # your timezone, so dates/calendar are local
mcp_server_command = "python"
mcp_server_args = ["examples/mcp_server.py"]
```

**Config B — Telegram (scene 4).** Same provider/model/timezone, different channel:
```toml
provider = "openai"
model = "anthropic/claude-haiku-4.5"
channel = "telegram"
permission_mode = "allow_all"
timezone = "Europe/Vienna"
telegram_chat_id = 123456789        # your paired chat id (step 4)
```

## Scenes

**1 · Hook (20s).** Title + repo on screen. Say: "ARIA is a self-hosted personal
assistant. You talk to it in plain English or German, and it manages your tasks,
notes, calendar, and email, stored locally on your own machine."

**2 · Terminal: natural language in, action out (60s).** *Config A.* Run
`uv run aria`. Type each line, wait for the tool card + reply before the next:
- `Add a high-priority task to submit the report by Friday.` → a `create_task` card + confirmation.
- `What's on my plate this week?` → `list_tasks`.
- `Save a note: the wifi password is hunter2.` → `create_note`.
- Say: "One sentence in, the agent picks the tool, and the data lands in local SQLite."

**3 · Memory across sessions (30s).** *Config A (same session continues).*
- Type: `Remember that I'm vegetarian.` → `set_memory`.
- **Press Ctrl-D to exit**, then run `uv run aria` again.
- Type: `What do you remember about me?` → it recalls "vegetarian."
- Say: "Memory survives restarts: core facts plus an episodic summary of past conversations, all in the local database."

**4 · Telegram + voice + calendar (60s).** *Switch to Config B and restart first
(`uv run aria`).* Move to the phone.
- Send a **voice note**: "Schedule lunch with Anna next Monday at noon." → ARIA shows `🎙️ heard: …`, then a `create_google_event` card, then the event appears in Google Calendar **at noon local time** (the timezone fix).
- Say: "Voice is transcribed on-device, it never leaves the machine. Same agent, now over Telegram, booking a real calendar event at the right local time."
- (Requires `uv sync --extra voice`; without it the bot replies with an install hint.)

**5 · Local-first + reliability (45s).** *Any terminal.*
- Say the boundary honestly: "Your data is 100% local. The model is whatever you point it at: a hosted provider, or Ollama running fully on your machine."
- Run `uv run python -m evals --only create_task --k 1` (fast, live), then show `evals/RESULTS.md` for the headline: "8 of 8 scenarios pass on every one of 3 runs."
- Say: "Reliability is a number here, not a claim."

**6 · Extending ARIA with MCP (25s).** *Switch back to Config A and restart.* On
startup the log shows `loaded 2 MCP tool(s)`.
- Type: `Use your calculator tool to compute 1234 * 5678.` → a `→ mcp_calculate` card, then the exact answer **7006652**.
- Say: "ARIA discovered that tool at startup from an external MCP server, with no changes to the agent core. That's how you extend it: point it at any MCP server and its tools just appear."

**7 · Architecture close (20s).** Show poster page 2 (the layer diagram). Say:
"One agent core behind four Protocol seams, channels, tools, providers, storage,
so it extends without rewrites, like the MCP tool you just saw. Self-hosted, MIT,
on GitHub."

## Notes and fallbacks

- Keep each action snappy; cut dead air while the model thinks.
- If a live API call is slow, `evals/RESULTS.md` and the poster are reliable things to show instead.
- Channel and config changes only happen at scenes 4 and 6; everywhere else you stay in the same running session.
- Total target: 3 to 4 minutes. Better tight than complete.
