"""Tests for checking the search's best cards with a decision model."""

import asyncio
from collections.abc import Sequence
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
    CachedChecker,
    CardEvidence,
    GeminiChecker,
    checker_from_settings,
    prompt,
    verdict_type,
)
from asdama_test.dataset import DataLayout
from asdama_test.search import CheckFailedError
from asdama_test.settings import CheckSettings
from tests.fakes import make_card, save_photo

RED, BLUE = (255, 0, 0), (0, 0, 255)


@pytest.fixture
def cards(tmp_path: Path) -> dict[int, CardEvidence]:
    """Two cards with two pictures each, as the checker is shown them."""
    layout = DataLayout(tmp_path)
    evidence = {}
    for nm_id, color in ((1, RED), (2, BLUE)):
        card = make_card(nm_id, title=f"Фигурка {nm_id}", photo_count=3)
        for index in range(1, 4):
            save_photo(layout.card_photo(nm_id, index), color)
        evidence[nm_id] = CardEvidence.of(card, layout)
    return evidence


PHOTO = Image.new("RGB", (60, 40), RED)


def test_each_card_is_a_question_answered_with_a_chance() -> None:
    """The output type asks about every card by its letter, as a chance from 0 to 1."""
    schema = verdict_type(3).model_json_schema()

    assert list(schema["properties"]) == ["card_a", "card_b", "card_c"]
    card_b = schema["properties"]["card_b"]
    assert (card_b["minimum"], card_b["maximum"]) == (0, 1)
    assert "card B" in card_b["description"]


def test_evidence_takes_the_first_two_pictures(cards: dict[int, CardEvidence]) -> None:
    """A card shows its title, colour and two of its pictures, in gallery order."""
    first = cards[1]

    assert (first.title, first.color) == ("Фигурка 1", "белый")
    assert [path.stem for path in first.pictures] == ["1", "2"]


def test_prompt_names_each_image(cards: dict[int, CardEvidence]) -> None:
    """The text says which image is the photo and which belong to which card."""
    text, *images = prompt(PHOTO, [cards[1], cards[2]])

    assert isinstance(text, str)
    assert "Image 1 is the buyer's photo" in text
    assert "Card A: «Фигурка 1», colour: белый; seller pictures: images 2-3." in text
    assert "Card B: «Фигурка 2», colour: белый; seller pictures: images 4-5." in text
    assert len(images) == 5
    assert all(
        isinstance(image, BinaryContent) and image.media_type == "image/jpeg"
        for image in images
    )


def test_checker_returns_the_models_chances(cards: dict[int, CardEvidence]) -> None:
    """The chance of each card comes back in the order the cards were asked."""
    model = TestModel(custom_output_args={"card_a": 0.93, "card_b": 0.04})
    checker = GeminiChecker(model, cards, timeout=10)

    assert checker.check(PHOTO, [1, 2]) == (0.93, 0.04)
    assert checker.fingerprint.startswith("test:test:")


def test_checker_sends_the_photo_and_the_cards(cards: dict[int, CardEvidence]) -> None:
    """One request carries the instructions, the layout text and every image."""
    sent: list[ModelMessage] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        sent.extend(messages)
        tool = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(tool, {"card_a": 0.5, "card_b": 0.2})])

    GeminiChecker(FunctionModel(answer), cards, timeout=10).check(PHOTO, [2, 1])

    request = sent[0]
    assert isinstance(request, ModelRequest)
    assert "3D-printed" in (request.instructions or "")
    content = next(p for p in request.parts if isinstance(p, UserPromptPart)).content
    assert isinstance(content, list)
    assert "Card A: «Фигурка 2»" in str(content[0])
    assert sum(isinstance(item, BinaryContent) for item in content) == 5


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

    def check(self, photo: Image.Image, nm_ids: Sequence[int]) -> tuple[float, ...]:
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
