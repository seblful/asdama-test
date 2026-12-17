"""Tests for the side-by-side preview."""

from pathlib import Path

from PIL import Image

from asdama_test.preview import side_by_side
from tests.fakes import save_photo


def test_preview_puts_every_photo_in_one_row(tmp_path: Path) -> None:
    """The query and each match are scaled to one height and laid side by side."""
    query = save_photo(tmp_path / "q.webp", (255, 0, 0))
    match = save_photo(tmp_path / "m.webp", (0, 0, 255))

    out = side_by_side(
        query, [(match, "1 0.91"), (match, "2 0.88")], tmp_path / "out" / "p.jpg"
    )

    with Image.open(out) as picture:
        assert picture.height > 480
        assert picture.width > 3 * 320
