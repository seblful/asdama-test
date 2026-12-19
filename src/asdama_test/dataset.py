"""The raw dataset, catalog cards and buyer reviews, and where it lives on disk."""

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, ConfigDict

from asdama_test.wildberries import product_url


class Record(BaseModel):
    """A frozen record that rejects fields it does not know."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class ListingItem(Record):
    """A card as exported from the catalog page in the browser."""

    nm_id: int
    image_base: str
    listing_title: str = ""


class Card(Record):
    """One Wildberries product card, identified by its article number (`nm_id`)."""

    nm_id: int
    imt_id: int
    title: str
    brand: str
    subject: str
    vendor_code: str
    color: str
    photo_count: int
    image_base: str

    @property
    def url(self) -> str:
        """Return the public product page."""
        return product_url(self.nm_id)

    @classmethod
    def from_card_json(cls, data: dict[str, Any], image_base: str) -> Self:
        """Build a card from Wildberries' `card.json`.

        Args:
            data: The parsed `card.json`.
            image_base: The card's CDN folder, which `card.json` does not repeat.
        """
        return cls(
            nm_id=data["nm_id"],
            imt_id=data["imt_id"],
            title=data["imt_name"],
            brand=data.get("selling", {}).get("brand_name", ""),
            subject=data.get("subj_name", ""),
            vendor_code=data.get("vendor_code", ""),
            color=data.get("nm_colors_names", ""),
            photo_count=data.get("media", {}).get("photo_count", 0),
            image_base=image_base,
        )


class Review(Record):
    """A buyer review; `nm_id` is the exact variant the buyer received."""

    review_id: str
    imt_id: int
    nm_id: int
    rating: int
    text: str
    pros: str
    cons: str
    created: datetime
    photo_keys: tuple[str, ...] = ()

    @classmethod
    def from_feedback(cls, data: dict[str, Any], imt_id: int) -> Self:
        """Build a review from one entry of the group's review list.

        Args:
            data: One item of the review list's `feedbacks`.
            imt_id: The product group the list belongs to.
        """
        return cls(
            review_id=data["id"],
            imt_id=imt_id,
            nm_id=data["nmId"],
            rating=data.get("productValuation", 0),
            text=data.get("text", ""),
            pros=data.get("pros", ""),
            cons=data.get("cons", ""),
            created=data["createdDate"],
            photo_keys=tuple(photo["key"] for photo in data.get("photos") or ()),
        )


@dataclass(frozen=True)
class DataLayout:
    """Paths of everything under the data directory.

    Each marketplace has a folder of what was collected and labelled, which cannot
    be rebuilt without loss; `splits` says which photos train, tune and test.
    Everything else is rebuilt by a command, and `cache` can be deleted at any time.
    Every path stored in a file is relative to the data folder. None of it is
    committed.
    """

    root: Path

    @property
    def wildberries(self) -> Path:
        """Return the Wildberries folder: the test set, never used for training."""
        return self.root / "wildberries"

    @property
    def listing(self) -> Path:
        """Return the catalog listing exported from the browser."""
        return self.wildberries / "export.json"

    @property
    def cards(self) -> Path:
        """Return the card metadata, one JSON object per line."""
        return self.wildberries / "cards.jsonl"

    @property
    def unlisted_cards(self) -> Path:
        """Return the cards of reviewed variants that the listing no longer shows."""
        return self.wildberries / "unlisted_cards.jsonl"

    @property
    def reviews(self) -> Path:
        """Return the reviews, one JSON object per line."""
        return self.wildberries / "reviews.jsonl"

    @property
    def labels(self) -> Path:
        """Return the checked labels of the review photos."""
        return self.wildberries / "labels.jsonl"

    @property
    def same_products(self) -> Path:
        """Return the groups of cards that sell one product, checked by hand."""
        return self.wildberries / "same_products.json"

    @property
    def splits(self) -> Path:
        """Return the folder of the splits, made by commands, never edited by hand."""
        return self.root / "splits"

    @property
    def split(self) -> Path:
        """Return the held-out evaluation: the test base and its query photos."""
        return self.splits / "evaluation.json"

    @property
    def photos(self) -> Path:
        """Return the folder of downloaded card and review photos."""
        return self.wildberries / "photos"

    @property
    def downloads(self) -> Path:
        """Return the folder of JSON as Wildberries sent it."""
        return self.wildberries / "downloads"

    @property
    def ozon(self) -> Path:
        """Return the Ozon folder: training data only."""
        return self.root / "ozon"

    @property
    def index_dir(self) -> Path:
        """Return the folder of the built search index."""
        return self.root / "index"

    @property
    def models(self) -> Path:
        """Return the folder of trained weights."""
        return self.root / "models"

    @property
    def results(self) -> Path:
        """Return the folder of evaluation reports."""
        return self.root / "results"

    @property
    def cache(self) -> Path:
        """Return the folder of files that are slow to remake but safe to delete."""
        return self.root / "cache"

    @property
    def gemini_checks(self) -> Path:
        """Return the Gemini answers that evaluate saves and the app replays."""
        return self.cache / "gemini-checks.jsonl"

    def card_json(self, nm_id: int) -> Path:
        """Return the cached `card.json` of a card."""
        return self.downloads / "cards" / f"{nm_id}.json"

    def card_photo(self, nm_id: int, index: int) -> Path:
        """Return a card's gallery photo; `index` starts at 1."""
        return self.photos / "cards" / str(nm_id) / f"{index}.webp"

    def reviews_json(self, imt_id: int) -> Path:
        """Return the cached review list of a product group."""
        return self.downloads / "reviews" / f"{imt_id}.json"

    def review_photo(self, review_id: str, index: int) -> Path:
        """Return a review's photo; `index` starts at 0, as in the review list."""
        return self.photos / "reviews" / review_id / f"{index}.webp"

    def card_photos(self, card: Card) -> list[Path]:
        """Return the gallery photos of a card that are on disk."""
        paths = (self.card_photo(card.nm_id, i) for i in range(1, card.photo_count + 1))
        return [path for path in paths if path.exists()]

    def review_photos(self, review: Review) -> list[Path]:
        """Return the photos of a review that are on disk."""
        paths = (
            self.review_photo(review.review_id, i)
            for i in range(len(review.photo_keys))
        )
        return [path for path in paths if path.exists()]


def load_listing(path: Path) -> list[ListingItem]:
    """Read the browser export, dropping repeated article numbers."""
    items = [
        ListingItem.model_validate(raw) for raw in json.loads(path.read_text("utf-8"))
    ]
    return list({item.nm_id: item for item in items}.values())


def read_jsonl[T: BaseModel](path: Path, model: type[T]) -> list[T]:
    """Read records written by `write_jsonl`."""
    with path.open(encoding="utf-8") as lines:
        return [model.model_validate_json(line) for line in lines if line.strip()]


def write_jsonl(path: Path, records: Iterable[BaseModel]) -> None:
    """Write records one JSON object per line, readable as UTF-8 text in diffs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as out:
        for record in records:
            out.write(
                json.dumps(record.model_dump(mode="json"), ensure_ascii=False) + "\n"
            )
