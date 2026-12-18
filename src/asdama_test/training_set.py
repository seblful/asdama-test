"""Choose the photos that train and validate the models, apart from all that is tested.

Wildberries tests the search, so nothing the evaluation uses may train: not its base
cards, not the cards of its query photos, not its reference photos, nor any card
sharing reviews or a title with them, since those are the same toy in another
colour or set. Buyer photos of the remaining Wildberries toys may train, once a
label confirms they show the card the buyer received. A buyer posting one photo
under several reviews would leak it across the line, so photos are compared by
fingerprint too. Whole toys, never single photos, are held out for validation.
"""

import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict

from asdama_test.dataset import Card, Review
from asdama_test.images import same_photo
from asdama_test.labels import PhotoLabel
from asdama_test.logging import get_logger
from asdama_test.ozon import OzonLayout, OzonProduct
from asdama_test.split import Split

log = get_logger(__name__)

Source = Literal["ozon", "wildberries"]
TrainingPart = Literal["train", "val"]

# A buyer posting several photos of one card adds little past this many.
PER_CARD: Final = 10


class TrainingPhoto(BaseModel):
    """A buyer photo that trains or validates, with the product it shows.

    Args:
        photo: Path relative to the data folder.
        source: The marketplace the photo comes from.
        product: The card or product the buyer received and the photo shows.
        toy: The group the product belongs to; a toy is never on both sides.
        part: Whether the photo trains or validates.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    photo: str
    source: Source
    product: int
    toy: str
    part: TrainingPart


class Exclusions(BaseModel):
    """How many buyer photos were kept out of training, and why.

    All but `shared` count Wildberries photos; `shared` counts photos from either
    marketplace that a buyer posted again under a review of another product.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    evaluated_toy: int
    reference: int
    unlabelled: int
    not_the_product: int
    repeated: int
    over_the_cap: int
    shared: int = 0


class TrainingSet(BaseModel):
    """The photos that train and validate, as chosen from one seed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    seed: int
    holdout: float
    photos: tuple[TrainingPhoto, ...]
    evaluated_toys: tuple[str, ...]
    excluded: Exclusions

    def save(self, path: Path) -> None:
        """Write the training set as JSON."""
        path.parent.mkdir(parents=True, exist_ok=True)
        text = self.model_dump_json(indent=1) + "\n"
        path.write_text(text, encoding="utf-8", newline="\n")

    @classmethod
    def load(cls, path: Path) -> Self:
        """Read a training set written by `save`."""
        return cls.model_validate_json(path.read_text(encoding="utf-8"))


def toy_groups(cards: Sequence[Card]) -> dict[int, str]:
    """Map each card to its toy: cards sharing reviews or a title are one toy.

    Reviews are shared by a product group, which holds one figure in several
    colours or sets; a title shared across groups is the same toy listed twice.
    """
    parent: dict[str, str] = {}

    def find(node: str) -> str:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def join(a: str, b: str) -> None:
        parent[find(a)] = find(b)

    for card in cards:
        join(f"nm:{card.nm_id}", f"imt:{card.imt_id}")
        join(f"nm:{card.nm_id}", "title:" + " ".join(card.title.lower().split()))
    members: dict[str, list[int]] = defaultdict(list)
    for card in cards:
        members[find(f"nm:{card.nm_id}")].append(card.nm_id)
    return {
        nm_id: f"wildberries:{min(group)}"
        for group in members.values()
        for nm_id in group
    }


def evaluated_toys(cards: Sequence[Card], evaluation: Split) -> set[str]:
    """Return the toys the evaluation uses: its base cards and its query photos'."""
    toy = toy_groups(cards)
    cards_used = [*evaluation.base, *(query.nm_id for query in evaluation.queries)]
    return {toy[nm_id] for nm_id in cards_used if nm_id in toy}


def wildberries_photos(
    cards: Sequence[Card],
    reviews: Sequence[Review],
    photos: Mapping[str, list[str]],
    labels: Mapping[str, PhotoLabel],
    evaluation: Split,
    fingerprints: Mapping[str, int],
    *,
    seed: int,
) -> tuple[list[tuple[str, int, str]], Exclusions]:
    """Return the Wildberries photos that may train, as photo, card and toy.

    Args:
        cards: The whole catalog, listed and unlisted.
        reviews: Every collected review.
        photos: The photo paths of each review, by review id.
        labels: The checked labels, by photo path.
        evaluation: The held-out evaluation, whose toys and photos stay out.
        fingerprints: A fingerprint of every photo named here and in the evaluation.
        seed: Decides which photos of a card past the cap are dropped.
    """
    toy = toy_groups(cards)
    evaluated = evaluated_toys(cards, evaluation)
    held_out = [q.photo for q in evaluation.queries] + list(evaluation.reference)
    reference = set(evaluation.reference)
    kept_prints = [fingerprints[photo] for photo in held_out]
    counts = defaultdict(int)
    by_card: dict[int, list[str]] = defaultdict(list)
    for review in sorted(reviews, key=lambda r: r.review_id):
        for photo in photos.get(review.review_id, []):
            label = labels.get(photo)
            if review.nm_id not in toy or toy[review.nm_id] in evaluated:
                counts["evaluated_toy"] += 1
            elif photo in reference:
                counts["reference"] += 1
            elif label is None:
                counts["unlabelled"] += 1
            elif label.verdict != "same":
                counts["not_the_product"] += 1
            elif any(same_photo(fingerprints[photo], p) for p in kept_prints):
                counts["repeated"] += 1
            else:
                kept_prints.append(fingerprints[photo])
                by_card[review.nm_id].append(photo)
    rng = random.Random(seed)
    kept = []
    for nm_id, card_photos in sorted(by_card.items()):
        rng.shuffle(card_photos)
        counts["over_the_cap"] += max(0, len(card_photos) - PER_CARD)
        kept += [(photo, nm_id, toy[nm_id]) for photo in sorted(card_photos[:PER_CARD])]
    exclusions = Exclusions(**{name: counts[name] for name in Exclusions.model_fields})
    return kept, exclusions


def drop_reposts(
    photos: Sequence[TrainingPhoto], fingerprints: Mapping[str, int]
) -> tuple[list[TrainingPhoto], int]:
    """Drop photos a buyer posted under several reviews.

    One photo under reviews of two products shows both toys, so it would teach two
    answers, maybe one in training and one in validation: every copy goes. A repost
    under the same product is kept once.
    """
    kept: list[TrainingPhoto] = []
    dropped = 0
    for photo in photos:
        mine = fingerprints[photo.photo]
        twins = [
            other
            for other in photos
            if other is not photo and same_photo(mine, fingerprints[other.photo])
        ]
        if any(other.product != photo.product for other in twins) or any(
            other in kept for other in twins
        ):
            dropped += 1
        else:
            kept.append(photo)
    return kept, dropped


def hold_out_toys(sizes: Mapping[str, int], share: float, seed: int) -> set[str]:
    """Pick whole toys to validate on until they hold about `share` of the photos.

    A toy that would take validation past twice its share is skipped, so one big
    toy cannot swallow it; at least one toy stays on each side.
    """
    toys = sorted(sizes)
    random.Random(seed).shuffle(toys)
    target = share * sum(sizes.values())
    held: set[str] = set()
    count = 0
    for name in toys:
        if count >= target:
            break
        if count + sizes[name] <= 2 * target and len(held) < len(toys) - 1:
            held.add(name)
            count += sizes[name]
    if not held and len(toys) > 1:
        held.add(min(toys, key=lambda name: sizes[name]))
    return held


@dataclass(frozen=True)
class TrainingProduct:
    """A product with buyer photos that show it and gallery photos to match them to.

    Args:
        key: On Ozon, products of one title are one toy and the smallest SKU stands
            for them; on Wildberries, the card.
        buyer: Buyer photos two labelers agreed show this product.
        gallery: The product's own gallery photos.
        source: The marketplace it is sold on.
    """

    key: int
    buyer: tuple[Path, ...]
    gallery: tuple[Path, ...]
    source: Source = "ozon"


def training_products(
    layout: OzonLayout,
    products: Sequence[OzonProduct],
    labels: Mapping[str, PhotoLabel],
) -> list[TrainingProduct]:
    """Group the labelled buyer photos by toy, with each toy's gallery.

    Products of the same title are one toy sold in several listings; kept apart they
    would be each other's negatives.
    """
    by_sku = {product.sku: product for product in products}
    titles: dict[str, list[OzonProduct]] = {}
    for product in products:
        titles.setdefault(" ".join(product.title.lower().split()), []).append(product)
    buyer: dict[int, list[Path]] = {}
    for label in labels.values():
        if label.verdict == "same" and label.product in by_sku:
            buyer.setdefault(label.product, []).append(layout.data / label.photo)
    toys = []
    for group in titles.values():
        photos = [photo for product in group for photo in buyer.get(product.sku, [])]
        gallery = [path for product in group for path in layout.product_photos(product)]
        if photos and gallery:
            key = min(product.sku for product in group)
            toys.append(TrainingProduct(key, tuple(sorted(photos)), tuple(gallery)))
    return sorted(toys, key=lambda toy: toy.key)


def split_products(
    products: Sequence[TrainingProduct], holdout: float, seed: int
) -> tuple[list[TrainingProduct], list[TrainingProduct]]:
    """Hold out whole toys, so validation sees toys training never did."""
    shuffled = list(products)
    random.Random(seed).shuffle(shuffled)
    cut = max(1, round(len(shuffled) * holdout))
    return shuffled[cut:], shuffled[:cut]


def make_training_set(
    ozon_toys: Sequence[TrainingProduct],
    data: Path,
    wildberries: Sequence[tuple[str, int, str]],
    exclusions: Exclusions,
    evaluation_toys: Sequence[str],
    fingerprints: Mapping[str, int],
    *,
    holdout: float = 0.15,
    seed: int = 0,
) -> TrainingSet:
    """Split Ozon and Wildberries photos into training and validation by toy.

    Args:
        ozon_toys: The labelled Ozon toys, held out as the embedder's fine-tuning
            holds them out, so its validation stays the same.
        data: The data folder, which stored paths are relative to.
        wildberries: The Wildberries photos that may train, from
            `wildberries_photos`.
        exclusions: Why the other Wildberries photos were left out.
        evaluation_toys: The Wildberries toys the evaluation uses.
        fingerprints: A fingerprint of every photo, by its stored path.
        holdout: Share of toys, or of photos for Wildberries, kept for validation.
        seed: Makes the choice reproducible.
    """
    _, held_ozon = split_products(ozon_toys, holdout, seed)
    held = {toy.key for toy in held_ozon}
    photos = [
        TrainingPhoto(
            photo=path.relative_to(data).as_posix(),
            source="ozon",
            product=toy.key,
            toy=f"ozon:{toy.key}",
            part="val" if toy.key in held else "train",
        )
        for toy in ozon_toys
        for path in toy.buyer
    ]
    sizes: dict[str, int] = defaultdict(int)
    for _, _, name in wildberries:
        sizes[name] += 1
    val = hold_out_toys(sizes, holdout, seed)
    photos += [
        TrainingPhoto(
            photo=photo,
            source="wildberries",
            product=nm_id,
            toy=name,
            part="val" if name in val else "train",
        )
        for photo, nm_id, name in wildberries
    ]
    photos, shared = drop_reposts(photos, fingerprints)
    return TrainingSet(
        seed=seed,
        holdout=holdout,
        photos=tuple(photos),
        evaluated_toys=tuple(sorted(evaluation_toys)),
        excluded=exclusions.model_copy(update={"shared": shared}),
    )


def products_by_part(
    chosen: TrainingSet,
    data: Path,
    galleries: Mapping[tuple[Source, int], Sequence[Path]],
) -> tuple[list[TrainingProduct], list[TrainingProduct]]:
    """Group the chosen buyer photos by product, with its gallery, into the two parts.

    A product without gallery photos has nothing to match its buyer photos to, so it
    is left out.

    Args:
        chosen: The training set, from `make_training_set`.
        data: The data folder, which stored paths are relative to.
        galleries: The gallery photos of each product, by marketplace and key.

    Returns:
        The products that train and those that validate.

    Raises:
        ValueError: A product has photos on both sides, so validation would leak.
    """
    grouped: dict[tuple[Source, int], list[TrainingPhoto]] = defaultdict(list)
    for photo in chosen.photos:
        grouped[photo.source, photo.product].append(photo)
    parts: dict[TrainingPart, list[TrainingProduct]] = {"train": [], "val": []}
    for (source, key), photos in sorted(grouped.items()):
        sides = {photo.part for photo in photos}
        if len(sides) > 1:
            msg = f"{source} product {key} both trains and validates"
            raise ValueError(msg)
        gallery = tuple(galleries.get((source, key), ()))
        if not gallery:
            log.warning("product without gallery left out", source=source, product=key)
            continue
        buyer = tuple(sorted(data / photo.photo for photo in photos))
        parts[sides.pop()].append(TrainingProduct(key, buyer, gallery, source))
    return parts["train"], parts["val"]
