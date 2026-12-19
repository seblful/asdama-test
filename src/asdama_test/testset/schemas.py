"""Response models of the held-out review photos, and so part of the API contract."""

from typing import Literal

from pydantic import BaseModel, Field

from asdama_test.catalog.schemas import CatalogCard
from asdama_test.evaluate import Outcome
from asdama_test.photo_search.schemas import SearchAnswer

Scene = Literal["one_toy", "several_toys", "no_toy"]


class ReviewPhoto(BaseModel):
    """A buyer's photo from a Wildberries review; never part of the test base."""

    id: str
    image_url: str
    truth: CatalogCard = Field(description="The card the buyer received")
    sibling_in_base: bool = Field(
        description="Whether a card of the same product group is in the test base"
    )
    same_as: CatalogCard | None = Field(
        default=None,
        description="The base card that sells the very same product, such as "
        "another size, when the buyer's own card is not in the base",
    )
    scene: Scene | None = Field(
        description="What the photo shows, as two labelers saw it; None if unlabelled"
    )
    packaged: bool = Field(
        default=False, description="The labelers saw the toy in its packaging"
    )
    outcome: Outcome | None = Field(
        description="How the evaluation judged its answer; None before it ran"
    )
    toys: int | None = Field(
        default=None,
        description="How many toys the evaluation's detector saw; None if unrecorded",
    )


class EdgeSummary(BaseModel):
    """How the search copes with photos of several toys and photos of none."""

    single: int = Field(description="Held-out photos of one toy alone")
    extra_items: float = Field(description="Share of them given a made-up second toy")
    multi: int = Field(description="Held-out in-base photos with other toys beside")
    multi_found: float = Field(description="Share of them whose card was answered")
    multi_items: float = Field(description="Mean number of toys answered on them")
    no_toy: int = Field(description="Photos with no toy to recognise")
    no_toy_quiet: float = Field(
        description="Share of them shown no card but the buyer's own"
    )
    no_toy_flagged: float = Field(description="Share of them reported as no toy")
    no_toy_unclear: float = Field(
        description="Share of them reported as a toy that cannot be made out"
    )
    toy_flagged: float = Field(
        description="Share of labelled photos of a toy wrongly reported as no toy"
    )
    toy_unclear: float = Field(
        description="Share of labelled photos of a toy reported as hard to make out"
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
    checker: str | None = Field(
        default=None,
        description="The decision model that checked the best cards; None if none did",
    )
    check_accept: float | None = Field(
        default=None, description="Lowest checked chance counted as found"
    )
    check_margin: float | None = Field(
        default=None, description="Lead in chance over the runner-up for an exact match"
    )
    search_score: float | None = Field(
        default=None, description="The score of the search alone, before the check"
    )
    search_exact: int | None = Field(
        default=None, description="In base, and found exactly by the search alone"
    )
    search_false_match: int | None = Field(
        default=None, description="Not in base, but the search alone showed a card"
    )
    edges: EdgeSummary | None = Field(
        description="Photos of several toys and of none; None without labels"
    )


class CheckedAnswer(BaseModel):
    """The answer to a held-out photo, judged against the card the buyer received."""

    photo: ReviewPhoto
    answer: SearchAnswer
    outcome: Outcome
