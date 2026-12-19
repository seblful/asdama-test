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

A checker can then rescore the main toy's best cards with the chance that each is the
photo's product. Similarity cannot tell a toy from its near-identical variants, or a
grey 3D print from the glossy render of the same toy; a model that looks at the photo
beside each card's pictures can. Its chances are decided on by thresholds of their own,
and when it cannot answer, the search's own ranking stands.
"""

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

import numpy as np
from PIL import Image

from asdama_test.clarity import UNCLEAR_AT, ClarityProbe
from asdama_test.images import Box, load_image, nested
from asdama_test.index import CatalogIndex
from asdama_test.logging import get_logger
from asdama_test.matcher import Candidate, Decision, Thresholds, Verdict, decide

if TYPE_CHECKING:
    from asdama_test.vision import EncodedImage, PhotoEncoder


log = get_logger(__name__)

# How many of the main toy's best cards a checker rescores: the right card is among the
# search's best three for 97% of the test photos in the base.
CHECKED_CARDS: Final = 3
# Checks overlap during an evaluation, but only a little: Gemini's free tier allows
# about six a minute, and more at once would only wait longer for their turn.
_CHECK_WORKERS: Final = 2


class CheckFailedError(RuntimeError):
    """A checker could not answer, so the search answers alone."""


class CardChecker(Protocol):
    """Tell how likely each of a few cards is the product in a photo."""

    @property
    def fingerprint(self) -> str:
        """Name the model and the questions, which together decide the answers."""
        ...

    def check(
        self, photo: Image.Image, nm_ids: Sequence[int], boxes: Sequence[Box] = ()
    ) -> tuple[float, ...]:
        """Return the chance, from 0 to 1, that the photo's toy is each card's product.

        Args:
            photo: The buyer's photo.
            nm_ids: The cards to judge, best first.
            boxes: The toys the detector saw, for a checker that looks at each.

        Raises:
            CheckFailedError: The checker could not answer.
        """
        ...


class PhotoVerdict(StrEnum):
    """What a photo shows, as a whole."""

    FOUND = "found"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"
    UNCLEAR = "unclear"
    NO_TOY = "no_toy"


@dataclass(frozen=True)
class ToyRanking:
    """A toy of the photo, or the whole photo when `box` is None, and its ranking.

    Args:
        box: Where the toy is; None is the whole photo.
        ranking: The cards, best first.
        checked: The scores are a checker's chances that each card is the toy's
            product, not the search's similarities.
    """

    box: Box | None
    ranking: tuple[Candidate, ...]
    checked: bool = False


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
    """A toy of the photo, the decision on it and the ranking behind it.

    Args:
        box: Where the toy is; None is the whole photo.
        decision: The verdict and the cards to show.
        ranking: The cards the decision was made from, best first.
        checked: The scores are a checker's chances, not similarities.
    """

    box: Box | None
    decision: Decision
    ranking: tuple[Candidate, ...]
    checked: bool = False


@dataclass(frozen=True)
class Shortlisted:
    """One of the main toy's best cards by similarity, and the checker's view of it.

    Args:
        nm_id: The card.
        similarity: The search's score of the card.
        chance: The checker's chance that the card is the photo's product; None
            when nothing checked it.
    """

    nm_id: int
    similarity: float
    chance: float | None = None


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
        shortlist: The photo's best cards by similarity, with the checker's chances:
            how the answer was reached, for anyone who wants to see.
    """

    main: ToyAnswer
    others: tuple[ToyAnswer, ...] = ()
    unmatched: tuple[Box, ...] = ()
    boxes: tuple[Box, ...] = ()
    detector_ran: bool = False
    unclear: float | None = None
    shortlist: tuple[Shortlisted, ...] = ()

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

    A main toy whose cards a checker rescored is decided by `thresholds.checked`.
    A checker that turned down every card it judged has seen all the outlined toys,
    so another toy's box, matched by similarity only, cannot bring one of them back.
    One that picked a card says nothing against the others, since it picks only one:
    another toy can still be one of them.

    Raises:
        ValueError: The main toy was checked but `thresholds` has none for chances.
    """
    main = _decide(ranked.main, _thresholds_for(ranked.main, thresholds))
    shown = [candidate.nm_id for candidate in main.decision.candidates]
    taken = [] if ranked.main.box is None else [ranked.main.box]
    turned_down = ranked.main.checked and main.decision.verdict is Verdict.NOT_FOUND
    judged = {c.nm_id for c in ranked.main.ranking} if turned_down else set()
    best_cards = set(shown[:1]) | judged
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


def shortlist(ranked: PhotoRanking, rescored: PhotoRanking) -> tuple[Shortlisted, ...]:
    """Return the main toy's best cards by similarity, with any chances checked on them.

    Args:
        ranked: The photo's rankings by similarity.
        rescored: The same rankings after the check; `ranked` again when unchecked.
    """
    main = rescored.main
    chances = {c.nm_id: c.score for c in main.ranking} if main.checked else {}
    return tuple(
        Shortlisted(c.nm_id, c.score, chances.get(c.nm_id))
        for c in ranked.main.ranking[:CHECKED_CARDS]
    )


def checked(ranked: PhotoRanking, chances: Sequence[float]) -> PhotoRanking:
    """Rank the main toy's best cards by a checker's chances instead of similarity.

    Args:
        ranked: The photo's rankings; its main ranking's first cards were checked.
        chances: The chance for each of those cards, in ranking order.
    """
    cards = ranked.main.ranking[: len(chances)]
    rescored = sorted(
        (Candidate(c.nm_id, float(p)) for c, p in zip(cards, chances, strict=True)),
        key=lambda candidate: -candidate.score,
    )
    return replace(
        ranked, main=ToyRanking(ranked.main.box, tuple(rescored), checked=True)
    )


def _thresholds_for(toy: ToyRanking, thresholds: Thresholds) -> Thresholds:
    """Return the thresholds for the scale of the toy's scores."""
    if not toy.checked:
        return thresholds
    if thresholds.checked is None:
        msg = "the main toy's cards were checked: pass thresholds for the chances"
        raise ValueError(msg)
    return thresholds.checked


def _decide(toy: ToyRanking, thresholds: Thresholds) -> ToyAnswer:
    decision = decide(list(toy.ranking), thresholds)
    return ToyAnswer(toy.box, decision, toy.ranking, toy.checked)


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
        checker: Rescores the main toy's best cards; optional.
    """

    encoder: PhotoEncoder
    index: CatalogIndex
    probe: ClarityProbe | None = None
    checker: CardChecker | None = None

    def __post_init__(self) -> None:
        """Refuse an index or probe that reads another model's vectors."""
        model = self.encoder.embedder.model_name
        if model != self.index.embedder:
            built = self.index.embedder
            msg = f"the index was built with {built}, not {model}: rebuild it"
            raise ValueError(msg)
        detector = self.encoder.detector
        if self.index.detector not in {None, detector}:
            built = self.index.detector
            msg = f"the index has crops of detector {built}, not {detector}: rebuild it"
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

    def check(self, photo: Image.Image, ranked: PhotoRanking) -> PhotoRanking:
        """Have the checker rescore the main toy's best cards, if there is one.

        A checker that fails leaves the search's ranking to answer alone, so a slow or
        unreachable model costs the answer its check, never the answer itself.
        """
        if self.checker is None or not ranked.main.ranking:
            return ranked
        nm_ids = [c.nm_id for c in ranked.main.ranking[:CHECKED_CARDS]]
        try:
            chances = self.checker.check(photo, nm_ids, ranked.boxes)
        except CheckFailedError as error:
            log.warning("card check failed, the search answers alone", error=str(error))
            return ranked
        return checked(ranked, chances)

    def check_all(
        self, photos: Sequence[Path], rankings: Sequence[PhotoRanking]
    ) -> list[PhotoRanking]:
        """Check the rankings of many photos, several at a time."""
        with ThreadPoolExecutor(_CHECK_WORKERS) as pool:
            return list(
                pool.map(
                    lambda path, ranked: self.check(load_image(path), ranked),
                    photos,
                    rankings,
                )
            )

    def search(
        self,
        photo: Image.Image,
        thresholds: Thresholds,
        *,
        check: bool = True,
        gpu: AbstractContextManager[object] | None = None,
    ) -> SearchResult:
        """Return what the photo shows: its toys and the cards they match.

        Args:
            photo: The photo to search.
            thresholds: Where a match starts, for scores and for checked chances.
            check: Let the checker rescore the best cards; off only to warm up.
            gpu: Held while the models run, and released before the checker is
                asked, so one search waiting on Gemini does not hold up the next.
        """
        with gpu or nullcontext():
            ranked = self.rank_encoded(self.encoder.encode_image(photo))
        rescored = self.check(photo, ranked) if check else ranked
        return replace(
            answer(rescored, thresholds), shortlist=shortlist(ranked, rescored)
        )
