"""Checked labels of buyer photos: does a photo show the toy its buyer received?

A review is filed under the card the buyer received, but its photo may show a closed
box, a different colour, or the toy among other purchases. Two labelers judge every
photo blind, and a third look settles where they disagree; the labels then tell
which photos are fair queries and which test how the search copes with edge cases.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from asdama_test.dataset import Record, read_jsonl

LabelVerdict = Literal["same", "different", "unusable"]


class PhotoLabel(Record):
    """What a buyer photo shows, checked against the product the buyer received.

    Args:
        photo: The buyer photo, relative to the data folder it belongs to.
        product: The card or product the buyer received.
        verdict: `same` is that product's toy; `different` is another toy or
            another colour of it; `unusable` has no toy to recognise (a closed box,
            a blur, an unrelated object).
        packaged: The toy is in a bag or a box.
        other_toys: Other toys share the photo with it.
        agreed: Two independent labelers agreed; otherwise a third look decided.
    """

    photo: str
    product: int
    verdict: LabelVerdict
    packaged: bool
    other_toys: bool = False
    agreed: bool


def read_labels(path: Path) -> Mapping[str, PhotoLabel]:
    """Return the labels by photo; none if the photos were never labelled."""
    if not path.exists():
        return {}
    return {label.photo: label for label in read_jsonl(path, PhotoLabel)}
