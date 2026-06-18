# ARIA eval results

Outcome-based eval: each scenario gives the agent one instruction, then we assert on the final SQLite state (not the model's text). `pass^k` means the scenario succeeded on ALL 3 runs, the strict reliability metric (tau-bench style).

- Model: `anthropic/claude-haiku-4.5`
- Runs per scenario (k): 3
- Generated: 2026-06-18 (UTC)

| Scenario | pass^k | passes | median latency | avg tool calls |
| --- | :---: | :---: | ---: | ---: |
| create_task | PASS | 3/3 | 3.5s | 1.0 |
| task_priority_due | PASS | 3/3 | 2.9s | 1.0 |
| complete_task | PASS | 3/3 | 5.2s | 2.0 |
| update_priority | PASS | 3/3 | 5.1s | 2.0 |
| delete_task | PASS | 3/3 | 3.9s | 2.0 |
| create_note | PASS | 3/3 | 3.3s | 1.0 |
| create_event | PASS | 3/3 | 2.9s | 1.0 |
| set_memory | PASS | 3/3 | 2.9s | 1.0 |

**Headline:** 8/8 scenarios pass^3 (100%); 24/24 individual runs succeeded (100%); median turn latency 3.4s.
