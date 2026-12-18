"""Tests for the dataset collector, against a fake CDN."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from asdama_test import wildberries as wb
from asdama_test.collect import collect
from asdama_test.dataset import Card, DataLayout, Review, read_jsonl

BASE = "https://basket-01.wbbasket.ru/vol1/part100/100"
GEO_BASE = "https://mns-basket-cdn-01.geobasket.net/vol1/part200/200"
CARD_JSON = {
    "imt_id": 9,
    "imt_name": "фигурка",
    "selling": {"brand_name": "ASDAMA 3D"},
    "media": {"photo_count": 2},
}
REVIEWS = {
    "feedbacks": [
        {
            "id": "r1",
            "nmId": 100,
            "createdDate": "2026-12-01T00:00:00Z",
            "photos": [{"key": "3/p1"}],
        },
        {"id": "r2", "nmId": 200, "createdDate": "2026-12-02T00:00:00Z"},
        {
            "id": "r3",
            "nmId": 300,
            "createdDate": "2026-12-03T00:00:00Z",
            "photos": [{"key": "3/p3"}],
        },
    ]
}


class FakeCdn:
    """Serve plain cards, one card behind a redirect, and their review list."""

    def __init__(self) -> None:
        self.requests: list[str] = []
        self.failures_left = {wb.card_photo_url(BASE, 2): 1}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requests.append(url)
        if self.failures_left.get(url):
            self.failures_left[url] -= 1
            return httpx.Response(503)
        if url.startswith(GEO_BASE):
            return httpx.Response(
                307, headers={"location": url.replace(GEO_BASE, BASE[:-3] + "200")}
            )
        if url.endswith("card.json"):
            nm_id = int(url.split("/")[-4])
            return httpx.Response(200, json={**CARD_JSON, "nm_id": nm_id})
        if url == wb.reviews_url(9):
            return httpx.Response(200, json=REVIEWS)
        if url.endswith(".webp"):
            return httpx.Response(200, content=b"webp")
        return httpx.Response(404)


@pytest.fixture
def layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DataLayout:
    """A data folder holding a two-card listing, with retries that do not wait."""
    real_sleep = asyncio.sleep
    monkeypatch.setattr(asyncio, "sleep", lambda _seconds: real_sleep(0))
    layout = DataLayout(tmp_path)
    layout.listing.parent.mkdir(parents=True)
    layout.listing.write_text(
        json.dumps(
            [{"nm_id": 100, "image_base": BASE}, {"nm_id": 200, "image_base": GEO_BASE}]
        )
    )
    return layout


def test_collect_downloads_cards_photos_and_reviews(layout: DataLayout) -> None:
    """Redirects are followed, a 503 is retried, and every record is written."""
    stats = asyncio.run(collect(layout, transport=httpx.MockTransport(FakeCdn())))

    assert (stats.cards, stats.card_photos, stats.reviews, stats.review_photos) == (
        2,
        6,
        3,
        2,
    )
    assert stats.failed_downloads == 0
    assert [c.nm_id for c in read_jsonl(layout.cards, Card)] == [100, 200]
    reviews = read_jsonl(layout.reviews, Review)
    assert [r.review_id for r in reviews] == ["r1", "r2", "r3"]
    assert layout.review_photo("r1", 0).read_bytes() == b"webp"


def test_collect_fetches_reviewed_cards_missing_from_the_listing(
    layout: DataLayout,
) -> None:
    """A reviewed variant outside the listing is found on the geo CDN, kept apart."""
    stats = asyncio.run(collect(layout, transport=httpx.MockTransport(FakeCdn())))

    unlisted = read_jsonl(layout.unlisted_cards, Card)
    assert stats.unlisted_cards == 1
    assert [(c.nm_id, c.image_base) for c in unlisted] == [(300, wb.image_base(300))]
    assert layout.card_photo(300, 2).read_bytes() == b"webp"


def test_collect_skips_what_is_already_on_disk(layout: DataLayout) -> None:
    """A second run downloads nothing: every file is cached."""
    asyncio.run(collect(layout, transport=httpx.MockTransport(FakeCdn())))
    cdn = FakeCdn()

    asyncio.run(collect(layout, transport=httpx.MockTransport(cdn)))

    assert cdn.requests == []


def test_collect_counts_files_that_never_arrive(layout: DataLayout) -> None:
    """A photo that keeps failing is reported, not fatal, and leaves no partial file."""
    cdn = FakeCdn()
    cdn.failures_left[wb.card_photo_url(BASE, 2)] = 99

    stats = asyncio.run(collect(layout, transport=httpx.MockTransport(cdn)))

    assert stats.failed_downloads == 1
    assert stats.card_photos == 5
    assert not list(layout.wildberries.rglob("*.part"))
