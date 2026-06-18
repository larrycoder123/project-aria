"""ARIA evaluation suite.

Outcome-based, tau-bench style: each scenario gives the agent one
natural-language instruction, runs the real agent loop against a real provider,
then asserts on the final SQLite state rather than the model's text or tool
trajectory. Kept out of `tests/` on purpose so CI never makes network calls.

Run with: `uv run python -m evals` (see evals/README.md).
"""
