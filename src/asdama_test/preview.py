"""Put a query photo next to the catalog photos it matched, for a visual check."""

from collections.abc import Sequence
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw, ImageFont

from asdama_test.images import load_image

_HEIGHT: Final = 480
_GAP: Final = 16
_CAPTION: Final = 32


def side_by_side(query: Path, matches: Sequence[tuple[Path, str]], out: Path) -> Path:
    """Save the query photo and the matched photos in one row, and return the file.

    Args:
        query: The photo that was searched for.
        matches: Each matched card's photo with its caption, best first.
        out: Where to save the picture.
    """
    tiles = [(load_image(query), "query"), *((load_image(p), c) for p, c in matches)]
    resized = [(_fit(image), caption) for image, caption in tiles]
    width = sum(image.width for image, _ in resized) + _GAP * (len(resized) + 1)
    canvas = Image.new("RGB", (width, _HEIGHT + _CAPTION + 2 * _GAP), "white")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=20)
    x = _GAP
    for image, caption in resized:
        canvas.paste(image, (x, _GAP))
        draw.text((x, _GAP + _HEIGHT + 6), caption, fill="black", font=font)
        x += image.width + _GAP
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return out


def _fit(image: Image.Image) -> Image.Image:
    """Scale to the row height, keeping the aspect ratio."""
    return image.resize((max(1, round(image.width * _HEIGHT / image.height)), _HEIGHT))
