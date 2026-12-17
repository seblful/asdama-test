"""The search index: one vector per view of every catalog photo, grouped by card."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self

import numpy as np

from asdama_test.dataset import Card, DataLayout
from asdama_test.matcher import Candidate

# vision imports torch, which takes seconds to load; searching needs none of it.
if TYPE_CHECKING:
    from asdama_test.vision import PhotoEncoder

_VECTORS: Final = "vectors.npz"
_META: Final = "index.json"


@dataclass(frozen=True)
class CatalogIndex:
    """Embedded catalog photos; with a few hundred cards exact search is instant.

    Args:
        nm_ids: The cards in the index.
        owners: For each vector, the position of its card in `nm_ids`.
        vectors: Unit-length rows, one per view of a catalog photo.
        embedder: The model that made the vectors; queries must use the same one.
    """

    nm_ids: tuple[int, ...]
    owners: np.ndarray
    vectors: np.ndarray
    embedder: str

    def rank(self, queries: np.ndarray, top_k: int = 10) -> list[Candidate]:
        """Rank cards by their best cosine similarity to any of the query's views.

        Args:
            queries: Unit-length rows, the views of one photo.
            top_k: How many of the best cards to return.
        """
        best_per_vector = (queries @ self.vectors.T).max(axis=0)
        scores = np.full(len(self.nm_ids), -np.inf, dtype=np.float32)
        np.maximum.at(scores, self.owners, best_per_vector)
        order = np.argsort(-scores, kind="stable")[:top_k]
        return [Candidate(self.nm_ids[i], float(scores[i])) for i in order]

    def save(self, folder: Path) -> None:
        """Write the index to `folder`."""
        folder.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(folder / _VECTORS, owners=self.owners, vectors=self.vectors)
        meta = {"embedder": self.embedder, "nm_ids": list(self.nm_ids)}
        (folder / _META).write_text(json.dumps(meta, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> Self:
        """Read an index written by `save`."""
        meta = json.loads((folder / _META).read_text(encoding="utf-8"))
        with np.load(folder / _VECTORS) as arrays:
            owners, vectors = arrays["owners"], arrays["vectors"]
        return cls(tuple(meta["nm_ids"]), owners, vectors, meta["embedder"])


def build_index(
    cards: Sequence[Card], layout: DataLayout, encoder: PhotoEncoder
) -> CatalogIndex:
    """Embed every gallery photo of `cards`.

    Args:
        cards: The cards to make searchable.
        layout: Where their photos are.
        encoder: How photos become vectors.
    """
    photos: list[Path] = []
    photo_card: list[int] = []
    for position, card in enumerate(cards):
        paths = layout.card_photos(card)
        photos.extend(paths)
        photo_card.extend([position] * len(paths))
    encoded = encoder.encode(photos)
    owners = np.asarray(photo_card, dtype=np.int64)[encoded.owners]
    return CatalogIndex(
        tuple(card.nm_id for card in cards),
        owners,
        encoded.vectors,
        encoder.embedder.model_name,
    )
