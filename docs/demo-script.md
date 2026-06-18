# ARIA demo video — script (~4 minutes)

A shot-by-shot script for the submission screencast. Goal: show that **one LLM
agent manages real personal data conversationally, across channels, local-first,
and reliably** (with a number).

## Before you record

- `.env` filled in (an OpenRouter or Anthropic key; optionally Google + Telegram).
- **Pre-warm anything that cold-starts:** send one Telegram voice note and run
  `uv run python -m evals --only create_task --k 1` once, so the Whisper model and
  the first API call aren't slow on camera.
- Seed a couple of tasks so lists aren't empty.
- For the MCP scene: set `mcp_server_command`/`mcp_server_args` to the example
  server (see the README) and run one calculation off-camera so the first
  subprocess spawn isn't slow.
- Use `permission_mode = "allow_all"` so you aren't approving every tool on camera
  (or show one approval in `ask_each` to demonstrate the permission gate).

## Scenes

**1 · Hook (20s).** Title + repo on screen. "ARIA is a self-hosted personal
assistant. You talk to it in plain English or German, and it manages your tasks,
notes, calendar, and email — stored locally on your own machine."

**2 · Terminal: natural language in, action out (60s).** Run `uv run aria`.
- "Add a high-priority task to submit the report by Friday." → show the
  `create_task` card + confirmation.
- "What's on my plate this week?" → `list_tasks`.
- "Save a note: the wifi password is hunter2." → `create_note`.
- Say: "One sentence; the agent picks the tool and the data lands in local SQLite."

**3 · Memory across sessions (30s).**
- "Remember that I'm vegetarian." → `set_memory`.
- Quit ARIA, restart it, then ask "What do you remember about me?" → it recalls.
- Say: "Memory survives restarts — core facts plus an episodic summary of past
  conversations, all in the local database."

**4 · Telegram + voice + calendar (60s).**
- Switch to the phone. Send a **voice note**: "Schedule lunch with Anna next
  Monday at noon." → show "🎙️ heard: …" then `create_google_event`, then the
  event appearing in Google Calendar.
- Say: "Voice is transcribed on-device — it never leaves the machine. Same agent,
  now over Telegram, booking a real calendar event."

**5 · Local-first + reliability (45s).**
- Mention the boundary honestly: "Your data is 100% local. The model is whatever
  you point it at — a hosted provider, or Ollama running fully on your machine."
- Run `uv run python -m evals` (or show `evals/RESULTS.md`): "We measure
  reliability: 8 of 8 scenarios pass on every one of 3 runs."
- Say: "Reliability is a number here, not a claim."

**6 · Extending ARIA with MCP (25s).** Back on the terminal, with the example
server configured in `.aria.toml` (`mcp_server_command`/`mcp_server_args`).
- Ask: "Use your calculator tool to compute 1234 times 5678." → show the
  `mcp_calculate` card and the exact answer (7006652).
- Say: "ARIA discovered that tool at startup from an external MCP server — no
  changes to the agent core. That's how you extend it: point it at any MCP
  server and its tools just appear."

**7 · Architecture close (20s).** Show poster page 2 (the layer diagram). "One
agent core behind four Protocol seams — channels, tools, providers, storage — so
it extends without rewrites, like the MCP tool you just saw. Self-hosted, MIT,
on GitHub."

## Notes

- Keep each action snappy; cut dead air while the model thinks.
- If a live API call is slow, the eval table and `RESULTS.md` are a reliable
  fallback to show on screen.
- Total target: 3–4 minutes. Better to be tight than complete.
