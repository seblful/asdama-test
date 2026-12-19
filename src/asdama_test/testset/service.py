"""The buyer photos held out for testing, and how the search does on them."""

import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Self

from pydantic import ValidationError

from asdama_test.catalog.service import Catalog
from asdama_test.dataset import DataLayout
from asdama_test.evaluate import Outcome, judge
from asdama_test.images import load_image
from asdama_test.labels import PhotoLabel
from asdama_test.logging import get_logger
from asdama_test.matcher import Candidate, Decision, Verdict
from asdama_test.photo_search.schemas import Match, SearchAnswer
from asdama_test.photo_search.service import PhotoFinder
from asdama_test.search import PhotoVerdict
from asdama_test.split import Query
from asdama_test.testset.schemas import (
    CheckedAnswer,
    EdgeSummary,
    EvaluationSummary,
    ReviewPhoto,
    Scene,
)

log = get_logger(__name__)

# The evaluation's reports on held-out photos, at the thresholds it calibrated.
_REPORT: Final = "test (tuned)"
_SEARCH_ONLY: Final = "test (search only)"
_EDGES: Final = "edge cases (tuned)"


def photo_id(query: Query) -> str:
    """Return a URL-safe id of a query photo: its review and its place in it."""
    return f"{query.review_id}-{Path(query.photo).stem}"


@dataclass(frozen=True)
class HeldOutPhotos:
    """The test part of the split: buyer photos labelled with the card received.

    Args:
        root: The data directory that photo paths are relative to.
        queries: The held-out photos, by id.
        labels: The checked labels of the photos, by path.
        outcomes: How the evaluation judged each photo's answer, by photo path.
        toys: How many toys the detector saw on each photo, by photo path.
        summary: The evaluation's totals; None before it ran.
        catalog: The cards the photos are labelled with.
        finder: The search the photos are checked against.
    """

    root: Path
    queries: Mapping[str, Query]
    labels: Mapping[str, PhotoLabel]
    outcomes: Mapping[str, Outcome]
    summary: EvaluationSummary | None
    catalog: Catalog
    finder: PhotoFinder
    toys: Mapping[str, int] = field(default_factory=dict)

    @classmethod
    def load(
        cls,
        layout: DataLayout,
        queries: Sequence[Query],
        catalog: Catalog,
        finder: PhotoFinder,
        labels: Mapping[str, PhotoLabel] | None = None,
    ) -> Self:
        """Read the held-out photos' labels and the results the evaluation saved.

        Args:
            layout: Where the photos and the evaluation results are.
            queries: The held-out photos: the test part of the split, and the
                photos with no toy, which must find nothing.
            catalog: The cards the photos are labelled with.
            finder: The search the photos are checked against.
            labels: The checked labels of the photos, by path.
        """
        return cls(
            root=layout.root,
            queries={photo_id(query): query for query in queries},
            labels=labels or {},
            outcomes=_read_outcomes(layout.results / "evaluation.csv"),
            toys=_read_toys(layout.results / "evaluation.csv"),
            summary=_read_summary(layout.results / "evaluation.json"),
            catalog=catalog,
            finder=finder,
        )

    def photos(self) -> list[ReviewPhoto]:
        """Return every held-out photo with its label."""
        return [self._photo(key, query) for key, query in self.queries.items()]

    def image(self, key: str) -> Path | None:
        """Return the file of a held-out photo; None for an unknown id."""
        query = self.queries.get(key)
        return self.root / query.photo if query else None

    def check(self, key: str) -> CheckedAnswer | None:
        """Search for the toy in a held-out photo and judge the answer.

        Returns None for an unknown id.
        """
        query = self.queries.get(key)
        if query is None:
            return None
        answer = self.finder.find(load_image(self.root / query.photo))
        others = [_shown(toy.verdict, toy.matches) for toy in answer.others]
        return CheckedAnswer(
            photo=self._photo(key, query),
            answer=answer,
            outcome=judge(query, _decision(answer), others),
        )

    def _photo(self, key: str, query: Query) -> ReviewPhoto:
        return ReviewPhoto(
            id=key,
            image_url=f"/api/testset/{key}/image",
            truth=self.catalog.card(query.nm_id),
            sibling_in_base=query.sibling_in_base,
            same_as=self.catalog.card(query.same[0]) if query.same else None,
            scene=_scene(self.labels.get(query.photo)),
            packaged=_packaged(self.labels.get(query.photo)),
            outcome=self.outcomes.get(query.photo),
            toys=self.toys.get(query.photo),
        )


def _scene(label: PhotoLabel | None) -> Scene | None:
    """Return what the photo shows besides the toy, as the labelers saw it."""
    if label is None:
        return None
    if label.verdict == "unusable":
        return "no_toy"
    return "several_toys" if label.other_toys else "one_toy"


def _packaged(label: PhotoLabel | None) -> bool:
    """Return whether the labelers saw the toy in its packaging."""
    return label is not None and label.packaged


def _decision(answer: SearchAnswer) -> Decision:
    """Return the decision on the main toy, as the evaluation judges it."""
    shown = answer.verdict in {PhotoVerdict.FOUND, PhotoVerdict.AMBIGUOUS}
    verdict = Verdict(answer.verdict.value) if shown else Verdict.NOT_FOUND
    return _shown(verdict, answer.matches)


def _shown(verdict: Verdict, matches: Sequence[Match]) -> Decision:
    """Return a toy's answer as a decision on the cards it shows."""
    return Decision(verdict, tuple(Candidate(m.card.nm_id, m.score) for m in matches))


def _read_toys(path: Path) -> dict[str, int]:
    """Read how many toys the evaluation saw on each photo; none in older answers."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as rows:
        return {
            row["photo"]: int(row["toys"])
            for row in csv.DictReader(rows)
            if row.get("toys")
        }


def _read_outcomes(path: Path) -> dict[str, Outcome]:
    """Read each photo's outcome from the evaluation's answers, if it ran."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as rows:
        return {row["photo"]: Outcome(row["outcome"]) for row in csv.DictReader(rows)}


def _read_summary(path: Path) -> EvaluationSummary | None:
    """Read the evaluation's totals on held-out photos, if it ran.

    A summary written by an older evaluation lacks the newer totals, which read as
    None; one that cannot be read at all is left out with a warning, so the app
    still starts and serves everything else.
    """
    if not path.exists():
        return None
    try:
        return _summary(json.loads(path.read_text(encoding="utf-8")))
    # ValidationError and JSONDecodeError are ValueErrors.
    except (OSError, ValueError, KeyError, TypeError) as error:
        log.warning("evaluation summary unreadable", path=str(path), error=repr(error))
        return None


def _summary(reports: Mapping[str, Any]) -> EvaluationSummary:
    """Return the totals of the evaluation's reports, None for what they lack."""
    report = reports[_REPORT]
    outcomes = report["outcomes"]
    checked = report["thresholds"].get("checked") or {}
    search_only = reports.get(_SEARCH_ONLY) or {}
    search_outcomes = search_only.get("outcomes") or {}
    return EvaluationSummary(
        photos_in_base=report["in_base"],
        photos_not_in_base=report["not_in_base"],
        **{outcome.value: outcomes[outcome.value] for outcome in Outcome},
        top1=report["top1"],
        top3=report["top3"],
        accept=report["thresholds"]["accept"],
        margin=report["thresholds"]["margin"],
        score=report["score"],
        checker=reports.get("checker"),
        check_accept=checked.get("accept"),
        check_margin=checked.get("margin"),
        search_score=search_only.get("score"),
        search_exact=search_outcomes.get("exact"),
        search_false_match=search_outcomes.get("false_match"),
        edges=_edges(reports),
    )


def _edges(reports: Mapping[str, Any]) -> EdgeSummary | None:
    """Return the edge-case totals; None without labels or in an older shape."""
    edges = reports.get(_EDGES) if reports.get("labelled") else None
    if not edges:
        return None
    try:
        return EdgeSummary.model_validate(edges)
    except ValidationError as error:
        log.warning("edge cases unreadable", error=repr(error))
        return None
