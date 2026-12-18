"""Download the raw dataset from Wildberries' static CDN.

Every file is cached on disk and skipped when present, so an interrupted run resumes
where it stopped. Delete `photos` and `downloads` in data/wildberries to refresh it.
"""

import asyncio
import json
from collections.abc import Awaitable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import httpx

from asdama_test import wildberries as wb
from asdama_test.dataset import (
    Card,
    DataLayout,
    Review,
    load_listing,
    write_jsonl,
)
from asdama_test.logging import get_logger

log = get_logger(__name__)

_ATTEMPTS: Final = 3
_USER_AGENT: Final = "asdama-test/0.1"


@dataclass(frozen=True)
class CollectStats:
    """What a collection run ended up with on disk."""

    cards: int
    unlisted_cards: int
    card_photos: int
    reviews: int
    review_photos: int
    failed_downloads: int


class Downloader:
    """A polite HTTP client: bounded concurrency, retries, and an on-disk cache."""

    def __init__(self, client: httpx.AsyncClient, concurrency: int) -> None:
        self._client = client
        self._slots = asyncio.Semaphore(concurrency)
        self.failed = 0

    async def get(self, url: str) -> bytes | None:
        """Return the body of `url`, or None when it is missing or keeps failing."""
        async with self._slots:
            for attempt in range(_ATTEMPTS):
                try:
                    response = await self._client.get(url)
                except httpx.TransportError:
                    pass
                else:
                    if response.status_code == httpx.codes.NOT_FOUND:
                        return None
                    if response.is_success:
                        return response.content
                    if not _is_transient(response.status_code):
                        break
                await asyncio.sleep(2**attempt)
        self.failed += 1
        log.warning("download failed", url=url)
        return None

    async def json(self, url: str, cache: Path) -> Any | None:
        """Return the JSON at `url`, read from `cache` when it was fetched before."""
        if cache.exists():
            return json.loads(cache.read_bytes())
        body = await self.get(url)
        if body is None:
            return None
        _write_atomically(cache, body)
        return json.loads(body)

    async def file(self, url: str, path: Path) -> bool:
        """Download `url` to `path` unless it is there; return whether it is now."""
        if path.exists():
            return True
        body = await self.get(url)
        if body is None:
            return False
        _write_atomically(path, body)
        return True


def http_client(
    transport: httpx.AsyncBaseTransport | None = None,
) -> httpx.AsyncClient:
    """Return the HTTP client every collector uses.

    Args:
        transport: A transport to use instead of the network, for tests.
    """
    # Some listed image folders sit on a geo CDN that redirects to the main one.
    return httpx.AsyncClient(
        headers={"User-Agent": _USER_AGENT},
        timeout=30,
        follow_redirects=True,
        transport=transport,
    )


def _is_transient(status: int) -> bool:
    """Tell whether a failed status is worth retrying."""
    return status == httpx.codes.TOO_MANY_REQUESTS or status >= 500


def _write_atomically(path: Path, body: bytes) -> None:
    """Write through a temporary file, so an interrupted run leaves no partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    partial.write_bytes(body)
    partial.replace(path)


async def _gather[T](tasks: Iterable[Awaitable[T]]) -> list[T]:
    """Await tasks concurrently; the downloader's semaphore bounds the real load."""
    return list(await asyncio.gather(*tasks))


async def _fetch_card(
    dl: Downloader, layout: DataLayout, nm_id: int, image_base: str
) -> Card | None:
    """Fetch and parse one card's metadata."""
    data = await dl.json(wb.card_json_url(image_base), layout.card_json(nm_id))
    return None if data is None else Card.from_card_json(data, image_base)


async def _fetch_reviews(
    dl: Downloader, layout: DataLayout, imt_id: int
) -> list[Review]:
    """Fetch and parse the review list of one product group."""
    data = await dl.json(wb.reviews_url(imt_id), layout.reviews_json(imt_id))
    feedbacks = (data or {}).get("feedbacks") or []
    return [Review.from_feedback(feedback, imt_id) for feedback in feedbacks]


async def _fetch_cards(
    dl: Downloader, layout: DataLayout, folders: list[tuple[int, str]]
) -> list[Card]:
    """Fetch the cards at these CDN folders, sorted by article; missing ones drop."""
    fetched = await _gather(
        _fetch_card(dl, layout, nm_id, base) for nm_id, base in folders
    )
    return sorted((card for card in fetched if card), key=lambda c: c.nm_id)


async def collect(
    layout: DataLayout,
    *,
    concurrency: int = 8,
    transport: httpx.AsyncBaseTransport | None = None,
) -> CollectStats:
    """Download cards, gallery photos, reviews and review photos of the listing.

    Reviews also cover variants that have left the listing. Their cards are fetched
    too, into a file of their own: their buyer photos are never queried, which makes
    them clean material for training without touching the test.

    Args:
        layout: Where the listing is read from and everything is written to.
        concurrency: Most requests in flight at once.
        transport: An httpx transport to use instead of the network, for tests.
    """
    listing = load_listing(layout.listing)
    async with http_client(transport) as client:
        dl = Downloader(client, concurrency)

        cards = await _fetch_cards(
            dl, layout, [(item.nm_id, item.image_base) for item in listing]
        )
        log.info("cards fetched", cards=len(cards), listed=len(listing))

        groups = sorted({card.imt_id for card in cards})
        per_group = await _gather(
            _fetch_reviews(dl, layout, imt_id) for imt_id in groups
        )
        reviews = [review for group in per_group for review in group]
        log.info("reviews fetched", reviews=len(reviews), groups=len(groups))

        listed = {card.nm_id for card in cards}
        missing = sorted({review.nm_id for review in reviews} - listed)
        unlisted = await _fetch_cards(
            dl, layout, [(nm_id, wb.image_base(nm_id)) for nm_id in missing]
        )
        log.info("unlisted cards fetched", cards=len(unlisted), reviewed=len(missing))

        card_photos = await _gather(
            dl.file(
                wb.card_photo_url(card.image_base, i), layout.card_photo(card.nm_id, i)
            )
            for card in [*cards, *unlisted]
            for i in range(1, card.photo_count + 1)
        )
        log.info("card photos downloaded", photos=sum(card_photos))

        review_photos = await _gather(
            dl.file(wb.review_photo_url(key), layout.review_photo(review.review_id, i))
            for review in reviews
            for i, key in enumerate(review.photo_keys)
        )
        log.info("review photos downloaded", photos=sum(review_photos))

    write_jsonl(layout.cards, cards)
    write_jsonl(layout.unlisted_cards, unlisted)
    write_jsonl(layout.reviews, reviews)
    return CollectStats(
        cards=len(cards),
        unlisted_cards=len(unlisted),
        card_photos=sum(card_photos),
        reviews=len(reviews),
        review_photos=sum(review_photos),
        failed_downloads=dl.failed,
    )
