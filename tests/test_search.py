"""Tests for finding one photo's toy in the catalog index."""

from pathlib import Path

import pytest
from PIL import Image

from asdama_test.dataset import DataLayout
from asdama_test.index import build_index
from asdama_test.matcher import Thresholds, Verdict
from asdama_test.search import Searcher
from asdama_test.vision import PhotoEncoder
from tests.fakes import ColorEmbedder, HalvesDetector, make_card, save_photo

RED, BLUE = (255, 0, 0), (0, 0, 255)


@pytest.fixture
def searcher(tmp_path: Path) -> Searcher:
    """Index a red card and a blue card, with a detector that finds two toys."""
    layout = DataLayout(tmp_path)
    save_photo(layout.card_photo(1, 1), RED)
    save_photo(layout.card_photo(2, 1), BLUE)
    encoder = PhotoEncoder(ColorEmbedder(), HalvesDetector())
    return Searcher(encoder, build_index([make_card(1), make_card(2)], layout, encoder))


def test_search_finds_the_card_and_where_the_toys_are(searcher: Searcher) -> None:
    """A photo of the red toy finds the red card and reports the detector's boxes."""
    result = searcher.search(Image.new("RGB", (40, 20), RED), Thresholds(0, 0.1))

    assert result.decision.verdict is Verdict.FOUND
    assert [c.nm_id for c in result.decision.candidates] == [1]
    assert [c.nm_id for c in result.ranking] == [1, 2]
    assert result.boxes == ((0, 0, 20, 20), (20, 0, 40, 20))


def test_search_below_the_threshold_finds_nothing(searcher: Searcher) -> None:
    """The ranking is kept even when no card is close enough to be the answer."""
    result = searcher.search(Image.new("RGB", (40, 20), RED), Thresholds(4, 0.1))

    assert result.decision.verdict is Verdict.NOT_FOUND
    assert result.ranking[0].nm_id == 1
