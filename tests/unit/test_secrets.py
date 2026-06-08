"""Tests for the provider-key secrets resolver (Phase 4 — core logic).

Behaviour contract (env first, then a 0600 secrets file):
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
_ANTHROPIC: ProviderName = "anthropic"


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


# 7. A corrupt/unreadable file degrades to empty AND logs loudly (never silent).
def test_corrupt_file_degrades_and_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secrets_path = tmp_path / "secrets.json"
    secrets_path.write_text("{not valid json", encoding="utf-8")

    with caplog.at_level("ERROR"):
        assert resolve_provider_key(_OPENAI, secrets_path=secrets_path) is None
        assert key_status(_OPENAI, secrets_path=secrets_path) == "unset"
    assert any("unreadable or malformed" in record.message for record in caplog.records)


# 8. Valid JSON that is not an object (list/scalar) degrades to empty.
def test_non_object_json_degrades_to_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secrets_path = tmp_path / "secrets.json"
    secrets_path.write_text('["sk-not-an-object"]', encoding="utf-8")

    assert resolve_provider_key(_OPENAI, secrets_path=secrets_path) is None


# 9. The anthropic path resolves from file, then env takes precedence.
def test_anthropic_env_and_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secrets_path = tmp_path / "secrets.json"
    secrets_path.write_text('{"anthropic": "sk-ant-file"}', encoding="utf-8")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    assert resolve_provider_key(_ANTHROPIC, secrets_path=secrets_path) == "sk-ant-file"
    assert key_status(_ANTHROPIC, secrets_path=secrets_path) == "file"

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-env")
    assert resolve_provider_key(_ANTHROPIC, secrets_path=secrets_path) == "sk-ant-env"
    assert key_status(_ANTHROPIC, secrets_path=secrets_path) == "env"


# 10. Saving one provider's key preserves the other's; re-saving overwrites.
def test_save_preserves_siblings_and_overwrites(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    secrets_path = tmp_path / "secrets.json"

    save_provider_key(_OPENAI, "sk-openai-1", secrets_path=secrets_path)
    save_provider_key(_ANTHROPIC, "sk-ant-1", secrets_path=secrets_path)
    assert resolve_provider_key(_OPENAI, secrets_path=secrets_path) == "sk-openai-1"
    assert resolve_provider_key(_ANTHROPIC, secrets_path=secrets_path) == "sk-ant-1"

    save_provider_key(_OPENAI, "sk-openai-2", secrets_path=secrets_path)
    assert resolve_provider_key(_OPENAI, secrets_path=secrets_path) == "sk-openai-2"
    assert resolve_provider_key(_ANTHROPIC, secrets_path=secrets_path) == "sk-ant-1"
