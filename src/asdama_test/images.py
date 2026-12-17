"""Photo loading shared by the models and the previews; no torch needed."""

from pathlib import Path

from PIL import Image, ImageOps


def load_image(path: Path) -> Image.Image:
    """Open a photo upright, as RGB."""
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def pad_to_square(image: Image.Image) -> Image.Image:
    """Pad to a white square, so that a model's center crop cuts nothing off."""
    side = max(image.size)
    square = Image.new("RGB", (side, side), (255, 255, 255))
    square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    return square
