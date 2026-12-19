"""Tests for checking the search's best cards with a decision model."""

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image
from pydantic import SecretStr
from pydantic_ai import BinaryContent
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from asdama_test.check import (
    NONE,
    SEVERAL_TOYS,
    CachedChecker,
    CardEvidence,
    GeminiChecker,
    checker_from_settings,
    outlined,
    pick_type,
    prompt,
)
from asdama_test.dataset import DataLayout
from asdama_test.images import Box
from asdama_test.search import CheckFailedError
from asdama_test.settings import CheckSettings
from tests.fakes import make_card, save_photo

RED, BLUE = (255, 0, 0), (0, 0, 255)


@pytest.fixture
def cards(tmp_path: Path) -> dict[int, CardEvidence]:
    """Two cards with four pictures each, as the checker is shown them."""
    layout = DataLayout(tmp_path)
    evidence = {}
    for nm_id, color in ((1, RED), (2, BLUE)):
        card = make_card(nm_id, title=f"Фигурка {nm_id}", photo_count=5)
        for index in range(1, 6):
            save_photo(layout.card_photo(nm_id, index), color)
        evidence[nm_id] = CardEvidence.of(card, layout)
    return evidence


PHOTO = Image.new("RGB", (60, 40), RED)


def test_the_cards_compete_in_one_pick_one_question() -> None:
    """The output type asks which card it is, by letter, or none of them."""
    schema = pick_type(3).model_json_schema()

    product = schema["properties"]["product"]
    assert product["enum"] == ["A", "B", "C", NONE]
    assert "the buyer's toy" in product["description"]
    several = pick_type(2, several=True).model_json_schema()["properties"]["product"]
    assert several["enum"] == ["A", "B", NONE]
    assert "one of the outlined toys" in several["description"]


def test_evidence_takes_the_first_four_pictures(cards: dict[int, CardEvidence]) -> None:
    """A card shows its title, colour and four of its pictures, in gallery order."""
    first = cards[1]

    assert (first.title, first.color) == ("Фигурка 1", "белый")
    assert [path.stem for path in first.pictures] == ["1", "2", "3", "4"]


def test_prompt_names_each_image(cards: dict[int, CardEvidence]) -> None:
    """The text says which image is the photo and which belong to which card."""
    text, *images = prompt(PHOTO, [cards[1], cards[2]])

    assert isinstance(text, str)
    assert "Image 1 is the buyer's photo" in text
    assert "Card A: «Фигурка 1», colour: белый; seller pictures: images 2-5." in text
    assert "Card B: «Фигурка 2», colour: белый; seller pictures: images 6-9." in text
    assert len(images) == 9
    assert all(
        isinstance(image, BinaryContent) and image.media_type == "image/jpeg"
        for image in images
    )
    # The photo keeps its detail; the card pictures go at a lower resolution.
    binaries = [image for image in images if isinstance(image, BinaryContent)]
    assert binaries[0].vendor_metadata is None
    assert all(image.vendor_metadata for image in binaries[1:])


def test_checker_returns_the_pick_as_chances(cards: dict[int, CardEvidence]) -> None:
    """A model that only names its pick is taken to be sure of it, card by card."""
    model = TestModel(custom_output_args={"product": "B"})
    checker = GeminiChecker(model, cards, timeout=10)

    assert checker.check(PHOTO, [1, 2]) == (0.0, 1.0)
    assert checker.fingerprint.startswith("test:test:")


def test_checker_reads_the_probability_of_each_card(
    cards: dict[int, CardEvidence],
) -> None:
    """A decision model's probabilities for the options are the cards' chances."""

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        tool = info.output_tools[0].name
        return ModelResponse(
            parts=[ToolCallPart(tool, {"product": "A"})],
            provider_details={
                "probabilities": {"product": {"A": 0.7, "B": 0.2, NONE: 0.1}}
            },
        )

    checker = GeminiChecker(FunctionModel(answer), cards, timeout=10)

    assert checker.check(PHOTO, [1, 2]) == (0.7, 0.2)


def test_several_toys_are_outlined_and_any_may_be_the_one(
    cards: dict[int, CardEvidence],
) -> None:
    """With two boxes the photo is sent outlined, and the question changes."""
    sent: list[ModelMessage] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        sent.extend(messages)
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, {"product": "A"})]
        )

    boxes: list[Box] = [(0, 0, 20, 20), (30, 10, 55, 35)]
    GeminiChecker(FunctionModel(answer), cards, timeout=10).check(PHOTO, [1], boxes)

    request = sent[0]
    assert isinstance(request, ModelRequest)
    assert SEVERAL_TOYS in (request.instructions or "")
    content = next(p for p in request.parts if isinstance(p, UserPromptPart)).content
    assert isinstance(content, list)
    photo = next(item for item in content if isinstance(item, BinaryContent))
    plain = prompt(PHOTO, [cards[1]])[1]
    assert isinstance(plain, BinaryContent)
    assert photo.data != plain.data


def test_one_box_is_not_outlined(cards: dict[int, CardEvidence]) -> None:
    """A single toy is judged as before: no boxes drawn, no question changed."""
    sent: list[ModelMessage] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        sent.extend(messages)
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, {"product": "A"})]
        )

    GeminiChecker(FunctionModel(answer), cards, timeout=10).check(
        PHOTO, [1], [(0, 0, 20, 20)]
    )

    request = sent[0]
    assert isinstance(request, ModelRequest)
    assert SEVERAL_TOYS not in (request.instructions or "")


def test_outlined_draws_on_a_copy() -> None:
    """The boxes go on a copy, so the photo the search holds stays as it was."""
    photo = Image.new("RGB", (100, 80), (0, 128, 0))

    marked = outlined(photo, [(10, 10, 50, 50), (55, 20, 95, 70)])

    assert marked.size == photo.size
    assert marked.getpixel((10, 30)) != photo.getpixel((10, 30))
    assert photo.getpixel((10, 30)) == (0, 128, 0)


def test_checker_sends_the_photo_and_the_cards(cards: dict[int, CardEvidence]) -> None:
    """One request carries the instructions, the layout text and every image."""
    sent: list[ModelMessage] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        sent.extend(messages)
        tool = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(tool, {"product": "A"})])

    GeminiChecker(FunctionModel(answer), cards, timeout=10).check(PHOTO, [2, 1])

    request = sent[0]
    assert isinstance(request, ModelRequest)
    assert "3D-printed" in (request.instructions or "")
    content = next(p for p in request.parts if isinstance(p, UserPromptPart)).content
    assert isinstance(content, list)
    assert "Card A: «Фигурка 2»" in str(content[0])
    assert sum(isinstance(item, BinaryContent) for item in content) == 9


def test_a_model_error_fails_the_check(cards: dict[int, CardEvidence]) -> None:
    """Whatever goes wrong in the model comes out as one error the search handles."""

    def broken(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise UnexpectedModelBehavior("the model said nothing")

    checker = GeminiChecker(FunctionModel(broken), cards, timeout=10)

    with pytest.raises(CheckFailedError, match="said nothing"):
        checker.check(PHOTO, [1])


def test_a_slow_model_fails_the_check(cards: dict[int, CardEvidence]) -> None:
    """The check gives up after its timeout, so a search never hangs on the model."""

    async def slow(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(5)
        raise AssertionError("never reached")

    checker = GeminiChecker(FunctionModel(slow), cards, timeout=0.1)

    with pytest.raises(CheckFailedError, match="no answer"):
        checker.check(PHOTO, [1])


def test_checker_is_off_without_a_model_or_a_key(tmp_path: Path) -> None:
    """An empty model name turns the check off, and so does a missing key."""
    layout = DataLayout(tmp_path)

    assert checker_from_settings(CheckSettings(model=""), layout, []) is None
    assert checker_from_settings(CheckSettings(), layout, []) is None


def test_checker_from_settings_names_its_model(tmp_path: Path) -> None:
    """With a key, the checker asks the named Gemini model, calling nothing yet."""
    settings = CheckSettings(api_key=SecretStr("test-key"), proxy=SecretStr(""))

    checker = checker_from_settings(settings, DataLayout(tmp_path), [make_card(1)])

    assert checker is not None
    assert checker.fingerprint.startswith("google-decisions:gemini-decision-2:")


class CountingChecker:
    """Answer one chance per card and count the questions."""

    fingerprint = "fake/counting"

    def __init__(self) -> None:
        self.calls = 0

    def check(
        self, photo: Image.Image, nm_ids: Sequence[int], boxes: Sequence[Box] = ()
    ) -> tuple[float, ...]:
        """Return a chance per card."""
        self.calls += 1
        return tuple(0.5 for _ in nm_ids)


def test_cache_asks_each_question_once(tmp_path: Path) -> None:
    """A repeated question is answered from memory, even by a new cache on the file."""
    inner = CountingChecker()
    path = tmp_path / "checks.jsonl"
    cache = CachedChecker(inner, path)

    assert cache.check(PHOTO, [1, 2]) == (0.5, 0.5)
    assert cache.check(PHOTO, [1, 2]) == (0.5, 0.5)
    assert CachedChecker(inner, path).check(PHOTO, [1, 2]) == (0.5, 0.5)
    assert inner.calls == 1

    cache.check(PHOTO, [2, 1])
    cache.check(Image.new("RGB", (60, 40), BLUE), [1, 2])
    assert inner.calls == 3
    # Outlined toys are another question about the same pixels.
    cache.check(PHOTO, [1, 2], [(0, 0, 9, 9), (10, 10, 19, 19)])
    cache.check(PHOTO, [1, 2], [(0, 0, 9, 9)])
    assert inner.calls == 4


def test_the_fingerprint_covers_what_the_cards_show(
    cards: dict[int, CardEvidence], tmp_path: Path
) -> None:
    """A renamed card asks again; the same data in another folder does not."""
    model = TestModel(custom_output_args={"product": "A"})
    renamed = cards | {1: replace(cards[1], title="Фигурка 1, синяя")}
    moved = {
        nm_id: replace(
            card,
            pictures=tuple(
                tmp_path / "copy" / p.parent.name / p.name for p in card.pictures
            ),
        )
        for nm_id, card in cards.items()
    }

    def fingerprint(evidence: dict[int, CardEvidence]) -> str:
        return GeminiChecker(model, evidence, timeout=10).fingerprint

    assert fingerprint(renamed) != fingerprint(cards)
    assert fingerprint(dict(reversed(cards.items()))) == fingerprint(cards)
    assert fingerprint(moved) == fingerprint(cards)
