"""Response models of the photo search, and so part of the API contract."""

from pydantic import BaseModel, Field

from asdama_test.catalog.schemas import CatalogCard
from asdama_test.matcher import Verdict


class Match(BaseModel):
    """A card the photo may show, and how closely."""

    card: CatalogCard
    score: float = Field(description="Similarity corrected with CSLS; higher is closer")


class ToyBox(BaseModel):
    """Where the detector found a toy, in fractions of the photo's width and height."""

    left: float
    top: float
    width: float
    height: float


class SearchAnswer(BaseModel):
    """What a photo shows: one card, up to three look-alikes, or none."""

    verdict: Verdict
    matches: list[Match] = Field(
        description="One card if found, up to three if ambiguous, none if not found"
    )
    nearest: Match | None = Field(
        description="The closest card when none is close enough to be the answer"
    )
    boxes: list[ToyBox] = Field(description="The toys found, most confident first")
    accept: float = Field(description="Lowest score counted as found")
    margin: float = Field(description="Lead over the runner-up for an exact match")
    elapsed_ms: int = Field(description="Time the search took, models already loaded")
