"""Tests for the model-free parts of the vision module."""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from PIL import Image

from asdama_test.vision import PhotoEncoder, _useful_boxes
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
