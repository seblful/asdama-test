"""Tests for building and starting the application."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from asdama_test import vision
from asdama_test.app import create_app, create_serving_app
from asdama_test.dataset import DataLayout
from asdama_test.logging import get_logger
from tests.served import fake_encoder


def test_operations_are_named_after_their_route_functions() -> None:
    """A generated client gets `search_photo`, not `search_photo_api_search_post`."""
    paths = create_app().openapi()["paths"]

    assert paths["/api/search"]["post"]["operationId"] == "search_photo"
    assert paths["/api/cards"]["get"]["operationId"] == "list_cards"


def test_schema_is_built_without_loading_the_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The client generator gets the schema without waiting seconds for torch."""

    def refuse(*_args: object) -> None:
        raise AssertionError("the models were loaded")

    monkeypatch.setattr(vision, "encoder_from_settings", refuse)

    assert "/api/testset/{photo_id}/search" in create_app().openapi()["paths"]


def test_starting_app_loads_what_the_settings_name(
    evaluated: DataLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a context, the app loads the data directory and models at startup."""
    monkeypatch.setattr(vision, "encoder_from_settings", lambda _s: fake_encoder())

    with TestClient(create_app()) as client:
        cards = client.get("/api/cards").json()

    assert len(cards) == 6


def test_serving_app_configures_logging_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The app uvicorn builds logs in the format the environment selects."""
    monkeypatch.setenv("ASDAMA_TEST_LOGGING__FORMAT", "json")

    assert isinstance(create_serving_app(), FastAPI)

    get_logger("test").info("serving")
    assert json.loads(capsys.readouterr().err)["event"] == "serving"
