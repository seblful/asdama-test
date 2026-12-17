"""Search the test base for the toy in a photo, free of FastAPI."""

import threading
import time
from dataclasses import dataclass, field
from typing import BinaryIO

from PIL import Image

from asdama_test.catalog.service import Catalog
from asdama_test.images import Box, load_image
from asdama_test.logging import get_logger
from asdama_test.matcher import Candidate, Thresholds, Verdict
from asdama_test.photo_search.schemas import Match, SearchAnswer, ToyBox
from asdama_test.search import Searcher

log = get_logger(__name__)


class UnreadablePhotoError(ValueError):
    """The upload is not an image that can be opened."""


@dataclass(frozen=True)
class PhotoFinder:
    """Answer what a photo shows, one photo at a time.

    Args:
        searcher: The models and the index of the test base.
        thresholds: Where a match starts and how far ahead it must be to be exact.
        catalog: The cards the answers show.
    """

    searcher: Searcher
    thresholds: Thresholds
    catalog: Catalog
    # FastAPI runs each request in a thread of its pool, and torch models are not
    # promised to be safe to call from several threads at once.
    _lock: threading.Lock = field(
        default_factory=threading.Lock, init=False, repr=False, compare=False
    )

    def find(self, photo: Image.Image) -> SearchAnswer:
        """Search the test base for the toy in a photo."""
        with self._lock:
            start = time.perf_counter()
            result = self.searcher.search(photo, self.thresholds)
            elapsed_ms = round(1000 * (time.perf_counter() - start))
        verdict = result.decision.verdict
        nearest = (
            result.ranking[0]
            if verdict is Verdict.NOT_FOUND and result.ranking
            else None
        )
        log.info("photo searched", verdict=verdict.value, elapsed_ms=elapsed_ms)
        return SearchAnswer(
            verdict=verdict,
            matches=[self._match(c) for c in result.decision.candidates],
            nearest=self._match(nearest) if nearest else None,
            boxes=[_relative(box, photo.size) for box in result.boxes],
            accept=self.thresholds.accept,
            margin=self.thresholds.margin,
            elapsed_ms=elapsed_ms,
        )

    def find_upload(self, upload: BinaryIO) -> SearchAnswer:
        """Search for the toy in an uploaded file.

        Raises:
            UnreadablePhotoError: The file is not an image Pillow can open.
        """
        try:
            photo = load_image(upload)
        # Pillow's UnidentifiedImageError and truncated files are OSErrors.
        except (OSError, Image.DecompressionBombError) as error:
            raise UnreadablePhotoError(str(error)) from error
        return self.find(photo)

    def _match(self, candidate: Candidate) -> Match:
        card = self.catalog.card(candidate.nm_id)
        return Match(card=card, score=round(candidate.score, 4))


def _relative(box: Box, size: tuple[int, int]) -> ToyBox:
    """Express a box in pixels as fractions of the photo, which any display scales."""
    width, height = size
    x0, y0, x1, y1 = box
    return ToyBox(
        left=x0 / width,
        top=y0 / height,
        width=(x1 - x0) / width,
        height=(y1 - y0) / height,
    )
