"""Tests for reading the checked labels of buyer photos."""

from pathlib import Path

from asdama_test.dataset import write_jsonl
from asdama_test.labels import PhotoLabel, read_labels


def test_labels_are_read_by_photo(tmp_path: Path) -> None:
    """Each label is found by the path of the photo it describes."""
    label = PhotoLabel(
        photo="wildberries/photos/reviews/r1/0.webp",
        product=7,
        verdict="unusable",
        packaged=True,
        other_toys=False,
        agreed=False,
    )
    path = tmp_path / "labels.jsonl"
    write_jsonl(path, [label])

    assert read_labels(path) == {label.photo: label}


def test_photos_never_labelled_have_no_labels(tmp_path: Path) -> None:
    """A missing labels file means no photo is labelled, not an error."""
    assert read_labels(tmp_path / "labels.jsonl") == {}
