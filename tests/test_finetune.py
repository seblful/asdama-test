"""Tests for fine-tuning the image tower on labelled Ozon buyer photos."""

import json
from pathlib import Path

import numpy as np
import pytest
import torch
from PIL import Image
from transformers import SiglipImageProcessor, SiglipVisionConfig, SiglipVisionModel

from asdama_test.finetune import (
    TowerTuner,
    TrainingProduct,
    TuneOptions,
    TuneReport,
    contrastive_loss,
    finetune,
    save_adapter,
    split_products,
    training_products,
    views,
)
from asdama_test.labels import PhotoLabel
from asdama_test.ozon import OzonLayout, OzonProduct
from asdama_test.vision import Embedder
from tests.fakes import palette


@pytest.fixture(scope="module")
def tiny_model(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Save a tiny random SigLIP image tower, so no test downloads a model."""
    folder = tmp_path_factory.mktemp("tiny-siglip")
    torch.manual_seed(0)
    config = SiglipVisionConfig(
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=3,
        num_attention_heads=4,
        image_size=32,
        patch_size=8,
    )
    SiglipVisionModel(config).save_pretrained(folder)
    SiglipImageProcessor(size={"height": 32, "width": 32}).save_pretrained(folder)
    return folder


def photo(path: Path, color: tuple[int, int, int]) -> Path:
    """Write a one-colour photo with a white border, as a toy on a table."""
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (48, 48), (255, 255, 255))
    image.paste(color, (8, 8, 40, 40))
    image.save(path, format="WEBP")
    return path


def product(sku: int, title: str, images: int = 1) -> OzonProduct:
    """Build an Ozon toy with `images` gallery photos."""
    return OzonProduct(
        sku=sku,
        title=title,
        category=("Игрушки и игры",),
        images=tuple(f"https://ir.ozone.ru/{sku}/{i}.jpg" for i in range(images)),
        listed=True,
    )


def label(photo_path: str, sku: int, verdict: str = "same") -> PhotoLabel:
    """Build a checked label of a buyer photo."""
    return PhotoLabel.model_validate(
        {
            "photo": photo_path,
            "product": sku,
            "verdict": verdict,
            "packaged": False,
            "agreed": True,
        }
    )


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
        photo(layout.product_photo(sku, 1), (200, 0, 0))
    labels = {
        "a.webp": label("a.webp", 1),
        "b.webp": label("b.webp", 2),
        "c.webp": label("c.webp", 3, "unusable"),
        "d.webp": label("d.webp", 4),
    }

    (toy,) = training_products(layout, products, labels)

    assert toy.key == 1
    assert toy.buyer == (tmp_path / "a.webp", tmp_path / "b.webp")
    assert len(toy.gallery) == 2


def test_split_holds_out_whole_toys() -> None:
    """No toy is on both sides, and the held-out share is as asked."""
    toys = [TrainingProduct(key, (), ()) for key in range(20)]

    train, held_out = split_products(toys, 0.25, seed=3)

    assert len(held_out) == 5
    assert {t.key for t in train}.isdisjoint({t.key for t in held_out})


def test_views_are_the_photo_its_toy_and_the_toy_mirrored() -> None:
    """Training sees what the search embeds, plus the toy's other side."""
    image = Image.new("RGB", (40, 30))
    image.paste((255, 0, 0), (0, 0, 10, 30))

    whole, toy, mirrored = views(image, [(0, 0, 20, 30)])

    assert (whole.size, toy.size) == ((40, 30), (20, 30))
    assert toy.getpixel((0, 0)) == mirrored.getpixel((19, 0)) == (255, 0, 0)
    assert len(views(image, [])) == 2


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
    save_adapter(state, out, tuner, TuneReport(baseline=0.1), TuneOptions())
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
    save_adapter(tuner.trainable(), out, tuner, TuneReport(baseline=0), TuneOptions())
    meta = json.loads(out.with_suffix(".json").read_text())
    meta["base"] = "google/another-model"
    out.with_suffix(".json").write_text(json.dumps(meta))

    with pytest.raises(ValueError, match="trained from google/another-model"):
        Embedder(str(tiny_model), "cpu", out)


def test_finetune_trains_validates_and_saves(tiny_model: Path, tmp_path: Path) -> None:
    """A short run reports every epoch and writes the weights it chose."""
    toys = []
    for key, color in enumerate(palette(6)):
        buyer = photo(tmp_path / f"buyer{key}.webp", color)
        gallery = photo(tmp_path / f"gallery{key}.webp", color)
        toys.append(TrainingProduct(key, (buyer,), (gallery,)))
    out = tmp_path / "models" / "tiny.safetensors"
    tuner = TowerTuner(str(tiny_model), 1, "cpu")

    options = TuneOptions(epochs=2, batch=4, lr=1e-3, holdout=0.34)

    report = finetune(tuner, toys, {}, options, out)

    assert [row["epoch"] for row in report.epochs] == [1, 2]
    assert all(np.isfinite(row["loss"]) for row in report.epochs)
    assert 0 <= report.best_epoch <= 2
    assert out.exists()
    meta = json.loads(out.with_suffix(".json").read_text())
    assert meta["best_epoch"] == report.best_epoch
