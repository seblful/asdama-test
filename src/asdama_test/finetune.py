"""Fine-tune the image tower on Ozon buyer photos, so they land near their cards.

Ozon sells the same seller's toys, and only its photos train the model: the
Wildberries review photos stay an honest test and the Wildberries cards stay the
base. A buyer photo and a gallery photo of the product it shows make a positive pair,
the other products of the batch the negatives (a symmetric InfoNCE loss). Only the
last blocks of the tower and its pooling head learn: they fit a 6 GB GPU, and with a
few hundred photos the frozen blocks keep what pretraining knows.
"""

import json
import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import numpy as np
import torch
from PIL import Image, ImageOps
from safetensors.torch import save_file
from torch.utils.checkpoint import checkpoint
from transformers import AutoImageProcessor, AutoModel

from asdama_test.images import Box, load_image, pad_to_square
from asdama_test.labels import PhotoLabel
from asdama_test.logging import get_logger
from asdama_test.ozon import OzonLayout, OzonProduct
from asdama_test.vision import ToyDetector, resolve_device

log = get_logger(__name__)

_TEMPERATURE: Final = 0.05
# A crop drawn a little wider or narrower each time, as a detector would draw it.
_JITTER: Final = (0.95, 1.25)
_EMBED_BATCH: Final = 16
_LARGEST: Final = 1024


@dataclass(frozen=True)
class TrainingProduct:
    """A toy with buyer photos that show it and gallery photos to match them to.

    Args:
        key: Products of one title are one toy; the smallest SKU stands for them.
        buyer: Buyer photos two labelers agreed show this toy.
        gallery: The product's own gallery photos.
    """

    key: int
    buyer: tuple[Path, ...]
    gallery: tuple[Path, ...]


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
            buyer.setdefault(label.product, []).append(layout.root / label.photo)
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


def jittered(box: Box, size: tuple[int, int], rng: random.Random) -> Box:
    """Return the box scaled and shifted a little, kept inside the photo."""
    x0, y0, x1, y1 = box
    scale = rng.uniform(*_JITTER)
    width, height = (x1 - x0) * scale, (y1 - y0) * scale
    cx = (x0 + x1) / 2 + rng.uniform(-0.05, 0.05) * width
    cy = (y0 + y1) / 2 + rng.uniform(-0.05, 0.05) * height
    left, top = max(0, round(cx - width / 2)), max(0, round(cy - height / 2))
    right = min(size[0], round(cx + width / 2))
    bottom = min(size[1], round(cy + height / 2))
    if right - left < 2 or bottom - top < 2:
        return (0, 0, size[0], size[1])
    return (left, top, right, bottom)


def random_view(
    image: Image.Image, boxes: Sequence[Box], rng: random.Random
) -> Image.Image:
    """Return the whole photo or its surest toy, at random, maybe mirrored.

    The search embeds both views of a photo, so training shows the model both.
    """
    view = image
    if boxes and rng.random() < 0.5:
        view = image.crop(jittered(boxes[0], image.size, rng))
    return ImageOps.mirror(view) if rng.random() < 0.5 else view


class TowerTuner(torch.nn.Module):
    """A SigLIP image tower whose last blocks and pooling head learn.

    The frozen blocks run without gradients, so memory grows only with the blocks
    that learn.

    Args:
        model_name: The Hugging Face model to start from.
        trainable_blocks: How many of the last transformer blocks learn.
        device: Where to train.
    """

    def __init__(self, model_name: str, trainable_blocks: int, device: str) -> None:
        super().__init__()
        self.model_name = model_name
        self.device_name = resolve_device(device)
        self.processor = AutoImageProcessor.from_pretrained(model_name)
        model = AutoModel.from_pretrained(model_name, dtype=torch.float32)
        self.tower = getattr(model, "vision_model", model).to(self.device_name)
        layers = self.tower.encoder.layers
        self.split = len(layers) - trainable_blocks
        for parameter in self.tower.parameters():
            parameter.requires_grad_(False)
        for module in (
            *layers[self.split :],
            self.tower.post_layernorm,
            self.tower.head,
        ):
            for parameter in module.parameters():
                parameter.requires_grad_(True)

    def trainable(self) -> dict[str, torch.Tensor]:
        """Return the weights that learn, by their name in the image tower."""
        return {
            name: parameter
            for name, parameter in self.tower.named_parameters()
            if parameter.requires_grad
        }

    def pixels(self, images: Sequence[Image.Image]) -> torch.Tensor:
        """Turn images into the tower's input, padded square as the search does."""
        squares = [pad_to_square(image) for image in images]
        inputs = self.processor(images=squares, return_tensors="pt")
        return inputs["pixel_values"].to(self.device_name)

    def forward(self, pixels: torch.Tensor) -> torch.Tensor:
        """Return unit-length embeddings, as the search's `Embedder` makes them."""
        layers = self.tower.encoder.layers
        cuda = self.device_name.startswith("cuda")
        with torch.autocast(self.device_name.split(":")[0], torch.float16, cuda):
            with torch.no_grad():
                hidden = self.tower.embeddings(pixels)
                for layer in layers[: self.split]:
                    hidden = _layer_output(layer(hidden, None))
            for layer in layers[self.split :]:
                hidden = self._learning_block(layer, hidden)
            pooled = self.tower.head(self.tower.post_layernorm(hidden))
        return torch.nn.functional.normalize(pooled.float(), dim=-1)

    def _learning_block(
        self, layer: torch.nn.Module, hidden: torch.Tensor
    ) -> torch.Tensor:
        """Run a block that learns; in training, keep only its input for backward.

        Recomputing a block's activations in the backward pass trades a little time
        for the memory a batch of 729-token images would otherwise take.
        """
        if self.training and torch.is_grad_enabled():
            output = checkpoint(layer, hidden, None, use_reentrant=False)
        else:
            output = layer(hidden, None)
        return _layer_output(output)

    @torch.no_grad()
    def embed(self, images: Sequence[Image.Image]) -> np.ndarray:
        """Return one unit-length row per image, without gradients."""
        rows = [
            self(self.pixels(images[start : start + _EMBED_BATCH])).cpu().numpy()
            for start in range(0, len(images), _EMBED_BATCH)
        ]
        return np.concatenate(rows) if rows else np.zeros((0, 0), np.float32)


def _layer_output(output: torch.Tensor | tuple[torch.Tensor, ...]) -> torch.Tensor:
    """Return a block's hidden states; some versions wrap them in a tuple."""
    return output[0] if isinstance(output, tuple) else output


def contrastive_loss(buyer: torch.Tensor, gallery: torch.Tensor) -> torch.Tensor:
    """Return the symmetric InfoNCE loss of matching rows of two batches."""
    logits = buyer @ gallery.T / _TEMPERATURE
    targets = torch.arange(len(buyer), device=buyer.device)
    forward = torch.nn.functional.cross_entropy(logits, targets)
    backward = torch.nn.functional.cross_entropy(logits.T, targets)
    return (forward + backward) / 2


@dataclass(frozen=True)
class TuneOptions:
    """How long and how hard to train.

    Args:
        epochs: Passes over the training buyer photos.
        batch: Toys per step, each with one buyer and one gallery view.
        lr: Peak learning rate of the blocks; the head learns ten times faster.
        holdout: Share of toys kept for validation.
        seed: Seeds the split, the batches and the views.
    """

    epochs: int = 8
    batch: int = 24
    lr: float = 1e-5
    holdout: float = 0.15
    seed: int = 0


@dataclass
class TuneReport:
    """Validation top-1 accuracy before training and after each epoch."""

    baseline: float
    epochs: list[dict[str, float]] = field(default_factory=list)
    best_epoch: int = 0

    @property
    def best(self) -> float:
        """Return the best validation accuracy, the baseline included."""
        return max([self.baseline, *(e["top1"] for e in self.epochs)])


def open_photo(path: Path) -> Image.Image:
    """Open a photo upright and no larger than training needs; boxes refer to this."""
    image = load_image(path)
    image.thumbnail((_LARGEST, _LARGEST))
    return image


def detect_boxes(paths: Sequence[Path], detector: ToyDetector) -> dict[Path, list[Box]]:
    """Find the toys in every photo once, before training needs the GPU."""
    boxes = {}
    for done, path in enumerate(paths, 1):
        boxes[path] = detector.boxes(open_photo(path))
        if done % 200 == 0 or done == len(paths):
            log.info("toys detected", done=done, total=len(paths))
    return boxes


def all_photos(products: Sequence[TrainingProduct]) -> list[Path]:
    """Return every buyer and gallery photo of the toys, each once."""
    return list(dict.fromkeys(p for t in products for p in (*t.buyer, *t.gallery)))


class _Photos:
    """Photos and their toy boxes, read once and kept for every epoch."""

    def __init__(self, boxes: Mapping[Path, list[Box]]) -> None:
        self._boxes = boxes
        self._images: dict[Path, Image.Image] = {}

    def get(self, path: Path) -> tuple[Image.Image, list[Box]]:
        if path not in self._images:
            self._images[path] = open_photo(path)
        return self._images[path], list(self._boxes.get(path, []))


def validate(
    tuner: TowerTuner,
    photos: Callable[[Path], tuple[Image.Image, list[Box]]],
    queries: Sequence[TrainingProduct],
    gallery: Sequence[TrainingProduct],
) -> float:
    """Return the share of held-out buyer photos whose toy ranks first.

    Each photo counts its whole view and its surest toy, and a toy its gallery's
    best-matching view, as the search scores cards.
    """
    tuner.eval()

    def views(path: Path) -> list[Image.Image]:
        image, boxes = photos(path)
        return [image, image.crop(boxes[0])] if boxes else [image]

    owners, images = [], []
    for index, toy in enumerate(gallery):
        for path in toy.gallery:
            found = views(path)
            images += found
            owners += [index] * len(found)
    vectors = tuner.embed(images)
    owner = np.array(owners)
    position = {toy.key: index for index, toy in enumerate(gallery)}
    hits = total = 0
    for toy in queries:
        for path in toy.buyer:
            similarity = (tuner.embed(views(path)) @ vectors.T).max(axis=0)
            best = np.full(len(gallery), -np.inf)
            np.maximum.at(best, owner, similarity)
            hits += int(best.argmax() == position[toy.key])
            total += 1
    return hits / total if total else 0.0


def finetune(
    tuner: TowerTuner,
    products: Sequence[TrainingProduct],
    boxes: Mapping[Path, list[Box]],
    options: TuneOptions,
    out: Path,
) -> TuneReport:
    """Train the tower's last blocks and save the epoch that validates best.

    Args:
        tuner: The tower to train, its learning blocks unfrozen.
        products: The labelled Ozon toys.
        boxes: The toys `detect_boxes` found in each photo; a photo without
            boxes trains on its whole view only.
        options: How long and how hard to train.
        out: Where the learnt weights go, as safetensors with a JSON beside them.
    """
    rng = random.Random(options.seed)
    torch.manual_seed(options.seed)
    train, held_out = split_products(products, options.holdout, options.seed)
    photos = _Photos(boxes)
    report = TuneReport(baseline=validate(tuner, photos.get, held_out, products))
    log.info("baseline validated", top1=round(report.baseline, 3), toys=len(train))
    blocks = [p for n, p in tuner.trainable().items() if ".head." not in f".{n}"]
    head = [p for n, p in tuner.trainable().items() if ".head." in f".{n}"]
    optimizer = torch.optim.AdamW(
        [{"params": blocks, "lr": options.lr}, {"params": head, "lr": 10 * options.lr}],
        weight_decay=0.05,
    )
    steps_per_epoch = max(1, sum(len(t.buyer) for t in train) // options.batch)
    total = steps_per_epoch * options.epochs
    warmup = max(1, total // 10)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer,
        lambda step: (
            min(1.0, (step + 1) / warmup)
            * 0.5
            * (1 + math.cos(math.pi * min(1.0, step / total)))
        ),
    )
    best_state = {
        name: value.detach().clone() for name, value in tuner.trainable().items()
    }
    for epoch in range(1, options.epochs + 1):
        tuner.train()
        losses = []
        for _ in range(steps_per_epoch):
            toys = rng.sample(train, min(options.batch, len(train)))
            buyer = [random_view(*photos.get(rng.choice(t.buyer)), rng) for t in toys]
            gallery = [
                random_view(*photos.get(rng.choice(t.gallery)), rng) for t in toys
            ]
            embedded = tuner(tuner.pixels(buyer + gallery))
            loss = contrastive_loss(embedded[: len(toys)], embedded[len(toys) :])
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            schedule.step()
            losses.append(loss.item())
        top1 = validate(tuner, photos.get, held_out, products)
        improved = top1 > report.best
        loss = float(np.mean(losses))
        report.epochs.append({"epoch": epoch, "loss": loss, "top1": top1})
        log.info("epoch trained", epoch=epoch, loss=round(loss, 3), top1=round(top1, 3))
        if improved:
            report.best_epoch = epoch
            best_state = {
                name: value.detach().clone()
                for name, value in tuner.trainable().items()
            }
    save_adapter(best_state, out, tuner, report, options)
    return report


def save_adapter(
    state: Mapping[str, torch.Tensor],
    out: Path,
    tuner: TowerTuner,
    report: TuneReport,
    options: TuneOptions,
) -> None:
    """Write the learnt weights in half precision and what produced them."""
    out.parent.mkdir(parents=True, exist_ok=True)
    save_file(
        {name: value.half().contiguous().cpu() for name, value in state.items()}, out
    )
    meta = {
        "base": tuner.model_name,
        "trainable_blocks": len(tuner.tower.encoder.layers) - tuner.split,
        "options": options.__dict__,
        "baseline_top1": report.baseline,
        "epochs": report.epochs,
        "best_epoch": report.best_epoch,
    }
    out.with_suffix(".json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8"
    )
