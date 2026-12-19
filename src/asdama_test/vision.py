"""Turn photos into embedding vectors: find the toy, then embed each view of it.

Catalog photos are infographics (banners, logos, a series-wide template) and review
photos show the toy in a hand, a bag or a box. Cropping the toy with a detector
removes most of that; the whole photo is embedded as well, as a fallback for
photos the detector misreads, and a card scores its best-matching view.
"""

import functools
import hashlib
import json
import warnings
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, Protocol

import numpy as np
import torch
from PIL import Image
from safetensors.torch import load_file
from transformers import AutoImageProcessor, AutoModel
from transformers.utils import logging as transformers_logging

from asdama_test.images import Box, distinct_toys, load_image, pad_to_square
from asdama_test.logging import get_logger
from asdama_test.settings import ModelSettings

log = get_logger(__name__)

# Weight-loading bars and SigLIP 2's harmless token-id warnings would bury the answer.
transformers_logging.set_verbosity_error()
transformers_logging.disable_progress_bar()

Views = Literal["full", "crops", "both"]

_BATCH: Final = 16
_PROGRESS_EVERY: Final = 4 * _BATCH
# What an index or a box cache records when no detector cropped the photos.
NO_DETECTOR: Final = "none"


def resolve_device(device: str) -> str:
    """Map `auto` to CUDA when it is available, else to the CPU."""
    if device != "auto":
        return device
    return "cuda" if torch.cuda.is_available() else "cpu"


def half_is_fast(device: str) -> bool:
    """Tell whether half precision speeds the device up rather than slowing it down.

    Only tensor cores run it fast: a CPU gains nothing, and the GTX 16 series, which
    shares compute capability 7.5 with cards that have them, runs SigLIP 2 five
    times slower in half precision than in single.
    """
    if not device.startswith("cuda"):
        return False
    major, _ = torch.cuda.get_device_capability(device)
    return major >= 7 and "GTX 16" not in torch.cuda.get_device_name(device)


def _batches[T](items: Sequence[T], size: int) -> Iterator[Sequence[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


class ImageEmbedder(Protocol):
    """Anything that turns images into unit-length vectors."""

    model_name: str

    def embed(self, images: Sequence[Image.Image]) -> np.ndarray:
        """Return one L2-normalized float32 row per image."""
        ...


class ToyDetector(Protocol):
    """Anything that finds the toys in a photo."""

    name: str

    def boxes(self, image: Image.Image) -> list[Box]:
        """Return the boxes of the detected toys, most confident first."""
        ...


class Embedder:
    """Embed images with a Hugging Face vision backbone into unit-length vectors.

    Args:
        model_name: The Hugging Face model, or a folder holding one.
        device: Where to run it; `auto` picks CUDA when available.
        adapter: Fine-tuned weights of the tower's last blocks, from `finetune`;
            its name joins the model's, so an index of the base model is refused.
    """

    def __init__(
        self, model_name: str, device: str, adapter: Path | None = None
    ) -> None:
        self.model_name = (
            model_name if adapter is None else f"{model_name}+{adapter.stem}"
        )
        self._device = resolve_device(device)
        # Half precision halves the memory, which lets SigLIP 2 so400m fit a 4 GB
        # laptop GPU, where tensor cores also make it faster.
        self._dtype = torch.float16 if half_is_fast(self._device) else torch.float32
        self._processor = AutoImageProcessor.from_pretrained(model_name)
        model = AutoModel.from_pretrained(model_name, dtype=self._dtype)
        # Search never uses SigLIP's text tower, so only the image tower is kept;
        # DINOv2 has nothing else.
        self._tower = getattr(model, "vision_model", model).eval().to(self._device)
        if adapter is not None:
            self._load_adapter(adapter, model_name)

    def _load_adapter(self, adapter: Path, model_name: str) -> None:
        """Overwrite the tower's last blocks with fine-tuned weights.

        Raises:
            ValueError: The weights were trained from another model or do not fit.
        """
        meta = adapter.with_suffix(".json")
        if meta.exists():
            base = json.loads(meta.read_text(encoding="utf-8"))["base"]
            if base != model_name:
                msg = f"{adapter.name} was trained from {base}, not {model_name}"
                raise ValueError(msg)
        weights = load_file(adapter)
        unknown = set(weights) - {name for name, _ in self._tower.named_parameters()}
        if unknown:
            msg = f"{adapter.name} has weights the tower lacks: {sorted(unknown)[:3]}"
            raise ValueError(msg)
        self._tower.load_state_dict(weights, strict=False)

    @torch.inference_mode()
    def embed(self, images: Sequence[Image.Image]) -> np.ndarray:
        """Return one L2-normalized float32 row per image."""
        rows = []
        for batch in _batches(images, _BATCH):
            inputs = self._processor(
                images=[pad_to_square(image) for image in batch], return_tensors="pt"
            )
            pixels = inputs["pixel_values"].to(self._device, self._dtype)
            # SigLIP's image features are its tower's pooled output (what
            # get_image_features returns); DINOv2 pools to its CLS token.
            features = self._tower(pixel_values=pixels).pooler_output
            rows.append(
                torch.nn.functional.normalize(features.float(), dim=-1).cpu().numpy()
            )
        return np.concatenate(rows) if rows else np.zeros((0, 0), np.float32)


class ToyFinder:
    """Find the toys in a photo with the fine-tuned detector and cut them out.

    The detector is YOLOE-26 small taught to find toys on Ozon photos by
    `scripts/train_detector.py`, exported to TorchScript so the search runs it with
    PyTorch alone and without the training library.

    Args:
        path: The exported detector.
        device: Where to run it; `auto` picks CUDA when available.
        threshold: Lowest confidence counted as a toy.
        max_crops: Most toys cut out of one photo.
        size: The side of the square the detector was exported for.
    """

    def __init__(
        self,
        path: Path,
        device: str,
        *,
        threshold: float = 0.25,
        max_crops: int = 6,
        size: int = 640,
    ) -> None:
        self._device = resolve_device(device)
        with warnings.catch_warnings():
            # Torch advises torch.export over TorchScript on Python 3.14, but YOLOE-26
            # exports only to TorchScript, which loads and runs fine.
            warnings.filterwarnings("ignore", ".*torch.jit.load", FutureWarning)
            self._model = torch.jit.load(str(path), map_location=self._device).eval()
        self._threshold = threshold
        self._max_crops = max_crops
        self._size = size
        # By content, not file name: a retrained detector is often saved over the old.
        self.name = file_digest(path)

    @torch.inference_mode()
    def boxes(self, image: Image.Image) -> list[Box]:
        """Return the boxes worth cropping, most confident first."""
        pixels, scale, (left, top) = letterbox(image.convert("RGB"), self._size)
        # Each row is x0, y0, x1, y1, confidence, class in the letterboxed square.
        rows = self._model(pixels.to(self._device))[0].float().cpu()
        rows = rows[rows[:, 4] >= self._threshold]
        rows = rows[rows[:, 4].argsort(descending=True)]
        raw = [
            (
                (x0 - left) / scale,
                (y0 - top) / scale,
                (x1 - left) / scale,
                (y1 - top) / scale,
            )
            for x0, y0, x1, y1 in rows[:, :4].tolist()
        ]
        return distinct_toys(list(_useful_boxes(raw, image.size)))[: self._max_crops]


def letterbox(
    image: Image.Image, size: int
) -> tuple[torch.Tensor, float, tuple[int, int]]:
    """Fit a photo into a grey square, the way the detector saw photos in training.

    Returns:
        A batch of one RGB image scaled to [0, 1], the scale the photo was resized
        by, and the left and top padding.
    """
    scale = min(size / image.width, size / image.height)
    width, height = round(image.width * scale), round(image.height * scale)
    # Rounded as Ultralytics does, so the toy lands on the same pixels as in training.
    left, top = round((size - width) / 2 - 0.1), round((size - height) / 2 - 0.1)
    array = torch.from_numpy(np.asarray(image, dtype=np.float32) / 255)
    # Without antialiasing, like the OpenCV resize the detector was trained through;
    # PIL's smoother downscaling costs it half its confidence.
    resized = torch.nn.functional.interpolate(
        array.permute(2, 0, 1)[None], (height, width), mode="bilinear"
    )
    pixels = torch.full((1, 3, size, size), 114 / 255)
    pixels[..., top : top + height, left : left + width] = resized
    return pixels, scale, (left, top)


def _useful_boxes(
    boxes: Sequence[Sequence[float]], size: tuple[int, int]
) -> Iterator[Box]:
    """Yield boxes worth cropping, padded a little to keep the toy's outline.

    A box covering most of the photo adds nothing over the full view, and a tiny one
    is a detail (a logo, a hand) rather than the toy.
    """
    width, height = size
    for x0, y0, x1, y1 in boxes:
        share = (x1 - x0) * (y1 - y0) / (width * height)
        if not 0.02 <= share <= 0.9:
            continue
        pad_x, pad_y = 0.08 * (x1 - x0), 0.08 * (y1 - y0)
        yield (
            int(max(0, x0 - pad_x)),
            int(max(0, y0 - pad_y)),
            int(min(width, x1 + pad_x)),
            int(min(height, y1 + pad_y)),
        )


@dataclass(frozen=True)
class EncodedImage:
    """The vectors of one photo's views, each tagged with the box it shows.

    Args:
        vectors: Unit-length rows, one per view.
        views: For each row, the toy box it was cut from; None is the whole photo.
    """

    vectors: np.ndarray
    views: tuple[Box | None, ...]

    @property
    def boxes(self) -> tuple[Box, ...]:
        """Return the detected toys, most confident first."""
        return tuple(view for view in self.views if view is not None)


@dataclass(frozen=True)
class EncodedPhotos:
    """Vectors of several photos, each row tagged with the photo it came from."""

    vectors: np.ndarray
    owners: np.ndarray
    views: tuple[tuple[Box | None, ...], ...]

    def of(self, photo: int) -> np.ndarray:
        """Return the vectors of one photo's views."""
        return self.vectors[self.owners == photo]

    def image(self, photo: int) -> EncodedImage:
        """Return one photo's vectors with the box each of them shows."""
        return EncodedImage(self.of(photo), self.views[photo])


class PhotoEncoder:
    """Embed photos as views: the whole photo, the detected toys, or both.

    Args:
        embedder: Turns a view into a shape vector.
        cropper: Finds the toys; without one every photo is a single full view.
        views: Which views of a photo to embed.
    """

    def __init__(
        self,
        embedder: ImageEmbedder,
        cropper: ToyDetector | None,
        views: Views = "both",
    ) -> None:
        self.embedder = embedder
        self._cropper = cropper
        self._views = views
        self._cache: dict[Path, EncodedImage] = {}

    @property
    def detects(self) -> bool:
        """Tell whether a detector looks for the toys in each photo."""
        return self._cropper is not None and self._views != "full"

    @property
    def detector(self) -> str:
        """Name the detector whose crops the vectors include, or `NO_DETECTOR`."""
        if self._cropper is None or not self.detects:
            return NO_DETECTOR
        return self._cropper.name

    def boxes(self, image: Image.Image) -> list[Box]:
        """Return where the toys are, most confident first; none if crops go unused."""
        if self._cropper is None or not self.detects:
            return []
        return self._cropper.boxes(image)

    def view_boxes(self, boxes: Sequence[Box]) -> tuple[Box | None, ...]:
        """Return the box each view shows, given the toys found; None is the photo."""
        if not boxes:
            return (None,)
        return tuple(boxes) if self._views == "crops" else (None, *boxes)

    def views(self, image: Image.Image, boxes: Sequence[Box]) -> list[Image.Image]:
        """Return the images that stand for one photo, given where its toys are."""
        return [
            image if box is None else image.crop(box) for box in self.view_boxes(boxes)
        ]

    def encode_image(self, image: Image.Image) -> EncodedImage:
        """Find the toys in one photo and embed its views."""
        boxes = self.boxes(image)
        vectors = self.embedder.embed(self.views(image, boxes))
        return EncodedImage(vectors, self.view_boxes(boxes))

    def encode(self, paths: Sequence[Path]) -> EncodedPhotos:
        """Embed every view of every photo, a batch of photos at a time.

        Each photo's vectors are kept, so splits that share photos embed them once.
        """
        new = list(dict.fromkeys(path for path in paths if path not in self._cache))
        for start in range(0, len(new), _BATCH):
            batch = new[start : start + _BATCH]
            images = [load_image(path) for path in batch]
            boxes = [self.boxes(image) for image in images]
            pairs = zip(images, boxes, strict=True)
            views = [self.views(image, found) for image, found in pairs]
            vectors = self.embedder.embed([image for group in views for image in group])
            bounds = np.cumsum([len(group) for group in views])[:-1]
            for path, found, block in zip(
                batch, boxes, np.split(vectors, bounds), strict=True
            ):
                self._cache[path] = EncodedImage(block, self.view_boxes(found))
            done = start + len(batch)
            if len(new) > _BATCH and (done % _PROGRESS_EVERY == 0 or done == len(new)):
                log.info("photos encoded", done=done, total=len(new))
        encoded = [self._cache[path] for path in paths]
        blocks = [image.vectors for image in encoded]
        owners = np.repeat(np.arange(len(paths)), [len(block) for block in blocks])
        stacked = np.concatenate(blocks) if blocks else np.zeros((0, 0), np.float32)
        return EncodedPhotos(
            stacked, owners.astype(np.int64), tuple(image.views for image in encoded)
        )


def existing_adapter(path: str) -> Path | None:
    """Return the fine-tuned weights to load: None when unset or not on disk.

    Without the weights the base model still works; an index built with them names
    them, so the search then refuses it rather than mixing two models.
    """
    if not path:
        return None
    adapter = Path(path)
    if not adapter.exists():
        log.warning("adapter not found, using the base model", adapter=path)
        return None
    return adapter


def file_digest(path: Path) -> str:
    """Return a short SHA-256 of a file's bytes, read again only when the file changes.

    Args:
        path: The file, such as a model's weights.
    """
    stat = path.stat()
    return _digest(path.resolve(), stat.st_mtime_ns, stat.st_size)


@functools.cache
def _digest(path: Path, mtime_ns: int, size: int) -> str:
    """Hash the file; its time and size key the cache, so an edited file is reread."""
    sha = hashlib.sha256()
    with path.open("rb") as weights:
        for chunk in iter(lambda: weights.read(1 << 20), b""):
            sha.update(chunk)
    return sha.hexdigest()[:12]


def detector_name(settings: ModelSettings) -> str:
    """Name the detector the settings load, by its weights; `NO_DETECTOR` if none."""
    path = Path(settings.detector)
    if not settings.detector or not path.exists():
        return NO_DETECTOR
    return file_digest(path)


def detector_from_settings(settings: ModelSettings) -> ToyFinder | None:
    """Load the detector the settings name; None when unset or not on disk.

    Without it every photo is one full view, which still works but sees toys in a
    crowd and in a hand less well.
    """
    if not settings.detector:
        return None
    path = Path(settings.detector)
    if not path.exists():
        log.warning("detector not found, photos are not cropped", detector=str(path))
        return None
    return ToyFinder(path, settings.device, threshold=settings.detector_threshold)


def encoder_from_settings(
    settings: ModelSettings, views: Views = "both"
) -> PhotoEncoder:
    """Load the models the settings name.

    Args:
        settings: Which embedder and detector to load, and on which device.
        views: Which views of a photo to embed.
    """
    embedder = Embedder(
        settings.embedder, settings.device, existing_adapter(settings.adapter)
    )
    return PhotoEncoder(embedder, detector_from_settings(settings), views)
