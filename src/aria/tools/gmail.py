"""Gmail tools: authenticate, list, read, send, search."""

import asyncio
from typing import Any

from aria.connectors.gmail import GmailConnector, GmailError
from aria.connectors.google_auth import GoogleAuthManager
from aria.models import ToolCall, ToolResult, ToolSchema
from aria.tools.arguments import ArgumentError, ToolArgs
from aria.tools.protocol import ToolPermission
from aria.tools.results import invalid_arguments, tool_error, tool_ok


def _format_message(msg: dict[str, Any]) -> str:
    return (
        f"[{msg['id']}] {msg['date']}\n  From: {msg['from']}\n"
        f"  Subject: {msg['subject']}\n  {msg['snippet']}"
    )


class AuthenticateGoogle:
    """Trigger the Google OAuth browser flow and save the token locally."""

    permission: ToolPermission = "always"
    schema: ToolSchema = ToolSchema(
        name="authenticate_google",
        description=(
            "Authenticate with Google via OAuth2. Opens a browser for the user to grant "
            "consent. Must be called once before using any Gmail or Google Calendar tools. "
            "Subsequent calls are no-ops if already authenticated."
        ),
        parameters={"type": "object", "properties": {}, "required": []},
    )

    def __init__(self, auth: GoogleAuthManager) -> None:
        self._auth = auth

    async def run(self, call: ToolCall) -> ToolResult:
        if self._auth.is_authenticated():
            return tool_ok(call, "Already authenticated with Google.")
        try:
            await asyncio.to_thread(self._auth.get_credentials)
        except Exception as exc:
            return tool_error(call, f"Google authentication failed: {exc}")
        return tool_ok(
            call, "Google authentication successful. Gmail and Calendar tools are now available."
        )


class ListEmails:
    permission: ToolPermission = "readonly"
    schema: ToolSchema = ToolSchema(
        name="list_emails",
        description=(
            "List recent emails from Gmail. Supports Gmail search syntax in the query field."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Gmail search query (e.g. 'is:unread', 'from:boss@example.com'). "
                        "Empty returns recent inbox."
                    ),
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of emails to return (default: 10, max: 50).",
                },
            },
            "required": [],
        },
    )

    def __init__(self, connector: GmailConnector) -> None:
        self._connector = connector

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            query = args.optional_string("query") or ""
            max_results = args.int("max_results", default=10, minimum=1)
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        max_results = min(max_results, 50)
        try:
            messages = await asyncio.to_thread(
                self._connector.list_messages, query=query, max_results=max_results
            )
        except GmailError as exc:
            return tool_error(call, f"Gmail error: {exc}")
        if not messages:
            return tool_ok(call, "No emails found.")
        lines = [f"{len(messages)} email(s):"] + [_format_message(m) for m in messages]
        return tool_ok(call, "\n".join(lines))


class ReadEmail:
    permission: ToolPermission = "readonly"
    schema: ToolSchema = ToolSchema(
        name="read_email",
        description="Read the full content of a specific email by its ID.",
        parameters={
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Gmail message ID (from list_emails)."},
            },
            "required": ["id"],
        },
    )

    def __init__(self, connector: GmailConnector) -> None:
        self._connector = connector

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            message_id = args.required_string("id")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            msg = await asyncio.to_thread(self._connector.get_message, message_id)
        except GmailError as exc:
            return tool_error(call, f"Gmail error: {exc}")
        content = (
            f"Subject: {msg['subject']}\n"
            f"From: {msg['from']}\n"
            f"To: {msg['to']}\n"
            f"Date: {msg['date']}\n"
            f"\n{msg['body'] or '(no plain-text body)'}"
        )
        return tool_ok(call, content)


class SendEmail:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="send_email",
        description="Send a plain-text email via Gmail.",
        parameters={
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Recipient email address."},
                "subject": {"type": "string", "description": "Email subject line."},
                "body": {"type": "string", "description": "Plain-text email body."},
            },
            "required": ["to", "subject", "body"],
        },
    )

    def __init__(self, connector: GmailConnector) -> None:
        self._connector = connector

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            to = args.required_string("to")
            subject = args.required_string("subject")
            body = args.required_string("body")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            message_id = await asyncio.to_thread(
                self._connector.send_message, to=to, subject=subject, body=body
            )
        except GmailError as exc:
            return tool_error(call, f"Gmail error: {exc}")
        return tool_ok(call, f"Email sent to {to}. Message ID: {message_id}")


class SearchEmails:
    permission: ToolPermission = "readonly"
    schema: ToolSchema = ToolSchema(
        name="search_emails",
        description="Search Gmail using a query string. Supports full Gmail search syntax.",
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Gmail search query (e.g. 'subject:invoice after:2024/01/01').",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum results to return (default: 10).",
                },
            },
            "required": ["query"],
        },
    )

    def __init__(self, connector: GmailConnector) -> None:
        self._connector = connector

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            query = args.required_string("query")
            max_results = args.int("max_results", default=10, minimum=1)
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        max_results = min(max_results, 50)
        try:
            messages = await asyncio.to_thread(
                self._connector.list_messages, query=query, max_results=max_results
            )
        except GmailError as exc:
            return tool_error(call, f"Gmail error: {exc}")
        if not messages:
            return tool_ok(call, f"No emails found for query: {query!r}")
        lines = [f"{len(messages)} result(s) for {query!r}:"] + [
            _format_message(m) for m in messages
        ]
        return tool_ok(call, "\n".join(lines))
