"""HTTP routes of the test base: its cards and their photos."""

from typing import Annotated, Final

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from asdama_test.catalog.schemas import CatalogCard
from asdama_test.catalog.service import Catalog
from asdama_test.problem import Problem

router = APIRouter(prefix="/cards", tags=["catalog"])


def _catalog(request: Request) -> Catalog:
    """Return the test base the app loaded when it started."""
    catalog: Catalog = request.app.state.catalog
    return catalog


CatalogDep = Annotated[Catalog, Depends(_catalog)]

# A photo never changes under its address, so the browser need not ask twice.
PHOTO_HEADERS: Final = {"Cache-Control": "public, max-age=86400"}


@router.get("")
def list_cards(catalog: CatalogDep) -> list[CatalogCard]:
    """Return the cards of the test base."""
    return catalog.base_cards()


@router.get(
    "/{nm_id}/photo",
    response_class=FileResponse,
    responses={200: {"content": {"image/webp": {}}}, 404: {"model": Problem}},
)
def read_card_photo(nm_id: int, catalog: CatalogDep) -> FileResponse:
    """Return a card's first photo, for any collected card."""
    photo = catalog.photo(nm_id)
    if photo is None:
        raise HTTPException(404, f"no photo of card {nm_id}")
    return FileResponse(photo, headers=PHOTO_HEADERS)
