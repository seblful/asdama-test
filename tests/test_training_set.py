"""Tests for choosing the photos that train and validate, apart from the evaluation."""

import io
import json
import random
from collections.abc import Hashable
from pathlib import Path

import pytest
from PIL import Image

from asdama_test.dataset import write_jsonl
from asdama_test.images import fingerprint, same_photo
from asdama_test.labels import PhotoLabel
from asdama_test.ozon import OzonLayout, OzonProduct
from asdama_test.split import Query, Split
from asdama_test.training_set import (
    BANNER_LISTINGS,
    PER_CARD,
    BoxedPhoto,
    Exclusions,
    Source,
    TrainingPhoto,
    TrainingProduct,
    TrainingSet,
    boxed_rows,
    detector_parts,
    distinctive,
    drop_reposts,
    hold_out_toys,
    make_training_set,
    negative_galleries,
    ozon_held_out,
    ozon_parts,
    ozon_toy_groups,
    products_by_part,
    same_pictures,
    same_products,
    shared_pictures,
    title_stem,
    toy_groups,
    training_products,
    twin_toys,
    untrained_reference,
    wildberries_photos,
    without_training_toys,
)
from tests.fakes import make_card, make_review, palette, save_photo

CARDS = [
    make_card(1, imt_id=10, title="дрим"),
    make_card(2, imt_id=10, title="дрим синий"),
    make_card(3, imt_id=20, title="тумка"),
    make_card(4, imt_id=30, title="Тумка"),
    make_card(5, imt_id=40, title="грамбл"),
]


def label(photo: str, verdict: str = "same", product: int = 0) -> PhotoLabel:
    """Label a photo as showing, or not, the product the buyer received."""
    return PhotoLabel.model_validate(
        {"photo": photo, "product": product, "verdict": verdict, "packaged": False}
        | {"agreed": True}
    )


def product(sku: int, title: str, images: int = 1) -> OzonProduct:
    """Build an Ozon toy with `images` gallery photos."""
    return OzonProduct(
        sku=sku,
        title=title,
        category=("Игрушки и игры",),
        images=tuple(f"https://ir.ozone.ru/{sku}/{i}.jpg" for i in range(images)),
        listed=True,
    )


def evaluation() -> Split:
    """An evaluation of card 1 with one query photo and one reference photo."""
    query = Query(
        photo="q/0.webp",
        review_id="q",
        nm_id=1,
        in_base=True,
        sibling_in_base=False,
        part="test",
    )
    return Split(seed=0, base=(1,), queries=(query,), reference=("ref/0.webp",))


def test_cards_sharing_reviews_or_a_title_are_one_toy() -> None:
    """A product group is one toy, and so is one title listed in two groups."""
    toy = toy_groups(CARDS)

    assert toy[1] == toy[2]
    assert toy[3] == toy[4]
    assert len({toy[1], toy[3], toy[5]}) == 3


def test_nothing_the_evaluation_uses_trains() -> None:
    """Sibling, reference, unlabelled, other-toy and reposted photos stay out."""
    reviews = [
        make_review(name, nm_id)
        for name, nm_id in [
            ("sib", 2),
            ("t3", 3),
            ("t4", 4),
            ("g", 5),
            ("ref", 5),
            ("odd", 5),
            ("new", 5),
            ("dup", 5),
        ]
    ]
    photos = {r.review_id: [f"{r.review_id}/0.webp"] for r in reviews}
    prints = {
        p: random.Random(i).getrandbits(64)
        for i, p in enumerate(
            ["q/0.webp", "ref/0.webp", *(ps[0] for ps in photos.values())]
        )
    }
    prints["dup/0.webp"] = prints["q/0.webp"]
    labels = {ps[0]: label(ps[0]) for ps in photos.values() if ps[0] != "new/0.webp"}
    labels["odd/0.webp"] = label("odd/0.webp", "different")

    kept, excluded = wildberries_photos(
        CARDS, reviews, photos, labels, evaluation(), prints, seed=0
    )

    assert sorted(photo for photo, _, _ in kept) == [
        "g/0.webp",
        "t3/0.webp",
        "t4/0.webp",
    ]
    assert excluded.evaluated_toy == 1
    assert excluded.reference == 1
    assert excluded.unlabelled == 1
    assert excluded.not_the_product == 1
    assert excluded.repeated == 1


def test_one_card_gives_at_most_the_cap() -> None:
    """A buyer with many photos cannot outweigh the other cards."""
    reviews = [make_review(f"r{i}", 5) for i in range(PER_CARD + 3)]
    photos = {r.review_id: [f"{r.review_id}/0.webp"] for r in reviews}
    prints = {
        p: random.Random(i).getrandbits(64)
        for i, p in enumerate(
            ["q/0.webp", "ref/0.webp", *(ps[0] for ps in photos.values())]
        )
    }
    labels = {ps[0]: label(ps[0]) for ps in photos.values()}

    kept, excluded = wildberries_photos(
        CARDS, reviews, photos, labels, evaluation(), prints, seed=0
    )

    assert len(kept) == PER_CARD
    assert excluded.over_the_cap == 3


def test_validation_takes_whole_toys_near_its_share() -> None:
    """Toys go to validation whole, a big one is skipped, and training keeps some."""
    sizes = {"big": 60, "a": 10, "b": 8, "c": 7, "d": 15}

    held = hold_out_toys(sizes, 0.15, seed=0)

    assert "big" not in held
    assert 0 < sum(sizes[name] for name in held) <= 2 * 0.15 * sum(sizes.values())
    assert set(sizes) - held


def test_no_toy_trains_and_validates(tmp_path: Path) -> None:
    """Ozon validates on the fine-tuning's held-out toys; no toy is on both sides."""
    ozon = [
        TrainingProduct(key, (tmp_path / f"ozon/{key}.webp",), ()) for key in range(20)
    ]
    wildberries = [(f"w{i}.webp", i, f"wildberries:{i % 6}") for i in range(30)]
    excluded = wildberries_photos(
        CARDS, [], {}, {}, evaluation(), {"q/0.webp": 0, "ref/0.webp": 1}, seed=0
    )[1]

    names = [f"ozon/{key}.webp" for key in range(20)] + [p for p, _, _ in wildberries]
    prints = {name: random.Random(name).getrandbits(64) for name in names}

    # Pairs of products are one toy, as two colours of one figure.
    ozon_toy = {key: f"ozon:{key // 2}" for key in range(20)}

    chosen = make_training_set(
        ozon,
        ozon_toy,
        tmp_path,
        wildberries,
        excluded,
        ["wildberries:1"],
        prints,
        holdout=0.2,
    )

    parts: dict[str, set[str]] = {}
    for photo in chosen.photos:
        parts.setdefault(photo.toy, set()).add(photo.part)
    assert all(len(sides) == 1 for sides in parts.values())
    ozon_val = {p.toy for p in chosen.photos if p.source == "ozon" and p.part == "val"}
    assert ozon_val == ozon_held_out(set(ozon_toy.values()), 0.2, 0)
    assert chosen.photos[0].photo == "ozon/0.webp"


def test_a_reposted_photo_keeps_its_fingerprint() -> None:
    """Resizing and recompressing a photo keeps it the same; another photo differs."""
    photo = Image.new("RGB", (64, 48))
    for x, color in enumerate(palette(8)):
        photo.paste(color, (x * 8, 0, x * 8 + 8, 48))
    buffer = io.BytesIO()
    photo.resize((160, 120)).save(buffer, format="JPEG", quality=60)
    repost = Image.open(buffer)
    other = photo.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    assert same_photo(fingerprint(photo), fingerprint(repost))
    assert not same_photo(fingerprint(photo), fingerprint(other))


def test_a_photo_posted_for_two_products_is_dropped() -> None:
    """A photo under two products' reviews goes; a repost of one product stays once."""

    def photo(name: str, product: int) -> TrainingPhoto:
        return TrainingPhoto(
            photo=name,
            source="ozon",
            product=product,
            toy=f"ozon:{product}",
            part="train",
        )

    photos = [photo("a", 1), photo("b", 2), photo("c", 3), photo("d", 3), photo("e", 4)]
    one, two, three = (random.Random(seed).getrandbits(64) for seed in range(3))
    prints = {"a": one, "b": one, "c": two, "d": two, "e": three}

    kept, dropped = drop_reposts(photos, prints)

    assert [p.photo for p in kept] == ["c", "e"]
    assert dropped == 3


def test_products_of_one_title_are_one_toy(tmp_path: Path) -> None:
    """Listings of one toy pool their photos; unusable photos and bare toys drop."""
    layout = OzonLayout(tmp_path)
    products = [
        product(2, "Фигурка  Демогоргон"),
        product(1, "фигурка демогоргон"),
        product(3, "Граната"),
        product(4, "Сехмет", images=0),
    ]
    for sku in (1, 2, 3):
        save_photo(layout.product_photo(sku, 1), (200, 0, 0))
    labels = {
        "a.webp": label("a.webp", product=1),
        "b.webp": label("b.webp", product=2),
        "c.webp": label("c.webp", "unusable", product=3),
        "d.webp": label("d.webp", product=4),
    }

    (toy,) = training_products(layout, products, labels)

    assert toy.key == 1
    assert toy.buyer == (tmp_path / "a.webp", tmp_path / "b.webp")
    assert len(toy.gallery) == 2


def test_adding_ozon_toys_moves_no_other_toy() -> None:
    """Each toy's side depends on its name alone, near the asked share."""
    toys = {f"ozon:{key}" for key in range(400)}
    more = toys | {f"ozon:{key}" for key in range(400, 500)}

    held = ozon_held_out(toys, 0.15, seed=0)

    assert ozon_held_out(more, 0.15, seed=0) & toys == held
    assert 0.08 < len(held) / len(toys) < 0.22


def test_few_toys_are_held_out_in_any_order() -> None:
    """The greedy choice for few toys does not depend on how they were listed."""
    sizes = {"big": 60, "a": 10, "b": 8, "c": 7, "d": 15}
    reordered = dict(reversed(list(sizes.items())))

    assert hold_out_toys(sizes, 0.15, seed=0) == hold_out_toys(reordered, 0.15, 0)


def test_colours_and_editions_of_a_figure_are_one_toy() -> None:
    """Colour and number words drop from the stem; other words stay."""
    products = [
        product(1, "Эль гран майя игрушка 3д Синий"),
        product(2, "Эль гран майя игрушка 3д Золотистая"),
        product(3, "Сиреноголовый игрушка подвижная siren head"),
        product(4, "Сиреноголовый игрушка подвижная siren head 6"),
        product(5, "Белка игрушка"),
    ]

    toy = ozon_toy_groups(products)

    assert toy[1] == toy[2] == "ozon:1"
    assert toy[3] == toy[4] == "ozon:3"
    assert toy[5] == "ozon:5"
    assert title_stem("Белка игрушка Белая 2") == "белка игрушка"


def test_ozon_products_take_their_toys_side() -> None:
    """A product validates with its toy, and one with no photos trains."""
    chosen = chosen_photos(
        ("o/1.webp", "ozon", 1, "val"), ("o/3.webp", "ozon", 3, "train")
    )
    toy_of = {1: "ozon:1", 2: "ozon:1", 3: "ozon:3", 4: "ozon:4"}

    parts = ozon_parts(chosen, toy_of)

    assert parts == {1: "val", 2: "val", 3: "train", 4: "train"}


def test_wrong_answers_are_toys_no_buyer_photo_shows(tmp_path: Path) -> None:
    """One gallery photo per unshown toy; toys in the training set are left out."""
    layout = OzonLayout(tmp_path)
    products = [product(sku, f"toy {sku}") for sku in (1, 2, 3, 4)]
    for sku in (1, 2, 3):
        save_photo(layout.product_photo(sku, 1), (200, 0, 0))
    toy_of = {1: "ozon:1", 2: "ozon:2", 3: "ozon:2", 4: "ozon:4"}

    unshown = negative_galleries(layout, products, toy_of, {"ozon:1"})

    assert unshown == [(layout.product_photo(2, 1),)]


def test_wrong_answers_skip_banners(tmp_path: Path) -> None:
    """A toy's first picture that is a shop banner gives way to its next one."""
    layout = OzonLayout(tmp_path)
    for index in (1, 2):
        save_photo(layout.product_photo(5, index), (0, 0, 200 * (index - 1)))
    banner = layout.product_photo(5, 1)

    unshown = negative_galleries(
        layout, [product(5, "toy 5", images=2)], {5: "ozon:5"}, set(), {banner}
    )

    assert unshown == [(layout.product_photo(5, 2),)]


def test_copies_of_a_picture_are_one_picture() -> None:
    """Fingerprints a few bits apart are one picture; far ones are not."""
    prints = {Path("a"): 0b1011, Path("b"): 0b1001, Path("c"): (1 << 64) - 1}

    groups = sorted(sorted(map(str, g)) for g in same_pictures(prints))

    assert groups == [["a", "b"], ["c"]]


def test_a_shared_picture_links_listings_but_a_banner_does_not() -> None:
    """Two listings with one picture are one toy; a picture of many links none."""
    rng = random.Random(0)
    banner, own = rng.getrandbits(64), rng.getrandbits(64)
    galleries: dict[tuple[str, int], list[Path]] = {
        ("wildberries", 1): [Path("w1/0"), Path("w1/1")],
        ("ozon", 7): [Path("o7/0"), Path("o7/1")],
    }
    prints = {Path("w1/0"): own, Path("o7/0"): own ^ 1, Path("w1/1"): banner}
    prints[Path("o7/1")] = banner
    for key in range(BANNER_LISTINGS):
        galleries["ozon", 100 + key] = [Path(f"b{key}")]
        prints[Path(f"b{key}")] = banner
    prints |= {Path(f"x{key}"): rng.getrandbits(64) for key in range(3)}

    found = shared_pictures(galleries, prints)

    assert found.links[("wildberries", 1)] == {("ozon", 7)}
    assert ("ozon", 100) not in found.links
    assert Path("w1/1") in found.banners
    assert found.shared >= {Path("w1/0"), Path("o7/0"), Path("w1/1")}
    assert twin_toys(found.links, {1: "wildberries:1"}, {7: "ozon:7"}) == {
        "wildberries:1": "ozon:7"
    }


def test_distinctive_pictures_leave_out_shared_ones() -> None:
    """A banner is no product's right answer, unless the product has nothing else."""
    gallery = [Path("own"), Path("banner")]

    assert distinctive(gallery, {Path("banner")}) == (Path("own"),)
    assert distinctive([Path("banner")], {Path("banner")}) == (Path("banner"),)


def test_a_twin_takes_its_ozon_toys_side(tmp_path: Path) -> None:
    """A Wildberries toy sold on Ozon validates exactly when its Ozon twin does."""
    ozon = [
        TrainingProduct(key, (tmp_path / f"ozon/{key}.webp",), ()) for key in range(20)
    ]
    ozon_toy = {key: f"ozon:{key}" for key in range(20)}
    held = ozon_held_out(set(ozon_toy.values()), 0.2, 0)
    trains = next(t for t in ozon_toy.values() if t not in held)
    validates = next(iter(held))
    wildberries = [("w/a.webp", 1, "wildberries:a"), ("w/b.webp", 2, "wildberries:b")]
    names = [f"ozon/{key}.webp" for key in range(20)] + ["w/a.webp", "w/b.webp"]
    prints = {name: random.Random(name).getrandbits(64) for name in names}
    excluded = wildberries_photos(
        CARDS, [], {}, {}, evaluation(), {"q/0.webp": 0, "ref/0.webp": 1}, seed=0
    )[1]

    chosen = make_training_set(
        ozon,
        ozon_toy,
        tmp_path,
        wildberries,
        excluded,
        [],
        prints,
        holdout=0.2,
        twins={"wildberries:a": validates, "wildberries:b": trains},
    )

    side = {p.toy: p.part for p in chosen.photos}
    assert (side["wildberries:a"], side["wildberries:b"]) == ("val", "train")
    assert chosen.twins["wildberries:a"] == validates


def test_one_product_under_two_keys_is_one_group() -> None:
    """Listings linked by a picture number their training products alike."""
    links: dict[Hashable, set[Hashable]] = {
        ("wildberries", 1): {("ozon", 70)},
        ("ozon", 70): {("wildberries", 1)},
        ("ozon", 80): {("ozon", 81)},
    }
    listing_of: dict[Hashable, tuple[Source, int]] = {
        ("wildberries", 1): ("wildberries", 1),
        ("ozon", 70): ("ozon", 7),
        ("ozon", 80): ("ozon", 8),
        ("ozon", 81): ("ozon", 8),
    }

    groups = same_products(links, listing_of)

    assert groups[("wildberries", 1)] == groups[("ozon", 7)]
    assert ("ozon", 8) not in groups


def test_reference_leaves_out_the_training_toys() -> None:
    """A stranger's photo is no stranger's when the embedder trained on its toy."""
    reviews = [make_review("r1", 1), make_review("r5", 5)]
    chosen = chosen_photos(("w/x.webp", "wildberries", 5, "train"))
    photo = chosen.photos[0].model_copy(update={"toy": "wildberries:5"})
    chosen = chosen.model_copy(update={"photos": (photo,)})
    reference = ["rev/r1/0.webp", "rev/r5/0.webp"]

    kept = untrained_reference(reference, reviews, CARDS, chosen)

    assert kept == ["rev/r1/0.webp"]


def test_an_incomplete_crowd_hides_its_unkept_candidates() -> None:
    """Unkept candidates are hidden, except those over a kept toy or most of it."""
    row = BoxedPhoto(
        photo="p.webp",
        kind="buyer",
        size=(100, 100),
        boxes=((0, 0, 30, 30),),
        complete=False,
        unchecked=((60, 60, 90, 90), (5, 5, 35, 35), (0, 0, 100, 100)),
    )

    assert row.ignored() == [(60, 60, 90, 90)]
    assert row.model_copy(update={"complete": True}).ignored() == []


def test_partial_boxes_join_the_detector_rows(tmp_path: Path) -> None:
    """Incomplete crowd photos are read beside the complete ones."""
    complete = BoxedPhoto(photo="a.webp", kind="buyer", size=(9, 9), boxes=())
    partial = complete.model_copy(update={"photo": "b.webp", "complete": False})
    write_jsonl(tmp_path / "ozon" / "boxes.jsonl", [complete])
    write_jsonl(tmp_path / "ozon" / "partial_boxes.jsonl", [partial])

    rows = boxed_rows(tmp_path)

    assert [(r.photo, r.complete) for r in rows] == [
        ("a.webp", True),
        ("b.webp", False),
    ]


def chosen_photos(*rows: tuple[str, str, int, str]) -> TrainingSet:
    """Build a training set of (photo, marketplace, product, part) rows."""
    photos = tuple(
        TrainingPhoto.model_validate(
            {"photo": photo, "source": source, "product": product, "part": part}
            | {"toy": f"{source}:{product}"}
        )
        for photo, source, product, part in rows
    )
    nothing = dict.fromkeys(Exclusions.model_fields, 0)
    return TrainingSet(
        seed=0,
        holdout=0.15,
        photos=photos,
        evaluated_toys=(),
        excluded=Exclusions.model_validate(nothing),
    )


def test_photos_become_products_with_their_galleries(tmp_path: Path) -> None:
    """Photos group by marketplace and product; one without a gallery is left out."""
    chosen = chosen_photos(
        ("o/1.webp", "ozon", 1, "train"),
        ("o/2.webp", "ozon", 1, "train"),
        ("w/1.webp", "wildberries", 1, "val"),
        ("w/2.webp", "wildberries", 2, "train"),
    )
    galleries: dict[tuple[Source, int], list[Path]] = {
        ("ozon", 1): [tmp_path / "ozon-card.webp"],
        ("wildberries", 1): [tmp_path / "wb-card.webp"],
    }

    train, val = products_by_part(chosen, tmp_path, galleries)

    assert [(p.source, p.key, len(p.buyer)) for p in train] == [("ozon", 1, 2)]
    assert [(p.source, p.key) for p in val] == [("wildberries", 1)]
    assert val[0].buyer == (tmp_path / "w/1.webp",)
    assert val[0].gallery == (tmp_path / "wb-card.webp",)


def test_a_product_on_both_sides_is_refused(tmp_path: Path) -> None:
    """A product that both trains and validates would leak, so it stops the run."""
    chosen = chosen_photos(
        ("w/1.webp", "wildberries", 1, "train"), ("w/2.webp", "wildberries", 1, "val")
    )

    with pytest.raises(ValueError, match="both trains and validates"):
        products_by_part(chosen, tmp_path, {("wildberries", 1): [tmp_path / "c.webp"]})


def test_the_detector_holds_out_what_the_embedder_holds_out(tmp_path: Path) -> None:
    """Gallery and buyer photos take their toy's side; outside Wildberries stays out."""
    layout = OzonLayout(tmp_path)
    write_jsonl(layout.products, [product(1, "дрим синий"), product(2, "дрим белый")])
    write_jsonl(layout.labels, [label("ozon/b.webp", product=2)])
    chosen_photos(
        ("ozon/a.webp", "ozon", 1, "val"), ("w/1.webp", "wildberries", 7, "train")
    ).save(tmp_path / "splits" / "training.json")
    box = {"size": [10, 10], "boxes": [[1, 1, 9, 9]]}
    rows = [
        {"photo": "ozon/photos/products/2/1.webp", "kind": "card"} | box,
        {"photo": "ozon/b.webp", "kind": "buyer"} | box,
    ]
    (tmp_path / "ozon" / "boxes.jsonl").write_text(
        "\n".join(json.dumps(row) for row in rows), encoding="utf-8"
    )
    (tmp_path / "wildberries").mkdir()
    (tmp_path / "wildberries" / "boxes.jsonl").write_text(
        json.dumps({"photo": "w/2.webp", "kind": "buyer"} | box), encoding="utf-8"
    )

    parts = detector_parts(tmp_path)

    assert parts == {
        "ozon/photos/products/2/1.webp": "val",
        "ozon/b.webp": "val",
        "w/1.webp": "train",
    }


def test_cross_validation_leaves_out_the_training_toys() -> None:
    """A trained toy's cards and reviews go, siblings included; other toys stay."""
    chosen = chosen_photos(("w/1.webp", "wildberries", 1, "train"))
    toy = toy_groups(CARDS)
    trained = chosen.model_copy(
        update={"photos": (chosen.photos[0].model_copy(update={"toy": toy[1]}),)}
    )
    reviews = [make_review("a", 2), make_review("b", 3)]

    cards, kept = without_training_toys(CARDS, reviews, CARDS, trained)

    assert [card.nm_id for card in cards] == [3, 4, 5]
    assert [review.nm_id for review in kept] == [3]
