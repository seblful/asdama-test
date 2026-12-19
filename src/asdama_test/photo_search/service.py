"""Search the test base for the toy in a photo, free of FastAPI."""

import io
import threading
import time
from dataclasses import dataclass, field
from typing import BinaryIO, Final

from PIL import Image

from asdama_test.catalog.service import Catalog
from asdama_test.images import Box, ImageTooLargeError, load_image
from asdama_test.logging import get_logger
from asdama_test.matcher import Candidate, Thresholds
from asdama_test.photo_search.schemas import (
    Match,
    OtherToy,
    SearchAnswer,
    ShortlistedCard,
    ToyBox,
)
from asdama_test.search import PhotoVerdict, Searcher, Shortlisted

log = get_logger(__name__)

# Far above any phone photo, far below what would exhaust the server's memory: a
# small PNG of one colour can decode to hundreds of megabytes.
MAX_UPLOAD_BYTES: Final = 20 * 2**20
# Phones shoot up to 50 megapixels; decoded as RGB that is 150 MB.
MAX_UPLOAD_PIXELS: Final = 50_000_000


class UnreadablePhotoError(ValueError):
    """The upload is not an image that can be opened."""


class PhotoTooLargeError(ValueError):
    """The upload has more bytes or pixels than a search accepts."""


@dataclass(frozen=True)
class PhotoFinder:
    """Answer what a photo shows, one photo at a time.

    Args:
        searcher: The models, the index of the test base and the checker.
        thresholds: Where a match starts and how far ahead it must be to be exact,
            for the search's scores and for the checker's chances.
        catalog: The cards the answers show.
    """

    searcher: Searcher
    thresholds: Thresholds
    catalog: Catalog
    # FastAPI runs each request in a thread of its pool, and torch models are not
    # promised to be safe to call from several threads at once. Only the models are
    # held to one at a time: a search waiting on Gemini lets the next one run.
    _lock: threading.Lock = field(
        default_factory=threading.Lock, init=False, repr=False, compare=False
    )

    def find(self, photo: Image.Image) -> SearchAnswer:
        """Search the test base for the toys in a photo."""
        start = time.perf_counter()
        result = self.searcher.search(photo, self.thresholds, gpu=self._lock)
        elapsed_ms = round(1000 * (time.perf_counter() - start))
        verdict = result.verdict
        ranking = result.main.ranking
        nearest = ranking[0] if verdict is PhotoVerdict.NOT_FOUND and ranking else None
        checked = result.main.checked
        check = self.thresholds.checked
        log.info(
            "photo searched",
            verdict=verdict.value,
            toys=len(result.answers),
            checked=checked,
            elapsed_ms=elapsed_ms,
        )

        def box(found: Box | None) -> ToyBox | None:
            return _relative(found, photo.size) if found else None

        return SearchAnswer(
            verdict=verdict,
            matches=[
                self._match(c, checked=checked) for c in result.main.decision.candidates
            ],
            box=box(result.main.box),
            nearest=self._match(nearest, checked=checked) if nearest else None,
            others=[
                OtherToy(
                    verdict=toy.decision.verdict,
                    matches=[self._match(c) for c in toy.decision.candidates],
                    box=box(toy.box),
                )
                for toy in result.others
            ],
            unmatched=[_relative(found, photo.size) for found in result.unmatched],
            boxes=[_relative(found, photo.size) for found in result.boxes],
            accept=self.thresholds.accept,
            margin=self.thresholds.margin,
            check_accept=check.accept if check else None,
            check_margin=check.margin if check else None,
            shortlist=[self._shortlisted(s) for s in result.shortlist],
            elapsed_ms=elapsed_ms,
        )

    def warm_up(self) -> None:
        """Run one search on a blank photo, so the first real one is not the slow one.

        The first pass through the models picks GPU kernels and fills caches, which
        takes seconds that a person waiting for an answer would otherwise see.
        """
        with self._lock:
            # No check: warming up the GPU should not cost a call to Gemini.
            blank = Image.new("RGB", (64, 64), "white")
            self.searcher.search(blank, self.thresholds, check=False)

    def find_upload(self, upload: BinaryIO) -> SearchAnswer:
        """Search for the toy in an uploaded file.

        Raises:
            UnreadablePhotoError: The file is not an image Pillow can open.
            PhotoTooLargeError: The file or the image in it is too large to search.
        """
        size = upload.seek(0, io.SEEK_END)
        upload.seek(0)
        if size > MAX_UPLOAD_BYTES:
            raise PhotoTooLargeError(f"{size} bytes, over {MAX_UPLOAD_BYTES}")
        try:
            photo = load_image(upload, max_pixels=MAX_UPLOAD_PIXELS)
        except ImageTooLargeError as error:
            raise PhotoTooLargeError(str(error)) from error
        # Pillow's UnidentifiedImageError and truncated files are OSErrors.
        except (OSError, Image.DecompressionBombError) as error:
            raise UnreadablePhotoError(str(error)) from error
        return self.find(photo)

    def _shortlisted(self, card: Shortlisted) -> ShortlistedCard:
        chance = None if card.chance is None else round(card.chance, 4)
        return ShortlistedCard(
            card=self.catalog.card(card.nm_id),
            similarity=round(card.similarity, 4),
            chance=chance,
        )

    def _match(self, candidate: Candidate, *, checked: bool = False) -> Match:
        card = self.catalog.card(candidate.nm_id)
        return Match(card=card, score=round(candidate.score, 4), checked=checked)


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
