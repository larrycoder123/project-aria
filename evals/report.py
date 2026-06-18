"""Render eval results as a console table and a Markdown results file."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

from evals.harness import ScenarioReport


@dataclass(frozen=True, slots=True)
class Summary:
    scenarios_total: int
    scenarios_pass_pow_k: int
    runs_total: int
    runs_passed: int
    median_latency: float


def summarize(reports: Sequence[ScenarioReport]) -> Summary:
    all_runs = [run for report in reports for run in report.runs]
    return Summary(
        scenarios_total=len(reports),
        scenarios_pass_pow_k=sum(1 for report in reports if report.pass_pow_k),
        runs_total=len(all_runs),
        runs_passed=sum(1 for run in all_runs if run.passed),
        median_latency=median([run.latency_s for run in all_runs]) if all_runs else 0.0,
    )


def render_text(reports: Sequence[ScenarioReport], *, model: str, k: int) -> str:
    width = max((len(report.scenario_id) for report in reports), default=8)
    rule = f"{'-' * width}  ------  ------  -------  -----"
    lines = [
        f"Model: {model}   k={k}   (pass^k = passed on ALL {k} runs)",
        "",
        f"{'scenario'.ljust(width)}  pass^k  passes  median   tools",
        rule,
    ]
    for report in reports:
        mark = "PASS" if report.pass_pow_k else "fail"
        lines.append(
            f"{report.scenario_id.ljust(width)}  {mark:^6}  "
            f"{f'{report.passes}/{report.k}':^6}  "
            f"{report.median_latency:>5.1f}s  {report.avg_tool_calls:>4.1f}"
        )
    summary = summarize(reports)
    lines += [
        rule,
        "",
        f"pass^{k}: {summary.scenarios_pass_pow_k}/{summary.scenarios_total} scenarios   "
        f"runs: {summary.runs_passed}/{summary.runs_total}   "
        f"median latency: {summary.median_latency:.1f}s",
    ]
    return "\n".join(lines)


def write_results_md(reports: Sequence[ScenarioReport], *, model: str, k: int) -> Path:
    summary = summarize(reports)
    generated = datetime.now(UTC).strftime("%Y-%m-%d")
    lines = [
        "# ARIA eval results",
        "",
        "Outcome-based eval: each scenario gives the agent one instruction, then we assert "
        "on the final SQLite state (not the model's text). `pass^k` means the scenario "
        f"succeeded on ALL {k} runs, the strict reliability metric (tau-bench style).",
        "",
        f"- Model: `{model}`",
        f"- Runs per scenario (k): {k}",
        f"- Generated: {generated} (UTC)",
        "",
        "| Scenario | pass^k | passes | median latency | avg tool calls |",
        "| --- | :---: | :---: | ---: | ---: |",
    ]
    for report in reports:
        mark = "PASS" if report.pass_pow_k else "fail"
        lines.append(
            f"| {report.scenario_id} | {mark} | {report.passes}/{report.k} | "
            f"{report.median_latency:.1f}s | {report.avg_tool_calls:.1f} |"
        )
    pct_scen = _percent(summary.scenarios_pass_pow_k, summary.scenarios_total)
    pct_runs = _percent(summary.runs_passed, summary.runs_total)
    lines += [
        "",
        f"**Headline:** {summary.scenarios_pass_pow_k}/{summary.scenarios_total} scenarios "
        f"pass^{k} ({pct_scen:.0f}%); {summary.runs_passed}/{summary.runs_total} individual "
        f"runs succeeded ({pct_runs:.0f}%); median turn latency {summary.median_latency:.1f}s.",
        "",
    ]
    path = Path(__file__).parent / "RESULTS.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _percent(part: int, whole: int) -> float:
    return 100 * part / whole if whole else 0.0
