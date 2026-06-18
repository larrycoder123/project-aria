"""Store protocol — the seam between tools and the storage backend."""

from typing import Protocol

from aria.storage.models import CalendarEvent, MemoryBlock, Note, Task


class Store(Protocol):
    # --- Tasks ---
    async def create_task(
        self, *, title: str, description: str, priority: str, due_date: str | None
    ) -> Task: ...

    async def list_tasks(self, *, status: str | None, priority: str | None) -> list[Task]: ...

    async def update_task(
        self,
        id: int,
        *,
        status: str | None,
        title: str | None,
        description: str | None,
        priority: str | None,
        due_date: str | None,
    ) -> Task | None: ...

    async def delete_task(self, id: int) -> bool: ...

    # --- Notes ---
    async def create_note(self, *, title: str, content: str, tags: str) -> Note: ...

    async def list_notes(self, *, query: str | None) -> list[Note]: ...

    async def update_note(
        self, id: int, *, title: str | None, content: str | None, tags: str | None
    ) -> Note | None: ...

    async def delete_note(self, id: int) -> bool: ...

    async def search_notes(self, *, query: str, limit: int) -> list[Note]: ...

    # --- Calendar events ---
    async def create_event(
        self,
        *,
        title: str,
        start_time: str,
        end_time: str | None,
        description: str,
        location: str | None,
    ) -> CalendarEvent: ...

    async def list_events(
        self, *, from_date: str | None, to_date: str | None
    ) -> list[CalendarEvent]: ...

    async def delete_event(self, id: int) -> bool: ...

    # --- Memory blocks ---
    async def list_memory_blocks(self) -> list[MemoryBlock]: ...

    async def set_memory_block(self, label: str, *, content: str) -> MemoryBlock: ...

    async def delete_memory_block(self, label: str) -> bool: ...

    # --- Conversation summary (episodic memory) ---
    async def get_conversation_summary(self) -> str: ...

    async def set_conversation_summary(self, content: str) -> None: ...
