"""Tests for sampling the test base and labelling the query photos."""

from pathlib import Path

import pytest

from asdama_test.dataset import Card, DataLayout, Review
from asdama_test.split import Split, make_split, read_same_products, with_in_base
from tests.fakes import make_card, make_review, palette, write_dataset


@pytest.fixture
def dataset(tmp_path: Path) -> tuple[list[Card], list[Review], DataLayout]:
    """Forty cards in four groups; the first ten have buyer photos, some many."""
    cards = [make_card(nm, imt_id=nm % 4) for nm in range(1, 41)]
    reviews = [
        make_review(f"r{nm}-{i}", nm, nm % 4) for nm in range(1, 11) for i in range(nm)
    ]
    reviews += [make_review(f"unlisted-{i}", 999, imt_id=1) for i in range(3)]
    colors = dict(zip([*range(1, 41), 999], palette(41), strict=True))
    return cards, reviews, write_dataset(tmp_path, cards, reviews, colors)


def test_split_is_reproducible(
    dataset: tuple[list[Card], list[Review], DataLayout],
) -> None:
    """One seed gives one split; another seed gives another."""
    cards, reviews, layout = dataset

    first = make_split(cards, reviews, layout, base_size=20, seed=1)

    assert make_split(cards, reviews, layout, base_size=20, seed=1) == first
    assert make_split(cards, reviews, layout, base_size=20, seed=2) != first


def test_half_the_photographed_cards_go_into_the_base(
    dataset: tuple[list[Card], list[Review], DataLayout],
) -> None:
    """The base has its size, and photos both to find and to reject."""
    cards, reviews, layout = dataset

    split = make_split(cards, reviews, layout, base_size=20, seed=0)

    assert len(split.base) == 20
    photographed_in_base = {q.nm_id for q in split.queries if q.in_base}
    photographed_out = {q.nm_id for q in split.queries if not q.in_base}
    assert len(photographed_in_base) == len(photographed_out) == 5
    assert photographed_in_base <= set(split.base)


def test_queries_are_capped_labelled_and_partitioned(
    dataset: tuple[list[Card], list[Review], DataLayout],
) -> None:
    """Unlisted variants are left out, and every card's photos share one part."""
    cards, reviews, layout = dataset

    split = make_split(cards, reviews, layout, base_size=20, seed=0, photos_per_card=3)

    per_card: dict[int, set[str]] = {}
    for query in split.queries:
        per_card.setdefault(query.nm_id, set()).add(query.part)
        assert (layout.root / query.photo).exists()
    assert 999 not in per_card
    assert all(len(parts) == 1 for parts in per_card.values())
    assert max(sum(q.nm_id == nm for q in split.queries) for nm in per_card) == 3
    for part in ("calibration", "test"):
        assert {q.in_base for q in split.part(part)} == {True, False}


def test_reference_photos_come_from_unlisted_variants_only(
    dataset: tuple[list[Card], list[Review], DataLayout],
) -> None:
    """At most two reference photos per variant, none of them a query."""
    cards, reviews, layout = dataset

    split = make_split(cards, reviews, layout, base_size=20)

    assert len(split.reference) == 2
    assert all("unlisted" in photo for photo in split.reference)
    assert not set(split.reference) & {q.photo for q in split.queries}


def test_split_round_trips_through_disk(
    dataset: tuple[list[Card], list[Review], DataLayout],
) -> None:
    """A saved split loads back equal."""
    cards, reviews, layout = dataset
    split = make_split(cards, reviews, layout, base_size=20)

    split.save(layout.split)

    assert Split.load(layout.split) == split


def test_cards_of_one_product_make_a_photo_of_either_one_to_find(
    dataset: tuple[list[Card], list[Review], DataLayout],
) -> None:
    """A photo of a card outside the base is to find when the base sells it too."""
    cards, reviews, layout = dataset
    split = make_split(cards, reviews, layout, base_size=20, seed=1)
    outside = next(q for q in split.queries if not q.in_base)
    inside = split.base[0]

    merged = split.merged([[outside.nm_id, inside], [9998, 9999]])

    query = next(q for q in merged.queries if q.photo == outside.photo)
    assert (query.in_base, query.same, query.right) == (
        True,
        (inside,),
        frozenset({outside.nm_id, inside}),
    )
    untouched = [q for q in merged.queries if q.nm_id != outside.nm_id]
    assert untouched == [q for q in split.queries if q.nm_id != outside.nm_id]


def test_same_products_are_none_without_their_file(tmp_path: Path) -> None:
    """The groups are read from JSON; with no file every card is its own product."""
    path = tmp_path / "same_products.json"
    assert read_same_products(path) == []

    path.write_text("[[1, 2]]", encoding="utf-8")

    assert read_same_products(path) == [[1, 2]]


def test_cards_moved_into_the_base_keep_its_size_and_every_query(
    dataset: tuple[list[Card], list[Review], DataLayout],
) -> None:
    """A moved card's photos become ones to find; a card without photos leaves."""
    cards, reviews, layout = dataset
    split = make_split(cards, reviews, layout, base_size=20, seed=1)
    outside = next(q.nm_id for q in split.queries if not q.in_base)

    moved = with_in_base(split, cards, [outside])

    assert len(moved.base) == len(split.base)
    assert outside in moved.base
    assert set(split.base) - set(moved.base) <= set(split.base) - {
        q.nm_id for q in split.queries
    }
    assert [q.photo for q in moved.queries] == [q.photo for q in split.queries]
    assert all(q.in_base == (q.nm_id in moved.base) for q in moved.queries)
    assert with_in_base(split, cards, [outside]) == moved
