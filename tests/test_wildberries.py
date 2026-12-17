"""Tests for the Wildberries URL builders."""

from asdama_test import wildberries as wb


def test_reviews_url_follows_the_sites_sharding() -> None:
    """The URL is the one the product page itself requested for this group."""
    assert wb.reviews_url(2856853588) == (
        "https://feedback01.wbbasket.ru/vol56/part5653/5653588"
        "/reviews/v1/ru/ru/imt/list/date/2856853588.json"
    )


def test_review_photo_url_pads_the_shard_number() -> None:
    """Key `4/<uuid>` lives on feedback-04, at full size."""
    assert (
        wb.review_photo_url("4/abc-123")
        == "https://feedback-04.wbbasket.ru/abc-123/fs.webp"
    )


def test_card_urls_hang_off_the_image_base() -> None:
    """Metadata and photos share the card's CDN folder."""
    base = "https://basket-44.wbbasket.ru/vol12157/part1215798/1215798991"

    assert wb.card_json_url(base) == f"{base}/info/ru/card.json"
    assert wb.card_photo_url(base, 2) == f"{base}/images/big/2.webp"
    assert wb.product_url(1215798991).endswith("/catalog/1215798991/detail.aspx")


def test_image_base_points_at_the_geo_cdn() -> None:
    """Any card's folder is addressed by its volume and part on the geo CDN."""
    assert wb.image_base(1215798991) == (
        "https://mns-basket-cdn-02.geobasket.net/vol12157/part1215798/1215798991"
    )
