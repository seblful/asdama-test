"""Tests for the model-free parts of the vision module."""

from asdama_test.vision import _useful_boxes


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
