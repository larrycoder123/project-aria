"""System-prompt assembly."""

from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

from aria.instructions import InstructionFile

_BASE_PROMPT = (
    "You are ARIA (Autonomous Reasoning and Intelligent Assistant), "
    "a self-hosted personal manager. "
    "Help the user manage tasks, notes, calendar events, and information through natural language. "
    "Be concise, prefer small focused actions, and ask the user before destructive operations."
)


def _now_line(tz_name: str) -> str:
    now = datetime.now(ZoneInfo(tz_name))
    return (
        f"Today is {now:%A}, {now:%Y-%m-%d} ({tz_name}). "
        "Use this local date when interpreting relative dates and times like "
        "'today', 'this week', 'next Monday', or '3pm'."
    )


def _compose(tz_name: str) -> str:
    return f"{_BASE_PROMPT}\n\n{_now_line(tz_name)}"


# Default uses UTC; app.py calls assemble_system_prompt(timezone=...) with the
# configured zone for a fresh, timezone-aware timestamp each run.
DEFAULT_SYSTEM_PROMPT: str = _compose("UTC")


def assemble_system_prompt(
    custom_instructions: str | None = None,
    *,
    instruction_files: Sequence[InstructionFile] = (),
    timezone: str = "UTC",
) -> str:
    """Return the system prompt with the local date and optional instructions."""
    parts = [_compose(timezone)]
    if instruction_files:
        parts.append(_format_instruction_files(instruction_files))
    if not custom_instructions:
        return "\n\n".join(parts)
    parts.append(custom_instructions)
    return "\n\n".join(parts)


def _format_instruction_files(instruction_files: Sequence[InstructionFile]) -> str:
    sections = [
        "Project instructions from AGENTS.md files follow. "
        "They are ordered from broadest scope to nearest cwd; later files override "
        "earlier files when instructions conflict."
    ]
    for instruction_file in instruction_files:
        sections.append(f"{instruction_file.path.as_posix()}:\n{instruction_file.content}")
    return "\n\n".join(sections)
