"""Tests for the TorchScript toy detector and the letterbox it reads photos through."""

from pathlib import Path

import pytest
import torch
from PIL import Image

from asdama_test.settings import ModelSettings
from asdama_test.vision import (
    NO_DETECTOR,
    ToyFinder,
    detector_from_settings,
    detector_name,
    file_digest,
    letterbox,
)

# The fake detector is scripted the way Ultralytics exports the real one.
pytestmark = pytest.mark.filterwarnings("ignore:.*torch.jit.script:FutureWarning")


class FixedDetections(torch.nn.Module):
    """Answer every photo with the same detections, as the exported detector would."""

    def __init__(self, rows: list[list[float]]) -> None:
        super().__init__()
        self.rows = torch.nn.Parameter(torch.tensor([rows]), requires_grad=False)

    def forward(self, pixels: torch.Tensor) -> torch.Tensor:
        """Return x0, y0, x1, y1, confidence and class in the letterboxed square."""
        return self.rows + pixels.sum() * 0


def save_detector(tmp_path: Path, rows: list[list[float]]) -> Path:
    """Script and save a fake detector; return its path."""
    path = tmp_path / "detector.torchscript"
    torch.jit.script(FixedDetections(rows)).save(str(path))
    return path


def test_letterbox_keeps_the_proportions_and_centres_the_photo() -> None:
    """A wide photo is scaled to the square's width and padded above and below."""
    pixels, scale, (left, top) = letterbox(Image.new("RGB", (200, 100), "red"), 64)

    assert pixels.shape == (1, 3, 64, 64)
    assert (scale, left, top) == (0.32, 0, 16)
    assert pixels[0, 0, 32, 32] == pytest.approx(1.0)
    assert pixels[0, 0, 0, 32] == pytest.approx(114 / 255)


def test_boxes_come_back_in_photo_pixels_most_confident_first(tmp_path: Path) -> None:
    """Boxes leave the letterbox for the photo's pixels; weak ones are dropped."""
    # A 200 x 100 photo in a 64 px square: scale 0.32, 16 px of padding on top.
    detector = save_detector(
        tmp_path,
        [
            [0.0, 16.0, 16.0, 48.0, 0.6, 0.0],
            [32.0, 16.0, 64.0, 48.0, 0.9, 0.0],
            [0.0, 16.0, 64.0, 48.0, 0.1, 0.0],
        ],
    )
    finder = ToyFinder(detector, "cpu", threshold=0.25, size=64)

    boxes = finder.boxes(Image.new("RGB", (200, 100)))

    # The surer box is the right half, then the left; the filter pads each a little.
    assert len(boxes) == 2
    first, second = boxes
    assert 85 <= first[0] <= 100
    assert first[2] == 200
    assert second[0] == 0
    assert 50 <= second[2] <= 65


def test_no_detector_file_means_no_cropping(tmp_path: Path) -> None:
    """A missing or unset detector leaves photos whole rather than failing."""
    missing = ModelSettings(detector=str(tmp_path / "absent.torchscript"))

    assert detector_from_settings(missing) is None
    assert detector_from_settings(ModelSettings(detector="")) is None


def test_a_detector_on_disk_is_loaded(tmp_path: Path) -> None:
    """The settings name the exported file, and the threshold travels with it."""
    path = save_detector(tmp_path, [[0.0, 0.0, 1.0, 1.0, 0.5, 0.0]])

    finder = detector_from_settings(ModelSettings(detector=str(path), device="cpu"))

    assert isinstance(finder, ToyFinder)


def test_a_detector_retrained_under_its_old_name_is_told_apart(tmp_path: Path) -> None:
    """The detector is named by its weights, so new weights in the old file differ."""
    path = save_detector(tmp_path, [[0.0, 0.0, 1.0, 1.0, 0.5, 0.0]])
    settings = ModelSettings(detector=str(path), device="cpu")
    before = detector_name(settings)
    old = ToyFinder(path, "cpu")
    assert before == old.name == file_digest(path) != ""

    save_detector(
        tmp_path, [[0.0, 0.0, 9.0, 9.0, 0.7, 0.0], [1.0, 1.0, 2.0, 2.0, 0.3, 0]]
    )

    assert detector_name(settings) != before
    assert ToyFinder(path, "cpu").name != old.name
    assert detector_name(ModelSettings(detector="")) == NO_DETECTOR
    assert detector_name(ModelSettings(detector=str(tmp_path / "no"))) == NO_DETECTOR
