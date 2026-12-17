"""Tests for the catalog index and how photos become its vectors."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from asdama_test.dataset import DataLayout
from asdama_test.index import CatalogIndex, build_index
from asdama_test.vision import PhotoEncoder, Views
from tests.fakes import ColorEmbedder, HalvesDetector, make_card, save_photo

RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)


def unit(*rows: list[float]) -> np.ndarray:
    """Return the rows scaled to unit length."""
    array = np.asarray(rows, dtype=np.float32)
    return array / np.linalg.norm(array, axis=1, keepdims=True)


def test_rank_scores_each_card_by_its_best_view() -> None:
    """A card with one perfect view beats a card with several decent ones."""
    index = CatalogIndex(
        nm_ids=(10, 20),
        owners=np.array([0, 0, 1]),
        vectors=unit([1, 1, 0], [0, 1, 1], [1, 0, 0]),
        embedder="fake",
    )

    ranking = index.rank(unit([1, 0, 0]))

    assert [c.nm_id for c in ranking] == [20, 10]
    assert ranking[0].score == np.float32(1.0)


def test_rank_takes_the_best_of_several_query_views() -> None:
    """A query crop that matches counts, even when the full photo does not."""
    index = CatalogIndex((10,), np.array([0]), unit([0, 0, 1]), "fake")

    ranking = index.rank(unit([1, 0, 0], [0, 0, 1]))

    assert ranking[0].score == np.float32(1.0)


def test_index_round_trips_through_disk(tmp_path: Path) -> None:
    """A saved index loads back equal."""
    index = CatalogIndex((1, 2), np.array([0, 1]), unit([1, 0], [0, 1]), "fake/model")

    index.save(tmp_path)
    loaded = CatalogIndex.load(tmp_path)

    assert (loaded.nm_ids, loaded.embedder) == (index.nm_ids, index.embedder)
    np.testing.assert_array_equal(loaded.vectors, index.vectors)
    np.testing.assert_array_equal(loaded.owners, index.owners)


def test_build_index_finds_the_card_a_photo_shows(tmp_path: Path) -> None:
    """Every gallery photo is embedded and owned by its card."""
    layout = DataLayout(tmp_path)
    cards = [make_card(1, photo_count=2), make_card(2)]
    save_photo(layout.card_photo(1, 1), RED)
    save_photo(layout.card_photo(1, 2), RED)
    save_photo(layout.card_photo(2, 1), BLUE)
    encoder = PhotoEncoder(ColorEmbedder(), None)

    index = build_index(cards, layout, encoder)
    query = encoder.encode([save_photo(tmp_path / "q.webp", BLUE)]).vectors

    assert index.owners.tolist() == [0, 0, 1]
    assert index.rank(query)[0].nm_id == 2


@pytest.mark.parametrize(("views", "count"), [("full", 1), ("crops", 2), ("both", 3)])
def test_encoder_views_follow_the_chosen_mode(views: Views, count: int) -> None:
    """Full keeps the photo, crops keeps the toys, both keeps all of them."""
    encoder = PhotoEncoder(ColorEmbedder(), HalvesDetector(), views)

    assert len(encoder.views(Image.new("RGB", (40, 20)))) == count


def test_encoder_without_a_detector_keeps_the_full_photo() -> None:
    """No detector, or nothing detected, means the whole photo is the one view."""
    encoder = PhotoEncoder(ColorEmbedder(), None, "crops")

    assert len(encoder.views(Image.new("RGB", (40, 20)))) == 1


def test_encoder_tags_each_vector_with_its_photo(tmp_path: Path) -> None:
    """Views of the same photo share an owner, in input order."""
    photos = [save_photo(tmp_path / f"{i}.webp", GREEN) for i in range(3)]

    encoded = PhotoEncoder(ColorEmbedder(), HalvesDetector(), "both").encode(photos)

    assert encoded.owners.tolist() == [0, 0, 0, 1, 1, 1, 2, 2, 2]
    assert encoded.vectors.shape == (9, 3)
