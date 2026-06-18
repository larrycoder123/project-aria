# ARIA evals

Outcome-based evaluation of ARIA's agent loop, in the style of
[tau-bench](https://arxiv.org/abs/2406.12045): give the agent one
natural-language instruction, run the **real** agent loop against a **real**
provider, then assert on the **final SQLite state**, not on the model's text or
on which tools it happened to call.

This is what turns "ARIA reliably manages your tasks" into a number.

## Why it lives outside `tests/`

These scenarios call a live LLM, so they cost money and need network access. They
are kept out of `tests/` on purpose, so `uv run pytest` and CI never hit the
network. Run them on demand.

## What it measures

- **task-success** — did the final database match the goal?
- **pass^k** — the scenario succeeded on **all** k runs (the strict reliability
  metric: one flaky run fails it). pass^k, not pass@k, is the honest number.
- **latency** — median wall-clock per turn.
- **tool calls** — average tool calls per run (a diagnostic for over/under-acting).

## Run it

```bash
# Uses the same provider/model as ARIA (from .aria.toml + .env), temperature 0.0.
uv run python -m evals                       # all scenarios, k=3
uv run python -m evals --k 5                 # stricter reliability
uv run python -m evals --only create_note,delete_task --k 1   # a fast subset
uv run python -m evals --model gpt-4o-mini   # compare another model
```

Results print as a table and are written to `evals/RESULTS.md`.

Requires a provider key in the environment (`OPENAI_API_KEY` + `OPENAI_BASE_URL`
for OpenRouter/Ollama, or `ANTHROPIC_API_KEY`). See `.env.example`.

## Scenarios

Eight scenarios span create / complete / update / delete across tasks, notes,
calendar events, and memory. `update_priority` and `delete_task` pre-seed the
database, so they test finding and modifying existing rows, not just creating new
ones.

Note: ARIA asks before destructive actions by design, so `delete_task` authorizes
the deletion in the prompt (a single-turn stand-in for the user confirming). The
eval surfaced this behavior directly: before the prompt authorized it, the agent
listed the task and stopped to ask, so the delete never happened.

## Latest result

See `RESULTS.md`. As of the last run: **8/8 scenarios pass^3**, 24/24 runs,
median turn latency ~3.4s on `claude-haiku-4.5` via OpenRouter.
