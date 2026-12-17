"""Lay photos out side by side, to check matches and labels by eye."""

from collections.abc import Sequence
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw, ImageFont

from asdama_test.images import load_image

_GAP: Final = 16
_CAPTION: Final = 32

Captioned = tuple[Path, str]


def side_by_side(query: Path, matches: Sequence[Captioned], out: Path) -> Path:
    """Save the query photo and the matched photos in one row, and return the file.

    Args:
        query: The photo that was searched for.
        matches: Each matched card's photo with its caption, best first.
        out: Where to save the picture.
    """
    return _save(_row([(query, "query"), *matches], height=480), out)


def contact_sheet(
    rows: Sequence[tuple[str, Sequence[Captioned]]], out: Path, *, height: int = 320
) -> Path:
    """Save titled rows of captioned photos, one under another, and return the file.

    Args:
        rows: Each row's title and its photos with their captions.
        out: Where to save the picture.
        height: The height every photo is scaled to.
    """
    pictures = [_row(photos, height=height, title=title) for title, photos in rows]
    width = max(picture.width for picture in pictures)
    sheet = Image.new("RGB", (width, sum(p.height for p in pictures)), "white")
    y = 0
    for picture in pictures:
        sheet.paste(picture, (0, y))
        y += picture.height
    return _save(sheet, out)


def _row(photos: Sequence[Captioned], *, height: int, title: str = "") -> Image.Image:
    """Scale the photos to one height and lay them left to right, under a title."""
    images = [(_fit(load_image(path), height), caption) for path, caption in photos]
    top = _GAP + (_CAPTION if title else 0)
    width = sum(image.width for image, _ in images) + _GAP * (len(images) + 1)
    canvas = Image.new("RGB", (width, top + height + _CAPTION + _GAP), "white")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=20)
    if title:
        draw.text((_GAP, _GAP // 2), title, fill="black", font=font)
    x = _GAP
    for image, caption in images:
        canvas.paste(image, (x, top))
        draw.text((x, top + height + 6), caption, fill="black", font=font)
        x += image.width + _GAP
    return canvas


def _fit(image: Image.Image, height: int) -> Image.Image:
    """Scale to the height, keeping the aspect ratio."""
    return image.resize((max(1, round(image.width * height / image.height)), height))


def _save(picture: Image.Image, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    picture.save(out)
    return out
