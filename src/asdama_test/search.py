"""Find the toys of a photo in the catalog index.

A photo is first matched as a whole: the best card over the photo and its toy crops is
its main answer, which is what the single-toy evaluation measures. When the detector
sees several toys, each one is then matched alone, so another purchase in the same
photo gets its own card, and toys that match no card are counted rather than hidden.
When nothing matches, a probe on the whole photo tells why: no toy at all, a toy that
cannot be made out, or a clear toy that is not in the base.

Ranking is kept apart from deciding: a `PhotoRanking` holds every ranking an answer
needs, and `answer` applies the thresholds to it, cheaply enough for calibration to
try thousands of thresholds on rankings computed once.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from PIL import Image

from asdama_test.clarity import UNCLEAR_AT, ClarityProbe
from asdama_test.images import Box, nested
from asdama_test.index import CatalogIndex
from asdama_test.matcher import Candidate, Decision, Thresholds, Verdict, decide

if TYPE_CHECKING:
    from asdama_test.vision import EncodedImage, PhotoEncoder


class PhotoVerdict(StrEnum):
    """What a photo shows, as a whole."""

    FOUND = "found"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"
    UNCLEAR = "unclear"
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
        unclear: The chance that the photo's toy cannot be made out; None
            without a probe.
    """

    main: ToyRanking
    toys: tuple[ToyRanking, ...]
    boxes: tuple[Box, ...]
    detector_ran: bool
    unclear: float | None = None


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
        unclear: The chance that the photo's toy cannot be made out; None
            without a probe.
    """

    main: ToyAnswer
    others: tuple[ToyAnswer, ...] = ()
    unmatched: tuple[Box, ...] = ()
    boxes: tuple[Box, ...] = ()
    detector_ran: bool = False
    unclear: float | None = None

    @property
    def verdict(self) -> PhotoVerdict:
        """Return the verdict on the photo, telling apart the ways to match nothing.

        A photo the detector saw no toy in has none, unless the probe finds it a
        clear photo of a toy: the detector misses a toy in plain view now and then.
        A toy the probe finds hard to make out is reported as such, not as missing
        from the base; it only speaks when no card matched.
        """
        if self.main.decision.verdict is not Verdict.NOT_FOUND:
            return PhotoVerdict(self.main.decision.verdict.value)
        murky = self.unclear is not None and self.unclear >= UNCLEAR_AT
        if self.detector_ran and not self.boxes:
            clear = self.unclear is not None and not murky
            return PhotoVerdict.NOT_FOUND if clear else PhotoVerdict.NO_TOY
        return PhotoVerdict.UNCLEAR if murky else PhotoVerdict.NOT_FOUND

    @property
    def answers(self) -> tuple[ToyAnswer, ...]:
        """Return every toy that matched, the main one first."""
        if self.main.decision.verdict is Verdict.NOT_FOUND:
            return self.others
        return (self.main, *self.others)


def rank_photo(
    index: CatalogIndex,
    vectors: np.ndarray,
    views: Sequence[Box | None],
    *,
    detector_ran: bool,
    unclear: float | None = None,
) -> PhotoRanking:
    """Rank the cards for a photo as a whole and for each of its other toys.

    Args:
        index: The catalog to search.
        vectors: One row per view of the photo.
        views: The box each row shows; None is the whole photo.
        detector_ran: A detector looked for toys in the photo.
        unclear: The chance that the photo's toy cannot be made out, if known.
    """
    boxes = tuple(box for box in views if box is not None)
    ranking = tuple(index.rank(vectors))
    main_box = views[index.best_view(vectors, ranking[0].nm_id)] if ranking else None
    if main_box is None and len(boxes) == 1:
        main_box = boxes[0]
    toys = tuple(
        ToyRanking(box, tuple(index.rank(vectors[row : row + 1])))
        for row, box in enumerate(views)
        if box is not None and box != main_box and len(boxes) >= 2
    )
    return PhotoRanking(
        ToyRanking(main_box, ranking), toys, boxes, detector_ran, unclear
    )


def answer(ranked: PhotoRanking, thresholds: Thresholds) -> SearchResult:
    """Decide what the photo shows from its rankings.

    Toys claim their boxes best match first, and a box nested in a claimed one is a
    part of that toy (a head, a stand), never a toy of its own. Another toy is
    reported when its best card is new: not the main toy's answer and not another
    toy's. A card the main toy was torn between that is another toy's best card is
    that toy, not a look-alike, so it leaves the main answer. When the photo as a
    whole matches nothing but one of its toys does, that toy leads the answer: the
    other toys diluted the photo's match.
    """
    main = _decide(ranked.main, thresholds)
    shown = [candidate.nm_id for candidate in main.decision.candidates]
    taken = [] if ranked.main.box is None else [ranked.main.box]
    best_cards = set(shown[:1])
    others: list[ToyAnswer] = []
    unmatched: list[Box] = []
    for toy in sorted(ranked.toys, key=_top_score, reverse=True):
        if toy.box is None or any(nested(toy.box, box) for box in taken):
            continue
        taken.append(toy.box)
        decided = _decide(toy, thresholds)
        if not decided.decision.candidates:
            unmatched.append(toy.box)
        elif (best := _best(decided)) not in best_cards:
            best_cards.add(best)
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
        main,
        tuple(others),
        tuple(unmatched),
        ranked.boxes,
        ranked.detector_ran,
        ranked.unclear,
    )


def _decide(toy: ToyRanking, thresholds: Thresholds) -> ToyAnswer:
    return ToyAnswer(toy.box, decide(list(toy.ranking), thresholds), toy.ranking)


def _best(toy: ToyAnswer) -> int:
    return toy.decision.candidates[0].nm_id


def _top_score(toy: ToyRanking) -> float:
    return toy.ranking[0].score if toy.ranking else float("-inf")


def _without(decision: Decision, cards: set[int]) -> Decision:
    """Drop the runners-up that are other toys; the best card always stays."""
    best, *rest = decision.candidates
    kept = (best, *(c for c in rest if c.nm_id not in cards))
    return Decision(Verdict.FOUND if len(kept) == 1 else Verdict.AMBIGUOUS, kept)


@dataclass(frozen=True)
class Searcher:
    """Embed photos with the index's own model and rank the cards for them.

    Args:
        encoder: Embeds a photo's views.
        index: The cards to rank, embedded by the same model.
        probe: Tells a photo whose toy cannot be made out; optional.
    """

    encoder: PhotoEncoder
    index: CatalogIndex
    probe: ClarityProbe | None = None

    def __post_init__(self) -> None:
        """Refuse an index or probe that reads another model's vectors."""
        model = self.encoder.embedder.model_name
        if model != self.index.embedder:
            built = self.index.embedder
            msg = f"the index was built with {built}, not {model}: rebuild it"
            raise ValueError(msg)
        if self.probe is not None and self.probe.embedder != model:
            msg = f"the probe reads {self.probe.embedder}, not {model}: retrain it"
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
            unclear=self._unclear(encoded),
        )

    def _unclear(self, encoded: EncodedImage) -> float | None:
        """Return the probe's chance on the whole-photo view, if both are there."""
        if self.probe is None or None not in encoded.views:
            return None
        row = encoded.views.index(None)
        return float(self.probe.unclear(encoded.vectors[row : row + 1])[0])

    def search(self, photo: Image.Image, thresholds: Thresholds) -> SearchResult:
        """Return what the photo shows: its toys and the cards they match."""
        return answer(self.rank_encoded(self.encoder.encode_image(photo)), thresholds)
