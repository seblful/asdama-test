"""Tests for the catalog index and how photos become its vectors."""

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from asdama_test.dataset import DataLayout
from asdama_test.index import CatalogIndex, build_index
from asdama_test.vision import NO_DETECTOR, PhotoEncoder, Views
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

    assert len(encoder.encode_image(Image.new("RGB", (40, 20))).vectors) == count


def test_encoder_without_a_detector_keeps_the_full_photo() -> None:
    """No detector, or nothing detected, means the whole photo is the one view."""
    encoder = PhotoEncoder(ColorEmbedder(), None, "crops")

    encoded = encoder.encode_image(Image.new("RGB", (40, 20)))

    assert len(encoded.vectors) == 1
    assert encoded.boxes == ()


@pytest.mark.parametrize(("views", "boxes"), [("full", 0), ("crops", 2), ("both", 2)])
def test_encoder_reports_the_toys_it_cropped(views: Views, boxes: int) -> None:
    """The boxes are the detector's, unless only the full photo is embedded."""
    encoder = PhotoEncoder(ColorEmbedder(), HalvesDetector(), views)

    encoded = encoder.encode_image(Image.new("RGB", (40, 20)))

    assert encoded.boxes == ((0, 0, 20, 20), (20, 0, 40, 20))[:boxes]


def test_encoder_tags_each_vector_with_its_photo(tmp_path: Path) -> None:
    """Views of the same photo share an owner, in input order."""
    photos = [save_photo(tmp_path / f"{i}.webp", GREEN) for i in range(3)]

    encoded = PhotoEncoder(ColorEmbedder(), HalvesDetector(), "both").encode(photos)

    assert encoded.owners.tolist() == [0, 0, 0, 1, 1, 1, 2, 2, 2]
    assert encoded.of(1).shape == (3, 3)


def test_index_names_the_detector_it_was_built_with(tmp_path: Path) -> None:
    """The crops' detector is saved with the index; without one, none is named."""
    layout = DataLayout(tmp_path)
    save_photo(layout.card_photo(1, 1), RED)
    cards = [make_card(1)]

    cropped = build_index(
        cards, layout, PhotoEncoder(ColorEmbedder(), HalvesDetector(), "both")
    )
    whole = build_index(
        cards, layout, PhotoEncoder(ColorEmbedder(), HalvesDetector(), "full")
    )
    cropped.save(tmp_path / "index")

    assert CatalogIndex.load(tmp_path / "index").detector == "fake/halves"
    assert whole.detector == NO_DETECTOR


def test_an_index_saved_before_the_detector_was_named_loads(tmp_path: Path) -> None:
    """An older index has no detector to compare: None, not a refusal."""
    index_of([0], unit([1, 0]), [0.0]).save(tmp_path)
    meta = tmp_path / "index.json"
    saved = json.loads(meta.read_text(encoding="utf-8"))
    del saved["detector"]
    meta.write_text(json.dumps(saved), encoding="utf-8")

    assert CatalogIndex.load(tmp_path).detector is None


def test_an_index_of_another_base_is_refused(tmp_path: Path) -> None:
    """An index left over from an older split would search the wrong cards."""
    index_of([0, 1], unit([1, 0], [0, 1]), [0.1, 0.3]).save(tmp_path)

    assert CatalogIndex.load(tmp_path, base=[20, 10]).nm_ids == (10, 20)
    with pytest.raises(ValueError, match="1 cards missing, 1 not in it"):
        CatalogIndex.load(tmp_path, base=[10, 30])
