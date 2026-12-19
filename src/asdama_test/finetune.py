"""Fine-tune the image tower on buyer photos, so they land near their cards.

The photos come from the training set (`training_set`): labelled Ozon photos and
Wildberries photos of the toys the evaluation never uses, so the Wildberries test
stays honest. A buyer photo and a gallery photo of the product it shows make a
positive pair, the other products of the batch the negatives (a symmetric InfoNCE
loss), joined by gallery photos of toys no buyer photo shows. Only the last blocks
of the tower and its pooling head learn: they fit a 6 GB GPU, and with a few hundred
photos the frozen blocks keep what pretraining knows.
"""

import io
import json
import math
import random
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import numpy as np
import torch
from PIL import Image, ImageEnhance, ImageFilter
from safetensors.torch import save_file
from torch.utils.checkpoint import checkpoint
from transformers import AutoImageProcessor, AutoModel

from asdama_test.images import Box, load_image, pad_to_square
from asdama_test.logging import get_logger
from asdama_test.training_set import Source, TrainingProduct
from asdama_test.vision import ToyDetector, half_is_fast, resolve_device

log = get_logger(__name__)

_TEMPERATURE: Final = 0.05
_EMBED_BATCH: Final = 16
# How much more like its product the bought toy's box must be than the next one.
BOUGHT_MARGIN: Final = 0.05
_LARGEST: Final = 1024


def views(image: Image.Image, boxes: Sequence[Box]) -> list[Image.Image]:
    """Return the views training sees: the whole photo and its surest toy.

    The search embeds the whole photo and its toys, so training shows the model
    both. Every view is cached in memory, so there are no more of them.
    """
    return [image, image.crop(boxes[0])] if boxes else [image]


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
        return self.learn(self.trunk(pixels))

    @torch.no_grad()
    def trunk(self, pixels: torch.Tensor) -> torch.Tensor:
        """Return the hidden states after the frozen blocks, which never change."""
        with self._autocast():
            hidden = self.tower.embeddings(pixels)
            for layer in self.tower.encoder.layers[: self.split]:
                hidden = _layer_output(layer(hidden, None))
        return hidden

    def learn(self, hidden: torch.Tensor) -> torch.Tensor:
        """Run the learning blocks and the head on the frozen blocks' output."""
        # The cache keeps half precision; autocast, where there is one, halves again.
        hidden = hidden.float()
        with self._autocast():
            for layer in self.tower.encoder.layers[self.split :]:
                hidden = self._learning_block(layer, hidden)
            pooled = self.tower.head(self.tower.post_layernorm(hidden))
        return torch.nn.functional.normalize(pooled.float(), dim=-1)

    def _autocast(self) -> torch.autocast:
        fast = half_is_fast(self.device_name)
        return torch.autocast(self.device_name.split(":")[0], torch.float16, fast)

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


def contrastive_loss(
    buyer: torch.Tensor, gallery: torch.Tensor, negatives: torch.Tensor | None = None
) -> torch.Tensor:
    """Return the symmetric InfoNCE loss of matching rows of two batches.

    `negatives` are gallery rows that match no buyer photo; they only add wrong
    answers to the buyer-to-gallery direction.
    """
    columns = gallery if negatives is None else torch.cat([gallery, negatives])
    logits = buyer @ columns.T / _TEMPERATURE
    targets = torch.arange(len(buyer), device=buyer.device)
    forward = torch.nn.functional.cross_entropy(logits, targets)
    backward = torch.nn.functional.cross_entropy(logits[:, : len(gallery)].T, targets)
    return (forward + backward) / 2


def augment(image: Image.Image, rng: random.Random) -> Image.Image:
    """Return the view as another buyer's phone might have taken it.

    A crop, a tilt, blur, compression and other light; never hue or saturation,
    since many toys differ only in colour.
    """
    width, height = image.size
    scale = rng.uniform(0.6, 1.0)
    ratio = math.exp(rng.uniform(math.log(3 / 4), math.log(4 / 3)))
    crop_w = max(1, min(width, round(width * math.sqrt(scale * ratio))))
    crop_h = max(1, min(height, round(height * math.sqrt(scale / ratio))))
    x = rng.randint(0, width - crop_w)
    y = rng.randint(0, height - crop_h)
    image = image.crop((x, y, x + crop_w, y + crop_h)).convert("RGB")
    image = image.rotate(
        rng.uniform(-10, 10), Image.Resampling.BILINEAR, fillcolor=(255, 255, 255)
    )
    if rng.random() < 0.3:
        image = image.filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 1.5)))
    image = ImageEnhance.Brightness(image).enhance(rng.uniform(0.8, 1.2))
    image = ImageEnhance.Contrast(image).enhance(rng.uniform(0.8, 1.2))
    if rng.random() < 0.5:
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=rng.randint(30, 90))
        image = Image.open(buffer).convert("RGB")
    return image


@dataclass(frozen=True)
class TuneOptions:
    """How long and how hard to train.

    Args:
        epochs: Passes over the training buyer photos.
        batch: Products per step, each with one buyer and one gallery view.
        lr: Peak learning rate of the blocks; the head learns ten times faster.
        seed: Seeds the batches and the views.
        negatives: Gallery photos of unshown toys added to each step as wrong
            answers; 0 adds none.
        augment: Whether each step shows the buyer views freshly augmented, which
            runs them through the frozen blocks every time instead of once.
        lookalikes: Share of each batch given to other variants of a figure already
            in it, so that colours and sets of one figure are told apart, not
            only figures from each other.
    """

    epochs: int = 8
    batch: int = 24
    lr: float = 1e-5
    seed: int = 0
    negatives: int = 24
    augment: bool = True
    lookalikes: float = 0.5


@dataclass
class TuneReport:
    """Validation top-1 accuracy before training and after each epoch.

    Each score is `top1` over all held-out photos and `top1_<marketplace>` per
    marketplace, as `validate` returns them; `products` counts the products of
    each part and marketplace, as `train_ozon`.
    """

    baseline: dict[str, float]
    epochs: list[dict[str, float]] = field(default_factory=list)
    best_epoch: int = 0
    products: dict[str, int] = field(default_factory=dict)

    @property
    def best(self) -> tuple[float, float]:
        """Return the best validation top-1 and rank score, the baseline included."""
        return max(_standing(s) for s in [self.baseline, *self.epochs])


def _standing(scores: Mapping[str, float]) -> tuple[float, float]:
    """Return how an epoch ranks: by top-1, ties broken by the mean reciprocal rank.

    About eighty held-out photos give top-1 in steps of 1.2 points, so epochs often
    tie; the rank of the right product separates them where top-1 cannot.
    """
    return scores["top1"], scores.get("mrr", 0.0)


def batch_of(
    train: Sequence[TrainingProduct],
    size: int,
    rng: random.Random,
    *,
    lookalikes: float = 0.0,
    same: Mapping[tuple[Source, int], int] | None = None,
) -> list[TrainingProduct]:
    """Return the products of one step, lookalikes beside each other.

    Args:
        train: The products that train.
        size: How many products the step holds.
        rng: Draws the products.
        lookalikes: Share of the batch taken by other variants of a figure in it.
        same: Listings of one product under several keys, such as a toy sold on
            both marketplaces; two of them in one batch would be each other's
            wrong answers, so a batch holds one at most.
    """
    same = same or {}
    variants: dict[str, list[TrainingProduct]] = {}
    for product in train:
        if product.toy:
            variants.setdefault(f"{product.source}|{product.toy}", []).append(product)
    order = rng.sample(list(train), len(train))
    chosen: list[TrainingProduct] = []
    taken: set[object] = set()

    def take(product: TrainingProduct) -> bool:
        key = (product.source, product.key)
        identity = same.get(key, key)
        if key in taken or identity in taken or len(chosen) >= size:
            return False
        chosen.append(product)
        taken.update({key, identity})
        return True

    paired = round(size * lookalikes / 2)
    for product in order:
        if paired <= 0 or len(chosen) >= size - 1:
            break
        siblings = [
            s
            for s in variants.get(f"{product.source}|{product.toy}", [])
            if s.key != product.key
        ]
        if not siblings or (product.source, product.key) in taken:
            continue
        sibling = rng.choice(siblings)
        identity = same.get((sibling.source, sibling.key))
        if identity is not None and identity == same.get((product.source, product.key)):
            continue
        if take(product) and take(sibling):
            paired -= 1
    for product in order:
        take(product)
    return chosen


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


@torch.no_grad()
def bought_boxes(
    tuner: TowerTuner,
    products: Sequence[TrainingProduct],
    boxes: Mapping[Path, Sequence[Box]],
    crowded: Collection[Path],
    margin: float = BOUGHT_MARGIN,
) -> dict[Path, list[Box]]:
    """Return the box of the bought toy on crowded photos, where it is clear.

    A photo of several toys was labelled with the product the buyer received, not
    with which toy that is. Its own product's seller pictures pick the box most like
    them; the pick stands only when it beats the next box, or with one box the
    whole photo, by `margin`, since a wrong box would teach another toy's look.

    Args:
        tuner: The tower before training, which already tells most toys apart.
        products: The products whose crowded buyer photos may get a box.
        boxes: The toys the detector found in each photo.
        crowded: Buyer photos with other toys beside the bought one.
        margin: How much more like the product the picked box must be.
    """
    tuner.eval()
    picked: dict[Path, list[Box]] = {}
    for product in products:
        photos = [path for path in product.buyer if path in crowded and boxes.get(path)]
        if not photos:
            continue
        gallery = tuner.embed([open_photo(path) for path in product.gallery])
        for path in photos:
            image = open_photo(path)
            found = list(boxes[path])
            vectors = tuner.embed([image, *(image.crop(box) for box in found)])
            scores = (vectors @ gallery.T).max(axis=1)
            order = np.argsort(-scores[1:])
            best = scores[1:][order[0]]
            runner_up = scores[1:][order[1]] if len(order) > 1 else scores[0]
            if best - runner_up >= margin:
                picked[path] = [found[order[0]]]
    return picked


def frozen_views(
    tuner: TowerTuner, paths: Sequence[Path], boxes: Mapping[Path, list[Box]]
) -> dict[Path, torch.Tensor]:
    """Run every view of every photo through the frozen blocks once.

    Training then runs only the blocks that learn, several times faster on the
    photos that need no fresh augmentation.
    """
    cached = {}
    for done, path in enumerate(paths, 1):
        photo_views = views(open_photo(path), boxes.get(path, []))
        cached[path] = tuner.trunk(tuner.pixels(photo_views)).half().cpu()
        if done % 200 == 0 or done == len(paths):
            log.info("views cached", done=done, total=len(paths))
    return cached


@torch.no_grad()
def _embed_cached(tuner: TowerTuner, hidden: torch.Tensor) -> np.ndarray:
    rows = [
        tuner.learn(hidden[start : start + _EMBED_BATCH].to(tuner.device_name))
        for start in range(0, len(hidden), _EMBED_BATCH)
    ]
    return torch.cat(rows).cpu().numpy()


def validate(
    tuner: TowerTuner,
    cached: Mapping[Path, torch.Tensor],
    queries: Sequence[TrainingProduct],
    gallery: Sequence[TrainingProduct],
) -> dict[str, float]:
    """Return the share of held-out buyer photos whose product ranks first.

    A photo counts its whole view and its surest toy, and a product its gallery's
    best-matching view, as the search scores cards. The share is given over all
    photos (`top1`) and per marketplace (`top1_ozon`, `top1_wildberries`), with
    the mean reciprocal rank of the right product (`mrr`).
    """
    tuner.eval()
    owners, blocks = [], []
    for index, toy in enumerate(gallery):
        for path in toy.gallery:
            blocks.append(_embed_cached(tuner, cached[path]))
            owners += [index] * len(cached[path])
    vectors = np.concatenate(blocks)
    owner = np.array(owners)
    position = {(toy.source, toy.key): index for index, toy in enumerate(gallery)}
    hits: dict[str, list[bool]] = {}
    reciprocal: list[float] = []
    for toy in queries:
        for path in toy.buyer:
            similarity = (_embed_cached(tuner, cached[path][:2]) @ vectors.T).max(
                axis=0
            )
            best = np.full(len(gallery), -np.inf)
            np.maximum.at(best, owner, similarity)
            right = best[position[toy.source, toy.key]]
            found = bool(best.argmax() == position[toy.source, toy.key])
            hits.setdefault(toy.source, []).append(found)
            reciprocal.append(1 / (1 + int((best > right).sum())))
    every = [found for source in hits.values() for found in source]
    scores = {"top1": float(np.mean(every)) if every else 0.0}
    scores["mrr"] = float(np.mean(reciprocal)) if reciprocal else 0.0
    scores |= {f"top1_{name}": float(np.mean(found)) for name, found in hits.items()}
    return scores


def finetune(
    tuner: TowerTuner,
    train: Sequence[TrainingProduct],
    held_out: Sequence[TrainingProduct],
    boxes: Mapping[Path, list[Box]],
    options: TuneOptions,
    out: Path,
    *,
    negatives: Sequence[Sequence[Path]] = (),
    crowded: Collection[Path] = frozenset(),
    same: Mapping[tuple[Source, int], int] | None = None,
) -> TuneReport:
    """Train the tower's last blocks and save the epoch that validates best.

    Args:
        tuner: The tower to train, its learning blocks unfrozen.
        train: The products that train.
        held_out: The products that validate; their buyer photos are ranked against
            the galleries of every product.
        boxes: The toys `detect_boxes` found in each photo; a photo without
            boxes trains on its whole view only.
        options: How long and how hard to train.
        out: Where the learnt weights go, as safetensors with a JSON beside them.
        negatives: The gallery photos of each toy no buyer photo shows.
        crowded: Buyer photos with other toys beside the bought one; a training
            photo trains on the box `bought_boxes` picks, or on the whole view
            only when the pick is unclear, as its surest toy may be another.
        same: Listings of one product under several keys, never in one batch.
    """
    rng = random.Random(options.seed)
    torch.manual_seed(options.seed)
    # Held-out crowded photos keep the whole view only: picking their box by their
    # own product would grade validation with the answer.
    picked = bought_boxes(tuner, train, boxes, crowded)
    log.info("bought toys boxed", photos=len(picked), crowded=len(crowded))
    boxes = {
        path: picked.get(path, []) if path in crowded else list(b)
        for path, b in boxes.items()
    }
    products = [*train, *held_out]
    # Augmented buyer views pass the frozen blocks at every step, so training buyer
    # photos need no cache then.
    cached_buyers = held_out if options.augment else products
    paths = [
        *(p for product in products for p in product.gallery),
        *(p for product in cached_buyers for p in product.buyer),
        *(p for gallery in negatives for p in gallery),
    ]
    cached = frozen_views(tuner, list(dict.fromkeys(paths)), boxes)
    report = TuneReport(
        baseline=validate(tuner, cached, held_out, products),
        products=dict(
            Counter(f"train_{p.source}" for p in train)
            + Counter(f"val_{p.source}" for p in held_out)
        )
        | {"negatives": len(negatives), "crowded_boxed": len(picked)},
    )
    log.info("baseline validated", **_rounded(report.baseline), products=len(train))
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

    def sample(photos: Sequence[Path]) -> torch.Tensor:
        photo_views = cached[rng.choice(photos)]
        return photo_views[rng.randrange(len(photo_views))]

    def buyer_views(toys: Sequence[TrainingProduct]) -> torch.Tensor:
        if not options.augment:
            return torch.stack([sample(t.buyer) for t in toys]).to(tuner.device_name)
        images = []
        for toy in toys:
            path = rng.choice(toy.buyer)
            photo_views = views(open_photo(path), boxes.get(path, []))
            images.append(augment(rng.choice(photo_views), rng))
        return tuner.trunk(tuner.pixels(images))

    best_state = {
        name: value.detach().clone() for name, value in tuner.trainable().items()
    }
    for epoch in range(1, options.epochs + 1):
        tuner.train()
        losses = []
        for _ in range(steps_per_epoch):
            toys = batch_of(
                train, options.batch, rng, lookalikes=options.lookalikes, same=same
            )
            gallery = torch.stack([sample(t.gallery) for t in toys])
            hidden = torch.cat(
                [buyer_views(toys).half(), gallery.to(tuner.device_name)]
            )
            embedded = tuner.learn(hidden)
            wrong = None
            if negatives and options.negatives:
                picked = rng.sample(negatives, min(options.negatives, len(negatives)))
                # Without gradients they cost one forward pass; they move the buyer
                # photos away from them, which is all they are for.
                with torch.no_grad():
                    stacked = torch.stack([sample(g) for g in picked])
                    wrong = tuner.learn(stacked.to(tuner.device_name))
            loss = contrastive_loss(embedded[: len(toys)], embedded[len(toys) :], wrong)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            schedule.step()
            losses.append(loss.item())
        scores = validate(tuner, cached, held_out, products)
        improved = _standing(scores) > report.best
        loss = float(np.mean(losses))
        report.epochs.append({"epoch": epoch, "loss": loss, **scores})
        log.info("epoch trained", epoch=epoch, loss=round(loss, 3), **_rounded(scores))
        if improved:
            report.best_epoch = epoch
            best_state = {
                name: value.detach().clone()
                for name, value in tuner.trainable().items()
            }
    save_adapter(best_state, out, tuner, report, options)
    return report


def _rounded(scores: Mapping[str, float]) -> dict[str, float]:
    return {name: round(value, 3) for name, value in scores.items()}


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
        "products": report.products,
        "baseline": report.baseline,
        "epochs": report.epochs,
        "best_epoch": report.best_epoch,
    }
    out.with_suffix(".json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8"
    )
