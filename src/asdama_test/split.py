"""Sample the test base and the labelled query photos, reproducibly from a seed.

Only a fifth of the cards have buyer photos, so a uniform sample of the base would
leave few photos to test with. The base is stratified instead: half of the
photographed cards go into it (their photos test finding), the other half stay out
(their photos test rejecting), and the remaining slots go to random unphotographed
cards, so the base still looks like the catalog.

Reviews of variants that are no longer listed are never queried: without their cards
there is no telling whether one is the same toy as a base card under a new article
number. They make good reference photos instead, buyer photos of ASDAMA toys that the
index uses to measure how readily each card matches a stranger.
"""

import json
import random
from collections import defaultdict
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict

from asdama_test.dataset import Card, DataLayout, Review

Part = Literal["calibration", "test"]


class Query(BaseModel):
    """A buyer's review photo, labelled with the card the buyer received.

    Args:
        photo: Path relative to the data directory.
        review_id: The review the photo belongs to.
        nm_id: The card the buyer received.
        in_base: Whether that card is in the test base, so it should be found.
        sibling_in_base: Whether a card of the same product group is in the base,
            which makes rejecting a not-in-base photo harder.
        part: Calibration photos tune the thresholds; test photos judge them.
        same: Other cards of the base that sell the very same product, such as
            another size, so showing one is as right as showing `nm_id`.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    photo: str
    review_id: str
    nm_id: int
    in_base: bool
    sibling_in_base: bool
    part: Part
    same: tuple[int, ...] = ()

    @property
    def right(self) -> frozenset[int]:
        """Return the cards that are a right answer when the product is in the base."""
        return frozenset((self.nm_id, *self.same))


class Split(BaseModel):
    """The test base and the queries, as sampled from one seed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    seed: int
    base: tuple[int, ...]
    queries: tuple[Query, ...]
    reference: tuple[str, ...]

    def save(self, path: Path) -> None:
        """Write the split as JSON."""
        text = self.model_dump_json(indent=1) + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    @classmethod
    def load(cls, path: Path) -> Self:
        """Read a split written by `save`."""
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def part(self, part: Part) -> list[Query]:
        """Return the queries of one part."""
        return [query for query in self.queries if query.part == part]

    def merged(self, groups: Sequence[Collection[int]]) -> Self:
        """Treat the cards of each group as one product, which a photo cannot split.

        A photo of a card whose product the base sells under another card is then
        one to find, and that card is the answer.
        """
        base = set(self.base)
        group_of = {nm_id: set(group) for group in groups for nm_id in group}
        queries = []
        for query in self.queries:
            same = tuple(
                sorted((group_of.get(query.nm_id, set()) - {query.nm_id}) & base)
            )
            if same:
                query = query.model_copy(update={"same": same, "in_base": True})
            queries.append(query)
        return self.model_copy(update={"queries": tuple(queries)})


def with_in_base(split: Split, cards: Sequence[Card], added: Collection[int]) -> Split:
    """Move cards into the base, so its photos test telling them from their variants.

    The base keeps its size: as many cards without buyer photos leave it, picked
    from the split's seed, so no query is lost. Which photos are to find, and which
    have a variant in the base, is worked out again.

    Args:
        split: The split to change.
        cards: The whole catalog.
        added: The cards to put into the base.
    """
    group = {card.nm_id: card.imt_id for card in cards}
    queried = {query.nm_id for query in split.queries}
    new = sorted(set(added) - set(split.base))
    spare = sorted(set(split.base) - queried)
    leaving = set(random.Random(split.seed).sample(spare, len(new)))
    base = (set(split.base) - leaving) | set(new)
    groups_in_base = {group[nm_id] for nm_id in base}
    queries = tuple(
        query.model_copy(
            update={
                "in_base": query.nm_id in base,
                "sibling_in_base": query.nm_id not in base
                and group[query.nm_id] in groups_in_base,
            }
        )
        for query in split.queries
    )
    return split.model_copy(update={"base": tuple(sorted(base)), "queries": queries})


def read_same_products(path: Path) -> list[list[int]]:
    """Read the groups of cards that sell one product; none without the file.

    Args:
        path: A JSON list of groups, each a list of article numbers.
    """
    if not path.exists():
        return []
    groups = json.loads(path.read_text(encoding="utf-8"))
    return [[int(nm_id) for nm_id in group] for group in groups]


def _photos_by_card(
    reviews: Sequence[Review],
    cards: Collection[int],
    layout: DataLayout,
    rng: random.Random,
    per_card: int,
) -> dict[int, list[tuple[Review, Path]]]:
    """Pick up to `per_card` review photos of each card, spread across buyers.

    Photos are taken round-robin over the card's reviews, so one enthusiastic
    buyer's ten photos cannot crowd out everyone else's.
    """
    reviews_by_card: dict[int, list[Review]] = defaultdict(list)
    for review in reviews:
        if review.nm_id in cards and layout.review_photos(review):
            reviews_by_card[review.nm_id].append(review)
    picked: dict[int, list[tuple[Review, Path]]] = {}
    for nm_id, card_reviews in sorted(reviews_by_card.items()):
        rng.shuffle(card_reviews)
        queues = [[(r, p) for p in layout.review_photos(r)] for r in card_reviews]
        photos: list[tuple[Review, Path]] = []
        while len(photos) < per_card and any(queues):
            photos.extend(queue.pop(0) for queue in queues if queue)
        picked[nm_id] = photos[:per_card]
    return picked


def _reference_photos(
    reviews: Sequence[Review],
    cards: Collection[int],
    layout: DataLayout,
    rng: random.Random,
    size: int,
) -> list[Path]:
    """Pick up to `size` photos of unlisted variants, at most two per variant."""
    photos_by_variant: dict[int, list[Path]] = defaultdict(list)
    for review in reviews:
        if review.nm_id not in cards:
            photos_by_variant[review.nm_id].extend(layout.review_photos(review))
    picked: list[Path] = []
    for _, photos in sorted(photos_by_variant.items()):
        picked.extend(rng.sample(photos, min(2, len(photos))))
    rng.shuffle(picked)
    return picked[:size]


def make_split(
    cards: Sequence[Card],
    reviews: Sequence[Review],
    layout: DataLayout,
    *,
    base_size: int = 150,
    seed: int = 0,
    photos_per_card: int = 5,
    reference_size: int = 400,
) -> Split:
    """Sample a test base of `base_size` cards and label every query photo.

    Args:
        cards: The whole catalog.
        reviews: Every collected review.
        layout: Where the photos are on disk.
        base_size: How many cards go into the test base.
        seed: Makes the sample reproducible.
        photos_per_card: Most query photos taken from one card.
        reference_size: Most reference photos of unlisted variants.
    """
    rng = random.Random(seed)
    by_nm = {
        c.nm_id: c
        for c in sorted(cards, key=lambda c: c.nm_id)
        if layout.card_photos(c)
    }
    photos = _photos_by_card(reviews, by_nm.keys(), layout, rng, photos_per_card)

    photographed = sorted(photos)
    rng.shuffle(photographed)
    found_half = photographed[: min(len(photographed) // 2, base_size)]
    rejected_half = photographed[len(found_half) :]
    unphotographed = [nm for nm in by_nm if nm not in photos]
    base = {*found_half, *rng.sample(unphotographed, base_size - len(found_half))}

    # Each half splits again into calibration and test, so both parts hold photos
    # that must be found and photos that must be rejected.
    calibration = {*found_half[::2], *rejected_half[::2]}
    groups_in_base = {by_nm[nm].imt_id for nm in base}
    queries = [
        Query(
            photo=path.relative_to(layout.root).as_posix(),
            review_id=review.review_id,
            nm_id=nm_id,
            in_base=nm_id in base,
            sibling_in_base=nm_id not in base and by_nm[nm_id].imt_id in groups_in_base,
            part="calibration" if nm_id in calibration else "test",
        )
        for nm_id in sorted(photos)
        for review, path in photos[nm_id]
    ]
    reference = _reference_photos(reviews, by_nm.keys(), layout, rng, reference_size)
    return Split(
        seed=seed,
        base=tuple(sorted(base)),
        queries=tuple(queries),
        reference=tuple(path.relative_to(layout.root).as_posix() for path in reference),
    )
