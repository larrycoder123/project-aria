"""CLI: run ARIA's eval suite against the configured provider and print results.

Reuses the app's own config loading and .env handling, so the eval uses exactly
the provider/model ARIA would run with. Defaults to temperature 0.0 for
reproducibility; override with flags to compare models.
"""

import argparse
import asyncio
from dataclasses import replace
from pathlib import Path

from aria.cli import _load_dotenv
from aria.config import load_config
from aria.providers.registry import build_provider
from evals.harness import RunResult, run_suite
from evals.report import render_text, write_results_md
from evals.scenarios import SCENARIOS


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run ARIA's outcome-based eval suite.")
    parser.add_argument("--k", type=int, default=3, help="Runs per scenario (pass^k). Default 3.")
    parser.add_argument("--model", default=None, help="Override the model id.")
    parser.add_argument(
        "--provider", default=None, help="Override the provider (openai|anthropic)."
    )
    parser.add_argument(
        "--temperature", type=float, default=0.0, help="Sampling temperature. Default 0.0."
    )
    parser.add_argument(
        "--only", default=None, help="Comma-separated scenario ids to run (default: all)."
    )
    parser.add_argument("--no-write", action="store_true", help="Do not write evals/RESULTS.md.")
    return parser.parse_args()


def _progress(result: RunResult, run_index: int) -> None:
    mark = "ok  " if result.passed else "FAIL"
    note = f"  ({result.error})" if result.error else ""
    print(f"  [{mark}] {result.scenario_id} run {run_index + 1}: {result.latency_s:.1f}s{note}")


async def _main() -> None:
    args = _parse_args()
    _load_dotenv(Path.cwd() / ".env")
    config = load_config(cwd=Path.cwd())
    config = replace(config, temperature=args.temperature)
    if args.model:
        config = replace(config, model=args.model)
    if args.provider:
        config = replace(config, provider=args.provider)

    scenarios = SCENARIOS
    if args.only:
        wanted = {name.strip() for name in args.only.split(",")}
        scenarios = tuple(scenario for scenario in SCENARIOS if scenario.id in wanted)
        if not scenarios:
            raise SystemExit(f"no scenarios matched --only={args.only!r}")

    provider = build_provider(config)
    print(
        f"Running {len(scenarios)} scenario(s) x k={args.k} "
        f"against {config.provider}:{config.model}\n"
    )
    reports = await run_suite(
        scenarios, provider, k=args.k, max_iterations=config.max_iterations, on_run=_progress
    )
    print()
    print(render_text(reports, model=config.model, k=args.k))
    if not args.no_write:
        path = write_results_md(reports, model=config.model, k=args.k)
        print(f"\nWrote {path}")


def main() -> None:
    asyncio.run(_main())


if __name__ == "__main__":
    main()
