"""Built-in tool registration."""

from aria.tools.bash import Bash
from aria.tools.delete import Delete
from aria.tools.edit import Edit
from aria.tools.list_files import ListFiles
from aria.tools.move import Move
from aria.tools.protocol import Tool
from aria.tools.read import Read
from aria.tools.search import Search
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
