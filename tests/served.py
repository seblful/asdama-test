"""Serve a tiny dataset through the API, with stand-in models."""

from pathlib import Path

from fastapi.testclient import TestClient

from asdama_test.app import create_app
from asdama_test.context import load_context
from asdama_test.settings import DataSettings, MatchSettings, Settings
from asdama_test.vision import PhotoEncoder
from tests.fakes import ColorEmbedder, HalvesDetector


def fake_encoder() -> PhotoEncoder:
    """Return the encoder the data was indexed with, and a detector for toy boxes."""
    return PhotoEncoder(ColorEmbedder(), HalvesDetector())


def serve(
    root: Path, accept: float | None = None, margin: float | None = None
) -> TestClient:
    """Return a client of the app over the data in `root`; enter it to start the app.

    Args:
        root: The data directory, taken through split, build-index and evaluate.
        accept: The accept threshold, if not the default.
        margin: The margin threshold, if not the default.
    """
    defaults = MatchSettings()
    match = MatchSettings(
        accept=defaults.accept if accept is None else accept,
        margin=defaults.margin if margin is None else margin,
    )
    settings = Settings(data=DataSettings(dir=root), match=match)
    return TestClient(create_app(load_context(settings, fake_encoder())))
