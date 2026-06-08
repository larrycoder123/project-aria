"""Storage domain types."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Task:
    id: int
    title: str
    description: str
    status: str  # "todo" | "in_progress" | "done"
    priority: str  # "low" | "medium" | "high"
    due_date: str | None  # ISO date YYYY-MM-DD
    created_at: str  # ISO datetime
    updated_at: str


@dataclass(frozen=True, slots=True)
class Note:
    id: int
    title: str
    content: str
    tags: str  # comma-separated
    created_at: str
    updated_at: str


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    id: int
    title: str
    description: str
    start_time: str  # ISO datetime YYYY-MM-DDTHH:MM
    end_time: str | None
    location: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True, slots=True)
class MemoryBlock:
    """A durable, labelled fact about the user, always injected into the prompt."""

    label: str
    content: str
    updated_at: str
