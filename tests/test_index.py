"""Tests for the catalog index and how photos become its vectors."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from asdama_test.dataset import DataLayout
from asdama_test.index import CatalogIndex, build_index
from asdama_test.vision import PhotoEncoder, Views, color_histogram
from tests.fakes import ColorEmbedder, HalvesDetector, make_card, save_photo

RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)


def unit(*rows: list[float]) -> np.ndarray:
    """Return the rows scaled to unit length."""
    array = np.asarray(rows, dtype=np.float32)
    return array / np.linalg.norm(array, axis=1, keepdims=True)


def index_of(
    owners: list[int], vectors: np.ndarray, hubness: list[float]
) -> CatalogIndex:
    """Build an index of cards 10, 20, 30... straight from vectors."""
    nm_ids = tuple(10 * (i + 1) for i in range(len(hubness)))
    return CatalogIndex(nm_ids, np.array(owners), vectors, np.array(hubness), "fake")


def test_each_card_scores_its_best_view() -> None:
    """A card with one perfect view beats a card with several decent ones."""
    index = index_of([0, 0, 1], unit([1, 1, 0], [0, 1, 1], [1, 0, 0]), [0, 0])

    similarities = index.similarities(unit([1, 0, 0]))

    assert similarities.tolist() == pytest.approx([0.7071, 1.0], abs=1e-4)
    assert [c.nm_id for c in index.rank(unit([1, 0, 0]))] == [20, 10]


def test_the_best_of_several_query_views_counts() -> None:
    """A query crop that matches counts, even when the full photo does not."""
    index = index_of([0], unit([0, 0, 1]), [0])

    assert index.similarities(unit([1, 0, 0], [0, 0, 1]))[0] == pytest.approx(1.0)


def test_a_hub_card_loses_a_tie() -> None:
    """Of two equally similar cards, the one that matches strangers ranks lower."""
    index = index_of([0, 1], unit([1, 0.1, 0], [1, 0, 0.1]), [0.9, 0.2])

    ranking = index.rank(unit([1, 0, 0]))

    assert [c.nm_id for c in ranking] == [20, 10]
    assert ranking[0].score - ranking[1].score == pytest.approx(0.7, abs=1e-4)


def test_index_round_trips_through_disk(tmp_path: Path) -> None:
    """A saved index loads back equal."""
    index = index_of([0, 1], unit([1, 0], [0, 1]), [0.1, 0.3])

    index.save(tmp_path)
    loaded = CatalogIndex.load(tmp_path)

    assert (loaded.nm_ids, loaded.embedder) == (index.nm_ids, index.embedder)
    for name in ("vectors", "owners", "hubness"):
        np.testing.assert_array_equal(getattr(loaded, name), getattr(index, name))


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
    assert index.hubness.tolist() == [0, 0]
    assert index.rank(query)[0].nm_id == 2


def test_reference_photos_raise_the_hubness_of_cards_they_resemble(
    tmp_path: Path,
) -> None:
    """A card that looks like the strangers is marked as a hub."""
    layout = DataLayout(tmp_path)
    cards = [make_card(1), make_card(2)]
    save_photo(layout.card_photo(1, 1), RED)
    save_photo(layout.card_photo(2, 1), BLUE)
    strangers = [save_photo(tmp_path / f"s{i}.webp", (250, 10, 10)) for i in range(2)]

    index = build_index(cards, layout, PhotoEncoder(ColorEmbedder(), None), strangers)

    assert index.hubness[0] > index.hubness[1]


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
    assert encoded.of(1).shape == (3, 3)


def test_colour_weight_mixes_into_unit_vectors() -> None:
    """With colour mixed in, rows stay unit length and tell red from blue."""
    encoder = PhotoEncoder(ColorEmbedder(), None, color_weight=0.3)
    red, red_too, blue = (Image.new("RGB", (32, 32), c) for c in (RED, RED, BLUE))

    rows = encoder.vectors([red, red_too, blue])

    np.testing.assert_allclose(np.linalg.norm(rows, axis=1), 1, rtol=1e-5)
    assert rows[0] @ rows[1] == pytest.approx(1.0)
    assert rows[0] @ rows[2] < 0.1


def test_colour_histogram_is_a_unit_vector() -> None:
    """Its square-root form makes it unit length whatever the image."""
    histogram = color_histogram(Image.new("RGB", (50, 30), (120, 200, 30)))

    assert np.linalg.norm(histogram) == pytest.approx(1.0)
