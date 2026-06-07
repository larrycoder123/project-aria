"""Tests for Gmail tools — FakeGmailConnector, no real API calls."""

import json
from typing import Any, cast
from unittest.mock import MagicMock

from google.oauth2.credentials import Credentials

from aria.connectors.gmail import GmailConnector, GmailError
from aria.connectors.google_auth import GoogleAuthManager
from aria.models import ToolCall
from aria.tools.gmail import AuthenticateGoogle, ListEmails, ReadEmail, SearchEmails, SendEmail


def _call(tool: str, args: dict[str, Any]) -> ToolCall:
    return ToolCall(id="t1", name=tool, arguments=json.dumps(args))


class FakeGmailConnector(GmailConnector):
    """In-memory Gmail connector for tool tests."""

    def __init__(self) -> None:
        self._messages: dict[str, dict[str, Any]] = {}
        self._sent: list[dict[str, Any]] = []
        self._next_id = 1

    def _add_message(
        self, *, subject: str, from_: str, body: str = "", snippet: str = ""
    ) -> dict[str, Any]:
        mid = str(self._next_id)
        self._next_id += 1
        msg = {
            "id": mid,
            "subject": subject,
            "from": from_,
            "to": "me@example.com",
            "date": "Mon, 1 Jan 2025 10:00:00 +0000",
            "snippet": snippet or subject[:50],
            "body": body,
        }
        self._messages[mid] = msg
        return msg

    def list_messages(self, *, query: str = "", max_results: int = 10) -> list[dict[str, Any]]:
        msgs = list(self._messages.values())
        if query:
            msgs = [m for m in msgs if query.lower() in m["subject"].lower()]
        return msgs[:max_results]

    def get_message(self, message_id: str) -> dict[str, Any]:
        msg = self._messages.get(message_id)
        if msg is None:
            raise GmailError(f"message {message_id} not found")
        return msg

    def send_message(self, *, to: str, subject: str, body: str) -> str:
        mid = str(self._next_id)
        self._next_id += 1
        self._sent.append({"id": mid, "to": to, "subject": subject, "body": body})
        return mid


class FakeGoogleAuthManager(GoogleAuthManager):
    """Fake auth manager — always reports authenticated."""

    def __init__(self, authenticated: bool = True) -> None:
        self._authenticated = authenticated

    def is_authenticated(self) -> bool:
        return self._authenticated

    def get_credentials(self) -> Credentials:
        return cast(Credentials, MagicMock())


async def test_authenticate_google_already_done() -> None:
    auth = FakeGoogleAuthManager(authenticated=True)
    result = await AuthenticateGoogle(auth).run(_call("authenticate_google", {}))
    assert result.is_error is False
    assert "Already" in result.content


async def test_list_emails_empty() -> None:
    connector = FakeGmailConnector()
    result = await ListEmails(connector).run(_call("list_emails", {}))
    assert result.is_error is False
    assert "No emails" in result.content


async def test_list_emails_returns_messages() -> None:
    connector = FakeGmailConnector()
    connector._add_message(subject="Hello", from_="alice@example.com")
    connector._add_message(subject="Invoice", from_="billing@example.com")
    result = await ListEmails(connector).run(_call("list_emails", {}))
    assert result.is_error is False
    assert "Hello" in result.content
    assert "Invoice" in result.content


async def test_list_emails_respects_max_results() -> None:
    connector = FakeGmailConnector()
    for i in range(5):
        connector._add_message(subject=f"Email {i}", from_="a@b.com")
    result = await ListEmails(connector).run(_call("list_emails", {"max_results": 2}))
    assert result.is_error is False
    assert "2 email(s)" in result.content


async def test_read_email_returns_body() -> None:
    connector = FakeGmailConnector()
    msg = connector._add_message(subject="Test", from_="x@y.com", body="Hello World")
    result = await ReadEmail(connector).run(_call("read_email", {"id": msg["id"]}))
    assert result.is_error is False
    assert "Hello World" in result.content
    assert "Test" in result.content


async def test_read_email_missing_id() -> None:
    connector = FakeGmailConnector()
    result = await ReadEmail(connector).run(_call("read_email", {}))
    assert result.is_error is True


async def test_read_email_not_found() -> None:
    connector = FakeGmailConnector()
    result = await ReadEmail(connector).run(_call("read_email", {"id": "nonexistent"}))
    assert result.is_error is True


async def test_send_email_success() -> None:
    connector = FakeGmailConnector()
    result = await SendEmail(connector).run(
        _call("send_email", {"to": "bob@example.com", "subject": "Hi", "body": "Hey Bob!"})
    )
    assert result.is_error is False
    assert "bob@example.com" in result.content
    assert len(connector._sent) == 1
    assert connector._sent[0]["subject"] == "Hi"


async def test_send_email_missing_fields() -> None:
    connector = FakeGmailConnector()
    result = await SendEmail(connector).run(_call("send_email", {"to": "x@y.com"}))
    assert result.is_error is True


async def test_search_emails_filters_by_query() -> None:
    connector = FakeGmailConnector()
    connector._add_message(subject="Invoice Q1", from_="a@b.com")
    connector._add_message(subject="Meeting notes", from_="a@b.com")
    result = await SearchEmails(connector).run(_call("search_emails", {"query": "invoice"}))
    assert result.is_error is False
    assert "Invoice" in result.content
    assert "Meeting" not in result.content


async def test_search_emails_missing_query() -> None:
    connector = FakeGmailConnector()
    result = await SearchEmails(connector).run(_call("search_emails", {}))
    assert result.is_error is True
