"""Serve a tiny dataset through the API, with stand-in models."""

from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from asdama_test.app import create_app
from asdama_test.context import load_context
from asdama_test.search import CardChecker
from asdama_test.settings import DataSettings, MatchSettings, ModelSettings, Settings
from asdama_test.vision import PhotoEncoder
from tests.fakes import ColorEmbedder, HalvesDetector


def fake_encoder() -> PhotoEncoder:
    """Return the encoder the data was indexed with, and a detector for toy boxes."""
    return PhotoEncoder(ColorEmbedder(), HalvesDetector())


def serve(
    root: Path,
    accept: float | None = None,
    margin: float | None = None,
    probe: Path | None = None,
    checker: CardChecker | None = None,
) -> TestClient:
    """Return a client of the app over the data in `root`; enter it to start the app.

    Args:
        root: The data directory, taken through split, build-index and evaluate.
        accept: The accept threshold, if not the default.
        margin: The margin threshold, if not the default.
        probe: The clarity probe to load; none by default, whatever the host has.
        checker: Checks the best cards in place of Gemini; none by default.
    """
    defaults = MatchSettings()
    match = MatchSettings(
        accept=defaults.accept if accept is None else accept,
        margin=defaults.margin if margin is None else margin,
    )
    model = ModelSettings(clarity=str(probe) if probe else "")
    settings = Settings(data=DataSettings(dir=root), model=model, match=match)
    context = load_context(settings, fake_encoder())
    if checker is not None:
        searcher = replace(context.finder.searcher, checker=checker)
        finder = replace(context.finder, searcher=searcher)
        testset = replace(context.testset, finder=finder)
        context = replace(context, finder=finder, testset=testset)
    return TestClient(create_app(context))
