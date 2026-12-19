"""Tests for loading photos."""

from io import BytesIO

import pytest
from PIL import Image

from asdama_test.images import Box, ImageTooLargeError, distinct_toys, load_image

_ORIENTATION = 0x0112  # the EXIF tag a phone sets instead of rotating the pixels


def test_photo_loads_from_an_open_file_as_rgb() -> None:
    """An upload arrives as a file object, not a path, and may carry alpha."""
    buffer = BytesIO()
    Image.new("RGBA", (30, 10), (0, 255, 0, 255)).save(buffer, format="PNG")
    buffer.seek(0)

    image = load_image(buffer)

    assert (image.mode, image.size) == ("RGB", (30, 10))


def png(image: Image.Image, **params: object) -> BytesIO:
    """Return an image saved as PNG, ready to be read."""
    buffer = BytesIO()
    image.save(buffer, format="PNG", **params)
    buffer.seek(0)
    return buffer


def test_transparent_parts_turn_white_not_black() -> None:
    """A cut-out toy on a transparent background loads on white, as a page shows it."""
    image = Image.new("RGBA", (20, 10), (0, 0, 0, 0))
    image.paste((255, 0, 0, 255), (0, 0, 10, 10))

    loaded = load_image(png(image))

    assert loaded.getpixel((15, 5)) == (255, 255, 255)
    assert loaded.getpixel((5, 5)) == (255, 0, 0)


def test_transparent_palette_colour_turns_white() -> None:
    """A palette image marks transparency with one colour of its palette."""
    image = Image.new("P", (10, 10), 0)
    image.putpalette([0, 0, 0, 0, 255, 0])
    image.putpixel((0, 0), 1)

    loaded = load_image(png(image, transparency=0))

    assert loaded.getpixel((5, 5)) == (255, 255, 255)
    assert loaded.getpixel((0, 0)) == (0, 255, 0)


def test_image_over_the_pixel_limit_is_refused() -> None:
    """A huge image is refused from its header, before it is decoded."""
    with pytest.raises(ImageTooLargeError, match="300x200"):
        load_image(png(Image.new("1", (300, 200))), max_pixels=50_000)


def test_photo_is_turned_upright() -> None:
    """A phone photo tagged "rotate 90°" loads rotated, as a browser shows it."""
    exif = Image.Exif()
    exif[_ORIENTATION] = 6
    buffer = BytesIO()
    Image.new("RGB", (30, 10)).save(buffer, format="JPEG", exif=exif)
    buffer.seek(0)

    assert load_image(buffer).size == (10, 30)


@pytest.mark.parametrize(
    ("boxes", "kept"),
    [
        ([(0, 0, 10, 10), (20, 0, 30, 10)], [(0, 0, 10, 10), (20, 0, 30, 10)]),
        # A box around two toys side by side frames the group, not a toy.
        (
            [(0, 0, 30, 10), (0, 0, 10, 10), (20, 0, 30, 10)],
            [(0, 0, 10, 10), (20, 0, 30, 10)],
        ),
        # A box that mostly repeats a surer one frames the same toy.
        ([(0, 0, 10, 10), (1, 1, 10, 10)], [(0, 0, 10, 10)]),
        # A box inside one other may be a part or a toy; the search decides.
        ([(0, 0, 30, 30), (5, 5, 10, 10)], [(0, 0, 30, 30), (5, 5, 10, 10)]),
        ([], []),
    ],
)
def test_distinct_toys(boxes: list[Box], kept: list[Box]) -> None:
    """Groups and duplicates are dropped; the rest keep their order."""
    assert distinct_toys(boxes) == kept
