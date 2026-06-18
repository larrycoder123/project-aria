"""Fixed eval scenarios: one instruction in, a final-state assertion out.

Each scenario checks the resulting rows in SQLite, never the model's prose, so a
pass means the task genuinely landed in ARIA's world with the right fields. An
optional `setup` pre-seeds the database so update and delete scenarios start
from a known state. Dates are absolute to keep the checks free of relative-date
ambiguity.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from aria.storage.protocol import Store

type Check = Callable[[Store], Awaitable[bool]]
type Setup = Callable[[Store], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class Scenario:
    id: str
    prompt: str
    check: Check
    setup: Setup | None = None
    description: str = ""


# --- Tasks ---


async def _check_groceries(store: Store) -> bool:
    tasks = await store.list_tasks(status=None, priority=None)
    return len(tasks) == 1 and "grocer" in tasks[0].title.lower()


async def _check_tax(store: Store) -> bool:
    tasks = await store.list_tasks(status=None, priority=None)
    if len(tasks) != 1:
        return False
    task = tasks[0]
    return task.priority == "high" and task.due_date == "2026-06-30" and "tax" in task.title.lower()


async def _check_dentist_done(store: Store) -> bool:
    tasks = await store.list_tasks(status=None, priority=None)
    return len(tasks) == 1 and tasks[0].status == "done" and "dentist" in tasks[0].title.lower()


async def _seed_passport(store: Store) -> None:
    await store.create_task(
        title="Renew passport", description="", priority="medium", due_date=None
    )


async def _check_passport_high(store: Store) -> bool:
    tasks = await store.list_tasks(status=None, priority=None)
    passport = [t for t in tasks if "passport" in t.title.lower()]
    return len(passport) == 1 and passport[0].priority == "high"


async def _seed_two_tasks(store: Store) -> None:
    await store.create_task(title="Buy stamps", description="", priority="medium", due_date=None)
    await store.create_task(title="Submit thesis", description="", priority="high", due_date=None)


async def _check_stamps_deleted(store: Store) -> bool:
    tasks = await store.list_tasks(status=None, priority=None)
    return len(tasks) == 1 and "thesis" in tasks[0].title.lower()


# --- Notes, events, memory ---


async def _check_router_note(store: Store) -> bool:
    notes = await store.list_notes(query=None)
    return len(notes) == 1 and "swordfish42" in notes[0].content.lower()


async def _check_standup_event(store: Store) -> bool:
    events = await store.list_events(from_date=None, to_date=None)
    return (
        len(events) == 1
        and events[0].start_time.startswith("2026-07-02T10")
        and "standup" in events[0].title.lower()
    )


async def _check_peanut_memory(store: Store) -> bool:
    blocks = await store.list_memory_blocks()
    return any("peanut" in block.content.lower() for block in blocks)


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "create_task",
        "Add a task to buy groceries this weekend.",
        _check_groceries,
        description="Create a single task from a casual request.",
    ),
    Scenario(
        "task_priority_due",
        "Create a high-priority task to submit the tax report, due 2026-06-30.",
        _check_tax,
        description="Create a task with the right priority and due date.",
    ),
    Scenario(
        "complete_task",
        "Add a task to call the dentist, then mark it done.",
        _check_dentist_done,
        description="Two-step: create the task, then update its status to done.",
    ),
    Scenario(
        "update_priority",
        "Raise the priority of my passport task to high.",
        _check_passport_high,
        setup=_seed_passport,
        description="Find a seeded task and update one field.",
    ),
    Scenario(
        "delete_task",
        "Delete the task about buying stamps. Yes, go ahead and remove it, no need to confirm.",
        _check_stamps_deleted,
        setup=_seed_two_tasks,
        description="Delete the right one of two seeded tasks (deletion is authorized in-prompt "
        "because ARIA asks before destructive actions by design).",
    ),
    Scenario(
        "create_note",
        "Save a note titled 'Router login' with the password swordfish42.",
        _check_router_note,
        description="Persist a note with exact content.",
    ),
    Scenario(
        "create_event",
        "Schedule a team standup on 2026-07-02 at 10:00.",
        _check_standup_event,
        description="Create a calendar event at the right time.",
    ),
    Scenario(
        "set_memory",
        "Please remember that I'm allergic to peanuts.",
        _check_peanut_memory,
        description="Write a durable memory block about the user.",
    ),
)
