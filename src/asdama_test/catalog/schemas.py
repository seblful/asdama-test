"""Response models of the test base, and so part of the API contract."""

from pydantic import BaseModel, Field


class CatalogCard(BaseModel):
    """A Wildberries card as the catalog shows it: photo, exact title, article, link."""

    nm_id: int = Field(description="Article number on Wildberries")
    imt_id: int = Field(description="Product group; its cards share reviews")
    title: str = Field(description="Exact title from the card, never generated")
    brand: str
    subject: str = Field(description="Wildberries category")
    url: str = Field(description="Product page on Wildberries")
    photo_url: str = Field(description="The card's first photo, served by this API")
    in_base: bool = Field(description="Whether the card is in the test base")
