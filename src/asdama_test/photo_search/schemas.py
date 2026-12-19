"""Response models of the photo search, and so part of the API contract."""

from pydantic import BaseModel, Field

from asdama_test.catalog.schemas import CatalogCard
from asdama_test.matcher import Verdict
from asdama_test.search import PhotoVerdict


class Match(BaseModel):
    """A card the photo may show, and how closely."""

    card: CatalogCard
    score: float = Field(
        description="Similarity corrected with CSLS, or when checked the chance from "
        "0 to 1 that the card is the photo's product; higher is closer"
    )
    checked: bool = Field(
        default=False,
        description="The score is the Gemini decision model's chance, not a similarity",
    )


class ToyBox(BaseModel):
    """Where the detector found a toy, in fractions of the photo's width and height."""

    left: float
    top: float
    width: float
    height: float


class ShortlistedCard(BaseModel):
    """One of the main toy's best cards by similarity, and what the check made of it."""

    card: CatalogCard
    similarity: float = Field(description="Similarity corrected with CSLS")
    chance: float | None = Field(
        description="The Gemini decision model's chance from 0 to 1 that the card is "
        "the photo's product; None when nothing checked it"
    )


class OtherToy(BaseModel):
    """Another toy in the photo that matches cards of the test base."""

    verdict: Verdict = Field(description="Found, or ambiguous between several cards")
    matches: list[Match] = Field(description="One card if found, up to three if not")
    box: ToyBox | None = Field(description="Where the toy is in the photo")


class SearchAnswer(BaseModel):
    """What a photo shows: its main toy, other toys from the base, or nothing."""

    verdict: PhotoVerdict = Field(
        description="About the main toy; no_toy when the detector saw no toy at all"
    )
    matches: list[Match] = Field(
        description="One card if found, up to three if ambiguous, none if not found"
    )
    box: ToyBox | None = Field(
        description="Where the main toy is; None when the whole photo matched best"
    )
    nearest: Match | None = Field(
        description="The closest card when none is close enough to be the answer"
    )
    others: list[OtherToy] = Field(
        description="Other toys in the photo that match cards of the test base"
    )
    unmatched: list[ToyBox] = Field(
        description="Where the other toys are that match no card of the test base"
    )
    boxes: list[ToyBox] = Field(description="The toys found, most confident first")
    accept: float = Field(description="Lowest similarity counted as found")
    margin: float = Field(description="Lead over the runner-up for an exact match")
    check_accept: float | None = Field(
        default=None,
        description="Lowest checked chance counted as found; None without thresholds "
        "for the check",
    )
    check_margin: float | None = Field(
        default=None, description="Lead in checked chance for an exact match"
    )
    shortlist: list[ShortlistedCard] = Field(
        default_factory=list,
        description="The three cards most similar to the photo, each with the check's "
        "chance: the steps the answer was decided from",
    )
    elapsed_ms: int = Field(description="Time the search took, models already loaded")
