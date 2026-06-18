# Changes for the final submission

This lists the feedback we got at the poster session, what we changed in response, and why. The "deliberately not changed" section covers feedback we chose not to act on, with our reasoning. At the end we include an extra review we ran ourselves and the rest of what we added this round.

## Poster session feedback

### Reviewer 1 (5/5)

**"No quantitative eval. Calling it 'reliable' is an unbacked claim."**
We built an outcome-based eval harness (`evals/`). It runs the real agent loop against the real model and checks the final SQLite state, not the model's text. It reports `pass^k` (success on all k runs), latency, and tool-call counts. The latest run is 8 of 8 scenarios passing on all 3 runs (24 of 24), about 3.4s median, on claude-haiku-4.5 via OpenRouter. See `evals/RESULTS.md`.

**"Answer the four questions on the poster with evidence."**
The poster now answers each of its four questions with a yes or no and one piece of evidence: the eval numbers, the four Protocol seams, and the read-only scheduler.

**"'100% local' is misleading when there is a cloud LLM and Gmail or Calendar."**
We reworded it to local-first. Your data store is 100% local SQLite. The LLM and the optional Google integrations are services you point ARIA at with your own keys. We also added key-free local-model support (Ollama, LM Studio, vLLM through `OPENAI_BASE_URL`), so you genuinely can run the model locally too.

### Reviewer 2 (4/4)

**"Stronger permission requirements."**
We hardened the security model. Telegram no longer trusts the first chat that messages it: with no `telegram_chat_id` set, the bot stays locked and only tells you how to pair. Shell and filesystem-changing tools (`bash`, `write`, `edit`, `move`, `delete`) are now local-only and are not exposed on the remote channels.

### Lecturer, Johannes Oster

**"How do you stop things like calendar timezones from breaking? The same principle applies elsewhere."**
We made the agent timezone-aware. A configurable IANA `timezone` makes it reason about "today", "tomorrow", and "3pm" in your local zone instead of UTC (verified: the rendered date shifts by zone). This pairs with the RFC3339 normalization already in the Google Calendar connector. It is the same idea both times: normalize model-produced data at the tool boundary.

## Deliberately not changed

- **No OS-level sandboxing.** ARIA is a self-hosted, single-user tool. Its security model is the permission tiers plus keeping host-affecting tools off remote channels, not an OS sandbox. We removed the word "sandboxed" from the poster so the claim matches reality. The scheduler agent is confined to read-only tools, which is accurate.
- **No schema migrations yet.** The schema is additive and create-if-not-exists, so data survives upgrades at personal scale. A migration framework is premature for a single-file local database. Noted as future work.
- **No semantic vector memory yet.** The tiered-memory foundation (core, recall, episodic) is in place. Embedding-based search is the clear next step, but a bigger lift than this submission window allowed.
- **Still a cloud LLM by default.** Local models work through Ollama, but the out-of-the-box setup targets a hosted provider for quality. We made that trade-off explicit instead of hiding it behind a "100% local" banner.

## An extra review we ran ourselves

To stress-test the project beyond the poster session, we ran a critical, prioritized review with a different model family (Codex), across two sessions. Its top findings and our responses:

| Finding (severity) | Our response |
|---|---|
| Telegram first-chat-wins plus shell tools is a remote-to-host compromise (critical) | Fixed: chat allowlist, and host tools removed from remote channels. |
| "100% local / private" is false; the cloud LLM sees everything (high) | Honesty pass across the poster and README; local-model support added. |
| Tests prove plumbing (FakeProvider), not real-model reliability (high) | The new eval runs the real model end to end and complements the unit suite. |
| Modularity slightly overstated; connectors have no Protocol (medium) | Softened the claim, then made it concrete with an MCP client that plugs an external tool server into the Tool seam. |
| Persistence has no migration or versioning (high) | Acknowledged and deferred (see "deliberately not changed"). |

## The rest of what we added

Beyond the feedback responses, this submission also adds:

- **On-device voice input for Telegram** (optional `uv sync --extra voice`). Transcription runs locally with faster-whisper, so audio never leaves the machine.
- **An episodic memory tier.** The rolling conversation summary persists to `aria.db` and reloads across restarts, next to core memory blocks and FTS5 note recall.
- **An MCP client.** Tools from an external Model Context Protocol server are discovered at startup and exposed as `mcp_<tool>` with no agent-core changes. Terminal-only for safety; example server in `examples/mcp_server.py`.
- **Demo polish.** Web settings show current values, a `/settings` command prints the effective config, the web token auto-generates when unset, tool-call output drops the raw JSON args (still in the logs), and a Google Calendar timezone fix means a "1pm" event is created at 1pm local, not UTC.

Every addition shipped on its own branch with tests. The suite is at 477 tests, green under `ruff`, `ruff format --check`, and `mypy .` (strict).
