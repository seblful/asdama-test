"""ASDAMA's toys on Ozon, a second marketplace, as material for training.

Ozon's buyer photos never meet the Wildberries test, so a model tuned on them is still
judged fairly. The shop sells the same toys there, so the photos show the catalog's own
toys in buyers' hands, as new queries would.

Ozon's pages sit behind antibot protection and are exported in the browser
(`scripts/export_ozon.js`); the photos come from Ozon's public image CDN.
"""

import asyncio
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final, Literal

import httpx

from asdama_test.collect import Downloader, http_client
from asdama_test.dataset import Record, read_jsonl, write_jsonl
from asdama_test.logging import get_logger
from asdama_test.preview import contact_sheet

log = get_logger(__name__)

TOYS: Final = "Игрушки и игры"
# A labeler compares the buyer photo with the product's first gallery photos; later
# ones are mostly size charts and banners.
_CARD_PHOTOS: Final = 3

PhotoVerdict = Literal["same", "different", "unusable"]
# Ozon resizes on its CDN: a 1000 px WebP matches the Wildberries photos and weighs a
# tenth of a full-size review photo.
_BUCKET: Final = re.compile(r"(/s3/[^/]+/)")


def resized(url: str) -> str:
    """Return the URL of an Ozon image scaled to at most 1000 px, as WebP."""
    return _BUCKET.sub(r"\1wc1000/", url, count=1)


class OzonProduct(Record):
    """An Ozon product, identified by its SKU; `category` is its breadcrumb trail."""

    sku: int
    title: str
    category: tuple[str, ...]
    images: tuple[str, ...]
    listed: bool

    @property
    def url(self) -> str:
        """Return the public product page."""
        return f"https://ozon.by/product/{self.sku}/"


class OzonReview(Record):
    """A buyer review; `sku` is the exact variant the buyer received."""

    uuid: str
    sku: int
    score: int
    published: datetime
    comment: str
    positive: str
    negative: str
    photos: tuple[str, ...]


@dataclass(frozen=True)
class OzonLayout:
    """Paths of the Ozon data, a folder of its own beside the Wildberries data.

    The records are small and committed; the browser export and the photos are
    gitignored.
    """

    root: Path

    @property
    def export(self) -> Path:
        """Return the browser export of `scripts/export_ozon.js`."""
        return self.root / "export.json"

    @property
    def products(self) -> Path:
        """Return the toys, one JSON object per line."""
        return self.root / "products.jsonl"

    @property
    def reviews(self) -> Path:
        """Return the reviews with photos, one JSON object per line."""
        return self.root / "reviews.jsonl"

    @property
    def labels(self) -> Path:
        """Return the checked labels of the review photos."""
        return self.root / "labels.jsonl"

    @property
    def media(self) -> Path:
        """Return the folder of downloaded photos."""
        return self.root / "media"

    @property
    def sheets(self) -> Path:
        """Return the folder of contact sheets for labeling."""
        return self.root / "sheets"

    def product_photo(self, sku: int, index: int) -> Path:
        """Return a product's gallery photo; `index` starts at 1."""
        return self.media / "products" / str(sku) / f"{index}.webp"

    def review_photo(self, uuid: str, index: int) -> Path:
        """Return a review's photo; `index` starts at 0."""
        return self.media / "review_photos" / uuid / f"{index}.webp"

    def product_photos(self, product: OzonProduct) -> list[Path]:
        """Return the gallery photos of a product that are on disk."""
        paths = (
            self.product_photo(product.sku, i)
            for i in range(1, len(product.images) + 1)
        )
        return [path for path in paths if path.exists()]

    def review_photos(self, review: OzonReview) -> list[Path]:
        """Return the photos of a review that are on disk."""
        paths = (self.review_photo(review.uuid, i) for i in range(len(review.photos)))
        return [path for path in paths if path.exists()]


def read_export(path: Path) -> tuple[list[OzonProduct], list[OzonReview]]:
    """Read the browser export, keeping the toys and the reviews with photos of them."""
    data = json.loads(path.read_text(encoding="utf-8"))
    products = sorted(
        (
            OzonProduct.model_validate(item)
            for item in data["products"]
            if TOYS in item["category"]
        ),
        key=lambda product: product.sku,
    )
    toys = {product.sku for product in products}
    reviews = sorted(
        (
            OzonReview(
                uuid=item["uuid"],
                sku=item["sku"],
                score=item["score"],
                published=item["published_at"],
                comment=item["comment"],
                positive=item["positive"],
                negative=item["negative"],
                photos=item["photos"],
            )
            for item in data["reviews"]
            if item["photos"] and item["sku"] in toys
        ),
        key=lambda review: (review.sku, review.uuid),
    )
    return products, reviews


@dataclass(frozen=True)
class OzonStats:
    """What an Ozon collection run ended up with on disk."""

    products: int
    product_photos: int
    reviews: int
    review_photos: int
    failed_downloads: int


async def collect_ozon(
    layout: OzonLayout,
    *,
    concurrency: int = 8,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OzonStats:
    """Download the photos of the exported toys and of their reviews.

    Args:
        layout: Where the export is read from and everything is written to.
        concurrency: Most requests in flight at once.
        transport: An httpx transport to use instead of the network, for tests.
    """
    products, reviews = read_export(layout.export)
    async with http_client(transport) as client:
        dl = Downloader(client, concurrency)
        product_photos = await asyncio.gather(
            *(
                dl.file(resized(url), layout.product_photo(product.sku, i))
                for product in products
                for i, url in enumerate(product.images, 1)
            )
        )
        log.info("product photos downloaded", photos=sum(product_photos))
        review_photos = await asyncio.gather(
            *(
                dl.file(resized(url), layout.review_photo(review.uuid, i))
                for review in reviews
                for i, url in enumerate(review.photos)
            )
        )
        log.info("review photos downloaded", photos=sum(review_photos))
    write_jsonl(layout.products, products)
    write_jsonl(layout.reviews, reviews)
    return OzonStats(
        products=len(products),
        product_photos=sum(product_photos),
        reviews=len(reviews),
        review_photos=sum(review_photos),
        failed_downloads=dl.failed,
    )


class LabelTile(Record):
    """One buyer photo on a contact sheet, next to the photos of its product.

    Args:
        tile: The number printed over the row.
        sheet: The contact sheet's file name.
        photo: The buyer photo, relative to the Ozon folder.
        sku: The product the buyer received.
        title: The product's title, which the sheet does not print.
    """

    tile: int
    sheet: str
    photo: str
    sku: int
    title: str


class PhotoLabel(Record):
    """What a buyer photo shows, checked against the product the buyer received.

    Args:
        photo: The buyer photo, relative to the Ozon folder.
        sku: The product the buyer received.
        verdict: `same` is that product's toy; `different` is another toy or
            another colour of it; `unusable` has no toy to recognise (a closed box,
            a blur, an unrelated object).
        packaged: The toy is in a bag or a box.
        agreed: Two independent labelers agreed; otherwise a third look decided.
    """

    photo: str
    sku: int
    verdict: PhotoVerdict
    packaged: bool
    agreed: bool


def label_sheets(layout: OzonLayout, *, rows: int = 5) -> list[LabelTile]:
    """Lay every buyer photo next to its product's photos on numbered sheets.

    Args:
        layout: Where the records and photos are, and where the sheets go.
        rows: Buyer photos per sheet; more would shrink below what a labeler sees.
    """
    products = {p.sku: p for p in read_jsonl(layout.products, OzonProduct)}
    pairs = [
        (photo, products[review.sku])
        for review in read_jsonl(layout.reviews, OzonReview)
        for photo in layout.review_photos(review)
        if review.sku in products and layout.product_photos(products[review.sku])
    ]
    tiles: list[LabelTile] = []
    for start in range(0, len(pairs), rows):
        sheet = f"{start // rows + 1:03d}.jpg"
        chunk = pairs[start : start + rows]
        contact_sheet(
            [
                (f"#{tile}", _tile_photos(layout, photo, product))
                for tile, (photo, product) in enumerate(chunk, start + 1)
            ],
            layout.sheets / sheet,
        )
        tiles.extend(
            LabelTile(
                tile=tile,
                sheet=sheet,
                photo=photo.relative_to(layout.root).as_posix(),
                sku=product.sku,
                title=product.title,
            )
            for tile, (photo, product) in enumerate(chunk, start + 1)
        )
    write_jsonl(layout.sheets / "tiles.jsonl", tiles)
    return tiles


def _tile_photos(
    layout: OzonLayout, photo: Path, product: OzonProduct
) -> Sequence[tuple[Path, str]]:
    """Return the buyer photo and the product's first gallery photos, captioned."""
    cards = layout.product_photos(product)[:_CARD_PHOTOS]
    return [(photo, "buyer"), *((card, f"card {i}") for i, card in enumerate(cards, 1))]
