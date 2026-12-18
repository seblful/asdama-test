"""Turn a ranking of catalog cards into an answer: found, ambiguous or not found."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

MAX_CANDIDATES: Final = 3


class Verdict(StrEnum):
    """What the search concluded about a photo."""

    FOUND = "found"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class Candidate:
    """A catalog card and how similar its best view is to the photo."""

    nm_id: int
    score: float


@dataclass(frozen=True)
class Thresholds:
    """Decision thresholds on the search's scores, and on the checker's chances.

    Args:
        accept: Lowest best-card score that counts as a match at all.
        margin: Lead over the runner-up that makes the best card the exact match;
            cards closer to the best than this are indistinguishable from it.
        checked: The same two thresholds for cards a checker rescored with the
            chance that each is the photo's product; None when nothing is checked.
    """

    accept: float
    margin: float
    checked: Thresholds | None = None


@dataclass(frozen=True)
class Decision:
    """The verdict and the cards to show: one if found, up to three if ambiguous."""

    verdict: Verdict
    candidates: tuple[Candidate, ...]


def decide(ranking: Sequence[Candidate], thresholds: Thresholds) -> Decision:
    """Decide from a ranking sorted by descending score.

    Args:
        ranking: Cards sorted best first.
        thresholds: Where a match starts and how far ahead it must be to be exact.
    """
    if not ranking or ranking[0].score < thresholds.accept:
        return Decision(Verdict.NOT_FOUND, ())
    best, *rest = ranking[:MAX_CANDIDATES]
    rivals = tuple(c for c in rest if best.score - c.score < thresholds.margin)
    if not rivals:
        return Decision(Verdict.FOUND, (best,))
    return Decision(Verdict.AMBIGUOUS, (best, *rivals))
