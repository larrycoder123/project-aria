"""Provider API-key resolution: environment first, then a local secrets file.

A key is taken from its environment variable (`OPENAI_API_KEY` /
`ANTHROPIC_API_KEY`) when set, otherwise from a JSON secrets file
(default: `user_data_dir/aria/secrets.json`) written with `0600` permissions.

This intentionally extends the project's "secrets in env only" rule with an
isolated, permission-restricted file so the web UI can store a key without an
env var. Keys are never written to `.aria.toml` and never returned to clients;
callers expose only the source (`env` / `file` / `unset`).
"""

import json
import logging
import os
from pathlib import Path
from typing import Literal

import platformdirs

from aria.config import ProviderName

type KeySource = Literal["env", "file", "unset"]

_logger = logging.getLogger(__name__)

_ENV_VARS: dict[ProviderName, str] = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}


def default_secrets_path() -> Path:
    """Location of the secrets file when no explicit path is given."""
    return Path(platformdirs.user_data_dir("aria")) / "secrets.json"


def resolve_provider_key(provider: ProviderName, *, secrets_path: Path | None = None) -> str | None:
    """Return the API key for `provider`: env var if set, else the secrets file."""
    env_value = os.environ.get(_ENV_VARS[provider])
    if env_value:
        return env_value
    return _read_key(provider, secrets_path or default_secrets_path())


def key_status(provider: ProviderName, *, secrets_path: Path | None = None) -> KeySource:
    """Report where `provider`'s key comes from without revealing its value."""
    if os.environ.get(_ENV_VARS[provider]):
        return "env"
    if _read_key(provider, secrets_path or default_secrets_path()) is not None:
        return "file"
    return "unset"


def save_provider_key(
    provider: ProviderName, key: str, *, secrets_path: Path | None = None
) -> None:
    """Persist `provider`'s key to the secrets file (0600), preserving other keys."""
    path = secrets_path or default_secrets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _read_all(path)
    data[provider] = key
    payload = json.dumps(data, indent=2)
    # Create owner-only so the plaintext key is never briefly world-readable; the
    # trailing chmod also fixes a pre-existing file (O_CREAT's mode is ignored then).
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(payload)
    path.chmod(0o600)


def _read_all(path: Path) -> dict[str, str]:
    """Read the secrets file as a string->string map.

    A missing file is the normal "no keys yet" case and returns empty quietly.
    A file that exists but is unreadable or malformed (half-written, hand-edited)
    is a real problem: log it loudly and degrade to empty so the app still
    starts, rather than silently reporting configured keys as unset.
    """
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        _logger.error(
            "secrets file at %s is unreadable or malformed; treating as empty "
            "(fix or delete it, or set the key via env var)",
            path,
            exc_info=True,
        )
        return {}
    if not isinstance(raw, dict):
        _logger.error(
            "secrets file at %s must be a JSON object, got %s; treating as empty",
            path,
            type(raw).__name__,
        )
        return {}
    return {str(name): str(value) for name, value in raw.items()}


def _read_key(provider: ProviderName, path: Path) -> str | None:
    return _read_all(path).get(provider)
