"""Find the toys of a photo in the catalog index.

A photo is first matched as a whole: the best card over the photo and its toy crops is
its main answer, which is what the single-toy evaluation measures. When the detector
sees several toys, each one is then matched alone, so another purchase in the same
photo gets its own card, and toys that match no card are counted rather than hidden.

Ranking is kept apart from deciding: a `PhotoRanking` holds every ranking an answer
needs, and `answer` applies the thresholds to it, cheaply enough for calibration to
try thousands of thresholds on rankings computed once.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final

import numpy as np
from PIL import Image

from asdama_test.images import Box
from asdama_test.index import CatalogIndex
from asdama_test.matcher import Candidate, Decision, Thresholds, Verdict, decide

if TYPE_CHECKING:
    from asdama_test.vision import EncodedImage, PhotoEncoder

# Two boxes overlapping this much frame the same toy.
_SAME_TOY: Final = 0.5
# A box this much inside another is a part of it (a head, a stand) or one of a group.
_INSIDE: Final = 0.8


class PhotoVerdict(StrEnum):
    """What a photo shows, as a whole."""

    FOUND = "found"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"
    NO_TOY = "no_toy"


@dataclass(frozen=True)
class ToyRanking:
    """A toy of the photo, or the whole photo when `box` is None, and its ranking."""

    box: Box | None
    ranking: tuple[Candidate, ...]


@dataclass(frozen=True)
class PhotoRanking:
    """The rankings a photo's answer is decided from, before any threshold.

    Args:
        main: The photo matched over all its views.
        toys: Every other toy the detector saw, each matched alone.
        boxes: All the toys the detector saw, most confident first.
        detector_ran: A detector looked for toys, so no boxes means no toy seen.
    """

    main: ToyRanking
    toys: tuple[ToyRanking, ...]
    boxes: tuple[Box, ...]
    detector_ran: bool


@dataclass(frozen=True)
class ToyAnswer:
    """A toy of the photo, the decision on it and the ranking behind it."""

    box: Box | None
    decision: Decision
    ranking: tuple[Candidate, ...]


@dataclass(frozen=True)
class SearchResult:
    """What a photo shows: its main toy, other toys from the base, and the rest.

    Args:
        main: The answer about the photo's main toy.
        others: Other toys of the photo that match cards of the base.
        unmatched: Where the other toys are that match no card.
        boxes: Every toy the detector saw, most confident first.
        detector_ran: A detector looked for toys, so no boxes means no toy seen.
    """

    main: ToyAnswer
    others: tuple[ToyAnswer, ...] = ()
    unmatched: tuple[Box, ...] = ()
    boxes: tuple[Box, ...] = ()
    detector_ran: bool = False

    @property
    def verdict(self) -> PhotoVerdict:
        """Return the verdict on the photo; no toy when nothing was seen or matched."""
        nothing = self.main.decision.verdict is Verdict.NOT_FOUND
        if nothing and self.detector_ran and not self.boxes:
            return PhotoVerdict.NO_TOY
        return PhotoVerdict(self.main.decision.verdict.value)

    @property
    def answers(self) -> tuple[ToyAnswer, ...]:
        """Return every toy that matched, the main one first."""
        if self.main.decision.verdict is Verdict.NOT_FOUND:
            return self.others
        return (self.main, *self.others)


def distinct_toys(boxes: Sequence[Box]) -> list[Box]:
    """Keep the boxes that frame one toy each, most confident first.

    A box around several others frames a group, and a box inside a single other box
    frames a part of that toy: neither is a toy of its own.
    """
    inside = {
        i: [j for j, other in enumerate(boxes) if j != i and _inside(other, box)]
        for i, box in enumerate(boxes)
    }
    groups = {i for i, parts in inside.items() if len(parts) >= 2}
    parts = {
        j
        for i, contained in inside.items()
        if i not in groups and len(contained) == 1
        for j in contained
    }
    return [box for i, box in enumerate(boxes) if i not in groups | parts]


def rank_photo(
    index: CatalogIndex,
    vectors: np.ndarray,
    views: Sequence[Box | None],
    *,
    detector_ran: bool,
) -> PhotoRanking:
    """Rank the cards for a photo as a whole and for each of its other toys.

    Args:
        index: The catalog to search.
        vectors: One row per view of the photo.
        views: The box each row shows; None is the whole photo.
        detector_ran: A detector looked for toys in the photo.
    """
    boxes = tuple(box for box in views if box is not None)
    ranking = tuple(index.rank(vectors))
    main_box = views[index.best_view(vectors, ranking[0].nm_id)] if ranking else None
    if main_box is None and len(boxes) == 1:
        main_box = boxes[0]
    toys: list[ToyRanking] = []
    distinct = distinct_toys(boxes)
    if len(distinct) >= 2:
        for row, box in enumerate(views):
            if box is None or box not in distinct:
                continue
            if main_box is not None and _overlap(box, main_box) > _SAME_TOY:
                continue
            toys.append(ToyRanking(box, tuple(index.rank(vectors[row : row + 1]))))
    return PhotoRanking(ToyRanking(main_box, ranking), tuple(toys), boxes, detector_ran)


def answer(ranked: PhotoRanking, thresholds: Thresholds) -> SearchResult:
    """Decide what the photo shows from its rankings.

    Another toy is reported when its best card is new: not the main toy's answer and
    not another toy's. A card the main toy was torn between that is another toy's
    best card is that toy, not a look-alike, so it leaves the main answer. When the
    photo as a whole matches nothing but one of its toys does, that toy leads the
    answer: the other toys diluted the photo's match.
    """
    main = _decide(ranked.main, thresholds)
    shown = [candidate.nm_id for candidate in main.decision.candidates]
    others: list[ToyAnswer] = []
    unmatched: list[Box] = []
    for toy in ranked.toys:
        decided = _decide(toy, thresholds)
        if not decided.decision.candidates:
            if toy.box is not None:
                unmatched.append(toy.box)
            continue
        best = decided.decision.candidates[0].nm_id
        if best not in shown[:1] and best not in {_best(other) for other in others}:
            others.append(decided)
    claimed = {_best(other) for other in others}
    if claimed & set(shown[1:]):
        main = replace(main, decision=_without(main.decision, claimed))
    if main.decision.verdict is Verdict.NOT_FOUND and others:
        lead = max(others, key=lambda toy: toy.decision.candidates[0].score)
        others.remove(lead)
        if main.box is not None:
            unmatched.insert(0, main.box)
        main = lead
    return SearchResult(
        main, tuple(others), tuple(unmatched), ranked.boxes, ranked.detector_ran
    )


def _decide(toy: ToyRanking, thresholds: Thresholds) -> ToyAnswer:
    return ToyAnswer(toy.box, decide(list(toy.ranking), thresholds), toy.ranking)


def _best(toy: ToyAnswer) -> int:
    return toy.decision.candidates[0].nm_id


def _without(decision: Decision, cards: set[int]) -> Decision:
    """Drop the runners-up that are other toys; the best card always stays."""
    best, *rest = decision.candidates
    kept = (best, *(c for c in rest if c.nm_id not in cards))
    return Decision(Verdict.FOUND if len(kept) == 1 else Verdict.AMBIGUOUS, kept)


def _area(box: Box) -> int:
    x0, y0, x1, y1 = box
    return max(0, x1 - x0) * max(0, y1 - y0)


def _intersection(a: Box, b: Box) -> int:
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def _overlap(a: Box, b: Box) -> float:
    """Return the intersection over the union of two boxes."""
    shared = _intersection(a, b)
    union = _area(a) + _area(b) - shared
    return shared / union if union else 0.0


def _inside(part: Box, whole: Box) -> bool:
    """Tell whether most of `part` lies within `whole`."""
    return _area(part) > 0 and _intersection(part, whole) / _area(part) >= _INSIDE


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

    def rank_all(self, photos: Sequence[Path]) -> list[PhotoRanking]:
        """Rank the cards for each photo; embedding photos together batches them."""
        encoded = self.encoder.encode(photos)
        return [self.rank_encoded(encoded.image(i)) for i in range(len(photos))]

    def rank_encoded(self, encoded: EncodedImage) -> PhotoRanking:
        """Rank the cards for a photo whose views are embedded already."""
        return rank_photo(
            self.index,
            encoded.vectors,
            encoded.views,
            detector_ran=self.encoder.detects,
        )

    def search(self, photo: Image.Image, thresholds: Thresholds) -> SearchResult:
        """Return what the photo shows: its toys and the cards they match."""
        return answer(self.rank_encoded(self.encoder.encode_image(photo)), thresholds)
