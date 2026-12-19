"""Tests for searching the test base for an uploaded photo."""

import threading
from collections.abc import Sequence
from io import BytesIO
from pathlib import Path

import httpx2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from asdama_test import context
from asdama_test.clarity import ClarityProbe
from asdama_test.dataset import DataLayout
from asdama_test.images import Box
from asdama_test.photo_search import service
from asdama_test.photo_search.service import PhotoFinder
from asdama_test.split import Split
from tests.fakes import ChoosyChecker, palette
from tests.served import serve


class StallingChecker:
    """Hold the first check until released, as Gemini does through a rate limit."""

    fingerprint = "fake/stalling"

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()
        self._first = threading.Lock()

    def check(
        self, photo: Image.Image, nm_ids: Sequence[int], boxes: Sequence[Box] = ()
    ) -> tuple[float, ...]:
        """Wait to be released on the first call; answer the others at once."""
        if self._first.acquire(blocking=False):
            self.entered.set()
            self.release.wait(10)
        return tuple(0.05 for _ in nm_ids)


def finder_of(client: TestClient) -> PhotoFinder:
    """Return the search the started app serves."""
    app = client.app
    assert isinstance(app, FastAPI)
    return app.state.finder


def upload(
    client: TestClient,
    color: tuple[int, int, int],
    right: tuple[int, int, int] | None = None,
) -> httpx2.Response:
    """Post a PNG, as a browser posts a chosen file; `right` paints its right half."""
    buffer = BytesIO()
    photo = Image.new("RGB", (40, 20), color)
    if right:
        photo.paste(right, (20, 0, 40, 20))
    photo.save(buffer, format="PNG")
    files = {"photo": ("toy.png", buffer.getvalue(), "image/png")}
    return client.post("/api/search", files=files)


def base_card(layout: DataLayout) -> tuple[int, tuple[int, int, int]]:
    """Return a card of the test base and the colour of its photos."""
    nm_id = Split.load(layout.split).base[0]
    return nm_id, palette(12)[nm_id - 1]


def test_photo_of_a_base_card_finds_that_card(evaluated: DataLayout) -> None:
    """The one matching card is the answer, with the toys the detector found."""
    nm_id, color = base_card(evaluated)

    with serve(evaluated.root) as client:
        answer = upload(client, color).json()

    assert answer["verdict"] == "found"
    assert [match["card"]["nm_id"] for match in answer["matches"]] == [nm_id]
    assert answer["matches"][0]["card"]["title"] == f"Фигурка {nm_id}"
    assert answer["nearest"] is None
    assert (answer["others"], answer["unmatched"]) == ([], [])
    assert answer["boxes"] == [
        {"left": 0, "top": 0, "width": 0.5, "height": 1},
        {"left": 0.5, "top": 0, "width": 0.5, "height": 1},
    ]
    assert answer["elapsed_ms"] >= 0


def test_two_toys_of_the_base_are_two_answers(evaluated: DataLayout) -> None:
    """Each toy of the photo gets its own card and its own box."""
    first, second = Split.load(evaluated.split).base[:2]
    colors = palette(12)

    with serve(evaluated.root) as client:
        answer = upload(client, colors[first - 1], colors[second - 1]).json()

    assert answer["verdict"] == "found"
    (other,) = answer["others"]
    shown = [answer["matches"][0], other["matches"][0]]
    assert sorted(match["card"]["nm_id"] for match in shown) == sorted([first, second])
    assert other["verdict"] == "found"
    assert {answer["box"]["left"], other["box"]["left"]} == {0, 0.5}


def test_close_runners_up_make_the_answer_ambiguous(evaluated: DataLayout) -> None:
    """With every card within the margin, up to three are shown."""
    nm_id, color = base_card(evaluated)

    with serve(evaluated.root, margin=2) as client:
        answer = upload(client, color).json()

    assert answer["verdict"] == "ambiguous"
    assert len(answer["matches"]) == 3
    assert answer["matches"][0]["card"]["nm_id"] == nm_id


def test_nothing_close_enough_is_not_found(evaluated: DataLayout) -> None:
    """No card is shown as the answer, but the nearest one is still named."""
    nm_id, color = base_card(evaluated)

    with serve(evaluated.root, accept=4) as client:
        answer = upload(client, color).json()

    assert answer["verdict"] == "not_found"
    assert answer["matches"] == []
    assert answer["nearest"]["card"]["nm_id"] == nm_id
    assert answer["accept"] == 4


def test_a_file_that_is_not_an_image_is_refused(evaluated: DataLayout) -> None:
    """A text file answers 415 instead of failing inside the models."""
    files = {"photo": ("notes.txt", b"not a photo", "text/plain")}

    with serve(evaluated.root) as client:
        response = client.post("/api/search", files=files)

    assert response.status_code == 415
    assert response.json() == {"detail": "the file is not an image that can be read"}


def test_a_request_without_a_photo_is_invalid(evaluated: DataLayout) -> None:
    """The photo field is required."""
    with serve(evaluated.root) as client:
        assert client.post("/api/search").status_code == 422


def test_warm_up_searches_without_answering(evaluated: DataLayout) -> None:
    """Warming the models up leaves the next answer as it would have been."""
    nm_id, color = base_card(evaluated)

    with serve(evaluated.root) as client:
        app = client.app
        assert isinstance(app, FastAPI)
        app.state.finder.warm_up()
        answer = upload(client, color).json()

    assert answer["matches"][0]["card"]["nm_id"] == nm_id


def test_a_photo_too_murky_to_make_out_is_told_so(
    evaluated: DataLayout, tmp_path: Path
) -> None:
    """With a probe that finds the photo murky, matching nothing means unclear."""
    probe = tmp_path / "clarity.json"
    ClarityProbe("fake/color", np.zeros(3, np.float32), 5.0).save(probe)

    with serve(evaluated.root, accept=4, probe=probe) as client:
        answer = upload(client, (128, 128, 128)).json()

    assert answer["verdict"] == "unclear"
    assert answer["matches"] == []


def test_checked_answer_shows_the_checkers_chance(evaluated: DataLayout) -> None:
    """With a checker, the card it is sure of is the answer, scored by its chance."""
    nm_id, color = base_card(evaluated)
    checker = ChoosyChecker({nm_id: 0.99})

    with serve(evaluated.root, checker=checker) as client:
        answer = upload(client, color).json()

    assert checker.asked, "the checker was never asked"
    assert answer["verdict"] == "found"
    assert answer["matches"] == [
        {**answer["matches"][0], "score": 0.99, "checked": True},
    ]
    assert answer["matches"][0]["card"]["nm_id"] == nm_id
    assert (answer["check_accept"], answer["check_margin"]) == (0.9743, 0.1)


def test_shortlist_shows_each_step_behind_the_answer(evaluated: DataLayout) -> None:
    """The three most similar cards come with their similarity and checked chance."""
    nm_id, color = base_card(evaluated)
    checker = ChoosyChecker({nm_id: 0.99})

    with serve(evaluated.root, checker=checker) as client:
        answer = upload(client, color).json()

    shortlist = answer["shortlist"]
    assert [s["card"]["nm_id"] for s in shortlist] == list(checker.asked[0])
    assert shortlist[0]["card"]["nm_id"] == nm_id
    similarities = [s["similarity"] for s in shortlist]
    assert similarities == sorted(similarities, reverse=True)
    assert [s["chance"] for s in shortlist] == [0.99, 0.05, 0.05]


def test_unchecked_shortlist_has_no_chances(evaluated: DataLayout) -> None:
    """Without a checker the shortlist still ranks cards, with no chance on them."""
    nm_id, color = base_card(evaluated)

    with serve(evaluated.root) as client:
        answer = upload(client, color).json()

    assert answer["shortlist"][0]["card"]["nm_id"] == nm_id
    assert {s["chance"] for s in answer["shortlist"]} == {None}


def test_a_card_the_checker_doubts_is_not_shown(evaluated: DataLayout) -> None:
    """The checker can turn down the search's best card: it is only the nearest."""
    _, color = base_card(evaluated)

    with serve(evaluated.root, checker=ChoosyChecker({}, rest=0.3)) as client:
        answer = upload(client, color).json()

    assert answer["verdict"] == "not_found"
    assert answer["matches"] == []
    assert answer["nearest"]["checked"] is True
    assert answer["nearest"]["score"] == 0.3


def test_a_failed_check_falls_back_to_the_search(evaluated: DataLayout) -> None:
    """When Gemini is down, the search's own answer is given, marked unchecked."""
    nm_id, color = base_card(evaluated)
    checker = ChoosyChecker({}, fails=True)

    with serve(evaluated.root, checker=checker) as client:
        answer = upload(client, color).json()

    assert answer["verdict"] == "found"
    assert answer["matches"][0]["card"]["nm_id"] == nm_id
    assert answer["matches"][0]["checked"] is False


def test_a_search_waiting_on_the_check_lets_the_next_one_run(
    evaluated: DataLayout,
) -> None:
    """Only the models are taken one search at a time, not the wait on Gemini."""
    _, color = base_card(evaluated)
    checker = StallingChecker()
    photo = Image.new("RGB", (40, 20), color)

    with serve(evaluated.root, checker=checker) as client:
        finder = finder_of(client)
        first = threading.Thread(target=finder.find, args=(photo,))
        first.start()
        try:
            assert checker.entered.wait(5), "the first search never reached the check"
            second = threading.Thread(target=finder.find, args=(photo,))
            second.start()
            second.join(timeout=5)
            assert not second.is_alive(), "the second search waited on the first"
        finally:
            checker.release.set()
            first.join()


def test_saved_check_answers_are_replayed(
    evaluated: DataLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A photo checked before gets its saved answer even when Gemini is down."""
    nm_id, color = base_card(evaluated)
    sure = ChoosyChecker({nm_id: 0.99})
    monkeypatch.setattr(context, "checker_from_settings", lambda *_a, **_k: sure)
    with serve(evaluated.root) as client:
        upload(client, color)
    down = ChoosyChecker({}, fails=True)
    monkeypatch.setattr(context, "checker_from_settings", lambda *_a, **_k: down)

    with serve(evaluated.root) as client:
        answer = upload(client, color).json()

    assert evaluated.gemini_checks.exists()
    assert down.asked == []
    assert answer["verdict"] == "found"
    assert answer["matches"][0]["card"]["nm_id"] == nm_id
    assert (answer["matches"][0]["checked"], answer["matches"][0]["score"]) == (
        True,
        0.99,
    )


def test_a_file_over_the_byte_limit_is_refused(
    evaluated: DataLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Too large an upload answers 413 before it is opened."""
    monkeypatch.setattr(service, "MAX_UPLOAD_BYTES", 10)

    with serve(evaluated.root) as client:
        response = upload(client, (0, 0, 0))

    assert response.status_code == 413
    assert response.json() == {"detail": "the photo is too large to search"}


def test_an_image_over_the_pixel_limit_is_refused(
    evaluated: DataLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A small file can hold a huge image: its pixels are counted too."""
    monkeypatch.setattr(service, "MAX_UPLOAD_PIXELS", 100)

    with serve(evaluated.root) as client:
        response = upload(client, (0, 0, 0))

    assert response.status_code == 413
