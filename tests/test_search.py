"""Tests for finding the toys of a photo in the catalog index."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from asdama_test.clarity import ClarityProbe
from asdama_test.dataset import DataLayout
from asdama_test.images import Box
from asdama_test.index import build_index
from asdama_test.matcher import Candidate, Decision, Thresholds, Verdict
from asdama_test.search import (
    PhotoRanking,
    PhotoVerdict,
    Searcher,
    SearchResult,
    ToyAnswer,
    ToyRanking,
    answer,
    checked,
)
from asdama_test.vision import PhotoEncoder, ToyDetector
from tests.fakes import (
    ChoosyChecker,
    ColorEmbedder,
    HalvesDetector,
    make_card,
    save_photo,
)

RED, BLUE, GREEN = (255, 0, 0), (0, 0, 255), (0, 255, 0)
LOOSE = Thresholds(0, 0.1)


class BlindDetector:
    """A detector that never sees a toy."""

    name = "fake/blind"

    def boxes(self, image: Image.Image) -> list[Box]:
        """Return no boxes."""
        return []


def searcher_with(tmp_path: Path, detector: ToyDetector | None) -> Searcher:
    """Index a red card and a blue card, searched with `detector`."""
    layout = DataLayout(tmp_path)
    save_photo(layout.card_photo(1, 1), RED)
    save_photo(layout.card_photo(2, 1), BLUE)
    encoder = PhotoEncoder(ColorEmbedder(), detector)
    return Searcher(encoder, build_index([make_card(1), make_card(2)], layout, encoder))


@pytest.fixture
def searcher(tmp_path: Path) -> Searcher:
    """Search with a detector that finds two toys: the halves of the photo."""
    return searcher_with(tmp_path, HalvesDetector())


def two_toys(left: tuple[int, int, int], right: tuple[int, int, int]) -> Image.Image:
    """Return a photo whose halves show toys of two colours."""
    photo = Image.new("RGB", (40, 20), left)
    photo.paste(right, (20, 0, 40, 20))
    return photo


def test_search_finds_the_card_and_where_the_toys_are(searcher: Searcher) -> None:
    """A photo of the red toy finds the red card and reports the detector's boxes."""
    result = searcher.search(Image.new("RGB", (40, 20), RED), LOOSE)

    assert result.verdict is PhotoVerdict.FOUND
    assert [c.nm_id for c in result.main.decision.candidates] == [1]
    assert [c.nm_id for c in result.main.ranking] == [1, 2]
    assert result.boxes == ((0, 0, 20, 20), (20, 0, 40, 20))
    assert (result.others, result.unmatched) == ((), ())


def test_search_below_the_threshold_finds_nothing(searcher: Searcher) -> None:
    """The ranking is kept even when no card is close enough to be the answer."""
    result = searcher.search(Image.new("RGB", (40, 20), RED), Thresholds(4, 0.1))

    assert result.verdict is PhotoVerdict.NOT_FOUND
    assert result.main.ranking[0].nm_id == 1
    assert result.answers == ()


def test_two_different_toys_get_a_card_each(searcher: Searcher) -> None:
    """A red and a blue toy are two answers, not one answer torn between two cards."""
    result = searcher.search(two_toys(RED, BLUE), LOOSE)

    assert result.verdict is PhotoVerdict.FOUND
    cards = [toy.decision.candidates for toy in result.answers]
    assert sorted(c.nm_id for found in cards for c in found) == [1, 2]
    assert all(toy.decision.verdict is Verdict.FOUND for toy in result.answers)
    assert {toy.box for toy in result.answers} == {(0, 0, 20, 20), (20, 0, 40, 20)}


def test_a_photo_without_a_toy_says_so(tmp_path: Path) -> None:
    """A detector that sees nothing and a photo that matches nothing mean no toy."""
    result = searcher_with(tmp_path, BlindDetector()).search(
        Image.new("RGB", (40, 20), GREEN), Thresholds(4, 0.1)
    )

    assert result.verdict is PhotoVerdict.NO_TOY
    assert result.answers == ()


def test_without_a_detector_nothing_is_claimed_about_toys(tmp_path: Path) -> None:
    """With no detector looking, a photo that matches nothing is only not found."""
    result = searcher_with(tmp_path, None).search(
        Image.new("RGB", (40, 20), GREEN), Thresholds(4, 0.1)
    )

    assert result.verdict is PhotoVerdict.NOT_FOUND


def test_a_toy_found_without_a_detector_is_found(tmp_path: Path) -> None:
    """The whole photo can match a card even when the detector sees no toy."""
    result = searcher_with(tmp_path, BlindDetector()).search(
        Image.new("RGB", (40, 20), RED), LOOSE
    )

    assert result.verdict is PhotoVerdict.FOUND
    assert result.main.box is None


def ranking(*pairs: tuple[int, float]) -> tuple[Candidate, ...]:
    """Build a ranking from (card, score) pairs."""
    return tuple(Candidate(nm_id, score) for nm_id, score in pairs)


def test_a_rival_that_is_another_toy_leaves_the_main_answer() -> None:
    """The main toy was torn between cards 1 and 2, but card 2 is the other toy."""
    ranked = PhotoRanking(
        main=ToyRanking((0, 0, 10, 10), ranking((1, 0.9), (2, 0.88), (3, 0.1))),
        toys=(ToyRanking((20, 0, 30, 10), ranking((2, 0.8), (1, 0.2))),),
        boxes=((0, 0, 10, 10), (20, 0, 30, 10)),
        detector_ran=True,
    )

    result = answer(ranked, Thresholds(0.5, 0.05))

    assert result.main.decision.verdict is Verdict.FOUND
    assert [c.nm_id for c in result.main.decision.candidates] == [1]
    assert [toy.decision.candidates[0].nm_id for toy in result.others] == [2]


def test_a_toy_found_alone_leads_when_the_photo_matches_nothing() -> None:
    """Other toys can dilute the photo's match; the toy that matches leads."""
    ranked = PhotoRanking(
        main=ToyRanking((0, 0, 10, 10), ranking((1, 0.3))),
        toys=(
            ToyRanking((20, 0, 30, 10), ranking((2, 0.7), (1, 0.1))),
            ToyRanking((40, 0, 50, 10), ranking((3, 0.2))),
        ),
        boxes=((0, 0, 10, 10), (20, 0, 30, 10), (40, 0, 50, 10)),
        detector_ran=True,
    )

    result = answer(ranked, Thresholds(0.5, 0.05))

    assert result.verdict is PhotoVerdict.FOUND
    assert result.main.box == (20, 0, 30, 10)
    assert result.others == ()
    assert result.unmatched == ((0, 0, 10, 10), (40, 0, 50, 10))


def test_the_same_card_twice_is_one_answer() -> None:
    """Two toys whose best card is the main toy's add nothing new."""
    ranked = PhotoRanking(
        main=ToyRanking(None, ranking((1, 0.9))),
        toys=(
            ToyRanking((0, 0, 10, 10), ranking((1, 0.8))),
            ToyRanking((20, 0, 30, 10), ranking((1, 0.7))),
        ),
        boxes=((0, 0, 10, 10), (20, 0, 30, 10)),
        detector_ran=True,
    )

    result = answer(ranked, Thresholds(0.5, 0.05))

    assert (len(result.answers), result.unmatched) == (1, ())


def test_a_box_inside_a_claimed_toy_is_part_of_it() -> None:
    """A head inside the main toy never becomes a second toy, matched or not."""
    ranked = PhotoRanking(
        main=ToyRanking((0, 0, 30, 30), ranking((1, 0.9))),
        toys=(
            ToyRanking((5, 5, 15, 15), ranking((2, 0.8))),
            ToyRanking((10, 10, 20, 20), ranking((3, 0.1))),
        ),
        boxes=((0, 0, 30, 30), (5, 5, 15, 15), (10, 10, 20, 20)),
        detector_ran=True,
    )

    result = answer(ranked, Thresholds(0.5, 0.05))

    assert (result.others, result.unmatched) == ((), ())


def test_the_better_match_claims_a_box_first() -> None:
    """Of two nested boxes, the one matching a card more closely is the toy."""
    ranked = PhotoRanking(
        main=ToyRanking((0, 0, 10, 10), ranking((1, 0.9))),
        toys=(
            ToyRanking((20, 0, 50, 30), ranking((3, 0.2))),
            ToyRanking((25, 5, 35, 15), ranking((2, 0.8))),
        ),
        boxes=((0, 0, 10, 10), (20, 0, 50, 30), (25, 5, 35, 15)),
        detector_ran=True,
    )

    result = answer(ranked, Thresholds(0.5, 0.05))

    assert [toy.box for toy in result.others] == [(25, 5, 35, 15)]
    assert result.unmatched == ()


NOTHING = ToyAnswer(None, Decision(Verdict.NOT_FOUND, ()), ())
BOX = (0, 0, 10, 10)


@pytest.mark.parametrize(
    ("boxes", "unclear", "verdict"),
    [
        ((BOX,), 0.9, PhotoVerdict.UNCLEAR),
        ((BOX,), 0.1, PhotoVerdict.NOT_FOUND),
        ((BOX,), None, PhotoVerdict.NOT_FOUND),
        ((), 0.9, PhotoVerdict.NO_TOY),
        ((), None, PhotoVerdict.NO_TOY),
        ((), 0.1, PhotoVerdict.NOT_FOUND),
    ],
)
def test_matching_nothing_is_told_apart_by_the_probe(
    boxes: tuple[Box, ...], unclear: float | None, verdict: PhotoVerdict
) -> None:
    """A murky toy cannot be made out; a clear photo the detector missed has a toy."""
    result = SearchResult(NOTHING, boxes=boxes, detector_ran=True, unclear=unclear)

    assert result.verdict is verdict


def test_a_found_card_is_never_hidden_by_the_probe() -> None:
    """The probe only speaks when no card matched."""
    found = ToyAnswer(
        BOX, Decision(Verdict.FOUND, ranking((1, 0.9))), ranking((1, 0.9))
    )

    result = SearchResult(found, boxes=(BOX,), detector_ran=True, unclear=0.99)

    assert result.verdict is PhotoVerdict.FOUND


def test_the_searcher_asks_the_probe_about_the_whole_photo(tmp_path: Path) -> None:
    """A probe that finds red murky makes a red photo that matches nothing unclear."""
    plain = searcher_with(tmp_path, HalvesDetector())
    probe = ClarityProbe("fake/color", np.array([20.0, -20.0, -20.0], np.float32), 0.0)
    searcher = Searcher(plain.encoder, plain.index, probe)

    red = searcher.search(Image.new("RGB", (40, 20), RED), Thresholds(4, 0.1))
    blue = searcher.search(Image.new("RGB", (40, 20), BLUE), Thresholds(4, 0.1))

    assert red.verdict is PhotoVerdict.UNCLEAR
    assert blue.verdict is PhotoVerdict.NOT_FOUND


def test_an_index_of_another_detector_is_refused(searcher: Searcher) -> None:
    """Crops of another detector's boxes make other vectors, whatever its file name."""
    index = replace(searcher.index, detector="0123456789ab")

    with pytest.raises(ValueError, match="detector 0123456789ab"):
        Searcher(searcher.encoder, index)


def test_an_index_that_predates_the_detector_record_is_still_read(
    searcher: Searcher,
) -> None:
    """An index saved before it named its detector loads, so a demo keeps running."""
    index = replace(searcher.index, detector=None)

    assert Searcher(searcher.encoder, index).index.detector is None
    assert searcher.index.detector == "fake/halves"


def test_a_probe_for_another_model_is_refused(searcher: Searcher) -> None:
    """Its weights read vectors of another model, so its chances would mean nothing."""
    probe = ClarityProbe("another/model", np.zeros(3, np.float32), 0.0)

    with pytest.raises(ValueError, match="retrain"):
        Searcher(searcher.encoder, searcher.index, probe)


CHECKED = Thresholds(0, 0.1, Thresholds(0.9, 0.1))


def ranked_photo(*scores: tuple[int, float]) -> PhotoRanking:
    """Return a photo ranked as a whole, with no toys detected."""
    ranking = tuple(Candidate(nm_id, score) for nm_id, score in scores)
    return PhotoRanking(ToyRanking(None, ranking), (), (), detector_ran=False)


def test_checked_ranks_the_best_cards_by_chance() -> None:
    """The checker's chances replace the similarities of the cards it was asked."""
    photo = ranked_photo((1, 0.8), (2, 0.7), (3, 0.6), (4, 0.5))

    rescored = checked(photo, [0.1, 0.95, 0.3])

    assert rescored.main.checked
    assert rescored.main.ranking == (
        Candidate(2, 0.95),
        Candidate(3, 0.3),
        Candidate(1, 0.1),
    )


@pytest.mark.parametrize(
    ("chances", "verdict"),
    [
        ((0.95, 0.2), PhotoVerdict.FOUND),
        ((0.95, 0.9), PhotoVerdict.AMBIGUOUS),
        ((0.6, 0.2), PhotoVerdict.NOT_FOUND),
    ],
    ids=["sure", "torn", "unsure"],
)
def test_checked_cards_are_decided_by_their_own_thresholds(
    chances: tuple[float, float], verdict: PhotoVerdict
) -> None:
    """Chances meet the checker's thresholds, whatever the search's would say."""
    photo = checked(ranked_photo((1, 0.8), (2, 0.1)), chances)

    result = answer(photo, CHECKED)

    assert result.verdict is verdict
    assert result.main.checked


def test_checked_cards_need_thresholds_for_chances() -> None:
    """Deciding chances by similarity thresholds is a mistake, not a quiet answer."""
    photo = checked(ranked_photo((1, 0.8)), [0.95])

    with pytest.raises(ValueError, match="thresholds for the chances"):
        answer(photo, LOOSE)


def test_searcher_has_the_checker_decide_the_main_toy(tmp_path: Path) -> None:
    """The checker can overrule the search: the blue card is its pick for a red toy."""
    checker = ChoosyChecker({2: 0.97, 1: 0.2})
    searcher = replace(searcher_with(tmp_path, None), checker=checker)

    result = searcher.search(Image.new("RGB", (40, 20), RED), CHECKED)

    assert checker.asked == [(1, 2)]
    assert result.verdict is PhotoVerdict.FOUND
    assert [c.nm_id for c in result.main.decision.candidates] == [2]


def test_searcher_answers_alone_when_the_checker_fails(tmp_path: Path) -> None:
    """A failed check leaves the search's own ranking and thresholds to answer."""
    checker = ChoosyChecker({}, fails=True)
    searcher = replace(searcher_with(tmp_path, None), checker=checker)

    result = searcher.search(Image.new("RGB", (40, 20), RED), CHECKED)

    assert not result.main.checked
    assert [c.nm_id for c in result.main.decision.candidates] == [1]


def test_searcher_can_search_without_the_check(tmp_path: Path) -> None:
    """Warming up asks the checker nothing."""
    checker = ChoosyChecker({1: 0.97})
    searcher = replace(searcher_with(tmp_path, None), checker=checker)

    searcher.search(Image.new("RGB", (40, 20), RED), CHECKED, check=False)

    assert checker.asked == []


def test_another_toy_cannot_bring_back_a_card_the_checker_turned_down() -> None:
    """A box matched by similarity alone does not overrule the checker on its card."""
    left, right = (0, 0, 10, 10), (10, 0, 20, 10)
    main = ToyRanking(left, (Candidate(1, 0.8), Candidate(2, 0.5)))
    same = ToyRanking(right, (Candidate(1, 0.9), Candidate(2, 0.4)))
    photo = PhotoRanking(main, (same,), (left, right), detector_ran=True)

    result = answer(checked(photo, [0.2, 0.1]), CHECKED)

    assert result.verdict is PhotoVerdict.NOT_FOUND
    assert result.answers == ()


def test_another_toy_of_a_card_not_judged_is_still_answered() -> None:
    """A second purchase, matching a card the checker was not asked about, stays."""
    left, right = (0, 0, 10, 10), (10, 0, 20, 10)
    main = ToyRanking(left, (Candidate(1, 0.8), Candidate(2, 0.5)))
    other = ToyRanking(right, (Candidate(3, 0.9), Candidate(2, 0.4)))
    photo = PhotoRanking(main, (other,), (left, right), detector_ran=True)

    result = answer(checked(photo, [0.95, 0.1]), CHECKED)

    assert [toy.decision.candidates[0].nm_id for toy in result.answers] == [1, 3]


def test_another_toy_can_be_a_card_the_checker_passed_over() -> None:
    """A checker that picks one card leaves the others free for the other toys."""
    left, right = (0, 0, 10, 10), (10, 0, 20, 10)
    main = ToyRanking(left, (Candidate(1, 0.8), Candidate(2, 0.5)))
    other = ToyRanking(right, (Candidate(2, 0.9), Candidate(1, 0.4)))
    photo = PhotoRanking(main, (other,), (left, right), detector_ran=True)

    result = answer(checked(photo, [0.95, 0.03]), CHECKED)

    assert [toy.decision.candidates[0].nm_id for toy in result.answers] == [1, 2]
