"""The test base: which cards it holds and where their photos are."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from asdama_test.catalog.schemas import CatalogCard
from asdama_test.dataset import Card, DataLayout


@dataclass(frozen=True)
class Catalog:
    """Every collected card, and which of them make up the test base.

    Args:
        layout: Where the cards' photos are.
        cards: Every collected card by article number, in the base or not: a buyer's
            photo of a card outside the base is still labelled with it.
        base: The article numbers in the test base, in their split order.
    """

    layout: DataLayout
    cards: Mapping[int, Card]
    base: tuple[int, ...]

    def card(self, nm_id: int) -> CatalogCard:
        """Return a card as the API shows it."""
        card = self.cards[nm_id]
        return CatalogCard(
            nm_id=card.nm_id,
            imt_id=card.imt_id,
            title=card.title,
            brand=card.brand,
            subject=card.subject,
            url=card.url,
            photo_url=f"/api/cards/{card.nm_id}/photo",
            in_base=card.nm_id in self.base,
        )

    def base_cards(self) -> list[CatalogCard]:
        """Return the cards of the test base."""
        return [self.card(nm_id) for nm_id in self.base]

    def photo(self, nm_id: int) -> Path | None:
        """Return a card's first photo; None for an unknown card or one without."""
        card = self.cards.get(nm_id)
        photos = self.layout.card_photos(card) if card else []
        return photos[0] if photos else None
