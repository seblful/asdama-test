"""Measure the search on labelled review photos and calibrate its thresholds.

Every query photo is ranked once; the thresholds are then tuned on the calibration
part and judged on the held-out test part, so the reported numbers are not fitted to
the photos they describe. A test part holds under two hundred photos, so its score
moves by several points with the luck of the draw; repeating the whole evaluation
over splits sampled from several seeds shows by how much.

Checked labels, when there are any, keep the score to photos that show the toy the
buyer received, and test the edge cases apart: photos with other toys beside it, and
photos with no toy to recognise, which must find nothing.
"""

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final

import numpy as np

from asdama_test.dataset import Card, DataLayout, Review
from asdama_test.index import build_index
from asdama_test.labels import PhotoLabel
from asdama_test.logging import get_logger
from asdama_test.matcher import Candidate, Decision, Thresholds, Verdict
from asdama_test.search import (
    PhotoRanking,
    PhotoVerdict,
    Searcher,
    SearchResult,
    answer,
)
from asdama_test.split import Query, Split, make_split

if TYPE_CHECKING:
    from asdama_test.vision import PhotoEncoder

log = get_logger(__name__)

# Showing the right card among several is half an answer: the buyer still has to pick.
_AMBIGUOUS_CREDIT: Final = 0.5
_MARGINS: Final = np.round(np.arange(0, 0.101, 0.005), 3)
# A checker's chances sit near 0 or 1, so a margin within the search's grid never
# leaves two cards close enough to show both: the checked margin may go much wider.
_CHECKED_MARGINS: Final = np.round(np.arange(0, 0.501, 0.025), 3)
# About one photo's worth of balanced score on a calibration part of ~180 photos.
_TOLERANCE: Final = 0.01
# Bootstrap samples that choose the cut-off on the checker's chances, which jumps
# between 0.85 and 0.97 from one sample of calibration photos to the next.
CHECK_RESAMPLES: Final = 100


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
    """A labelled query photo and the cards the index ranked for it and its toys."""

    query: Query
    ranked: PhotoRanking
    label: PhotoLabel | None = None

    @property
    def ranking(self) -> tuple[Candidate, ...]:
        """Return the cards ranked for the photo as a whole."""
        return self.ranked.main.ranking

    def answer(self, thresholds: Thresholds) -> SearchResult:
        """Return the answer the search gives under `thresholds`."""
        return answer(self.ranked, thresholds)


def judge(query: Query, decision: Decision, others: Sequence[Decision] = ()) -> Outcome:
    """Classify an answer to a query photo.

    Args:
        query: The photo and the card its buyer received.
        decision: The answer about the photo's main toy.
        others: The answers about its other toys; the received card counts as found
            when one of them shows it, since the photo is then answered toy by toy.
    """
    if not query.in_base:
        if decision.verdict is Verdict.NOT_FOUND:
            return Outcome.REJECTED
        # A photo labelled as showing no toy to recognise, answered with exactly the
        # buyer's card, was recognisable after all: the shop got the right answer.
        shown = [candidate.nm_id for candidate in decision.candidates]
        found = decision.verdict is Verdict.FOUND
        return (
            Outcome.EXACT if found and shown == [query.nm_id] else Outcome.FALSE_MATCH
        )
    if decision.verdict is Verdict.NOT_FOUND:
        return Outcome.MISSED
    for toy in (decision, *others):
        if query.right & {candidate.nm_id for candidate in toy.candidates}:
            found = toy.verdict is Verdict.FOUND
            return Outcome.EXACT if found else Outcome.AMBIGUOUS_HIT
    return Outcome.WRONG


def judge_result(query: Query, result: SearchResult) -> Outcome:
    """Classify the answer about every toy of a query photo."""
    return judge(query, result.main.decision, [toy.decision for toy in result.others])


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
    outcomes = Counter(judge_result(r.query, r.answer(thresholds)) for r in ranked)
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


def calibrate(
    ranked: Sequence[RankedQuery],
    base: Thresholds | None = None,
    *,
    resamples: int = 0,
    seed: int = 0,
) -> Thresholds:
    """Return the thresholds that answer the calibration photos best.

    With `resamples`, the acceptance level is the median of those chosen on that many
    bootstrap samples of the photos, the margin staying the one the whole sample
    chose. One sample of ~150 photos can put the level anywhere on a wide plateau, a
    few photos deciding which end; the median of the resampled choices sits where
    most samples agree.

    Acceptance levels are tried halfway between the queries' best scores, which
    covers every distinct decision the data allows while keeping clear of the
    photos on either side. Thresholds within `_TOLERANCE` of the best score are
    equally good at this sample size; of those the widest margin is taken, since
    three cards that include the right one mislead less than one wrong card, and
    then the middle acceptance level.

    Args:
        ranked: The calibration queries with their rankings.
        base: The search's thresholds, already calibrated; given, only the
            thresholds on the checked chances are tuned, from the checked queries.
            With no checked query (every check failed), `base` comes back alone.
        resamples: How many bootstrap samples choose the acceptance level; none
            keeps the whole sample's choice.
        seed: Makes the resampling reproducible.
    """
    margins = _MARGINS if base is None else _CHECKED_MARGINS
    chosen = _calibrate_once(ranked, base, [float(m) for m in margins])
    if chosen is None:
        if base is None:
            msg = "no ranked photo to calibrate the thresholds on"
            raise ValueError(msg)
        # A bad key or a dead proxy fails every check; the search still answers.
        log.warning("no photo was checked, the checked thresholds stay unset")
        return replace(base, checked=None)
    if not resamples:
        return chosen
    margin = _own(chosen, base).margin
    rng = np.random.default_rng(seed)
    samples = (
        _calibrate_once(
            [ranked[i] for i in rng.integers(0, len(ranked), len(ranked))],
            base,
            (margin,),
        )
        for _ in range(resamples)
    )
    # When few photos were checked, a sample can hold none of them.
    accepts = [_own(t, base).accept for t in samples if t is not None]
    if not accepts:
        return chosen
    return _tuned(round(float(np.median(accepts)), 4), margin, base)


def _calibrate_once(
    ranked: Sequence[RankedQuery], base: Thresholds | None, margins: Sequence[float]
) -> Thresholds | None:
    """Return the thresholds that answer these photos best, of the margins given.

    None when no photo has a score to tune on.
    """
    tops = np.unique(
        [
            r.ranking[0].score
            for r in ranked
            if r.ranking and (base is None or r.ranked.main.checked)
        ]
    )
    if not len(tops):
        return None
    accepts = np.convolve(tops, [0.5, 0.5], mode="valid") if len(tops) > 1 else tops
    grid = [
        _tuned(round(float(a), 4), float(m), base) for a in accepts for m in margins
    ]
    scores = [report(ranked, thresholds).score for thresholds in grid]
    good = [
        t for t, s in zip(grid, scores, strict=True) if s >= max(scores) - _TOLERANCE
    ]
    widest = max(_own(t, base).margin for t in good)
    candidates = [t for t in good if _own(t, base).margin == widest]
    return candidates[len(candidates) // 2]


def _tuned(accept: float, margin: float, base: Thresholds | None) -> Thresholds:
    """Return the thresholds to try: the search's, or the base's with these checked."""
    if base is None:
        return Thresholds(accept, margin)
    return Thresholds(base.accept, base.margin, Thresholds(accept, margin))


def _own(thresholds: Thresholds, base: Thresholds | None) -> Thresholds:
    """Return the thresholds being tuned: the checked ones when `base` is fixed."""
    if base is None or thresholds.checked is None:
        return thresholds
    return thresholds.checked


@dataclass(frozen=True)
class EdgeReport:
    """How the answers cope with photos of several toys and photos of none.

    Args:
        single: Labelled photos of one toy alone.
        extra_items: Share of `single` that were given a second, made-up toy.
        multi: Labelled in-base photos with other toys beside the received one.
        multi_found: Share of `multi` whose received card is among the answers.
        multi_items: Mean number of toys answered on `multi`.
        no_toy: Photos with no toy to recognise.
        no_toy_quiet: Share of `no_toy` shown no card but the buyer's own.
        no_toy_flagged: Share of `no_toy` reported as having no toy.
        no_toy_unclear: Share of `no_toy` reported as a toy that cannot be made out.
        toy_flagged: Share of labelled photos of a toy reported as having none.
        toy_unclear: Share of labelled photos of a toy reported as one that cannot
            be made out.
    """

    single: int
    extra_items: float
    multi: int
    multi_found: float
    multi_items: float
    no_toy: int
    no_toy_quiet: float
    no_toy_flagged: float
    no_toy_unclear: float
    toy_flagged: float
    toy_unclear: float


def edge_report(
    ranked: Sequence[RankedQuery],
    no_toy: Sequence[RankedQuery],
    thresholds: Thresholds,
    crowded: Sequence[RankedQuery] | None = None,
) -> EdgeReport:
    """Judge the per-toy answers on labelled photos.

    Args:
        ranked: Labelled queries; those without a label are skipped.
        no_toy: Photos with nothing to recognise.
        thresholds: The decision thresholds to apply.
        crowded: Photos of base cards with other toys beside; by default the
            labelled queries that show other toys.
    """
    single = [r for r in ranked if r.label and not r.label.other_toys]
    pool = ranked if crowded is None else crowded
    multi = [r for r in pool if r.label and r.label.other_toys and r.query.in_base]

    def shown(result: SearchResult) -> set[int]:
        return {c.nm_id for toy in result.answers for c in toy.decision.candidates}

    single_results = [r.answer(thresholds) for r in single]
    multi_results = [r.answer(thresholds) for r in multi]
    blank_results = [r.answer(thresholds) for r in no_toy]
    toy_results = [*single_results, *multi_results]

    def told(results: Sequence[SearchResult], verdict: PhotoVerdict) -> float:
        return _share(result.verdict is verdict for result in results)

    return EdgeReport(
        single=len(single),
        extra_items=_share(bool(result.others) for result in single_results),
        multi=len(multi),
        multi_found=_share(
            bool(r.query.right & shown(result))
            for r, result in zip(multi, multi_results, strict=True)
        ),
        multi_items=(
            sum(len(result.answers) for result in multi_results) / len(multi)
            if multi
            else 0.0
        ),
        no_toy=len(no_toy),
        no_toy_quiet=_share(
            shown(result) <= {r.query.nm_id}
            for r, result in zip(no_toy, blank_results, strict=True)
        ),
        no_toy_flagged=told(blank_results, PhotoVerdict.NO_TOY),
        no_toy_unclear=told(blank_results, PhotoVerdict.UNCLEAR),
        toy_flagged=told(toy_results, PhotoVerdict.NO_TOY),
        toy_unclear=told(toy_results, PhotoVerdict.UNCLEAR),
    )


def _share(flags: Iterable[bool]) -> float:
    values = list(flags)
    return sum(values) / len(values) if values else 0.0


def rank_queries(
    searcher: Searcher,
    root: Path,
    queries: Sequence[Query],
    labels: Mapping[str, PhotoLabel] | None = None,
) -> list[RankedQuery]:
    """Rank the cards for every query photo.

    Args:
        searcher: Embeds the photos and ranks the cards.
        root: The data directory the query paths are relative to.
        queries: The labelled photos.
        labels: Checked labels by photo, attached to the queries they describe.
    """
    rankings = searcher.rank_all([root / query.photo for query in queries])
    labels = labels or {}
    return [
        RankedQuery(query, ranking, labels.get(query.photo))
        for query, ranking in zip(queries, rankings, strict=True)
    ]


def fair(queries: Sequence[Query], labels: Mapping[str, PhotoLabel]) -> list[Query]:
    """Keep the photos that show the toy the buyer received; all without labels.

    A photo of a toy outside the base that shows other toys too is left out: one of
    them may be in the base, so neither "not found" nor a card is known to be right.
    """
    return [
        query
        for query in queries
        if (label := labels.get(query.photo)) is None
        or (label.verdict == "same" and (query.in_base or not label.other_toys))
    ]


def blank_queries(labels: Mapping[str, PhotoLabel]) -> list[Query]:
    """Return the labelled photos with no toy to recognise, as queries to reject.

    None of them is ever a calibration query, so they test the thresholds fairly.
    Photos that show other toys are left out, since one of those may be in the base.
    """
    return [
        Query(
            photo=label.photo,
            review_id=Path(label.photo).parent.name,
            nm_id=label.product,
            in_base=False,
            sibling_in_base=False,
            part="test",
        )
        for label in labels.values()
        # Beside other toys, a card may be right for one of them.
        if label.verdict == "unusable" and not label.other_toys
    ]


def crowded_queries(split: Split, labels: Mapping[str, PhotoLabel]) -> list[Query]:
    """Return labelled photos of base cards with other toys beside them.

    A test part holds few such photos, so photos that were never queries count too;
    only calibration photos are left out, though thresholds are all they tune.
    """
    base = set(split.base)
    calibration = {query.photo for query in split.part("calibration")}
    test = {query.photo: query for query in split.part("test")}
    return [
        test.get(label.photo)
        or Query(
            photo=label.photo,
            review_id=Path(label.photo).parent.name,
            nm_id=label.product,
            in_base=True,
            sibling_in_base=False,
            part="test",
        )
        for label in labels.values()
        if label.verdict == "same"
        and label.other_toys
        and label.product in base
        and label.photo not in calibration
    ]


@dataclass(frozen=True)
class CheckCount:
    """How many photos of a part the checker answered, and how many it failed."""

    checked: int
    unchecked: int

    @classmethod
    def of(cls, ranked: Sequence[RankedQuery]) -> CheckCount:
        """Count the photos whose main toy the checker rescored."""
        done = sum(r.ranked.main.checked for r in ranked)
        return cls(done, len(ranked) - done)


@dataclass(frozen=True)
class Evaluation:
    """Both parts of a split ranked, and the thresholds its calibration part chose.

    Args:
        calibration: The calibration photos that show the received toy.
        test: The test photos that show the received toy.
        thresholds: What the calibration photos chose.
        no_toy: Labelled photos with no toy to recognise.
        crowded: Labelled photos of base cards with other toys beside them.
        searched: The test photos as the search alone ranked them, when a checker
            rescored the rankings above; None without a checker.
        checks: For each part, how many photos the checker answered and how many
            fell back to the search alone; empty without a checker.
    """

    calibration: list[RankedQuery]
    test: list[RankedQuery]
    thresholds: Thresholds
    no_toy: list[RankedQuery]
    crowded: list[RankedQuery]
    searched: list[RankedQuery] | None = None
    checks: Mapping[str, CheckCount] = field(default_factory=dict)

    def edges(self, thresholds: Thresholds | None = None) -> EdgeReport:
        """Return how the test answers cope with several toys and with none."""
        chosen = thresholds or self.thresholds
        return edge_report(self.test, self.no_toy, chosen, self.crowded)


def evaluate_split(
    searcher: Searcher,
    split: Split,
    root: Path,
    labels: Mapping[str, PhotoLabel] | None = None,
) -> Evaluation:
    """Rank both parts of the split and calibrate the thresholds on the first.

    With a checker, the search's thresholds are calibrated first, on its own
    rankings; the checker then rescores every photo's best cards, and the thresholds
    on its chances are calibrated on the same calibration photos. When no
    calibration photo got an answer, there is nothing to decide chances by, and
    every part is answered by the search alone.

    Args:
        searcher: Searches the split's base.
        split: The labelled query photos.
        root: The data directory the query paths are relative to.
        labels: Checked labels: photos that do not show the received toy are left
            out, and those with no toy at all are checked apart.
    """
    labels = labels or {}
    parts = (fair(split.part(name), labels) for name in ("calibration", "test"))
    calibration, test = (rank_queries(searcher, root, part, labels) for part in parts)
    no_toy = rank_queries(searcher, root, blank_queries(labels), labels)
    crowded = rank_queries(searcher, root, crowded_queries(split, labels), labels)
    thresholds = calibrate(calibration)
    if searcher.checker is None:
        return Evaluation(calibration, test, thresholds, no_toy, crowded)
    parts = {
        "calibration": calibration,
        "test": test,
        "no_toy": no_toy,
        "crowded": crowded,
    }
    rescored = {name: check_queries(searcher, root, p) for name, p in parts.items()}
    checks = {name: CheckCount.of(part) for name, part in rescored.items()}
    tuned = calibrate(
        rescored["calibration"], base=thresholds, resamples=CHECK_RESAMPLES
    )
    if tuned.checked is None:
        return Evaluation(calibration, test, tuned, no_toy, crowded, test, checks)
    return Evaluation(
        rescored["calibration"],
        rescored["test"],
        tuned,
        rescored["no_toy"],
        rescored["crowded"],
        test,
        checks,
    )


def check_queries(
    searcher: Searcher, root: Path, ranked: Sequence[RankedQuery]
) -> list[RankedQuery]:
    """Have the searcher's checker rescore every query's best cards.

    Args:
        searcher: Holds the checker.
        root: The data directory the query paths are relative to.
        ranked: The queries as the search ranked them.
    """
    photos = [root / r.query.photo for r in ranked]
    rankings = searcher.check_all(photos, [r.ranked for r in ranked])
    unchecked = sum(not k.main.checked for k in rankings)
    log.info("cards checked", photos=len(ranked), unchecked=unchecked)
    return [replace(r, ranked=k) for r, k in zip(ranked, rankings, strict=True)]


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
    labels: Mapping[str, PhotoLabel] | None = None,
    same: Sequence[Collection[int]] = (),
) -> list[SplitRun]:
    """Evaluate the search on a fresh split, base and index for every seed.

    Args:
        cards: The whole catalog.
        reviews: Every collected review.
        layout: Where the photos are on disk.
        encoder: How photos become vectors; it embeds a photo shared by splits once.
        seeds: One split is sampled from each.
        base_size: How many cards go into each test base.
        labels: Checked labels; photos that do not show the received toy are left out.
        same: Groups of cards that sell one product.
    """
    runs = []
    for seed in seeds:
        split = make_split(
            cards, reviews, layout, base_size=base_size, seed=seed
        ).merged(same)
        in_base = set(split.base)
        base = [card for card in cards if card.nm_id in in_base]
        reference = [layout.root / photo for photo in split.reference]
        index = build_index(base, layout, encoder, reference)
        searcher = Searcher(encoder, index)
        evaluation = evaluate_split(searcher, split, layout.root, labels)
        run = SplitRun(
            seed,
            report(evaluation.calibration, evaluation.thresholds),
            report(evaluation.test, evaluation.thresholds),
        )
        log.info("split evaluated", seed=seed, test_score=round(run.test.score, 3))
        runs.append(run)
    return runs
