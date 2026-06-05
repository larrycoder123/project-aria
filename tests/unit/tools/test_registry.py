"""Tests for the tool Registry."""

from aria.tools.delete import Delete
from aria.tools.edit import Edit
from aria.tools.list_files import ListFiles
from aria.tools.move import Move
from aria.tools.read import Read
from aria.tools.registry import Registry
from aria.tools.search import Search
from aria.tools.write import Write


def test_init_indexes_tools_by_schema_name() -> None:
    registry = Registry(
        [
            Read(),
            Write(),
            Edit(),
            Search(),
            ListFiles(),
            Move(),
            Delete(),
        ]
    )

    assert registry.get("read").__class__ is Read
    assert registry.get("write").__class__ is Write
    assert registry.get("edit").__class__ is Edit
    assert registry.get("search").__class__ is Search
    assert registry.get("list_files").__class__ is ListFiles
    assert registry.get("move").__class__ is Move
    assert registry.get("delete").__class__ is Delete


def test_get_returns_none_for_unknown_tool() -> None:
    registry = Registry([Read()])

    assert registry.get("nonexistent") is None


def test_schemas_returns_each_tools_schema() -> None:
    read, write = Read(), Write()
    registry = Registry([read, write])

    assert list(registry.schemas()) == [read.schema, write.schema]


def test_names_with_permission_returns_matching_tool_names() -> None:
    registry = Registry([Read(), Search(), Write(), Delete()])

    assert registry.names_with_permission("readonly") == frozenset({"read", "search"})
    assert registry.names_with_permission("write") == frozenset({"write", "delete"})
    assert registry.names_with_permission("execute") == frozenset()


def test_empty_registry_has_no_schemas() -> None:
    assert Registry().schemas() == ()
