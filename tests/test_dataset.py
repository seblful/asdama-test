"""Tests for the dataset records and their storage."""

import json
from pathlib import Path

from asdama_test.dataset import (
    Card,
    DataLayout,
    Review,
    load_listing,
    read_jsonl,
    write_jsonl,
)
from asdama_test.ozon import OzonLayout
from tests.fakes import make_card, save_photo

CARD_JSON = {
    "imt_id": 2856853588,
    "nm_id": 1215798991,
    "imt_name": "meccha chameleon игрушка поза согнувшись",
    "subj_name": "Фигурки и статуэтки",
    "vendor_code": "VAD-1737",
    "nm_colors_names": "белый",
    "selling": {"brand_name": "ASDAMA 3D"},
    "media": {"photo_count": 5},
}


def test_card_takes_its_exact_title_from_card_json() -> None:
    """The title is `imt_name` verbatim, never rewritten."""
    card = Card.from_card_json(CARD_JSON, "https://basket-44.wbbasket.ru/x")

    assert card.title == "meccha chameleon игрушка поза согнувшись"
    assert (card.brand, card.photo_count, card.imt_id) == ("ASDAMA 3D", 5, 2856853588)
    assert card.url == "https://www.wildberries.ru/catalog/1215798991/detail.aspx"


def test_review_keeps_the_variant_and_photo_keys() -> None:
    """`nmId` labels the photo with the exact card the buyer received."""
    review = Review.from_feedback(
        {
            "id": "r1",
            "nmId": 1215812452,
            "productValuation": 5,
            "text": "отлично",
            "createdDate": "2026-12-09T17:44:58.887Z",
            "photos": [{"key": "4/abc"}, {"key": "1/def"}],
        },
        imt_id=2856853588,
    )

    assert review.nm_id == 1215812452
    assert review.photo_keys == ("4/abc", "1/def")


def test_review_without_photos_has_no_keys() -> None:
    """A null `photos` field, as Wildberries sends it, means no photos."""
    review = Review.from_feedback(
        {"id": "r2", "nmId": 1, "createdDate": "2026-12-09T17:44:58Z", "photos": None},
        imt_id=1,
    )

    assert review.photo_keys == ()


def test_jsonl_round_trips_cyrillic_text(tmp_path: Path) -> None:
    """Records come back equal, and the file stays readable UTF-8."""
    cards = [make_card(1, title="фигурка"), make_card(2)]
    path = tmp_path / "cards.jsonl"

    write_jsonl(path, cards)

    assert read_jsonl(path, Card) == cards
    assert "фигурка" in path.read_text(encoding="utf-8")


def test_listing_drops_repeated_cards(tmp_path: Path) -> None:
    """A card seen twice while scrolling is listed once."""
    path = tmp_path / "listing.json"
    item = {"nm_id": 1, "image_base": "https://b/1"}
    path.write_text(json.dumps([item, item, {"nm_id": 2, "image_base": "https://b/2"}]))

    assert [item.nm_id for item in load_listing(path)] == [1, 2]


def test_each_marketplace_keeps_its_data_in_its_own_folder(tmp_path: Path) -> None:
    """Each marketplace's data stays in its folder; splits and cache stand apart."""
    layout = DataLayout(tmp_path)
    wildberries = [
        layout.listing,
        layout.cards,
        layout.unlisted_cards,
        layout.reviews,
        layout.labels,
        layout.card_json(1),
        layout.card_photo(1, 1),
        layout.reviews_json(2),
        layout.review_photo("r", 0),
    ]
    ozon = OzonLayout(tmp_path)

    assert all(path.is_relative_to(layout.wildberries) for path in wildberries)
    assert ozon.review_photo("u", 0).is_relative_to(layout.ozon)
    assert ozon.sheets.is_relative_to(layout.cache)
    assert layout.split.is_relative_to(layout.splits)


def test_layout_lists_only_photos_on_disk(tmp_path: Path) -> None:
    """A photo that failed to download is not offered to the index."""
    layout = DataLayout(tmp_path)
    card = make_card(7, photo_count=3)
    save_photo(layout.card_photo(7, 1), (255, 0, 0))
    save_photo(layout.card_photo(7, 3), (255, 0, 0))

    assert layout.card_photos(card) == [
        layout.card_photo(7, 1),
        layout.card_photo(7, 3),
    ]
