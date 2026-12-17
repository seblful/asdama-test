"""Tests for the found / ambiguous / not found decision."""

import pytest

from asdama_test.matcher import Candidate, Thresholds, Verdict, decide

T = Thresholds(accept=0.6, margin=0.05)


def ranking(*scores: float) -> list[Candidate]:
    """Build a ranking of cards 1, 2, 3... with these scores."""
    return [Candidate(nm_id, score) for nm_id, score in enumerate(scores, 1)]


@pytest.mark.parametrize(
    ("scores", "verdict", "shown"),
    [
        ((0.9, 0.7, 0.6), Verdict.FOUND, [1]),
        ((0.9, 0.88, 0.7), Verdict.AMBIGUOUS, [1, 2]),
        ((0.9, 0.89, 0.88, 0.87), Verdict.AMBIGUOUS, [1, 2, 3]),
        ((0.59, 0.2), Verdict.NOT_FOUND, []),
        ((0.9,), Verdict.FOUND, [1]),
        ((), Verdict.NOT_FOUND, []),
    ],
    ids=[
        "clear-lead",
        "close-runner-up",
        "at-most-three",
        "below-accept",
        "single",
        "empty",
    ],
)
def test_decide(scores: tuple[float, ...], verdict: Verdict, shown: list[int]) -> None:
    """The verdict and the cards shown follow the two thresholds."""
    decision = decide(ranking(*scores), T)

    assert decision.verdict is verdict
    assert [c.nm_id for c in decision.candidates] == shown


def test_zero_margin_always_picks_the_best_card() -> None:
    """With no margin required, even a tie is an exact match on the first card."""
    decision = decide(ranking(0.9, 0.9), Thresholds(accept=0.5, margin=0))

    assert decision.verdict is Verdict.FOUND
    assert [c.nm_id for c in decision.candidates] == [1]
