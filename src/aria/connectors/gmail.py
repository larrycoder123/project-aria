"""Gmail connector — thin wrapper around the Gmail REST API."""

import base64
from email.mime.text import MIMEText
from typing import Any

from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError

from aria.connectors.google_auth import GoogleAuthManager


class GmailError(Exception):
    """Raised when a Gmail API call fails."""


class GmailConnector:
    """Wraps Gmail API v1 with simple, typed methods."""

    def __init__(self, auth: GoogleAuthManager) -> None:
        self._auth = auth

    def _service(self) -> Resource:
        return build("gmail", "v1", credentials=self._auth.get_credentials())

    def list_messages(self, *, query: str = "", max_results: int = 10) -> list[dict[str, Any]]:
        """Return a list of message summaries: {id, subject, from, date, snippet}."""
        try:
            svc = self._service()
            resp = (
                svc.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
            )
            messages = resp.get("messages", [])
            result = []
            for msg in messages:
                detail = (
                    svc.users()
                    .messages()
                    .get(
                        userId="me",
                        id=msg["id"],
                        format="metadata",
                        metadataHeaders=["Subject", "From", "Date"],
                    )
                    .execute()
                )
                headers = {
                    h["name"]: h["value"] for h in detail.get("payload", {}).get("headers", [])
                }
                result.append(
                    {
                        "id": detail["id"],
                        "subject": headers.get("Subject", "(no subject)"),
                        "from": headers.get("From", ""),
                        "date": headers.get("Date", ""),
                        "snippet": detail.get("snippet", ""),
                    }
                )
            return result
        except HttpError as exc:
            raise GmailError(str(exc)) from exc

    def get_message(self, message_id: str) -> dict[str, Any]:
        """Return full message: {id, subject, from, to, date, body}."""
        try:
            svc = self._service()
            detail = svc.users().messages().get(userId="me", id=message_id, format="full").execute()
            headers = {h["name"]: h["value"] for h in detail.get("payload", {}).get("headers", [])}
            body = _extract_body(detail.get("payload", {}))
            return {
                "id": detail["id"],
                "subject": headers.get("Subject", "(no subject)"),
                "from": headers.get("From", ""),
                "to": headers.get("To", ""),
                "date": headers.get("Date", ""),
                "body": body,
            }
        except HttpError as exc:
            raise GmailError(str(exc)) from exc

    def send_message(self, *, to: str, subject: str, body: str) -> str:
        """Send a plain-text email, return the sent message ID."""
        try:
            svc = self._service()
            msg = MIMEText(body)
            msg["to"] = to
            msg["subject"] = subject
            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
            sent = svc.users().messages().send(userId="me", body={"raw": raw}).execute()
            return str(sent["id"])
        except HttpError as exc:
            raise GmailError(str(exc)) from exc


def _extract_body(payload: dict[str, Any]) -> str:
    """Extract plain-text body from a Gmail message payload (handles MIME parts)."""
    mime_type = payload.get("mimeType", "")
    if mime_type == "text/plain":
        data = payload.get("body", {}).get("data", "")
        if data:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        return ""
    if mime_type.startswith("multipart/"):
        for part in payload.get("parts", []):
            text = _extract_body(part)
            if text:
                return text
    return ""
