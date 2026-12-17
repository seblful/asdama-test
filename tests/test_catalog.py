"""Tests for the routes of the test base."""

from asdama_test.dataset import Card, DataLayout, read_jsonl
from asdama_test.split import Split
from tests.served import serve


def test_cards_are_the_test_base_with_their_exact_titles(
    evaluated: DataLayout,
) -> None:
    """`GET /api/cards` lists the base in split order, titles as collected."""
    base = Split.load(evaluated.split).base
    titles = {card.nm_id: card.title for card in read_jsonl(evaluated.cards, Card)}

    with serve(evaluated.root) as client:
        cards = client.get("/api/cards").json()

    assert [card["nm_id"] for card in cards] == list(base)
    assert all(card["in_base"] for card in cards)
    assert [card["title"] for card in cards] == [titles[nm] for nm in base]
    assert cards[0]["url"] == (
        f"https://www.wildberries.ru/catalog/{base[0]}/detail.aspx"
    )


def test_card_photo_is_its_first_gallery_photo(evaluated: DataLayout) -> None:
    """A card's `photo_url` serves its first photo, cacheable by the browser."""
    with serve(evaluated.root) as client:
        card = client.get("/api/cards").json()[0]
        response = client.get(card["photo_url"])

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    assert "max-age" in response.headers["cache-control"]
    assert response.content == evaluated.card_photo(card["nm_id"], 1).read_bytes()


def test_photo_of_a_card_outside_the_base_is_served(evaluated: DataLayout) -> None:
    """A buyer's photo of a card outside the base is shown beside that card's photo."""
    base = Split.load(evaluated.split).base
    outside = next(nm for nm in range(1, 13) if nm not in base)

    with serve(evaluated.root) as client:
        response = client.get(f"/api/cards/{outside}/photo")

    assert response.status_code == 200


def test_photo_of_an_unknown_card_is_not_found(evaluated: DataLayout) -> None:
    """An article number nobody collected answers 404 with a reason."""
    with serve(evaluated.root) as client:
        response = client.get("/api/cards/999/photo")

    assert response.status_code == 404
    assert response.json() == {"detail": "no photo of card 999"}
