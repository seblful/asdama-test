"""Turn photos into embedding vectors: find the toy, then embed each view of it.

Catalog photos are infographics (banners, logos, a series-wide template) and review
photos show the toy in a hand, a bag or a box. Cropping the toy with a zero-shot
detector removes most of that; the whole photo is embedded as well, as a fallback for
photos the detector misreads, and a card scores its best-matching view.

DINOv2 is trained to ignore colour, yet ASDAMA prints one model in several filament
colours, so each view also carries a small colour histogram.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, Protocol

import numpy as np
import torch
from PIL import Image
from transformers import (
    AutoImageProcessor,
    AutoModel,
    AutoModelForZeroShotObjectDetection,
    AutoProcessor,
)

from asdama_test.images import load_image, pad_to_square
from asdama_test.logging import get_logger
from asdama_test.settings import ModelSettings

log = get_logger(__name__)

Views = Literal["full", "crops", "both"]
Box = tuple[int, int, int, int]

_BATCH: Final = 16
_PROGRESS_EVERY: Final = 4 * _BATCH
_COLOR_BINS: Final = (12, 4, 4)  # hue, saturation, value
_COLOR_SIDE: Final = 64
# Weights pixels towards the middle, where a crop's toy is, away from its background.
_yy, _xx = np.mgrid[0:_COLOR_SIDE, 0:_COLOR_SIDE] / (_COLOR_SIDE - 1)
_CENTER: Final = np.exp(-((_xx - 0.5) ** 2 + (_yy - 0.5) ** 2) / (2 * 0.25**2)).ravel()


def resolve_device(device: str) -> str:
    """Map `auto` to CUDA when it is available, else to the CPU."""
    if device != "auto":
        return device
    return "cuda" if torch.cuda.is_available() else "cpu"


def _batches[T](items: Sequence[T], size: int) -> Iterator[Sequence[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def color_histogram(image: Image.Image) -> np.ndarray:
    """Return a centre-weighted HSV histogram as a unit-length vector.

    The vector is the square root of the normalized histogram, so the dot product of
    two of them is their Bhattacharyya coefficient: colour mixes into cosine
    similarity like any other embedding.
    """
    small = image.resize((_COLOR_SIDE, _COLOR_SIDE)).convert("HSV")
    hsv = np.asarray(small, dtype=np.float32).reshape(-1, 3) / 256
    hist, _ = np.histogramdd(hsv, bins=_COLOR_BINS, range=[(0, 1)] * 3, weights=_CENTER)
    return np.sqrt(hist.ravel() / hist.sum()).astype(np.float32)


class ImageEmbedder(Protocol):
    """Anything that turns images into unit-length vectors."""

    model_name: str

    def embed(self, images: Sequence[Image.Image]) -> np.ndarray:
        """Return one L2-normalized float32 row per image."""
        ...


class ToyDetector(Protocol):
    """Anything that cuts the toys out of a photo."""

    def crops(self, image: Image.Image) -> list[Image.Image]:
        """Return the detected toys, most confident first."""
        ...


class Embedder:
    """Embed images with a Hugging Face vision backbone into unit-length vectors."""

    def __init__(self, model_name: str, device: str) -> None:
        self.model_name = model_name
        self._device = resolve_device(device)
        self._processor = AutoImageProcessor.from_pretrained(model_name)
        self._model = AutoModel.from_pretrained(model_name).eval().to(self._device)

    @torch.inference_mode()
    def embed(self, images: Sequence[Image.Image]) -> np.ndarray:
        """Return one L2-normalized float32 row per image."""
        rows = []
        for batch in _batches(images, _BATCH):
            inputs = self._processor(
                images=[pad_to_square(image) for image in batch], return_tensors="pt"
            )
            pixels = inputs["pixel_values"].to(self._device)
            # Contrastive models (SigLIP, CLIP) expose their image tower this way;
            # self-supervised ones (DINOv2) return the CLS token as pooler_output.
            if hasattr(self._model, "get_image_features"):
                features = self._model.get_image_features(
                    pixel_values=pixels
                ).pooler_output
            else:
                features = self._model(pixel_values=pixels).pooler_output
            rows.append(
                torch.nn.functional.normalize(features.float(), dim=-1).cpu().numpy()
            )
        return np.concatenate(rows) if rows else np.zeros((0, 0), np.float32)


class Cropper:
    """Find the toys in a photo with a zero-shot detector and cut them out."""

    def __init__(
        self,
        model_name: str,
        prompt: str,
        device: str,
        *,
        threshold: float = 0.3,
        max_crops: int = 3,
        resolution: int = 400,
    ) -> None:
        self._device = resolve_device(device)
        self._prompt = prompt
        self._threshold = threshold
        self._max_crops = max_crops
        # A toy fills much of the frame, so 400 px finds the same boxes as the
        # detector's default 800 px, 3.5 times faster on a CPU.
        self._processor = AutoProcessor.from_pretrained(
            model_name,
            size={"shortest_edge": resolution, "longest_edge": resolution * 5 // 3},
        )
        self._model = (
            AutoModelForZeroShotObjectDetection.from_pretrained(model_name)
            .eval()
            .to(self._device)
        )

    @torch.inference_mode()
    def boxes(self, image: Image.Image) -> list[Box]:
        """Return the boxes worth cropping, most confident first."""
        inputs = self._processor(images=image, text=self._prompt, return_tensors="pt")
        inputs = inputs.to(self._device)
        detection = self._processor.post_process_grounded_object_detection(
            self._model(**inputs),
            inputs["input_ids"],
            threshold=self._threshold,
            text_threshold=self._threshold,
            target_sizes=[(image.height, image.width)],
        )[0]
        order = detection["scores"].argsort(descending=True).tolist()
        raw = [detection["boxes"][i].tolist() for i in order]
        return list(_useful_boxes(raw, image.size))[: self._max_crops]

    def crops(self, image: Image.Image) -> list[Image.Image]:
        """Return the detected toys, most confident first."""
        return [image.crop(box) for box in self.boxes(image)]


def _useful_boxes(boxes: list[list[float]], size: tuple[int, int]) -> Iterator[Box]:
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
class EncodedPhotos:
    """Vectors of several photos, each row tagged with the photo it came from."""

    vectors: np.ndarray
    owners: np.ndarray

    def of(self, photo: int) -> np.ndarray:
        """Return the vectors of one photo's views."""
        return self.vectors[self.owners == photo]


class PhotoEncoder:
    """Embed photos as views: the whole photo, the detected toys, or both.

    Args:
        embedder: Turns a view into a shape vector.
        cropper: Finds the toys; without one every photo is a single full view.
        views: Which views of a photo to embed.
        color_weight: Share of the colour histogram in the cosine similarity of two
            views; the shape embedding gets the rest.
    """

    def __init__(
        self,
        embedder: ImageEmbedder,
        cropper: ToyDetector | None,
        views: Views = "both",
        color_weight: float = 0.0,
    ) -> None:
        self.embedder = embedder
        self._cropper = cropper
        self._views = views
        self._color_weight = color_weight

    def views(self, image: Image.Image) -> list[Image.Image]:
        """Return the images that stand for one photo."""
        crops = self._cropper.crops(image) if self._cropper else []
        if self._views == "full" or not crops:
            return [image]
        return crops if self._views == "crops" else [image, *crops]

    def vectors(self, images: Sequence[Image.Image]) -> np.ndarray:
        """Return one unit-length row per image: shape and colour, weighted."""
        shape = self.embedder.embed(images)
        if not self._color_weight:
            return shape
        color = np.stack([color_histogram(image) for image in images])
        w = self._color_weight
        return np.hstack([np.sqrt(1 - w) * shape, np.sqrt(w) * color])

    def encode(self, paths: Sequence[Path]) -> EncodedPhotos:
        """Embed every view of every photo, a batch of photos at a time."""
        vectors: list[np.ndarray] = []
        owners: list[int] = []
        for start in range(0, len(paths), _BATCH):
            images: list[Image.Image] = []
            for owner, path in enumerate(paths[start : start + _BATCH], start):
                views = self.views(load_image(path))
                images.extend(views)
                owners.extend([owner] * len(views))
            vectors.append(self.vectors(images))
            done = min(start + _BATCH, len(paths))
            if len(paths) > _BATCH and (
                done % _PROGRESS_EVERY == 0 or done == len(paths)
            ):
                log.info("photos encoded", done=done, total=len(paths))
        stacked = np.concatenate(vectors) if vectors else np.zeros((0, 0), np.float32)
        return EncodedPhotos(stacked, np.asarray(owners, dtype=np.int64))


def encoder_from_settings(
    settings: ModelSettings, views: Views = "both"
) -> PhotoEncoder:
    """Load the models the settings name.

    Args:
        settings: Which embedder and detector to load, and on which device.
        views: Which views of a photo to embed.
    """
    embedder = Embedder(settings.embedder, settings.device)
    cropper = (
        Cropper(settings.detector, settings.detector_prompt, settings.device)
        if settings.detector
        else None
    )
    return PhotoEncoder(embedder, cropper, views, settings.color_weight)
