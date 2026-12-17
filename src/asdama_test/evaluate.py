"""Measure the search on labelled review photos and calibrate its thresholds.

Every query photo is ranked once; the thresholds are then tuned on the calibration
part and judged on the held-out test part, so the reported numbers are not fitted to
the photos they describe.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

import numpy as np

from asdama_test.matcher import Candidate, Decision, Thresholds, Verdict, decide
from asdama_test.split import Query

# Showing the right card among several is half an answer: the buyer still has to pick.
_AMBIGUOUS_CREDIT: Final = 0.5
_MARGINS: Final = np.round(np.arange(0, 0.101, 0.005), 3)


class Outcome(StrEnum):
    """How one answer compares with the truth."""

    EXACT = "exact"
    AMBIGUOUS_HIT = "ambiguous_hit"
    WRONG = "wrong"
    MISSED = "missed"
    REJECTED = "rejected"
    FALSE_MATCH = "false_match"


@dataclass(frozen=True)
class RankedQuery:
    """A labelled query photo and the cards the index ranked for it."""

    query: Query
    ranking: tuple[Candidate, ...]


def judge(query: Query, decision: Decision) -> Outcome:
    """Classify an answer to a query photo."""
    shown = {candidate.nm_id for candidate in decision.candidates}
    if not query.in_base:
        return (
            Outcome.REJECTED
            if decision.verdict is Verdict.NOT_FOUND
            else Outcome.FALSE_MATCH
        )
    if decision.verdict is Verdict.NOT_FOUND:
        return Outcome.MISSED
    if query.nm_id not in shown:
        return Outcome.WRONG
    return Outcome.EXACT if decision.verdict is Verdict.FOUND else Outcome.AMBIGUOUS_HIT


@dataclass(frozen=True)
class Report:
    """Outcomes of a set of queries under one pair of thresholds."""

    thresholds: Thresholds
    outcomes: Counter[Outcome]
    in_base: int
    not_in_base: int
    top1: float
    top3: float

    @property
    def score(self) -> float:
        """Return the mean of the in-base and not-in-base success rates."""
        credit = (
            self.outcomes[Outcome.EXACT]
            + _AMBIGUOUS_CREDIT * self.outcomes[Outcome.AMBIGUOUS_HIT]
        )
        found_rate = credit / self.in_base if self.in_base else 0.0
        reject_rate = (
            self.outcomes[Outcome.REJECTED] / self.not_in_base
            if self.not_in_base
            else 0.0
        )
        return (found_rate + reject_rate) / 2

    def rate(self, outcome: Outcome) -> float:
        """Return the share of the relevant queries with this outcome.

        Relevant are the in-base queries for in-base outcomes, the others otherwise.
        """
        negative = outcome in {Outcome.REJECTED, Outcome.FALSE_MATCH}
        total = self.not_in_base if negative else self.in_base
        return self.outcomes[outcome] / total if total else 0.0


def report(ranked: Sequence[RankedQuery], thresholds: Thresholds) -> Report:
    """Judge every query under `thresholds`.

    Args:
        ranked: Queries with their rankings.
        thresholds: The decision thresholds to apply.
    """
    outcomes = Counter(judge(r.query, decide(r.ranking, thresholds)) for r in ranked)
    positives = [r for r in ranked if r.query.in_base]

    def hit_rate(k: int) -> float:
        hits = sum(r.query.nm_id in {c.nm_id for c in r.ranking[:k]} for r in positives)
        return hits / len(positives) if positives else 0.0

    return Report(
        thresholds=thresholds,
        outcomes=outcomes,
        in_base=len(positives),
        not_in_base=len(ranked) - len(positives),
        top1=hit_rate(1),
        top3=hit_rate(3),
    )


def calibrate(ranked: Sequence[RankedQuery]) -> Thresholds:
    """Return the thresholds with the best balanced score on `ranked`.

    Acceptance levels are tried halfway between the queries' best scores, which
    covers every distinct decision the data allows while keeping clear of the
    photos on either side. Of equally good thresholds the middle one is taken, for
    the same reason.
    """
    tops = np.unique([r.ranking[0].score for r in ranked if r.ranking])
    accepts = (
        np.round(np.convolve(tops, [0.5, 0.5], mode="valid"), 4)
        if len(tops) > 1
        else tops
    )
    scored = [
        (report(ranked, t).score, t)
        for t in (Thresholds(float(a), float(m)) for a in accepts for m in _MARGINS)
    ]
    best = max(score for score, _ in scored)
    tied = [t for score, t in scored if score == best]
    return tied[len(tied) // 2]
