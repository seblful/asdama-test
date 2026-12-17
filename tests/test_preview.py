"""Tests for the side-by-side preview and the contact sheet."""

from pathlib import Path

from PIL import Image

from asdama_test.preview import contact_sheet, side_by_side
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


def test_contact_sheet_stacks_one_row_per_title(tmp_path: Path) -> None:
    """Rows of different lengths stack under each other, as wide as the widest."""
    red = save_photo(tmp_path / "r.webp", (255, 0, 0))
    blue = save_photo(tmp_path / "b.webp", (0, 0, 255))

    out = contact_sheet(
        [("#1", [(red, "buyer"), (blue, "card")]), ("#2", [(red, "buyer")])],
        tmp_path / "sheet.jpg",
        height=120,
    )

    with Image.open(out) as sheet:
        assert sheet.height > 2 * 120
        assert sheet.width > 2 * 80  # two 40x60 photos scaled to 80x120
