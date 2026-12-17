"""Response models of the held-out review photos, and so part of the API contract."""

from pydantic import BaseModel, Field

from asdama_test.catalog.schemas import CatalogCard
from asdama_test.evaluate import Outcome
from asdama_test.photo_search.schemas import SearchAnswer


class ReviewPhoto(BaseModel):
    """A buyer's photo from a Wildberries review; never part of the test base."""

    id: str
    image_url: str
    truth: CatalogCard = Field(description="The card the buyer received")
    sibling_in_base: bool = Field(
        description="Whether a card of the same product group is in the test base"
    )
    outcome: Outcome | None = Field(
        description="How the evaluation judged its answer; None before it ran"
    )


class EvaluationSummary(BaseModel):
    """How the search did on the held-out photos, as the evaluation measured it."""

    photos_in_base: int
    photos_not_in_base: int
    exact: int = Field(description="In base, and found exactly")
    ambiguous_hit: int = Field(description="In base, and among several cards shown")
    wrong: int = Field(description="In base, but other cards were shown")
    missed: int = Field(description="In base, but reported as not found")
    rejected: int = Field(description="Not in base, and reported as not found")
    false_match: int = Field(description="Not in base, but a card was shown")
    top1: float = Field(description="Share of in-base photos whose card ranks first")
    top3: float = Field(description="Share of in-base photos with their card in top 3")
    accept: float
    margin: float
    score: float = Field(description="Mean of the found and the rejected rates")


class CheckedAnswer(BaseModel):
    """The answer to a held-out photo, judged against the card the buyer received."""

    photo: ReviewPhoto
    answer: SearchAnswer
    outcome: Outcome
