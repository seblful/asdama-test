"""Choose the photos that train and validate the models, apart from all that is tested.

Wildberries tests the search, so nothing the evaluation uses may train: not its base
cards, not the cards of its query photos, not its reference photos, nor any card
sharing reviews or a title with them, since those are the same toy in another
colour or set. Buyer photos of the remaining Wildberries toys may train, once a
label confirms they show the card the buyer received. A buyer posting one photo
under several reviews would leak it across the line, so photos are compared by
fingerprint too. Whole toys, never single photos, are held out for validation, and
each toy's side follows from a hash of its name, so adding toys moves no other toy.

Many Wildberries toys are sold on Ozon too, under another title, with the same seller
pictures. Such twins share a validation side and stay out of the wrong answers, found
by the pictures they share; a shop's banners and size charts, which hundreds of
listings share, link nothing.
"""

import hashlib
import random
import re
from collections import defaultdict
from collections.abc import Collection, Hashable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict

from asdama_test.dataset import Card, Review, read_jsonl
from asdama_test.images import same_photo
from asdama_test.labels import PhotoLabel, read_labels
from asdama_test.logging import get_logger
from asdama_test.ozon import OzonLayout, OzonProduct
from asdama_test.split import Split

log = get_logger(__name__)

Source = Literal["ozon", "wildberries"]
TrainingPart = Literal["train", "val"]

# A buyer posting several photos of one card adds little past this many.
PER_CARD: Final = 10
# A picture in this many listings is a shop banner or size chart, not one toy: the
# pictures of one toy are shared by its few listings, banners by hundreds.
BANNER_LISTINGS: Final = 6
# Seven slices of a 64-bit fingerprint: two fingerprints at most six bits apart agree
# on at least one slice, so only photos sharing a slice need comparing.
_SLICES: Final = ((0, 9), (9, 9), (18, 9), (27, 9), (36, 9), (45, 9), (54, 10))

_GALLERY_PHOTO: Final = re.compile(r"ozon/photos/products/(\d+)/")

# Ozon names a toy's colour or edition at the end of its title; without them the
# listings of one figure share a stem.
_VARIANT_WORD: Final = re.compile(
    # Russian on purpose: the titles are Russian, so the letters are Cyrillic.
    r"\d+|(?:син|красн|зел[её]н|ж[её]лт|ч[её]рн|бел|золот|золотист|серебрист|розов"
    r"|фиолетов|оранжев|голуб|сер|коричнев|бирюзов|радужн|прозрачн|разноцветн)"  # noqa: RUF001
    r"(?:ый|ий|ая|яя|ое|ее|ые|ие|ой)|blue|red|green|yellow|black|white|gold|silver"  # noqa: RUF001
    r"|pink|purple|orange|gr[ae]y"
)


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
    # Wildberries toys sold on Ozon too, by their Ozon toy; older sets have none.
    twins: dict[str, str] = {}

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


def stable_fraction(name: str, seed: int) -> float:
    """Return a number in [0, 1) that depends only on the name and the seed."""
    digest = hashlib.sha256(f"{seed}:{name}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def hold_out_toys(sizes: Mapping[str, int], share: float, seed: int) -> set[str]:
    """Pick whole toys to validate on until they hold about `share` of the photos.

    For marketplaces with few toys, where a fixed cut could hold out none or most of
    the photos. Toys are taken in hash order; a toy that would take validation past
    one and a half times its share is skipped, so one big toy cannot swallow it; at
    least one toy stays on each side.
    """
    toys = sorted(sizes, key=lambda name: stable_fraction(name, seed))
    target = share * sum(sizes.values())
    held: set[str] = set()
    count = 0
    for name in toys:
        if count >= target:
            break
        if count + sizes[name] <= 1.5 * target and len(held) < len(toys) - 1:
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
        toy: The figure it is a variant of, shared by its other colours and sets.
    """

    key: int
    buyer: tuple[Path, ...]
    gallery: tuple[Path, ...]
    source: Source = "ozon"
    toy: str = ""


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


def title_stem(title: str) -> str:
    """Return the title without the colour and number words that name a variant."""
    words = title.lower().split()
    return " ".join(word for word in words if not _VARIANT_WORD.fullmatch(word))


def ozon_toy_groups(products: Sequence[OzonProduct]) -> dict[int, str]:
    """Map each Ozon product to its toy: products sharing a title stem are one toy.

    Colours and numbered editions of one figure are separate products to match, but
    one toy to hold out, or a colour in training would leak into validation.
    """
    parent: dict[str, str] = {}

    def find(node: str) -> str:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for product in products:
        parent[find(f"sku:{product.sku}")] = find("stem:" + title_stem(product.title))
    members: dict[str, list[int]] = defaultdict(list)
    for product in products:
        members[find(f"sku:{product.sku}")].append(product.sku)
    return {sku: f"ozon:{min(group)}" for group in members.values() for sku in group}


def ozon_held_out(toys: Collection[str], share: float, seed: int) -> set[str]:
    """Return the Ozon toys to validate on: each whose hash falls under the share.

    Ozon has a couple of hundred toys, enough for a fixed cut, which keeps every
    toy on its side however many toys are added later.
    """
    held = {name for name in toys if stable_fraction(name, seed) < share}
    if not held and len(toys) > 1:
        held.add(min(toys, key=lambda name: stable_fraction(name, seed)))
    return held


def ozon_parts(
    chosen: TrainingSet, toy_of: Mapping[int, str]
) -> dict[int, TrainingPart]:
    """Return the side of every Ozon product, for models trained on its other photos.

    A product validates when its toy does in the training set, and trains otherwise,
    so the detector holds out the toys the embedder holds out.

    Args:
        chosen: The training set, from `make_training_set`.
        toy_of: Each product's toy, from `ozon_toy_groups`.
    """
    val = {p.toy for p in chosen.photos if p.source == "ozon" and p.part == "val"}
    return {sku: "val" if toy in val else "train" for sku, toy in toy_of.items()}


def negative_galleries(
    layout: OzonLayout,
    products: Sequence[OzonProduct],
    toy_of: Mapping[int, str],
    used_toys: Collection[str],
    skip: Collection[Path] = frozenset(),
) -> list[tuple[Path, ...]]:
    """Return the first gallery photo of each Ozon toy no buyer photo shows.

    They match no buyer photo, so they serve as extra wrong answers. A toy that
    trains or validates is skipped: its other listings would be wrong answers that
    are in fact right.

    Args:
        layout: Where the Ozon photos are.
        products: Every Ozon product.
        toy_of: Each product's toy, from `ozon_toy_groups`.
        used_toys: The toys of the training set and the Ozon twins of its
            Wildberries toys.
        skip: Pictures that are no toy's own, such as banners shared by many
            listings.
    """
    first: dict[str, Path] = {}
    for product in sorted(products, key=lambda p: p.sku):
        toy = toy_of[product.sku]
        photos = [p for p in layout.product_photos(product) if p not in skip]
        if toy not in used_toys and photos and toy not in first:
            first[toy] = photos[0]
    return [(photo,) for _, photo in sorted(first.items())]


def same_pictures(prints: Mapping[Path, int]) -> list[list[Path]]:
    """Return the photos grouped into pictures: copies of one picture share a group."""
    paths = sorted(prints)
    parent = list(range(len(paths)))

    def find(node: int) -> int:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    slices: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, path in enumerate(paths):
        for shift, bits in _SLICES:
            slices[shift, prints[path] >> shift & (1 << bits) - 1].append(index)
    for members in slices.values():
        for a, b in combinations(members, 2):
            if find(a) != find(b) and same_photo(prints[paths[a]], prints[paths[b]]):
                parent[find(a)] = find(b)
    groups: dict[int, list[Path]] = defaultdict(list)
    for index, path in enumerate(paths):
        groups[find(index)].append(path)
    return list(groups.values())


@dataclass(frozen=True)
class SharedPictures:
    """Which listings share seller pictures, and which pictures are shared.

    Args:
        links: For each listing, the others that share one of its own pictures.
        shared: Pictures in more than one listing; they cannot tell one apart.
        banners: Pictures in so many listings that they show no particular toy.
    """

    links: Mapping[Hashable, frozenset[Hashable]]
    shared: frozenset[Path]
    banners: frozenset[Path]


def shared_pictures[Key: Hashable](
    galleries: Mapping[Key, Sequence[Path]], prints: Mapping[Path, int]
) -> SharedPictures:
    """Find the pictures listings share, and the listings a toy's own picture links.

    Args:
        galleries: The seller pictures of each listing.
        prints: A fingerprint of every picture in `galleries`.
    """
    owner: dict[Path, set[Key]] = defaultdict(set)
    for key, pictures in galleries.items():
        for picture in pictures:
            owner[picture].add(key)
    links: dict[Hashable, set[Hashable]] = defaultdict(set)
    shared: set[Path] = set()
    banners: set[Path] = set()
    for group in same_pictures({p: prints[p] for p in owner}):
        listings = {key for picture in group for key in owner[picture]}
        if len(listings) < 2:
            continue
        shared.update(group)
        if len(listings) >= BANNER_LISTINGS:
            banners.update(group)
            continue
        for key in listings:
            links[key] |= listings - {key}
    return SharedPictures(
        {key: frozenset(others) for key, others in links.items()},
        frozenset(shared),
        frozenset(banners),
    )


def twin_toys(
    links: Mapping[Hashable, Collection[Hashable]],
    wildberries_toy: Mapping[int, str],
    ozon_toy: Mapping[int, str],
) -> dict[str, str]:
    """Return the Ozon toy of each Wildberries toy whose card shares a picture there.

    Args:
        links: Listings sharing a picture, keyed `("wildberries", nm_id)` and
            `("ozon", sku)`, from `shared_pictures`.
        wildberries_toy: The toy of each Wildberries card, from `toy_groups`.
        ozon_toy: The toy of each Ozon product, from `ozon_toy_groups`.
    """
    twins: dict[str, set[str]] = defaultdict(set)
    for key, others in links.items():
        if not (isinstance(key, tuple) and key[0] == "wildberries"):
            continue
        if key[1] not in wildberries_toy:
            continue
        for other in others:
            if isinstance(other, tuple) and other[0] == "ozon" and other[1] in ozon_toy:
                twins[wildberries_toy[key[1]]].add(ozon_toy[other[1]])
    # One Ozon toy stands for all: those sharing a picture with it are one toy too.
    return {name: min(toys) for name, toys in sorted(twins.items())}


def distinctive(gallery: Sequence[Path], shared: Collection[Path]) -> tuple[Path, ...]:
    """Return the pictures only this listing has, or all of them if it has none.

    A picture of several listings, such as a series banner, would be the right
    answer for one product and a wrong one for its neighbour in the same batch.
    """
    own = tuple(picture for picture in gallery if picture not in shared)
    return own or tuple(gallery)


def same_products[Listing: Hashable](
    links: Mapping[Listing, Collection[Listing]],
    listing_of: Mapping[Listing, tuple[Source, int]],
) -> dict[tuple[Source, int], int]:
    """Number the training products that are one product under several keys.

    Args:
        links: Listings sharing a picture, from `shared_pictures`.
        listing_of: The training product of each listing in `links` that has one.

    Returns:
        A number for each linked product, the same for products of one group.
    """
    parent: dict[tuple[Source, int], tuple[Source, int]] = {}

    def find(node: tuple[Source, int]) -> tuple[Source, int]:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for listing, others in links.items():
        if listing not in listing_of:
            continue
        for other in others:
            if other in listing_of and listing_of[other] != listing_of[listing]:
                parent[find(listing_of[listing])] = find(listing_of[other])
    roots = sorted({find(node) for node in list(parent)})
    number = {root: index for index, root in enumerate(roots)}
    return {node: number[find(node)] for node in list(parent)}


def untrained_reference(
    reference: Sequence[str],
    reviews: Sequence[Review],
    catalog: Sequence[Card],
    chosen: TrainingSet,
) -> list[str]:
    """Return the reference photos of toys the embedder never trained on.

    The reference photos measure how readily each card matches a stranger's photo;
    a toy the embedder trained on is no stranger to it. Cross-validation drops those
    toys before sampling, so the saved split's index drops them too.

    Args:
        reference: Photo paths, each in its review's folder.
        reviews: Every collected review.
        catalog: Every card, listed and unlisted, to tell each card's toy.
        chosen: The training set, from `make_training_set`.
    """
    toy = toy_groups(catalog)
    used = {p.toy for p in chosen.photos if p.source == "wildberries"}
    card_of = {review.review_id: review.nm_id for review in reviews}
    return [
        photo
        for photo in reference
        if toy.get(card_of.get(Path(photo).parent.name, -1)) not in used
    ]


def make_training_set(
    ozon_toys: Sequence[TrainingProduct],
    ozon_toy: Mapping[int, str],
    data: Path,
    wildberries: Sequence[tuple[str, int, str]],
    exclusions: Exclusions,
    evaluation_toys: Sequence[str],
    fingerprints: Mapping[str, int],
    *,
    holdout: float = 0.15,
    seed: int = 0,
    twins: Mapping[str, str] | None = None,
) -> TrainingSet:
    """Split Ozon and Wildberries photos into training and validation by toy.

    Args:
        ozon_toys: The labelled Ozon products.
        ozon_toy: The toy of each Ozon product, from `ozon_toy_groups`.
        data: The data folder, which stored paths are relative to.
        wildberries: The Wildberries photos that may train, from
            `wildberries_photos`.
        exclusions: Why the other Wildberries photos were left out.
        evaluation_toys: The Wildberries toys the evaluation uses.
        fingerprints: A fingerprint of every photo, by its stored path.
        holdout: Share of toys, or of photos for Wildberries, kept for validation.
        seed: Makes the choice reproducible.
        twins: The Ozon toy of each Wildberries toy sold on Ozon too, from
            `twin_toys`; a twin whose Ozon toy trains or validates takes its side.
    """
    twins = dict(twins or {})
    ozon_side = {ozon_toy[toy.key] for toy in ozon_toys}
    held = ozon_held_out(ozon_side, holdout, seed)
    photos = [
        TrainingPhoto(
            photo=path.relative_to(data).as_posix(),
            source="ozon",
            product=toy.key,
            toy=ozon_toy[toy.key],
            part="val" if ozon_toy[toy.key] in held else "train",
        )
        for toy in ozon_toys
        for path in toy.buyer
    ]
    sizes: dict[str, int] = defaultdict(int)
    for _, _, name in wildberries:
        if twins.get(name) not in ozon_side:
            sizes[name] += 1
    val = hold_out_toys(sizes, holdout, seed)
    val |= {name for name, twin in twins.items() if twin in held}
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
        twins=twins,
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
        product = TrainingProduct(key, buyer, gallery, source, photos[0].toy)
        parts[sides.pop()].append(product)
    return parts["train"], parts["val"]


class BoxedPhoto(BaseModel):
    """A photo with a checked box around every toy on it, or around some of them.

    Args:
        photo: Path relative to the data folder.
        kind: `buyer` for a review photo, `card` for a gallery photo.
        size: Width and height the boxes refer to.
        boxes: One x0, y0, x1, y1 box per toy; none when the photo shows no toy.
        complete: Whether every toy on the photo has its box; a crowd photo where
            some toy got no exact box still teaches the boxes it has.
        unchecked: The candidate boxes the reviewers did not keep on an incomplete
            photo; a toy without its box is likely among them.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    photo: str
    kind: Literal["buyer", "card"]
    size: tuple[int, int]
    boxes: tuple[tuple[float, float, float, float], ...]
    complete: bool = True
    unchecked: tuple[tuple[float, float, float, float], ...] = ()

    def ignored(self) -> list[tuple[float, float, float, float]]:
        """Return the areas to hide from the detector, so no toy there counts as none.

        On an incomplete photo every unkept candidate may be a toy without its box.
        A candidate that would cover a kept toy, or most of the photo, is left as
        it is: hiding it would hide what the photo does teach.
        """
        if self.complete:
            return []
        width, height = self.size
        hidden = []
        for box in self.unchecked:
            if _area(box) > _MOST_OF_PHOTO * width * height:
                continue
            if any(_overlap(box, kept) > _COVERED * _area(kept) for kept in self.boxes):
                continue
            hidden.append(box)
        return hidden


# A candidate this large is a group of toys or the whole photo, not one toy.
_MOST_OF_PHOTO: Final = 0.5
# Hiding more of a kept toy than this would take away what it teaches.
_COVERED: Final = 0.2


def _area(box: tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = box
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def _overlap(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> float:
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def boxed_rows(data: Path) -> list[BoxedPhoto]:
    """Return every checked photo of toy boxes, from both marketplaces.

    Args:
        data: The data folder, holding `ozon/boxes.jsonl` and maybe
            `wildberries/boxes.jsonl`, and the incomplete crowd photos in
            `partial_boxes.jsonl` beside them.
    """
    rows: list[BoxedPhoto] = []
    for market in ("ozon", "wildberries"):
        for name in ("boxes.jsonl", "partial_boxes.jsonl"):
            path = data / market / name
            if path.exists():
                rows += read_jsonl(path, BoxedPhoto)
    return rows


def detector_parts(data: Path) -> dict[str, TrainingPart]:
    """Return the side of every boxed photo; a photo with no side stays out.

    An Ozon photo, buyer's or gallery's, takes the side of its product's toy in the
    training set, so the detector holds out the toys the embedder holds out. A
    Wildberries photo takes its own side, and one outside the training set has none,
    so the evaluation's photos never train the detector.

    Args:
        data: The data folder.
    """
    chosen = TrainingSet.load(data / "splits" / "training.json")
    ozon = OzonLayout(data)
    parts = ozon_parts(chosen, ozon_toy_groups(read_jsonl(ozon.products, OzonProduct)))
    received = {
        photo: label.product for photo, label in read_labels(ozon.labels).items()
    }
    sides: dict[str, TrainingPart] = {
        p.photo: p.part for p in chosen.photos if p.source == "wildberries"
    }
    for row in boxed_rows(data):
        photo = row.photo
        card = _GALLERY_PHOTO.match(photo)
        sku = int(card.group(1)) if card else received.get(photo)
        if sku is not None and sku in parts:
            sides[photo] = parts[sku]
    return sides


def without_training_toys(
    cards: Sequence[Card],
    reviews: Sequence[Review],
    catalog: Sequence[Card],
    chosen: TrainingSet,
) -> tuple[list[Card], list[Review]]:
    """Drop the cards of every Wildberries toy the training set uses, and their reviews.

    Other evaluation splits than the saved one would otherwise make the training
    photos queries, or reference photos, of a model trained on them.

    Args:
        cards: The cards to sample bases and queries from.
        reviews: Every collected review.
        catalog: Every card, listed and unlisted, to tell each card's toy.
        chosen: The training set, from `make_training_set`.
    """
    toy = toy_groups(catalog)
    used = {p.toy for p in chosen.photos if p.source == "wildberries"}
    kept_cards = [card for card in cards if toy.get(card.nm_id) not in used]
    kept_reviews = [r for r in reviews if toy.get(r.nm_id) not in used]
    return kept_cards, kept_reviews
