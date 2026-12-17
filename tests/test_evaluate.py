"""Tests for judging answers, calibrating the thresholds and cross-validating."""

from pathlib import Path

import pytest

from asdama_test.evaluate import (
    Outcome,
    RankedQuery,
    calibrate,
    cross_validate,
    judge,
    report,
)
from asdama_test.matcher import Candidate, Decision, Thresholds, Verdict
from asdama_test.split import Query
from asdama_test.vision import PhotoEncoder
from tests.fakes import ColorEmbedder, make_card, make_review, palette, write_dataset


def query(nm_id: int, *, in_base: bool) -> Query:
    """Build a query photo of card `nm_id`."""
    return Query(
        photo=f"{nm_id}.webp",
        review_id=f"r{nm_id}",
        nm_id=nm_id,
        in_base=in_base,
        sibling_in_base=False,
        part="test",
    )


def decision(verdict: Verdict, *nm_ids: int) -> Decision:
    """Build a decision showing these cards."""
    return Decision(verdict, tuple(Candidate(nm, 0.9) for nm in nm_ids))


@pytest.mark.parametrize(
    ("in_base", "answer", "outcome"),
    [
        (True, decision(Verdict.FOUND, 1), Outcome.EXACT),
        (True, decision(Verdict.AMBIGUOUS, 2, 1), Outcome.AMBIGUOUS_HIT),
        (True, decision(Verdict.FOUND, 2), Outcome.WRONG),
        (True, decision(Verdict.AMBIGUOUS, 2, 3), Outcome.WRONG),
        (True, decision(Verdict.NOT_FOUND), Outcome.MISSED),
        (False, decision(Verdict.NOT_FOUND), Outcome.REJECTED),
        (False, decision(Verdict.AMBIGUOUS, 2, 3), Outcome.FALSE_MATCH),
    ],
)
def test_judge(in_base: bool, answer: Decision, outcome: Outcome) -> None:
    """Each answer to a photo of card 1 gets the right outcome."""
    assert judge(query(1, in_base=in_base), answer) is outcome


def ranked(nm_id: int, scores: tuple[float, ...], *, in_base: bool) -> RankedQuery:
    """Build a query whose ranking puts card `nm_id` first when it is in the base."""
    others = (nm for nm in range(100, 200) if nm != nm_id)
    first = nm_id if in_base else next(others)
    ids = [first, *(next(others) for _ in scores[1:])]
    return RankedQuery(
        query(nm_id, in_base=in_base), tuple(map(Candidate, ids, scores, strict=True))
    )


def test_report_counts_outcomes_and_retrieval() -> None:
    """Rates are shares of the in-base or the not-in-base photos."""
    queries = [
        ranked(1, (0.9, 0.5), in_base=True),
        ranked(2, (0.9, 0.88), in_base=True),
        ranked(3, (0.4, 0.3), in_base=False),
        ranked(4, (0.8, 0.3), in_base=False),
    ]

    result = report(queries, Thresholds(accept=0.6, margin=0.05))

    assert result.rate(Outcome.EXACT) == result.rate(Outcome.AMBIGUOUS_HIT) == 0.5
    assert result.rate(Outcome.REJECTED) == result.rate(Outcome.FALSE_MATCH) == 0.5
    assert (result.top1, result.score) == (1.0, 0.625)


def test_calibrate_separates_matches_from_strangers() -> None:
    """When known photos score high and unknown ones low, both are answered right."""
    queries = [ranked(nm, (0.8 + nm / 100, 0.5), in_base=True) for nm in range(1, 6)]
    queries += [
        ranked(nm, (0.55 + nm / 100, 0.5), in_base=False) for nm in range(6, 11)
    ]

    thresholds = calibrate(queries)

    assert 0.65 < thresholds.accept <= 0.81
    assert report(queries, thresholds).score == 1.0


def test_calibrate_prefers_a_margin_when_it_costs_nothing() -> None:
    """Of equally good thresholds, the one that admits ambiguity wins."""
    queries = [ranked(nm, (0.9, 0.5), in_base=True) for nm in range(1, 6)]
    queries += [ranked(nm, (0.4, 0.3), in_base=False) for nm in range(6, 11)]

    assert calibrate(queries).margin == 0.1


def test_cross_validation_evaluates_one_split_per_seed(tmp_path: Path) -> None:
    """Every seed gets its own base and index, judged on both kinds of photo."""
    cards = [make_card(nm, imt_id=nm % 3) for nm in range(1, 13)]
    reviews = [
        make_review(f"r{nm}-{i}", nm, nm % 3) for nm in range(1, 7) for i in range(2)
    ]
    colors = dict(zip(range(1, 13), palette(12), strict=True))
    layout = write_dataset(tmp_path, cards, reviews, colors)

    runs = cross_validate(
        cards, reviews, layout, PhotoEncoder(ColorEmbedder(), None), [0, 1], base_size=6
    )

    assert [run.seed for run in runs] == [0, 1]
    assert all(run.test.in_base and run.test.not_in_base for run in runs)
    # Each toy has a colour of its own, so the right card always comes first.
    assert all(run.test.top1 == 1 for run in runs)
