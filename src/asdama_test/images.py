"""Photo loading shared by the models, the previews and the API; no torch needed."""

from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageOps

Box = tuple[int, int, int, int]
"""A region of a photo in pixels: left, top, right and bottom."""


def load_image(source: Path | BinaryIO) -> Image.Image:
    """Open a photo, from a path or an open binary file, upright and as RGB."""
    with Image.open(source) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def pad_to_square(image: Image.Image) -> Image.Image:
    """Pad to a white square, so that a model's center crop cuts nothing off."""
    side = max(image.size)
    square = Image.new("RGB", (side, side), (255, 255, 255))
    square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    return square
