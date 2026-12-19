"""Tests for judging answers, calibrating the thresholds and cross-validating."""

from dataclasses import replace
from pathlib import Path

import pytest

from asdama_test.evaluate import (
    CheckCount,
    Outcome,
    RankedQuery,
    blank_queries,
    calibrate,
    cross_validate,
    crowded_queries,
    edge_report,
    evaluate_split,
    fair,
    judge,
    report,
)
from asdama_test.index import build_index
from asdama_test.labels import PhotoLabel
from asdama_test.matcher import Candidate, Decision, Thresholds, Verdict
from asdama_test.search import PhotoRanking, Searcher, ToyRanking, checked
from asdama_test.split import Query, Split, make_split
from asdama_test.vision import PhotoEncoder
from tests.fakes import (
    ChoosyChecker,
    ColorEmbedder,
    FirstCardChecker,
    make_card,
    make_review,
    palette,
    write_dataset,
)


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


def test_judge_counts_the_received_card_shown_as_another_toy() -> None:
    """A photo answered toy by toy is found when any toy shows the received card."""
    main, other = decision(Verdict.FOUND, 2), decision(Verdict.AMBIGUOUS, 3, 1)

    assert judge(query(1, in_base=True), main, [other]) is Outcome.AMBIGUOUS_HIT
    assert judge(query(1, in_base=False), main, [other]) is Outcome.FALSE_MATCH


def test_judge_counts_a_card_of_the_same_product_as_found() -> None:
    """Another card selling the very same product is as right as the buyer's."""
    twin = query(1, in_base=True).model_copy(update={"same": (5,)})

    assert judge(twin, decision(Verdict.FOUND, 5)) is Outcome.EXACT
    assert judge(twin, decision(Verdict.FOUND, 6)) is Outcome.WRONG


def test_judge_counts_the_buyers_own_card_on_a_blank_photo_as_right() -> None:
    """A photo thought unrecognisable is right when its answer is the buyer's card."""
    blank = query(1, in_base=False)

    assert judge(blank, decision(Verdict.FOUND, 1)) is Outcome.EXACT
    assert judge(blank, decision(Verdict.AMBIGUOUS, 1, 2)) is Outcome.FALSE_MATCH
    assert judge(blank, decision(Verdict.FOUND, 2)) is Outcome.FALSE_MATCH


def ranked(nm_id: int, scores: tuple[float, ...], *, in_base: bool) -> RankedQuery:
    """Build a query whose ranking puts card `nm_id` first when it is in the base."""
    others = (nm for nm in range(100, 200) if nm != nm_id)
    first = nm_id if in_base else next(others)
    ids = [first, *(next(others) for _ in scores[1:])]
    candidates = tuple(map(Candidate, ids, scores, strict=True))
    whole = PhotoRanking(ToyRanking(None, candidates), (), (), detector_ran=False)
    return RankedQuery(query(nm_id, in_base=in_base), whole)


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


def test_calibrate_tunes_the_checked_thresholds_on_top_of_the_search() -> None:
    """Given the search's thresholds, only those on the checker's chances move."""
    queries = [
        replace(r, ranked=checked(r.ranked, [0.9 + r.query.nm_id / 100, 0.1]))
        for r in (ranked(nm, (0.5, 0.4), in_base=True) for nm in range(1, 6))
    ]
    queries += [
        replace(r, ranked=checked(r.ranked, [0.3 + r.query.nm_id / 100, 0.1]))
        for r in (ranked(nm, (0.5, 0.4), in_base=False) for nm in range(6, 11))
    ]
    base = Thresholds(0.45, 0.05)

    thresholds = calibrate(queries, base=base)

    assert (thresholds.accept, thresholds.margin) == (base.accept, base.margin)
    assert thresholds.checked is not None
    assert 0.4 < thresholds.checked.accept <= 0.91
    assert report(queries, thresholds).score == 1.0


def test_resampled_calibration_takes_the_level_most_samples_agree_on() -> None:
    """One stray photo can pull the whole-sample choice; the resampled median not."""
    queries = [ranked(nm, (0.9, 0.3), in_base=True) for nm in range(1, 21)]
    queries += [ranked(nm, (0.4, 0.3), in_base=False) for nm in range(21, 41)]
    # A photo outside the base that scores like the ones in it, and one inside it
    # that scores like the strangers: alone they decide where the plateau ends.
    queries += [ranked(41, (0.85, 0.3), in_base=False)]
    queries += [ranked(42, (0.45, 0.3), in_base=True)]

    once = calibrate(queries)
    resampled = calibrate(queries, resamples=50, seed=1)

    assert resampled.margin == once.margin
    assert 0.4 < resampled.accept < 0.9
    assert report(queries, resampled).score >= report(queries, once).score - 0.05
    assert calibrate(queries, resamples=50, seed=1) == resampled


def test_calibrate_prefers_a_checked_margin_when_it_costs_nothing() -> None:
    """The margin tie-break looks at the checked thresholds, not the fixed ones."""
    queries = [
        replace(r, ranked=checked(r.ranked, [0.95, 0.01]))
        for r in (ranked(nm, (0.5, 0.4), in_base=True) for nm in range(1, 6))
    ]
    queries += [
        replace(r, ranked=checked(r.ranked, [0.2, 0.01]))
        for r in (ranked(nm, (0.5, 0.4), in_base=False) for nm in range(6, 11))
    ]

    thresholds = calibrate(queries, base=Thresholds(0.45, 0.05))

    # Wider than the search's own grid, which stops at 0.1: chances sit near 0 or 1.
    assert thresholds.checked is not None
    assert thresholds.checked.margin == 0.5
    assert calibrate(queries, base=Thresholds(0.45, 0.05), resamples=5) == thresholds


def test_calibrate_with_no_checked_photo_keeps_the_search_thresholds() -> None:
    """Every check failing (a bad key, a dead proxy) leaves the search to answer."""
    queries = [ranked(nm, (0.9, 0.3), in_base=True) for nm in range(1, 6)]
    queries += [ranked(nm, (0.4, 0.3), in_base=False) for nm in range(6, 11)]
    base = Thresholds(0.45, 0.05, Thresholds(0.9, 0.1))

    assert calibrate(queries, base=base) == Thresholds(0.45, 0.05)
    assert calibrate(queries, base=base, resamples=5) == Thresholds(0.45, 0.05)


def test_evaluation_with_a_checker_keeps_the_search_alone_too(tmp_path: Path) -> None:
    """The checked answers are evaluated, and the search's own beside them."""
    cards = [make_card(nm, imt_id=nm % 3) for nm in range(1, 13)]
    reviews = [
        make_review(f"r{nm}-{i}", nm, nm % 3) for nm in range(1, 13) for i in range(2)
    ]
    colors = dict(zip(range(1, 13), palette(12), strict=True))
    layout = write_dataset(tmp_path, cards, reviews, colors)
    split = make_split(cards, reviews, layout, base_size=6)
    encoder = PhotoEncoder(ColorEmbedder(), None)
    index = build_index([c for c in cards if c.nm_id in split.base], layout, encoder)
    # The checker trusts the search's best card: the first one it is asked about.
    checker = FirstCardChecker()

    evaluation = evaluate_split(
        Searcher(encoder, index, checker=checker), split, layout.root
    )

    assert evaluation.searched is not None
    assert len(evaluation.searched) == len(evaluation.test)
    assert all(r.ranked.main.checked for r in evaluation.test)
    assert not any(r.ranked.main.checked for r in evaluation.searched)
    assert evaluation.thresholds.checked is not None
    assert len(checker.asked) == len(evaluation.calibration) + len(evaluation.test)
    assert evaluation.checks["test"] == CheckCount(len(evaluation.test), 0)
    assert set(evaluation.checks) == {"calibration", "test", "no_toy", "crowded"}


def test_evaluation_survives_a_checker_that_never_answers(tmp_path: Path) -> None:
    """With every check failed, the search answers alone; no photo counts as checked."""
    cards = [make_card(nm, imt_id=nm % 3) for nm in range(1, 13)]
    reviews = [
        make_review(f"r{nm}-{i}", nm, nm % 3) for nm in range(1, 13) for i in range(2)
    ]
    colors = dict(zip(range(1, 13), palette(12), strict=True))
    layout = write_dataset(tmp_path, cards, reviews, colors)
    split = make_split(cards, reviews, layout, base_size=6)
    encoder = PhotoEncoder(ColorEmbedder(), None)
    index = build_index([c for c in cards if c.nm_id in split.base], layout, encoder)
    checker = ChoosyChecker({}, fails=True)

    evaluation = evaluate_split(
        Searcher(encoder, index, checker=checker), split, layout.root
    )

    assert checker.asked
    assert evaluation.thresholds.checked is None
    assert evaluation.checks["calibration"] == CheckCount(
        0, len(evaluation.calibration)
    )
    assert evaluation.checks["test"] == CheckCount(0, len(evaluation.test))
    assert report(evaluation.test, evaluation.thresholds).in_base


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


def label(photo: str, verdict: str = "same", *, other_toys: bool = False) -> PhotoLabel:
    """Build a checked label of a photo of card 1."""
    return PhotoLabel.model_validate(
        {
            "photo": photo,
            "product": 1,
            "verdict": verdict,
            "packaged": False,
            "other_toys": other_toys,
            "agreed": True,
        }
    )


def test_fair_leaves_out_crowded_photos_of_toys_outside_the_base() -> None:
    """Another toy beside one outside the base may be in it: no answer is known."""
    outside = query(1, in_base=False)
    inside = query(1, in_base=True)
    crowded = {"1.webp": label("1.webp", other_toys=True)}

    assert fair([outside], crowded) == []
    assert fair([inside], crowded) == [inside]


def test_fair_keeps_photos_of_the_received_toy() -> None:
    """Photos of another toy or of no toy are not fair queries; unlabelled ones are."""
    queries = [query(nm, in_base=True) for nm in (1, 2, 3, 4)]
    labels = {
        "1.webp": label("1.webp"),
        "2.webp": label("2.webp", "different"),
        "3.webp": label("3.webp", "unusable"),
    }

    assert [q.nm_id for q in fair(queries, labels)] == [1, 4]
    assert fair(queries, {}) == queries


def test_blank_queries_are_photos_with_no_toy_to_find() -> None:
    """Every unusable photo becomes a query that must find nothing."""
    labels = {
        "raw/r1/0.webp": label("raw/r1/0.webp", "unusable"),
        "raw/r2/0.webp": label("raw/r2/0.webp"),
        "raw/r3/0.webp": label("raw/r3/0.webp", "unusable", other_toys=True),
    }

    (blank,) = blank_queries(labels)

    assert (blank.photo, blank.review_id) == ("raw/r1/0.webp", "r1")
    assert not blank.in_base


def with_label(r: RankedQuery, photo_label: PhotoLabel) -> RankedQuery:
    """Attach a checked label to a ranked query."""
    return RankedQuery(r.query, r.ranked, photo_label)


def test_edge_report_judges_several_toys_and_none() -> None:
    """Shares are of labelled photos: found among the toys, quiet when blank."""
    crowded = label("a", other_toys=True)
    found = with_label(ranked(1, (0.9, 0.2), in_base=True), crowded)
    missed = with_label(ranked(2, (0.3, 0.2), in_base=True), crowded)
    alone = with_label(ranked(3, (0.9, 0.2), in_base=True), label("c"))
    blank = ranked(4, (0.3, 0.2), in_base=False)

    edges = edge_report([found, missed, alone], [blank], Thresholds(0.5, 0.05))

    assert (edges.multi, edges.multi_found, edges.multi_items) == (2, 0.5, 0.5)
    assert (edges.single, edges.extra_items) == (1, 0.0)
    assert (edges.no_toy, edges.no_toy_quiet, edges.no_toy_flagged) == (1, 1.0, 0.0)
    assert (edges.no_toy_unclear, edges.toy_flagged, edges.toy_unclear) == (0, 0, 0)


def test_edge_report_counts_a_blank_photo_shown_its_own_card_as_quiet() -> None:
    """Only a card other than the buyer's is a wrong answer on a blank photo."""
    own = RankedQuery(
        query(1, in_base=False), ranked(1, (0.9, 0.2), in_base=True).ranked
    )
    other = ranked(2, (0.9, 0.2), in_base=False)

    edges = edge_report([], [own, other], Thresholds(0.5, 0.05))

    assert (edges.no_toy, edges.no_toy_quiet) == (2, 0.5)


def test_edge_report_counts_toys_too_murky_to_make_out() -> None:
    """A blank photo told unclear is credited; a toy photo told unclear is a cost."""
    murky = PhotoRanking(
        ToyRanking((0, 0, 1, 1), (Candidate(9, 0.3),)), (), ((0, 0, 1, 1),), True, 0.9
    )
    blank = RankedQuery(query(4, in_base=False), murky)
    toy = RankedQuery(query(3, in_base=True), murky, label("c"))
    clear = with_label(ranked(1, (0.9, 0.2), in_base=True), label("a"))

    edges = edge_report([toy, clear], [blank], Thresholds(0.5, 0.05))

    assert (edges.no_toy_unclear, edges.no_toy_flagged) == (1.0, 0.0)
    assert (edges.toy_unclear, edges.toy_flagged) == (0.5, 0.0)


def test_crowded_queries_skip_calibration_and_other_cards() -> None:
    """Crowded photos of base cards count, from the test part or from no part."""
    split = Split.model_validate(
        {
            "seed": 0,
            "base": [1, 2],
            "queries": [
                {**query(1, in_base=True).model_dump(), "part": "calibration"},
                {**query(2, in_base=True).model_dump(), "photo": "2-test.webp"},
            ],
            "reference": [],
        }
    )
    labels = {
        name: PhotoLabel.model_validate(
            {
                "photo": name,
                "product": product,
                "verdict": "same",
                "packaged": False,
                "other_toys": True,
                "agreed": True,
            }
        )
        for name, product in [
            ("1.webp", 1),
            ("2-test.webp", 2),
            ("r9/0.webp", 2),
            ("r8/0.webp", 3),
        ]
    }

    crowded = crowded_queries(split, labels)

    assert [q.photo for q in crowded] == ["2-test.webp", "r9/0.webp"]
    assert all(q.in_base for q in crowded)
