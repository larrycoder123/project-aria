"""Tests for cli helpers (the .env loader)."""

import os
from pathlib import Path

from aria.cli import _load_dotenv


def test_load_dotenv_sets_unset_vars_and_skips_noise(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        '# a comment\nARIA_T_A=hello\nARIA_T_B="quoted value"\n\nnot a setting line\n',
        encoding="utf-8",
    )
    for key in ("ARIA_T_A", "ARIA_T_B"):
        os.environ.pop(key, None)
    try:
        _load_dotenv(env)
        assert os.environ["ARIA_T_A"] == "hello"
        assert os.environ["ARIA_T_B"] == "quoted value"
    finally:
        for key in ("ARIA_T_A", "ARIA_T_B"):
            os.environ.pop(key, None)


def test_load_dotenv_does_not_override_a_real_env_var(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("ARIA_T_C=from_file\n", encoding="utf-8")
    os.environ["ARIA_T_C"] = "from_env"
    try:
        _load_dotenv(env)
        assert os.environ["ARIA_T_C"] == "from_env"  # the real env var wins
    finally:
        os.environ.pop("ARIA_T_C", None)


def test_load_dotenv_missing_file_is_a_noop(tmp_path: Path) -> None:
    _load_dotenv(tmp_path / "does-not-exist.env")  # must not raise
