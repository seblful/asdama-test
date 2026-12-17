"""Find a photo's toy in the catalog index."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from asdama_test.index import CatalogIndex
from asdama_test.matcher import Candidate, Decision, Thresholds, decide

if TYPE_CHECKING:
    from asdama_test.vision import PhotoEncoder


@dataclass(frozen=True)
class SearchResult:
    """The decision, and the full ranking it was made from."""

    decision: Decision
    ranking: list[Candidate]


@dataclass(frozen=True)
class Searcher:
    """Embed photos with the index's own model and rank the cards for them."""

    encoder: PhotoEncoder
    index: CatalogIndex

    def __post_init__(self) -> None:
        """Refuse an encoder whose vectors are not comparable with the index's."""
        if self.encoder.embedder.model_name != self.index.embedder:
            msg = (
                f"the index was built with {self.index.embedder}, "
                f"not {self.encoder.embedder.model_name}: rebuild it"
            )
            raise ValueError(msg)

    def rank(self, photo: Path) -> list[Candidate]:
        """Return the cards most similar to the photo, best first."""
        return self.rank_all([photo])[0]

    def rank_all(self, photos: Sequence[Path]) -> list[list[Candidate]]:
        """Rank the cards for each photo; embedding photos together batches them."""
        encoded = self.encoder.encode(photos)
        return [self.index.rank(encoded.of(i)) for i in range(len(photos))]

    def search(self, photo: Path, thresholds: Thresholds) -> SearchResult:
        """Return what the photo shows: one card, up to three, or none."""
        ranking = self.rank(photo)
        return SearchResult(decide(ranking, thresholds), ranking)
