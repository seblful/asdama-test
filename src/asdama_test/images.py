"""Photo loading shared by the models, the previews and the API; no torch needed."""

from collections.abc import Sequence
from pathlib import Path
from typing import BinaryIO, Final

from PIL import Image, ImageOps

Box = tuple[int, int, int, int]
"""A region of a photo in pixels: left, top, right and bottom."""

# Two boxes overlapping this much frame the same toy.
SAME_TOY: Final = 0.5
# A box this much inside another is part of it, or one of a group it frames.
INSIDE: Final = 0.8
# Fingerprints of one photo saved twice differ in a few bits; other photos in ~32.
_SAME_PHOTO_BITS: Final = 6


class ImageTooLargeError(ValueError):
    """The image has more pixels than the caller accepts."""


def area(box: Box) -> int:
    """Return the area of a box in pixels."""
    x0, y0, x1, y1 = box
    return max(0, x1 - x0) * max(0, y1 - y0)


def intersection(a: Box, b: Box) -> int:
    """Return the area two boxes share."""
    return area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def overlap(a: Box, b: Box) -> float:
    """Return the intersection over the union of two boxes."""
    shared = intersection(a, b)
    union = area(a) + area(b) - shared
    return shared / union if union else 0.0


def inside(part: Box, whole: Box) -> bool:
    """Tell whether most of `part` lies within `whole`."""
    return area(part) > 0 and intersection(part, whole) / area(part) >= INSIDE


def nested(a: Box, b: Box) -> bool:
    """Tell whether one box lies mostly within the other."""
    return inside(a, b) or inside(b, a)


def distinct_toys(boxes: Sequence[Box]) -> list[Box]:
    """Drop group boxes and duplicates, keeping the order of confidence.

    A detector frames a row of toys as one more "toy": a box around two or more
    boxes that are not nested in each other is such a group. A box that overlaps a
    more confident one this much frames the same toy. A box inside one other box may
    be a part of it or a toy of a group framed alone, which geometry cannot tell, so
    it stays for the search to settle.
    """
    groups = {
        i
        for i, box in enumerate(boxes)
        if _holds_separate_boxes(box, [b for j, b in enumerate(boxes) if j != i])
    }
    kept: list[Box] = []
    for i, box in enumerate(boxes):
        if i in groups or any(overlap(box, k) > SAME_TOY for k in kept):
            continue
        kept.append(box)
    return kept


def _holds_separate_boxes(box: Box, others: Sequence[Box]) -> bool:
    """Tell whether two boxes lie within `box` side by side, not one in the other."""
    members = [other for other in others if inside(other, box)]
    return any(
        not nested(a, b) and overlap(a, b) <= SAME_TOY
        for i, a in enumerate(members)
        for b in members[i + 1 :]
    )


def load_image(
    source: Path | BinaryIO, *, max_pixels: int | None = None
) -> Image.Image:
    """Open a photo, from a path or an open binary file, upright and as RGB.

    Transparent parts turn white, as a browser shows them on a white page, not the
    black that dropping the alpha channel leaves.

    Args:
        source: The photo's path, or the file holding it.
        max_pixels: Refuse an image larger than this, before decoding it.

    Raises:
        ImageTooLargeError: The image has more than `max_pixels` pixels.
    """
    with Image.open(source) as image:
        # Opening reads only the header, so the size is known before any decoding.
        width, height = image.size
        if max_pixels is not None and width * height > max_pixels:
            message = f"{width}x{height} pixels, over {max_pixels}"
            raise ImageTooLargeError(message)
        upright = ImageOps.exif_transpose(image)
        if not upright.has_transparency_data:
            return upright.convert("RGB")
        white = Image.new("RGBA", upright.size, (255, 255, 255, 255))
        return Image.alpha_composite(white, upright.convert("RGBA")).convert("RGB")


def pad_to_square(image: Image.Image) -> Image.Image:
    """Pad to a white square, so that a model's center crop cuts nothing off."""
    side = max(image.size)
    square = Image.new("RGB", (side, side), (255, 255, 255))
    square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    return square


def fingerprint(image: Image.Image) -> int:
    """Return a 64-bit fingerprint that survives resizing and recompression.

    Each bit says whether a pixel of an 8 by 9 thumbnail is brighter than the one
    to its left, so a repost of the photo keeps nearly every bit.
    """
    small = image.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
    pixels = small.tobytes()
    bits = 0
    for row in range(8):
        for col in range(8):
            left, right = pixels[row * 9 + col], pixels[row * 9 + col + 1]
            bits = bits << 1 | (right > left)
    return bits


def same_photo(a: int, b: int) -> bool:
    """Tell whether two fingerprints belong to one photo."""
    return (a ^ b).bit_count() <= _SAME_PHOTO_BITS
