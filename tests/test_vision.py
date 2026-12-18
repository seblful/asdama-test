"""Tests for the model-free parts of the vision module."""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
import torch
from PIL import Image

from asdama_test.vision import (
    PhotoEncoder,
    _useful_boxes,
    existing_adapter,
    half_is_fast,
)
from tests.fakes import ColorEmbedder, HalvesDetector, palette, save_photo


class CountingEmbedder(ColorEmbedder):
    """Count the images it embeds."""

    def __init__(self) -> None:
        self.embedded = 0

    def embed(self, images: Sequence[Image.Image]) -> np.ndarray:
        """Count, then embed as the mean colour."""
        self.embedded += len(images)
        return super().embed(images)


def test_boxes_that_add_nothing_are_dropped() -> None:
    """A box over most of the photo, or a speck, is not a toy worth cropping."""
    boxes = [[0, 0, 100, 100], [10, 10, 11, 11], [20, 20, 60, 80]]

    kept = list(_useful_boxes(boxes, (100, 100)))

    assert len(kept) == 1


def test_kept_boxes_are_padded_but_stay_inside_the_photo() -> None:
    """Padding keeps the toy's outline, clipped at the photo's edges."""
    ((x0, y0, x1, y1),) = _useful_boxes([[0, 10, 50, 60]], (100, 100))

    assert (x0, x1) == (0, 54)
    assert (y0, y1) == (6, 64)


def test_encoder_embeds_each_photo_once(tmp_path: Path) -> None:
    """A photo seen before comes from memory, its views in the order asked for."""
    red, green, blue = (
        save_photo(tmp_path / f"{i}.webp", color) for i, color in enumerate(palette(3))
    )
    embedder = CountingEmbedder()
    encoder = PhotoEncoder(embedder, HalvesDetector(), "both")

    first = encoder.encode([red, green])
    again = encoder.encode([green, blue, red])

    assert embedder.embedded == 3 * 3  # three photos, three views each
    assert again.owners.tolist() == [0, 0, 0, 1, 1, 1, 2, 2, 2]
    np.testing.assert_array_equal(again.of(0), first.of(1))
    np.testing.assert_array_equal(again.of(2), first.of(0))


def test_half_precision_is_never_used_on_a_cpu() -> None:
    """Without a GPU, half precision only loses accuracy."""
    assert not half_is_fast("cpu")


@pytest.mark.parametrize(
    ("capability", "name", "fast"),
    [
        ((8, 6), "NVIDIA GeForce RTX 3050 Ti Laptop GPU", True),
        ((7, 5), "NVIDIA GeForce GTX 1660 Ti", False),
        ((7, 5), "NVIDIA GeForce RTX 2070", True),
        ((6, 1), "NVIDIA GeForce GTX 1080", False),
    ],
)
def test_half_precision_needs_tensor_cores(
    monkeypatch: pytest.MonkeyPatch,
    capability: tuple[int, int],
    name: str,
    fast: bool,
) -> None:
    """Cards without tensor cores run half precision slower, so they keep single."""
    monkeypatch.setattr(torch.cuda, "get_device_capability", lambda _: capability)
    monkeypatch.setattr(torch.cuda, "get_device_name", lambda _: name)

    assert half_is_fast("cuda") is fast


def test_an_adapter_is_loaded_only_when_set_and_on_disk(tmp_path: Path) -> None:
    """Missing weights fall back to the base model; the index guards the rest."""
    weights = tmp_path / "tuned.safetensors"
    weights.write_bytes(b"")

    assert existing_adapter("") is None
    assert existing_adapter(str(tmp_path / "missing.safetensors")) is None
    assert existing_adapter(str(weights)) == weights
