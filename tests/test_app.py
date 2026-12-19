"""Tests for building and starting the application."""

import json
from pathlib import Path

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


def test_built_web_app_is_served_beside_the_api(tmp_path: Path) -> None:
    """Without the Vite dev server, the API serves the built app's files and page."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not served", encoding="utf-8")

    # Not entered, so the app starts without loading data or models.
    client = TestClient(create_app(web_dist=dist))
    page = client.get("/")
    asset = client.get("/assets/app.js")
    # A page of the app's own router, opened from a link or reloaded.
    routed = client.get("/search/abc-0")
    outside = client.get("/assets/..%2F..%2Fsecret.txt")
    health = client.get("/api/health")
    unknown = client.get("/api/nothing-here")

    assert page.text == routed.text == outside.text == "<div id=root></div>"
    assert asset.text == "console.log(1)"
    assert health.json()["status"] == "ok"
    assert unknown.status_code == 404


def test_without_a_build_only_the_api_is_served(tmp_path: Path) -> None:
    """With no built app, other paths are not found rather than failing."""
    client = TestClient(create_app(web_dist=tmp_path / "missing"))

    assert client.get("/").status_code == 404


def test_serving_app_configures_logging_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The app uvicorn builds logs in the format the environment selects."""
    monkeypatch.setenv("ASDAMA_TEST_LOGGING__FORMAT", "json")

    assert isinstance(create_serving_app(), FastAPI)

    get_logger("test").info("serving")
    assert json.loads(capsys.readouterr().err)["event"] == "serving"
