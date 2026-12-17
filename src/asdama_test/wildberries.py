"""URLs of the public Wildberries static files that the dataset is built from.

Everything here is served by Wildberries' static CDN, the same files the website itself
loads, so no API key or browser session is needed. The search and catalog APIs are not
used: they sit behind an antibot challenge, which is why the card listing comes from a
browser export (see `scripts/export_listing.js`).
"""

from typing import Final

PRODUCT_PAGE: Final = "https://www.wildberries.ru/catalog/{nm_id}/detail.aspx"
FEEDBACK_HOST: Final = "https://feedback01.wbbasket.ru"
# The geo CDN serves every card's folder, redirecting to the basket that holds it, so a
# card missing from the listing is found without the site's basket table.
GEO_CDN: Final = "https://mns-basket-cdn-02.geobasket.net"

# Copied from the site's productFeedbacksService: review files are sharded by
# imt_id modulo this number. Every resulting volume (0-143) lives on feedback01.
_FEEDBACK_SHARD_MODULO: Final = 14_400_000


def product_url(nm_id: int) -> str:
    """Return the public product page of a card."""
    return PRODUCT_PAGE.format(nm_id=nm_id)


def image_base(nm_id: int) -> str:
    """Return a CDN folder of any card, for cards the listing gives none for."""
    return f"{GEO_CDN}/vol{nm_id // 100_000}/part{nm_id // 1000}/{nm_id}"


def card_json_url(image_base: str) -> str:
    """Return the URL of a card's metadata file.

    Args:
        image_base: The card's CDN folder, e.g.
            `https://basket-44.wbbasket.ru/vol12157/part1215798/1215798991`.
    """
    return f"{image_base}/info/ru/card.json"


def card_photo_url(image_base: str, index: int) -> str:
    """Return the URL of a card's gallery photo; `index` starts at 1."""
    return f"{image_base}/images/big/{index}.webp"


def reviews_url(imt_id: int) -> str:
    """Return the URL of the review list shared by every card of a product group."""
    key = imt_id % _FEEDBACK_SHARD_MODULO
    return (
        f"{FEEDBACK_HOST}/vol{key // 100_000}/part{key // 1000}/{key}"
        f"/reviews/v1/ru/ru/imt/list/date/{imt_id}.json"
    )


def review_photo_url(photo_key: str) -> str:
    """Return the full-size URL of a review photo.

    Args:
        photo_key: The key from the review list, `<shard>/<uuid>`, as in
            `4/32457494-8c60-4b5b-a28a-e8301abc4c51`.
    """
    shard, uuid = photo_key.split("/", 1)
    return f"https://feedback-{int(shard):02d}.wbbasket.ru/{uuid}/fs.webp"
