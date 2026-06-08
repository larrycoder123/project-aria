"""Built-in tool registration."""

from aria.connectors.gcalendar import GCalendarConnector
from aria.connectors.gmail import GmailConnector
from aria.connectors.google_auth import GoogleAuthManager
from aria.storage.protocol import Store
from aria.tools.bash import Bash
from aria.tools.delete import Delete
from aria.tools.edit import Edit
from aria.tools.events import CreateEvent, DeleteEvent, ListEvents
from aria.tools.gmail import AuthenticateGoogle, ListEmails, ReadEmail, SearchEmails, SendEmail
from aria.tools.google_calendar import CreateGoogleEvent, DeleteGoogleEvent, ListGoogleEvents
from aria.tools.list_files import ListFiles
from aria.tools.memory import DeleteMemory, SetMemory
from aria.tools.move import Move
from aria.tools.notes import CreateNote, DeleteNote, ListNotes, SearchNotes, UpdateNote
from aria.tools.protocol import Tool
from aria.tools.read import Read
from aria.tools.search import Search
from aria.tools.tasks import CreateTask, DeleteTask, ListTasks, UpdateTask
from aria.tools.write import Write


def builtin_tools() -> tuple[Tool, ...]:
    return (
        Read(),
        Write(),
        Edit(),
        Bash(),
        Search(),
        ListFiles(),
        Move(),
        Delete(),
    )


def storage_tools(store: Store) -> tuple[Tool, ...]:
    return (
        CreateTask(store),
        ListTasks(store),
        UpdateTask(store),
        DeleteTask(store),
        CreateNote(store),
        ListNotes(store),
        SearchNotes(store),
        UpdateNote(store),
        DeleteNote(store),
        CreateEvent(store),
        ListEvents(store),
        DeleteEvent(store),
        SetMemory(store),
        DeleteMemory(store),
    )


def gmail_tools(connector: GmailConnector, auth: GoogleAuthManager) -> tuple[Tool, ...]:
    return (
        AuthenticateGoogle(auth),
        ListEmails(connector),
        ReadEmail(connector),
        SendEmail(connector),
        SearchEmails(connector),
    )


def gcalendar_tools(connector: GCalendarConnector) -> tuple[Tool, ...]:
    return (
        ListGoogleEvents(connector),
        CreateGoogleEvent(connector),
        DeleteGoogleEvent(connector),
    )
