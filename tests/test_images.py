"""Tests for loading photos."""

from io import BytesIO

from PIL import Image

from asdama_test.images import load_image

_ORIENTATION = 0x0112  # the EXIF tag a phone sets instead of rotating the pixels


def test_photo_loads_from_an_open_file_as_rgb() -> None:
    """An upload arrives as a file object, not a path, and may carry alpha."""
    buffer = BytesIO()
    Image.new("RGBA", (30, 10), (0, 255, 0, 255)).save(buffer, format="PNG")
    buffer.seek(0)

    image = load_image(buffer)

    assert (image.mode, image.size) == ("RGB", (30, 10))


def test_photo_is_turned_upright() -> None:
    """A phone photo tagged "rotate 90°" loads rotated, as a browser shows it."""
    exif = Image.Exif()
    exif[_ORIENTATION] = 6
    buffer = BytesIO()
    Image.new("RGB", (30, 10)).save(buffer, format="JPEG", exif=exif)
    buffer.seek(0)

    assert load_image(buffer).size == (10, 30)
