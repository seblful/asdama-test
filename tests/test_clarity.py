"""Tests for the probe that tells a photo whose toy cannot be made out."""

from pathlib import Path

import numpy as np
import pytest

from asdama_test.clarity import (
    UNCLEAR_AT,
    ClarityProbe,
    fit_probe,
    load_probe,
    out_of_fold,
    probe_photos,
)
from asdama_test.labels import PhotoLabel


def photos(seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Return unit vectors: grey-ish unclear photos and colourful clear ones."""
    rng = np.random.default_rng(seed)
    grey = np.ones((12, 3)) + rng.normal(0, 0.05, (12, 3))
    # One strong channel each, so no colourful photo comes out grey.
    colourful = rng.random((40, 3)) * 0.2
    colourful[np.arange(40), rng.integers(0, 3, 40)] = 1.0
    vectors = np.vstack([grey, colourful])
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors.astype(np.float32), np.r_[np.ones(12, bool), np.zeros(40, bool)]


def test_the_probe_learns_which_photos_are_unclear() -> None:
    """Fitted on labelled vectors, it calls the unclear ones unclear and no others."""
    vectors, unclear = photos()

    chances = fit_probe(vectors, unclear, "fake/color").unclear(vectors)

    assert np.array_equal(chances >= UNCLEAR_AT, unclear)


def test_the_probe_needs_both_kinds_of_photo() -> None:
    """With one class only there is nothing to tell apart."""
    vectors, _ = photos()

    with pytest.raises(ValueError, match="both"):
        fit_probe(vectors, np.zeros(len(vectors), bool), "fake/color")


def test_out_of_fold_chances_come_from_probes_that_never_saw_the_photo() -> None:
    """Each photo is judged by a probe fitted on the others, which still tells."""
    vectors, unclear = photos(1)

    chances = out_of_fold(vectors, unclear)

    assert chances.shape == (len(unclear),)
    assert chances[unclear].min() > chances[~unclear].max()


def test_a_probe_survives_its_file(tmp_path: Path) -> None:
    """Saved and loaded, the probe gives the same chances."""
    vectors, unclear = photos()
    probe = fit_probe(vectors, unclear, "fake/color")
    path = tmp_path / "models" / "clarity.json"

    probe.save(path)
    loaded = ClarityProbe.load(path)

    assert loaded.embedder == "fake/color"
    assert np.allclose(loaded.unclear(vectors), probe.unclear(vectors), atol=1e-5)


def test_only_a_probe_for_the_embedder_in_use_is_loaded(tmp_path: Path) -> None:
    """Unset, missing or made for another model, there is no probe to use."""
    vectors, unclear = photos()
    path = tmp_path / "clarity.json"
    fit_probe(vectors, unclear, "fake/color").save(path)

    assert load_probe("", "fake/color") is None
    assert load_probe(str(tmp_path / "missing.json"), "fake/color") is None
    assert load_probe(str(path), "another/model") is None
    loaded = load_probe(str(path), "fake/color")
    assert loaded is not None
    assert loaded.embedder == "fake/color"


def test_the_probe_never_learns_from_photos_the_embedder_trained_on() -> None:
    """Trained photos would teach it what the embedder knows, not what is clear."""
    labels = {
        name: PhotoLabel(
            photo=name, product=1, verdict="same", packaged=False, agreed=True
        )
        for name in ("a.webp", "b.webp", "c.webp")
    }

    assert probe_photos(labels, {"b.webp"}) == ["a.webp", "c.webp"]
