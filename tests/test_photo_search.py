"""Tests for searching the test base for an uploaded photo."""

from io import BytesIO

import httpx2
from fastapi.testclient import TestClient
from PIL import Image

from asdama_test.dataset import DataLayout
from asdama_test.split import Split
from tests.fakes import palette
from tests.served import serve


def upload(client: TestClient, color: tuple[int, int, int]) -> httpx2.Response:
    """Post a one-colour PNG, as a browser posts a chosen file."""
    buffer = BytesIO()
    Image.new("RGB", (40, 20), color).save(buffer, format="PNG")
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
    assert answer["boxes"] == [
        {"left": 0, "top": 0, "width": 0.5, "height": 1},
        {"left": 0.5, "top": 0, "width": 0.5, "height": 1},
    ]
    assert answer["elapsed_ms"] >= 0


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
