"""Tests for the provider-key secrets resolver (Phase 4 — core logic).

STUB MODE / RED: the module `aria.secrets` does not exist yet, so importing it
fails and every test below errors in collection. That failing import is the
intended RED state — it encodes the contract the implementation must satisfy.

Interface contract encoded here (honor these when implementing `aria.secrets`):
  * `resolve_provider_key(provider: ProviderName, *,
        secrets_path: Path | None = None) -> str | None`
    ENV FIRST: `OPENAI_API_KEY` for "openai", `ANTHROPIC_API_KEY` for
    "anthropic". Else read `secrets_path` (a JSON object like
    `{"openai": "...", "anthropic": "..."}`) and return the stored value,
    else `None`.
  * `key_status(provider, *, secrets_path=None)
        -> Literal["env", "file", "unset"]`.
  * `save_provider_key(provider, key, *, secrets_path=None) -> None`
    writes/updates the JSON secrets file, `chmod 0o600`, creating parent dirs.
    Never touches `.aria.toml`.
"""

import sys
from pathlib import Path

import pytest

from aria.config import ProviderName
from aria.secrets import key_status, resolve_provider_key, save_provider_key

_OPENAI: ProviderName = "openai"


# 1. Env takes precedence over a (different) file value for both resolve + status.
def test_env_takes_precedence_over_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secrets_path = tmp_path / "secrets.json"
    secrets_path.write_text('{"openai": "sk-from-file"}', encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-from-env")

    assert resolve_provider_key(_OPENAI, secrets_path=secrets_path) == "sk-from-env"
    assert key_status(_OPENAI, secrets_path=secrets_path) == "env"


# 2. With env unset, a file value is resolved and reported as "file".
def test_file_used_when_env_unset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secrets_path = tmp_path / "secrets.json"
    secrets_path.write_text('{"openai": "sk-from-file"}', encoding="utf-8")

    assert resolve_provider_key(_OPENAI, secrets_path=secrets_path) == "sk-from-file"
    assert key_status(_OPENAI, secrets_path=secrets_path) == "file"


# 3. With neither env nor file, resolve is None and status is "unset".
def test_unset_when_neither_env_nor_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secrets_path = tmp_path / "secrets.json"  # does not exist

    assert resolve_provider_key(_OPENAI, secrets_path=secrets_path) is None
    assert key_status(_OPENAI, secrets_path=secrets_path) == "unset"


# 4. save_provider_key then resolve_provider_key round-trips; the file is created.
def test_save_then_resolve_round_trips(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secrets_path = tmp_path / "nested" / "secrets.json"

    save_provider_key(_OPENAI, "sk-roundtrip", secrets_path=secrets_path)

    assert secrets_path.is_file()
    assert resolve_provider_key(_OPENAI, secrets_path=secrets_path) == "sk-roundtrip"


# 5. The secrets file is created with exactly 0o600 permissions (POSIX only).
@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file mode")
def test_saved_file_permission_is_0600(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secrets_path = tmp_path / "secrets.json"

    save_provider_key(_OPENAI, "sk-perms", secrets_path=secrets_path)

    assert (secrets_path.stat().st_mode & 0o777) == 0o600


# 6. save_provider_key never creates a .aria.toml anywhere under tmp_path.
def test_save_does_not_create_aria_toml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secrets_path = tmp_path / "secrets.json"

    save_provider_key(_OPENAI, "sk-no-toml", secrets_path=secrets_path)

    assert list(tmp_path.rglob(".aria.toml")) == []
