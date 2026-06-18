"""Run scenarios against the real agent loop and aggregate the results.

Every run gets a fresh temp database and a fresh Agent (so no state leaks
between runs), drives the real provider, and is timed end to end. A failed
provider call counts as a failed run, never a crash, so one flaky API call
cannot abort the whole suite.
"""

import shutil
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from aria.agent.loop import Agent
from aria.agent.prompt import assemble_system_prompt
from aria.events import ToolCallRequested
from aria.permissions import allow_all
from aria.providers.protocol import Provider
from aria.storage.sqlite import SQLiteStore
from aria.tools.builtins import storage_tools
from aria.tools.registry import Registry
from evals.scenarios import Scenario


@dataclass(frozen=True, slots=True)
class RunResult:
    scenario_id: str
    passed: bool
    latency_s: float
    tool_calls: int
    error: str | None = None


@dataclass(frozen=True, slots=True)
class ScenarioReport:
    scenario_id: str
    runs: tuple[RunResult, ...]

    @property
    def k(self) -> int:
        return len(self.runs)

    @property
    def passes(self) -> int:
        return sum(1 for run in self.runs if run.passed)

    @property
    def pass_pow_k(self) -> bool:
        """True only if every one of the k runs passed (strict reliability)."""
        return self.k > 0 and all(run.passed for run in self.runs)

    @property
    def median_latency(self) -> float:
        return median([run.latency_s for run in self.runs]) if self.runs else 0.0

    @property
    def avg_tool_calls(self) -> float:
        return sum(run.tool_calls for run in self.runs) / self.k if self.runs else 0.0


def _build_agent(provider: Provider, store: SQLiteStore, max_iterations: int) -> Agent:
    """A minimal agent confined to the storage tools, with no human in the loop."""
    return Agent(
        provider=provider,
        registry=Registry(storage_tools(store)),
        check_permission=allow_all,
        system_prompt=assemble_system_prompt(),
        max_iterations=max_iterations,
    )


async def run_once(scenario: Scenario, provider: Provider, max_iterations: int) -> RunResult:
    """Run one scenario once in an isolated temp DB and check the final state."""
    workdir = Path(tempfile.mkdtemp(prefix="aria-eval-"))
    try:
        store = SQLiteStore(workdir / "aria.db")
        if scenario.setup is not None:
            await scenario.setup(store)
        agent = _build_agent(provider, store, max_iterations)
        tool_calls = 0
        start = time.perf_counter()
        try:
            async for event in agent.run_turn(scenario.prompt):
                if isinstance(event, ToolCallRequested):
                    tool_calls += 1
        except Exception as exc:
            # A provider or agent failure is a failed run, not a suite crash. We
            # catch broadly on purpose so one flaky API call can't end the suite.
            return RunResult(scenario.id, False, time.perf_counter() - start, tool_calls, str(exc))
        latency = time.perf_counter() - start
        passed = await scenario.check(store)
        return RunResult(scenario.id, passed, latency, tool_calls)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


async def run_suite(
    scenarios: Sequence[Scenario],
    provider: Provider,
    *,
    k: int,
    max_iterations: int,
    on_run: Callable[[RunResult, int], None] | None = None,
) -> list[ScenarioReport]:
    """Run every scenario k times. `on_run` is called after each run for progress."""
    reports: list[ScenarioReport] = []
    for scenario in scenarios:
        runs: list[RunResult] = []
        for index in range(k):
            result = await run_once(scenario, provider, max_iterations)
            runs.append(result)
            if on_run is not None:
                on_run(result, index)
        reports.append(ScenarioReport(scenario.id, tuple(runs)))
    return reports
