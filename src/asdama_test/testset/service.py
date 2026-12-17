"""The buyer photos held out for testing, and how the search does on them."""

import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from asdama_test.catalog.service import Catalog
from asdama_test.dataset import DataLayout
from asdama_test.evaluate import Outcome, judge
from asdama_test.images import load_image
from asdama_test.matcher import Candidate, Decision
from asdama_test.photo_search.schemas import SearchAnswer
from asdama_test.photo_search.service import PhotoFinder
from asdama_test.split import Query
from asdama_test.testset.schemas import CheckedAnswer, EvaluationSummary, ReviewPhoto

# The evaluation's report on held-out photos, at the thresholds it calibrated.
_REPORT: Final = "test (tuned)"


def photo_id(query: Query) -> str:
    """Return a URL-safe id of a query photo: its review and its place in it."""
    return f"{query.review_id}-{Path(query.photo).stem}"


@dataclass(frozen=True)
class HeldOutPhotos:
    """The test part of the split: buyer photos labelled with the card received.

    Args:
        root: The data directory that photo paths are relative to.
        queries: The held-out photos, by id.
        outcomes: How the evaluation judged each photo's answer, by photo path.
        summary: The evaluation's totals; None before it ran.
        catalog: The cards the photos are labelled with.
        finder: The search the photos are checked against.
    """

    root: Path
    queries: Mapping[str, Query]
    outcomes: Mapping[str, Outcome]
    summary: EvaluationSummary | None
    catalog: Catalog
    finder: PhotoFinder

    @classmethod
    def load(
        cls,
        layout: DataLayout,
        queries: Sequence[Query],
        catalog: Catalog,
        finder: PhotoFinder,
    ) -> Self:
        """Read the held-out photos' labels and the results the evaluation saved.

        Args:
            layout: Where the photos and the evaluation results are.
            queries: The test part of the split.
            catalog: The cards the photos are labelled with.
            finder: The search the photos are checked against.
        """
        return cls(
            root=layout.root,
            queries={photo_id(query): query for query in queries},
            outcomes=_read_outcomes(layout.results / "evaluation.csv"),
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
        return CheckedAnswer(
            photo=self._photo(key, query),
            answer=answer,
            outcome=judge(query, _decision(answer)),
        )

    def _photo(self, key: str, query: Query) -> ReviewPhoto:
        return ReviewPhoto(
            id=key,
            image_url=f"/api/testset/{key}/image",
            truth=self.catalog.card(query.nm_id),
            sibling_in_base=query.sibling_in_base,
            outcome=self.outcomes.get(query.photo),
        )


def _decision(answer: SearchAnswer) -> Decision:
    """Return the decision an answer shows, as the evaluation judges it."""
    shown = (Candidate(match.card.nm_id, match.score) for match in answer.matches)
    return Decision(answer.verdict, tuple(shown))


def _read_outcomes(path: Path) -> dict[str, Outcome]:
    """Read each photo's outcome from the evaluation's answers, if it ran."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as rows:
        return {row["photo"]: Outcome(row["outcome"]) for row in csv.DictReader(rows)}


def _read_summary(path: Path) -> EvaluationSummary | None:
    """Read the evaluation's totals on held-out photos, if it ran."""
    if not path.exists():
        return None
    report = json.loads(path.read_text(encoding="utf-8"))[_REPORT]
    outcomes = report["outcomes"]
    return EvaluationSummary(
        photos_in_base=report["in_base"],
        photos_not_in_base=report["not_in_base"],
        **{outcome.value: outcomes[outcome.value] for outcome in Outcome},
        top1=report["top1"],
        top3=report["top3"],
        accept=report["thresholds"]["accept"],
        margin=report["thresholds"]["margin"],
        score=report["score"],
    )
