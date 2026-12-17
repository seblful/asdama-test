"""Tests for reading the Ozon export and collecting its photos."""

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from asdama_test.ozon import OzonLayout, collect_ozon, read_export, resized

TOY = ["Детские товары", "Игрушки и игры", "Фигурки и аксессуары"]
SHIRT = ["Одежда", "Футболки"]


def product(sku: int, category: list[str], images: int = 2) -> dict[str, object]:
    """Build an exported product."""
    return {
        "sku": sku,
        "title": f"toy {sku}",
        "category": category,
        "images": [
            f"https://ir.ozone.ru/s3/multimedia-1-a/{sku}{i}.jpg" for i in range(images)
        ],
        "listed": True,
    }


def review(uuid: str, sku: int, photos: int = 1) -> dict[str, object]:
    """Build an exported review."""
    return {
        "uuid": uuid,
        "sku": sku,
        "score": 5,
        "published_at": 1789895843,
        "comment": "",
        "positive": "",
        "negative": "",
        "photos": [
            f"https://ir.ozone.ru/s3/rp-photo-1/{uuid}-{i}.jpeg" for i in range(photos)
        ],
    }


@pytest.fixture
def layout(tmp_path: Path) -> OzonLayout:
    """An Ozon folder holding an export of two toys, a shirt and their reviews."""
    layout = OzonLayout(tmp_path)
    export = {
        "products": [product(2, TOY), product(1, TOY, images=1), product(3, SHIRT)],
        "reviews": [
            review("a", 1),
            review("b", 2, photos=2),
            review("c", 2, photos=0),
            review("d", 3),
        ],
    }
    layout.export.write_text(json.dumps(export), encoding="utf-8")
    return layout


def test_resized_asks_the_cdn_for_a_1000_px_copy() -> None:
    """The size goes right after the bucket, for gallery and review photos alike."""
    assert resized("https://ir.ozone.ru/s3/multimedia-1-z/10246022243.jpg") == (
        "https://ir.ozone.ru/s3/multimedia-1-z/wc1000/10246022243.jpg"
    )
    assert resized("https://ir.ozone.ru/s3/rp-photo-14/x.jpeg") == (
        "https://ir.ozone.ru/s3/rp-photo-14/wc1000/x.jpeg"
    )


def test_export_keeps_toys_and_their_reviews_with_photos(layout: OzonLayout) -> None:
    """Clothes, reviews without photos and reviews of clothes are dropped."""
    products, reviews = read_export(layout.export)

    assert [p.sku for p in products] == [1, 2]
    assert [r.uuid for r in reviews] == ["a", "b"]
    assert reviews[0].published == datetime.fromtimestamp(1789895843, UTC)


def test_collect_downloads_every_photo_once(layout: OzonLayout) -> None:
    """Resized photos land under the SKU or review; a second run fetches nothing."""
    requested: list[str] = []

    def cdn(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(200, content=b"webp")

    stats = asyncio.run(collect_ozon(layout, transport=httpx.MockTransport(cdn)))
    first_run = len(requested)
    asyncio.run(collect_ozon(layout, transport=httpx.MockTransport(cdn)))

    assert (stats.products, stats.product_photos) == (2, 3)
    assert (stats.reviews, stats.review_photos) == (2, 3)
    assert all("/wc1000/" in url for url in requested)
    assert layout.review_photo("b", 1).read_bytes() == b"webp"
    assert layout.products.exists()
    assert layout.reviews.exists()
    assert len(requested) == first_run
