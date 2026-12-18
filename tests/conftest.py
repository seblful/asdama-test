"""Shared pytest fixtures for asdama-test."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from asdama_test import cli
from asdama_test.dataset import DataLayout
from asdama_test.logging import reset_logging
from asdama_test.settings import Settings
from asdama_test.vision import PhotoEncoder
from tests.fakes import ColorEmbedder, make_card, make_review, palette, write_dataset

_PREFIX = Settings.model_config.get("env_prefix", "").upper()
_GEMINI_KEYS = {"GEMINI_API_KEY", "GOOGLE_API_KEY"}


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear every variable the settings could read from the host.

    The Gemini keys go too: with one, a test would call the real model.
    """
    for key in list(os.environ):
        if key.upper().startswith(_PREFIX) or key.upper() in _GEMINI_KEYS:
            monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def _isolated_logging() -> Iterator[None]:
    """Detach any handler a test installed."""
    yield
    reset_logging()


@pytest.fixture
def evaluated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DataLayout:
    """Take a dataset of twelve one-colour toys through split, build-index, evaluate.

    Card `n` and its buyers' photos share colour `palette(12)[n - 1]`.
    """
    cards = [make_card(nm, imt_id=nm % 3, title=f"Фигурка {nm}") for nm in range(1, 13)]
    reviews = [
        make_review(f"r{nm}x{i}", nm, nm % 3) for nm in range(1, 13) for i in range(2)
    ]
    colors = dict(zip(range(1, 13), palette(12), strict=True))
    layout = write_dataset(tmp_path / "data", cards, reviews, colors)
    monkeypatch.setenv("ASDAMA_TEST_DATA__DIR", str(layout.root))
    # The host's trained probe reads another model's vectors; the fake needs none.
    monkeypatch.setenv("ASDAMA_TEST_MODEL__CLARITY", "")
    monkeypatch.setattr(
        cli, "_encoder", lambda _settings: PhotoEncoder(ColorEmbedder(), None)
    )
    for args in (["split", "--base-size", "6"], ["build-index"], ["evaluate"]):
        result = CliRunner().invoke(cli.app, args)
        assert result.exit_code == 0, result.output
    return layout
