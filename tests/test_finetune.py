"""Tests for fine-tuning the image tower on labelled Ozon buyer photos."""

import json
import random
from pathlib import Path

import numpy as np
import pytest
import torch
from PIL import Image

from asdama_test.finetune import (
    TowerTuner,
    TuneOptions,
    TuneReport,
    augment,
    batch_of,
    bought_boxes,
    contrastive_loss,
    finetune,
    save_adapter,
    views,
)
from asdama_test.training_set import Source, TrainingProduct
from asdama_test.vision import Embedder
from tests.fakes import palette


def photo(path: Path, color: tuple[int, int, int]) -> Path:
    """Write a one-colour photo with a white border, as a toy on a table."""
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (48, 48), (255, 255, 255))
    image.paste(color, (8, 8, 40, 40))
    image.save(path, format="WEBP")
    return path


def test_views_are_the_photo_and_its_surest_toy() -> None:
    """Training sees what the search embeds: the whole photo and the toy."""
    image = Image.new("RGB", (40, 30))

    whole, toy = views(image, [(0, 0, 20, 30), (20, 0, 40, 30)])

    assert (whole.size, toy.size) == ((40, 30), (20, 30))
    assert len(views(image, [])) == 1


def test_contrastive_loss_rewards_matching_rows() -> None:
    """Rows that match their partners lose less than rows matched to strangers."""
    rows = torch.nn.functional.normalize(torch.eye(4) + 0.01, dim=-1)

    assert contrastive_loss(rows, rows) < contrastive_loss(rows, rows.roll(1, 0))


def test_tuner_unfreezes_only_the_last_blocks(tiny_model: Path) -> None:
    """The learning weights are the last block, the final norm and the head."""
    tuner = TowerTuner(str(tiny_model), 1, "cpu")

    names = set(tuner.trainable())

    assert any(name.startswith("encoder.layers.2.") for name in names)
    assert not any(name.startswith("encoder.layers.1.") for name in names)
    assert any(name.startswith("head.") for name in names)


def test_tuner_embeds_as_the_search_does(tiny_model: Path) -> None:
    """Before training, the tuner and the search's embedder agree."""
    images = [Image.new("RGB", (40, 30), color) for color in palette(3)]

    tuned = TowerTuner(str(tiny_model), 1, "cpu").embed(images)
    searched = Embedder(str(tiny_model), "cpu").embed(images)

    np.testing.assert_allclose(tuned, searched, atol=1e-5)


def test_adapter_changes_the_embedder_and_its_name(
    tiny_model: Path, tmp_path: Path
) -> None:
    """Saved weights load over the base model, which then embeds differently."""
    tuner = TowerTuner(str(tiny_model), 1, "cpu")
    state = {name: value + 0.5 for name, value in tuner.trainable().items()}
    out = tmp_path / "tiny-ozon.safetensors"
    save_adapter(state, out, tuner, TuneReport(baseline={"top1": 0.1}), TuneOptions())
    images = [Image.new("RGB", (40, 30), (255, 0, 0))]

    tuned = Embedder(str(tiny_model), "cpu", out)

    assert tuned.model_name == f"{tiny_model}+tiny-ozon"
    base = Embedder(str(tiny_model), "cpu")
    assert not np.allclose(tuned.embed(images), base.embed(images))
    assert json.loads(out.with_suffix(".json").read_text())["base"] == str(tiny_model)


def test_adapter_of_another_model_is_refused(tiny_model: Path, tmp_path: Path) -> None:
    """Weights trained from one model never load into another."""
    tuner = TowerTuner(str(tiny_model), 1, "cpu")
    out = tmp_path / "other.safetensors"
    save_adapter(
        tuner.trainable(), out, tuner, TuneReport(baseline={"top1": 0.0}), TuneOptions()
    )
    meta = json.loads(out.with_suffix(".json").read_text())
    meta["base"] = "google/another-model"
    out.with_suffix(".json").write_text(json.dumps(meta))

    with pytest.raises(ValueError, match="trained from google/another-model"):
        Embedder(str(tiny_model), "cpu", out)


def test_finetune_trains_validates_and_saves(tiny_model: Path, tmp_path: Path) -> None:
    """A short run scores each marketplace every epoch and writes what it chose."""
    toys = []
    for key, color in enumerate(palette(6)):
        buyer = photo(tmp_path / f"buyer{key}.webp", color)
        gallery = photo(tmp_path / f"gallery{key}.webp", color)
        source = "wildberries" if key == 5 else "ozon"
        toys.append(TrainingProduct(key, (buyer,), (gallery,), source))
    out = tmp_path / "models" / "tiny.safetensors"
    tuner = TowerTuner(str(tiny_model), 1, "cpu")
    options = TuneOptions(epochs=2, batch=4, lr=1e-3)

    report = finetune(tuner, toys[:4], toys[4:], {}, options, out)

    assert set(report.baseline) == {"top1", "mrr", "top1_ozon", "top1_wildberries"}
    assert [row["epoch"] for row in report.epochs] == [1, 2]
    assert all(np.isfinite(row["loss"]) for row in report.epochs)
    assert 0 <= report.best_epoch <= 2
    assert out.exists()
    meta = json.loads(out.with_suffix(".json").read_text())
    assert meta["best_epoch"] == report.best_epoch
    assert meta["products"] == {
        "train_ozon": 4,
        "val_ozon": 1,
        "val_wildberries": 1,
        "negatives": 0,
        "crowded_boxed": 0,
    }


def test_finetune_adds_wrong_answers_and_skips_crowd_crops(
    tiny_model: Path, tmp_path: Path
) -> None:
    """Unshown toys join the run, and a crowd photo trains on its whole view only."""
    toys = []
    for key, color in enumerate(palette(5)):
        buyer = photo(tmp_path / f"buyer{key}.webp", color)
        gallery = photo(tmp_path / f"gallery{key}.webp", color)
        toys.append(TrainingProduct(key, (buyer,), (gallery,)))
    unshown = [
        (photo(tmp_path / f"unshown{i}.webp", (i * 40, 9, 9)),) for i in range(3)
    ]
    crowd = toys[0].buyer[0]
    boxes = {crowd: [(0, 0, 10, 10)]}
    out = tmp_path / "tiny.safetensors"
    options = TuneOptions(epochs=1, batch=3, lr=1e-3, negatives=2, augment=False)

    report = finetune(
        TowerTuner(str(tiny_model), 1, "cpu"),
        toys[:4],
        toys[4:],
        boxes,
        options,
        out,
        negatives=unshown,
        crowded={crowd},
    )

    assert report.products["negatives"] == 3
    assert np.isfinite(report.epochs[0]["loss"])
    assert boxes == {crowd: [(0, 0, 10, 10)]}


def test_a_crowd_photo_trains_on_the_box_its_product_picks(
    tiny_model: Path, tmp_path: Path
) -> None:
    """Of two toys on a photo, the one like the product's own pictures is the box."""
    crowd = tmp_path / "crowd.webp"
    image = Image.new("RGB", (48, 48), (0, 0, 220))
    image.paste((220, 0, 0), (0, 0, 24, 48))
    image.save(crowd, format="WEBP")
    gallery = tmp_path / "gallery.webp"
    Image.new("RGB", (48, 48), (220, 0, 0)).save(gallery, format="WEBP")
    red, blue = (0, 0, 24, 48), (24, 0, 48, 48)
    toy = TrainingProduct(1, (crowd,), (gallery,))
    tuner = TowerTuner(str(tiny_model), 1, "cpu")

    picked = bought_boxes(tuner, [toy], {crowd: [blue, red]}, {crowd}, margin=0.0)
    unsure = bought_boxes(tuner, [toy], {crowd: [blue, red]}, {crowd}, margin=2.0)

    assert picked == {crowd: [red]}
    assert unsure == {}


def test_augmented_run_trains(tiny_model: Path, tmp_path: Path) -> None:
    """With augmentation the buyer views pass the frozen blocks at every step."""
    toys = [
        TrainingProduct(
            key,
            (photo(tmp_path / f"b{key}.webp", color),),
            (photo(tmp_path / f"g{key}.webp", color),),
        )
        for key, color in enumerate(palette(4))
    ]
    options = TuneOptions(epochs=1, batch=3, lr=1e-3, augment=True)

    report = finetune(
        TowerTuner(str(tiny_model), 1, "cpu"),
        toys[:3],
        toys[3:],
        {},
        options,
        tmp_path / "tiny.safetensors",
    )

    assert np.isfinite(report.epochs[0]["loss"])


def test_batches_put_variants_of_a_figure_side_by_side() -> None:
    """Half the batch goes to pairs of variants of one figure."""
    train = [
        TrainingProduct(
            key, (Path(f"b{key}"),), (Path(f"g{key}"),), "ozon", f"t{key // 2}"
        )
        for key in range(40)
    ]

    batch = batch_of(train, 8, random.Random(0), lookalikes=0.5)

    assert len(batch) == len({p.key for p in batch}) == 8
    toys = [p.toy for p in batch]
    assert sum(toys.count(t) == 2 for t in set(toys)) >= 2


def test_listings_of_one_product_never_share_a_batch() -> None:
    """A toy sold on both marketplaces is not its own wrong answer."""
    train = [
        TrainingProduct(1, (Path("b1"),), (Path("g1"),), "wildberries", "w"),
        TrainingProduct(2, (Path("b2"),), (Path("g2"),), "ozon", "o"),
        TrainingProduct(3, (Path("b3"),), (Path("g3"),), "ozon", "p"),
    ]
    same: dict[tuple[Source, int], int] = {("wildberries", 1): 0, ("ozon", 2): 0}

    for seed in range(20):
        batch = batch_of(train, 3, random.Random(seed), same=same)
        keys = {(p.source, p.key) for p in batch}
        assert not {("wildberries", 1), ("ozon", 2)} <= keys


def test_rank_score_breaks_ties_in_top1() -> None:
    """Of two epochs with equal top-1, the one ranking the right product higher wins."""
    report = TuneReport(baseline={"top1": 0.5, "mrr": 0.6})
    report.epochs.append({"top1": 0.7, "mrr": 0.75})

    assert report.best == (0.7, 0.75)
    report.epochs.append({"top1": 0.7, "mrr": 0.8})
    assert report.best == (0.7, 0.8)


def test_wrong_answers_raise_the_loss() -> None:
    """A wrong answer close to a buyer photo makes matching it harder."""
    rows = torch.nn.functional.normalize(torch.eye(3) + 0.01, dim=-1)
    near = rows[:1] * 0.99 + 0.01

    assert contrastive_loss(rows, rows, near) > contrastive_loss(rows, rows)
    assert contrastive_loss(rows, rows, None) == contrastive_loss(rows, rows)


def test_augmentation_keeps_the_colour() -> None:
    """Augmented views vary, but a red toy stays red."""
    image = Image.new("RGB", (64, 64), (255, 255, 255))
    image.paste((200, 30, 30), (16, 16, 48, 48))
    rng = random.Random(0)

    views_seen = [augment(image, rng) for _ in range(8)]

    assert len({view.size for view in views_seen}) > 1
    for view in views_seen:
        red, green, blue = np.asarray(view, dtype=float).reshape(-1, 3).min(axis=0)
        assert red > green
        assert red > blue
