"""Google OAuth2 token lifecycle management."""

from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/calendar",
]

_CLIENT_CONFIG_TEMPLATE = {
    "installed": {
        "redirect_uris": ["http://localhost"],
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
}


class GoogleAuthManager:
    """Manages OAuth2 credentials: load from disk, refresh, or run browser flow."""

    def __init__(self, token_path: Path, client_id: str, client_secret: str) -> None:
        self._token_path = token_path
        self._client_id = client_id
        self._client_secret = client_secret
        self._creds: Credentials | None = None

    def is_authenticated(self) -> bool:
        return self._token_path.is_file()

    def get_credentials(self) -> Credentials:
        """Return valid credentials, refreshing or triggering browser flow as needed."""
        if self._creds is not None and self._creds.valid:
            return self._creds

        if self._token_path.is_file():
            self._creds = Credentials.from_authorized_user_file(  # type: ignore[no-untyped-call]
                str(self._token_path), SCOPES
            )

        if self._creds is not None and self._creds.expired and self._creds.refresh_token:
            self._creds.refresh(Request())  # type: ignore[no-untyped-call]
            self._persist()
            return self._creds

        # First-time flow: opens browser, waits for consent, saves token
        config = {**_CLIENT_CONFIG_TEMPLATE}
        config["installed"] = {
            **_CLIENT_CONFIG_TEMPLATE["installed"],
            "client_id": self._client_id,
            "client_secret": self._client_secret,
        }
        flow = InstalledAppFlow.from_client_config(config, SCOPES)
        self._creds = flow.run_local_server(port=0, open_browser=True)
        self._persist()
        return self._creds

    def _persist(self) -> None:
        if self._creds is not None:
            self._token_path.parent.mkdir(parents=True, exist_ok=True)
            self._token_path.write_text(
                self._creds.to_json(),  # type: ignore[no-untyped-call]
                encoding="utf-8",
            )
