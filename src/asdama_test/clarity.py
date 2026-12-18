"""Tell a photo whose toy cannot be made out from a clear one.

Buyers photograph the parcel as often as the toy: a closed bag, a box, a blurred
shot. No card matches such a photo, yet "not in the base" would wrongly say the toy
is not the shop's. A linear probe on the whole-photo vector, which the search
computes anyway, tells these photos apart at no extra cost. It learns from labelled
Ozon photos only, so every Wildberries photo still tests it, and its two classes are
weighted evenly, so even odds is where it calls a photo unclear.

It never learns from photos the embedder trained on: those all show the toy, so the
probe would learn "the embedder knows this photo" instead of "the toy is clear".
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
from pydantic import BaseModel

from asdama_test.labels import PhotoLabel
from asdama_test.logging import get_logger

log = get_logger(__name__)

UNCLEAR_AT: Final = 0.5
# Unit vectors have tiny components; scaled up, a unit L2 penalty is a mild one.
_SCALE: Final = 10.0
_L2: Final = 0.1
_NEWTON_STEPS: Final = 60
_CONVERGED: Final = 1e-7


class _ProbeFile(BaseModel):
    """The probe as saved on disk."""

    embedder: str
    weights: list[float]
    bias: float


@dataclass(frozen=True)
class ClarityProbe:
    """A logistic regression on whole-photo vectors: is the toy hard to make out?

    Args:
        embedder: The model whose vectors it reads; another model's mean nothing.
        weights: One weight per vector component.
        bias: The intercept.
    """

    embedder: str
    weights: np.ndarray
    bias: float

    def unclear(self, vectors: np.ndarray) -> np.ndarray:
        """Return, for each row, the chance that its photo's toy cannot be made out."""
        return _sigmoid(vectors @ self.weights + self.bias)

    def save(self, path: Path) -> None:
        """Write the probe as JSON."""
        saved = _ProbeFile(
            embedder=self.embedder,
            weights=self.weights.astype(float).tolist(),
            bias=self.bias,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(saved.model_dump_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> ClarityProbe:
        """Read a probe written by `save`."""
        saved = _ProbeFile.model_validate_json(path.read_text(encoding="utf-8"))
        return cls(saved.embedder, np.array(saved.weights, np.float32), saved.bias)


def probe_photos(
    labels: Mapping[str, PhotoLabel], trained: Collection[str]
) -> list[str]:
    """Return the labelled photos the probe may learn from: those that never trained.

    Args:
        labels: The checked labels, by photo.
        trained: The photos the embedder trained on.
    """
    return sorted(photo for photo in labels if photo not in trained)


def fit_probe(vectors: np.ndarray, unclear: np.ndarray, embedder: str) -> ClarityProbe:
    """Fit the probe by Newton steps on an evenly weighted, L2-penalised log loss.

    Args:
        vectors: One whole-photo vector per row.
        unclear: Whether each photo's toy cannot be made out.
        embedder: The model that made the vectors.
    """
    labels = unclear.astype(np.float64)
    if labels.min() == labels.max():
        msg = "the probe needs both clear and unclear photos"
        raise ValueError(msg)
    x = np.hstack([vectors.astype(np.float64) * _SCALE, np.ones((len(labels), 1))])
    # Weighted evenly, the few unclear photos count as much as the many clear ones.
    weight = np.where(unclear, 0.5 / labels.mean(), 0.5 / (1 - labels.mean()))
    penalty = np.r_[np.full(x.shape[1] - 1, _L2), 0.0]
    beta = np.zeros(x.shape[1])
    for _ in range(_NEWTON_STEPS):
        chance = _sigmoid(x @ beta)
        gradient = x.T @ (weight * (chance - labels)) + penalty * beta
        curvature = (x.T * (weight * chance * (1 - chance))) @ x + np.diag(penalty)
        step = np.linalg.solve(curvature + 1e-9 * np.eye(len(beta)), gradient)
        beta -= step
        if np.abs(step).max() < _CONVERGED:
            break
    weights = (beta[:-1] * _SCALE).astype(np.float32)
    return ClarityProbe(embedder, weights, float(beta[-1]))


def out_of_fold(
    vectors: np.ndarray, unclear: np.ndarray, *, folds: int = 5, seed: int = 0
) -> np.ndarray:
    """Return each photo's chance from a probe fitted without it.

    Args:
        vectors: One whole-photo vector per row.
        unclear: Whether each photo's toy cannot be made out.
        folds: How many probes to fit, each leaving out a share of the photos.
        seed: Seed of the assignment of photos to folds.
    """
    fold = np.random.default_rng(seed).permutation(len(unclear)) % folds
    chances = np.zeros(len(unclear))
    for k in range(folds):
        probe = fit_probe(vectors[fold != k], unclear[fold != k], "")
        chances[fold == k] = probe.unclear(vectors[fold == k])
    return chances


def load_probe(path: str, embedder: str) -> ClarityProbe | None:
    """Return the probe at `path` for `embedder`; None when unset, missing or stale.

    Without it the search still answers; only photos it cannot make out are then
    reported as "not found" instead.
    """
    if not path:
        return None
    if not Path(path).exists():
        log.warning("clarity probe not found, train it with train-clarity", path=path)
        return None
    probe = ClarityProbe.load(Path(path))
    if probe.embedder != embedder:
        log.warning(
            "clarity probe is for another embedder, retrain it",
            probe=probe.embedder,
            embedder=embedder,
        )
        return None
    return probe


def _sigmoid(z: np.ndarray) -> np.ndarray:
    # tanh never overflows, unlike exp on a large negative input.
    return 0.5 * (1 + np.tanh(z / 2))
