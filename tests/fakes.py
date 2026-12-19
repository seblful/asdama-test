"""Small stand-ins for the vision models and the dataset, shared by the tests."""

import colorsys
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from string import ascii_lowercase

import numpy as np
from PIL import Image

from asdama_test.dataset import Card, DataLayout, Review, write_jsonl
from asdama_test.images import Box
from asdama_test.labels import PhotoLabel
from asdama_test.ozon import OzonLayout, OzonProduct
from asdama_test.search import CheckFailedError


class ColorEmbedder:
    """Embed an image as its mean colour: photos of one toy share a colour."""

    model_name = "fake/color"

    def embed(self, images: Sequence[Image.Image]) -> np.ndarray:
        """Return the unit-length mean RGB of each image."""
        rows = np.array(
            [np.asarray(i, dtype=np.float32).mean(axis=(0, 1)) for i in images]
        )
        rows += 1e-6  # a black image would otherwise divide by zero
        return (rows / np.linalg.norm(rows, axis=1, keepdims=True)).reshape(-1, 3)


class ChoosyChecker:
    """Check cards by a rule: the chance of each card is looked up by its article.

    Args:
        chances: The chance answered for each article; any other card gets `rest`.
        rest: The chance of a card not in `chances`.
        fails: Raise `CheckFailedError` instead of answering.
    """

    fingerprint = "fake/choosy"

    def __init__(
        self, chances: dict[int, float], rest: float = 0.05, *, fails: bool = False
    ) -> None:
        self.chances = chances
        self.rest = rest
        self.fails = fails
        self.asked: list[tuple[int, ...]] = []

    def check(
        self, photo: Image.Image, nm_ids: Sequence[int], boxes: Sequence[Box] = ()
    ) -> tuple[float, ...]:
        """Return the looked-up chance of each card, or fail if told to."""
        self.asked.append(tuple(nm_ids))
        if self.fails:
            raise CheckFailedError("the checker is down")
        return tuple(self.chances.get(nm_id, self.rest) for nm_id in nm_ids)


class FirstCardChecker:
    """Say the first card asked about is surely the product, and the rest are not."""

    fingerprint = "fake/first"

    def __init__(self) -> None:
        self.asked: list[tuple[int, ...]] = []

    def check(
        self, photo: Image.Image, nm_ids: Sequence[int], boxes: Sequence[Box] = ()
    ) -> tuple[float, ...]:
        """Return a high chance for the first card and a low one for the others."""
        self.asked.append(tuple(nm_ids))
        return (0.95, *(0.05 for _ in nm_ids[1:]))


class HalvesDetector:
    """Detect two toys: the left and the right half of the photo."""

    name = "fake/halves"

    def boxes(self, image: Image.Image) -> list[Box]:
        """Return both halves."""
        w, h = image.size
        return [(0, 0, w // 2, h), (w // 2, 0, w, h)]


def save_photo(path: Path, color: tuple[int, int, int]) -> Path:
    """Write a small one-colour photo."""
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (40, 60), color).save(path, format="WEBP")
    return path


def make_card(
    nm_id: int, imt_id: int = 1, title: str = "", photo_count: int = 1
) -> Card:
    """Build a card with plausible defaults."""
    return Card(
        nm_id=nm_id,
        imt_id=imt_id,
        title=title or f"toy {nm_id}",
        brand="ASDAMA 3D",
        subject="Фигурки и статуэтки",
        vendor_code=f"V-{nm_id}",
        color="белый",
        photo_count=photo_count,
        image_base=f"https://basket-01.wbbasket.ru/vol0/part0/{nm_id}",
    )


def make_review(review_id: str, nm_id: int, imt_id: int = 1, photos: int = 1) -> Review:
    """Build a review with `photos` photo keys."""
    return Review(
        review_id=review_id,
        imt_id=imt_id,
        nm_id=nm_id,
        rating=5,
        text="",
        pros="",
        cons="",
        created=datetime(2026, 12, 1, tzinfo=UTC),
        photo_keys=tuple(f"1/{review_id}-{i}" for i in range(photos)),
    )


def palette(n: int) -> list[tuple[int, int, int]]:
    """Return `n` colours of evenly spaced hues."""
    colors = []
    for i in range(n):
        r, g, b = colorsys.hsv_to_rgb(i / n, 1, 1)
        colors.append((int(255 * r), int(255 * g), int(255 * b)))
    return colors


def write_dataset(
    root: Path,
    cards: Sequence[Card],
    reviews: Sequence[Review],
    colors: dict[int, tuple[int, int, int]],
) -> DataLayout:
    """Write cards, reviews and one-colour photos (a card and its reviews share one)."""
    layout = DataLayout(root)
    for card in cards:
        for i in range(1, card.photo_count + 1):
            save_photo(layout.card_photo(card.nm_id, i), colors[card.nm_id])
    for review in reviews:
        for i in range(len(review.photo_keys)):
            save_photo(layout.review_photo(review.review_id, i), colors[review.nm_id])
    write_jsonl(layout.cards, cards)
    write_jsonl(layout.reviews, reviews)
    layout.listing.write_text(
        json.dumps([{"nm_id": c.nm_id, "image_base": c.image_base} for c in cards]),
        "utf-8",
    )
    return layout


def write_ozon(data: Path, toys: int) -> OzonLayout:
    """Write Ozon toys, each with a gallery photo and one labelled buyer photo."""
    layout = OzonLayout(data)
    skus = range(1, toys + 1)
    write_jsonl(
        layout.products,
        [
            OzonProduct(
                sku=sku,
                # A letter, not just the number, tells the toys apart: numbers name
                # editions of one toy.
                title=f"Игрушка {sku} серии {ascii_lowercase[sku % 26]}",
                category=("Игрушки",),
                images=("https://ir.ozone.ru/s3/multimedia-1-a/1.jpg",),
                listed=True,
            )
            for sku in skus
        ],
    )
    labels = []
    for sku, color in zip(skus, palette(toys), strict=True):
        save_photo(layout.product_photo(sku, 1), color)
        # Textured, so no two buyer photos share a fingerprint as flat colours do.
        photo = layout.review_photo(f"o{sku}", 0)
        photo.parent.mkdir(parents=True, exist_ok=True)
        noise = np.random.default_rng(sku).integers(0, 255, (40, 60, 3), np.uint8)
        Image.fromarray(noise).save(photo, format="WEBP")
        labels.append(
            PhotoLabel(
                photo=photo.relative_to(data).as_posix(),
                product=sku,
                verdict="same",
                packaged=False,
                agreed=True,
            )
        )
    write_jsonl(layout.labels, labels)
    return layout
