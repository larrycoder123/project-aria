# CHANGES — Final Submission (2026-06-18)

What changed since the poster session, organized by the feedback that drove it.
Each item links the critique to a concrete, tested response. The last section
lists what we deliberately did **not** change, and why.

---

## Feedback received and how we responded

### Poster reviewer 1 (5/5)

1. **"No quantitative eval; 'reliably' is an unbacked claim."**
   → Built an **outcome-based eval harness** (`evals/`), tau-bench style: it runs
   the *real* agent loop against the *real* model and asserts on the **final
   SQLite state**, not on the model's text. It reports `pass^k` (succeeds on all
   k runs), latency, and tool-call counts.
   **Result: 8/8 scenarios pass^3, 24/24 runs, ~3.4s median latency**
   (`claude-haiku-4.5` via OpenRouter). See `evals/RESULTS.md`. "Reliably" is now
   a number.

2. **"Answer the four posed questions with evidence."**
   → The poster now answers each of its four questions with a yes/no and a piece
   of evidence (eval numbers, the Protocol seams, the read-only scheduler).

3. **"'100% local' is misleading (cloud LLM + Gmail/Calendar)."**
   → Reworded to **local-first**: your *data store* is 100% local SQLite; the LLM
   and the optional Google integrations are services you point ARIA at with your
   own keys. We also added **key-free local-model support** (Ollama / LM Studio /
   vLLM via `OPENAI_BASE_URL`), so you genuinely *can* run the model locally too.

### Poster reviewer 2 (4/4)

- **"Stronger permission requirements."**
  → **Security hardening.** Telegram no longer uses "first chat wins": with no
  `telegram_chat_id` set the bot stays locked and only tells you how to pair.
  Shell and filesystem-mutating tools (`bash`, `write`, `edit`, `move`,
  `delete`) are now **local-only** and are not exposed on remote channels
  (Telegram, web).

### Lecturer — Johannes Oster

- **"How do you keep things like calendar timezones from messing up? The same
  principle applies elsewhere."**
  → **Timezone awareness.** A configurable IANA `timezone` makes the agent reason
  about "today"/"tomorrow"/"3pm" in your *local* zone instead of UTC (verified:
  the rendered date shifts by zone). This pairs with the existing RFC3339
  normalization in the Google Calendar connector — the same principle of
  normalizing model-produced data at the tool boundary, applied on the Google
  side. (Raised by Johannes Oster.)

### External review — Codex (two sessions, a different model family)

We deliberately ran a critical, prioritized review with a *different* model
family (Codex) to stress-test the project. Its top findings and our responses:

| Finding (severity) | Response |
| --- | --- |
| Telegram first-chat-wins + shell tools = remote-to-host compromise (**Critical**) | Fixed: chat allowlist + host tools off remote channels. |
| "100% local / private" is false; the cloud LLM sees everything (**High**) | Honesty pass across poster + README; local-model support added. |
| Tests prove plumbing (FakeProvider), not real-model reliability (**High**) | The new eval runs the real model end to end; it complements the unit suite. |
| Modularity slightly overstated — connectors have no Protocol (**Medium**) | Softened the claim, then made it concrete: an **MCP client** now plugs an external tool server into the Tool seam (`mcp_<tool>`), discovered at startup with no agent-core changes. |
| Persistence has no migration/versioning (**High**) | Acknowledged; deferred (see below). |

---

## New in this submission (feature additions)

- **Eval harness** (`evals/`) — real-model task-success + `pass^k` + latency.
- **On-device voice input** for Telegram — optional `uv sync --extra voice`;
  transcription runs locally with faster-whisper, so audio never leaves the
  machine.
- **Episodic memory tier** — the rolling conversation summary now persists to
  `aria.db` and reloads across restarts, alongside core memory blocks
  (always-injected facts) and FTS5 note recall.
- **Timezone-aware date reasoning** — configurable IANA `timezone`.
- **Key-free local model endpoints** — Ollama / LM Studio / vLLM.
- **Remote-channel security** — Telegram chat allowlist + host tools confined to
  the local terminal.
- **MCP client (Phase E modularity)** — use tools from an external Model Context
  Protocol server, discovered at startup and exposed as `mcp_<tool>` with no
  agent-core changes. Terminal-only for safety; example server in
  `examples/mcp_server.py`.

Polish before the demo: web settings now show current values, a `/settings`
command prints the effective config, the web token auto-generates when unset,
tool-call output across channels drops the raw JSON args (kept in the logs), and
a Google Calendar timezone fix means a "1pm" event is created at 1pm local, not
UTC.

Every addition shipped on its own branch with tests; the suite is at 476 tests,
all green under `ruff`, `ruff format --check`, and `mypy .` (strict).

---

## Deliberately not changed (and why)

- **No OS-level sandboxing.** ARIA is a self-hosted, single-user tool. Its
  security model is the permission tiers plus keeping host-affecting tools off
  remote channels, not an OS sandbox. We removed the word "sandboxed" from the
  poster so the claim matches the reality (the scheduler agent is *confined* to
  read-only tools, which is accurate).
- **No schema migrations yet.** The schema is additive and create-if-not-exists,
  so data survives upgrades at personal scale. A migration framework is premature
  for a single-file local database; noted as future work.
- **No sqlite-vec semantic memory yet.** The tiered-memory foundation (core +
  recall + episodic) is in place; embedding-based semantic search is the clear
  next step but is a larger lift than this submission window allowed.
- **Still uses a cloud LLM by default.** Local models work (Ollama), but the
  out-of-the-box experience targets a hosted provider for quality. We made that
  trade-off explicit rather than hiding it behind a "100% local" banner.
