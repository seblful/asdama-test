"""Measure the search on labelled review photos and calibrate its thresholds.

Every query photo is ranked once; the thresholds are then tuned on the calibration
part and judged on the held-out test part, so the reported numbers are not fitted to
the photos they describe. A test part holds under two hundred photos, so its score
moves by several points with the luck of the draw; repeating the whole evaluation
over splits sampled from several seeds shows by how much.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final

import numpy as np

from asdama_test.dataset import Card, DataLayout, Review
from asdama_test.index import build_index
from asdama_test.logging import get_logger
from asdama_test.matcher import Candidate, Decision, Thresholds, Verdict, decide
from asdama_test.search import Searcher
from asdama_test.split import Query, Split, make_split

if TYPE_CHECKING:
    from asdama_test.vision import PhotoEncoder

log = get_logger(__name__)

# Showing the right card among several is half an answer: the buyer still has to pick.
_AMBIGUOUS_CREDIT: Final = 0.5
_MARGINS: Final = np.round(np.arange(0, 0.101, 0.005), 3)
# About one photo's worth of balanced score on a calibration part of ~180 photos.
_TOLERANCE: Final = 0.01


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
    """Return the thresholds that answer the calibration photos best.

    Acceptance levels are tried halfway between the queries' best scores, which
    covers every distinct decision the data allows while keeping clear of the
    photos on either side. Thresholds within `_TOLERANCE` of the best score are
    equally good at this sample size; of those the widest margin is taken, since
    three cards that include the right one mislead less than one wrong card, and
    then the middle acceptance level.
    """
    tops = np.unique([r.ranking[0].score for r in ranked if r.ranking])
    accepts = np.convolve(tops, [0.5, 0.5], mode="valid") if len(tops) > 1 else tops
    grid = [Thresholds(round(float(a), 4), float(m)) for a in accepts for m in _MARGINS]
    scores = [report(ranked, thresholds).score for thresholds in grid]
    good = [
        t for t, s in zip(grid, scores, strict=True) if s >= max(scores) - _TOLERANCE
    ]
    widest = max(t.margin for t in good)
    candidates = [t for t in good if t.margin == widest]
    return candidates[len(candidates) // 2]


def rank_queries(
    searcher: Searcher, root: Path, queries: Sequence[Query]
) -> list[RankedQuery]:
    """Rank the cards for every query photo.

    Args:
        searcher: Embeds the photos and ranks the cards.
        root: The data directory the query paths are relative to.
        queries: The labelled photos.
    """
    rankings = searcher.rank_all([root / query.photo for query in queries])
    return [
        RankedQuery(query, tuple(ranking))
        for query, ranking in zip(queries, rankings, strict=True)
    ]


@dataclass(frozen=True)
class Evaluation:
    """Both parts of a split ranked, and the thresholds its calibration part chose."""

    calibration: list[RankedQuery]
    test: list[RankedQuery]
    thresholds: Thresholds


def evaluate_split(searcher: Searcher, split: Split, root: Path) -> Evaluation:
    """Rank both parts of the split and calibrate the thresholds on the first.

    Args:
        searcher: Searches the split's base.
        split: The labelled query photos.
        root: The data directory the query paths are relative to.
    """
    calibration = rank_queries(searcher, root, split.part("calibration"))
    test = rank_queries(searcher, root, split.part("test"))
    return Evaluation(calibration, test, calibrate(calibration))


@dataclass(frozen=True)
class SplitRun:
    """How the thresholds one split calibrated did on both of its parts."""

    seed: int
    calibration: Report
    test: Report


def cross_validate(
    cards: Sequence[Card],
    reviews: Sequence[Review],
    layout: DataLayout,
    encoder: PhotoEncoder,
    seeds: Iterable[int],
    *,
    base_size: int = 150,
) -> list[SplitRun]:
    """Evaluate the search on a fresh split, base and index for every seed.

    Args:
        cards: The whole catalog.
        reviews: Every collected review.
        layout: Where the photos are on disk.
        encoder: How photos become vectors; it embeds a photo shared by splits once.
        seeds: One split is sampled from each.
        base_size: How many cards go into each test base.
    """
    runs = []
    for seed in seeds:
        split = make_split(cards, reviews, layout, base_size=base_size, seed=seed)
        in_base = set(split.base)
        base = [card for card in cards if card.nm_id in in_base]
        reference = [layout.root / photo for photo in split.reference]
        index = build_index(base, layout, encoder, reference)
        evaluation = evaluate_split(Searcher(encoder, index), split, layout.root)
        run = SplitRun(
            seed,
            report(evaluation.calibration, evaluation.thresholds),
            report(evaluation.test, evaluation.thresholds),
        )
        log.info("split evaluated", seed=seed, test_score=round(run.test.score, 3))
        runs.append(run)
    return runs
