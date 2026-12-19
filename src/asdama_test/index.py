"""The search index: one vector per view of every catalog photo, grouped by card.

Raw cosine similarity is a poor judge of whether a photo's toy is in the catalog: a
cluttered buyer photo is far from every card, its own included, while some cards
(a plain white figure, say) sit close to many photos. Scores are therefore corrected
with CSLS (cross-domain similarity local scaling, Conneau et al., 2018): from twice
the similarity, subtract how close the photo is to cards in general and how close
the card is to buyer photos in general, both averaged over nearest neighbours.
"""

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self

import numpy as np

from asdama_test.dataset import Card, DataLayout
from asdama_test.logging import get_logger
from asdama_test.matcher import Candidate

# vision imports torch, which takes seconds to load; searching needs none of it.
if TYPE_CHECKING:
    from asdama_test.vision import PhotoEncoder

log = get_logger(__name__)

NEIGHBOURS: Final = 10
_VECTORS: Final = "vectors.npz"
_META: Final = "index.json"


@dataclass(frozen=True)
class CatalogIndex:
    """Embedded catalog photos; with a few hundred cards exact search is instant.

    Args:
        nm_ids: The cards in the index.
        owners: For each vector, the position of its card in `nm_ids`.
        vectors: Unit-length rows, one per view of a catalog photo.
        hubness: For each card, its mean similarity to its nearest reference
            buyer photos: how readily it matches photos of other toys.
        embedder: The model that made the vectors; queries must use the same one.
        detector: The detector whose crops are among the vectors, by its weights'
            digest; None for an index saved before it was recorded.
    """

    nm_ids: tuple[int, ...]
    owners: np.ndarray
    vectors: np.ndarray
    hubness: np.ndarray
    embedder: str
    detector: str | None = None

    def view_similarities(self, queries: np.ndarray) -> np.ndarray:
        """Return, for each of the query's views, each card's best cosine similarity."""
        scores = np.full((len(queries), len(self.nm_ids)), -np.inf, dtype=np.float32)
        for row, per_vector in enumerate(queries @ self.vectors.T):
            np.maximum.at(scores[row], self.owners, per_vector)
        return scores

    def similarities(self, queries: np.ndarray) -> np.ndarray:
        """Return each card's best cosine similarity to any of the query's views."""
        return self.view_similarities(queries).max(axis=0)

    def best_view(self, queries: np.ndarray, nm_id: int) -> int:
        """Return which of the query's views matches the card most closely."""
        card = self.nm_ids.index(nm_id)
        return int(self.view_similarities(queries)[:, card].argmax())

    def rank(self, queries: np.ndarray, top_k: int = 10) -> list[Candidate]:
        """Rank cards by their CSLS score against the query's views.

        Args:
            queries: Unit-length rows, the views of one photo.
            top_k: How many of the best cards to return.
        """
        similarities = self.similarities(queries)
        density = _nearest_mean(similarities, axis=0)
        scores = 2 * similarities - density - self.hubness
        order = np.argsort(-scores, kind="stable")[:top_k]
        return [Candidate(self.nm_ids[i], float(scores[i])) for i in order]

    def save(self, folder: Path) -> None:
        """Write the index to `folder`."""
        folder.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            folder / _VECTORS,
            owners=self.owners,
            vectors=self.vectors,
            hubness=self.hubness,
        )
        meta = {
            "embedder": self.embedder,
            "detector": self.detector,
            "nm_ids": list(self.nm_ids),
        }
        (folder / _META).write_text(
            json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n"
        )

    @classmethod
    def load(cls, folder: Path, *, base: Collection[int] | None = None) -> Self:
        """Read an index written by `save`.

        Args:
            folder: Where the index was saved.
            base: The cards the index must hold, the split's base; None checks none.

        Raises:
            ValueError: The index holds other cards than `base`.
        """
        meta = json.loads((folder / _META).read_text(encoding="utf-8"))
        if base is not None and set(meta["nm_ids"]) != set(base):
            missing = len(set(base) - set(meta["nm_ids"]))
            extra = len(set(meta["nm_ids"]) - set(base))
            msg = (
                f"the index in {folder} is not of the split's base: {missing} cards "
                f"missing, {extra} not in it; rebuild it with build-index"
            )
            raise ValueError(msg)
        with np.load(folder / _VECTORS) as arrays:
            owners, vectors, hubness = (
                arrays["owners"],
                arrays["vectors"],
                arrays["hubness"],
            )
        if "detector" not in meta:
            log.warning("the index does not name its detector, rebuild it to check")
        return cls(
            tuple(meta["nm_ids"]),
            owners,
            vectors,
            hubness,
            meta["embedder"],
            meta.get("detector"),
        )


def _nearest_mean(similarities: np.ndarray, axis: int) -> np.ndarray:
    """Average the `NEIGHBOURS` highest similarities along `axis`."""
    k = min(NEIGHBOURS, similarities.shape[axis])
    return (
        np.sort(similarities, axis=axis).take(range(-k, 0), axis=axis).mean(axis=axis)
    )


def build_index(
    cards: Sequence[Card],
    layout: DataLayout,
    encoder: PhotoEncoder,
    reference: Sequence[Path] = (),
) -> CatalogIndex:
    """Embed every gallery photo of `cards` and measure each card's hubness.

    Args:
        cards: The cards to make searchable.
        layout: Where their photos are.
        encoder: How photos become vectors.
        reference: Buyer photos of toys outside the index, never searched for; they
            show how readily each card matches a stranger. Without them no card is
            corrected.
    """
    photos: list[Path] = []
    photo_card: list[int] = []
    for position, card in enumerate(cards):
        paths = layout.card_photos(card)
        photos.extend(paths)
        photo_card.extend([position] * len(paths))
    encoded = encoder.encode(photos)
    index = CatalogIndex(
        nm_ids=tuple(card.nm_id for card in cards),
        owners=np.asarray(photo_card, dtype=np.int64)[encoded.owners],
        vectors=encoded.vectors,
        hubness=np.zeros(len(cards), dtype=np.float32),
        embedder=encoder.embedder.model_name,
        detector=encoder.detector,
    )
    if not reference:
        return index
    strangers = encoder.encode(reference)
    matrix = np.stack(
        [index.similarities(strangers.of(i)) for i in range(len(reference))]
    )
    return CatalogIndex(
        index.nm_ids,
        index.owners,
        index.vectors,
        _nearest_mean(matrix, axis=0).astype(np.float32),
        index.embedder,
        index.detector,
    )
