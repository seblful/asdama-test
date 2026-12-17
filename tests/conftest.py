"""Shared pytest fixtures for asdama-test."""

import os
from collections.abc import Iterator

import pytest

from asdama_test.logging import reset_logging
from asdama_test.settings import Settings

_PREFIX = Settings.model_config.get("env_prefix", "").upper()


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear every variable the settings could read from the host."""
    for key in list(os.environ):
        if key.upper().startswith(_PREFIX):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def _isolated_logging() -> Iterator[None]:
    """Detach any handler a test installed."""
    yield
    reset_logging()
