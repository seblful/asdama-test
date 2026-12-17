"""HTTP routes of the held-out review photos: list, show, search and totals."""

from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from asdama_test.catalog.router import PHOTO_HEADERS
from asdama_test.problem import Problem
from asdama_test.testset.schemas import CheckedAnswer, EvaluationSummary, ReviewPhoto
from asdama_test.testset.service import HeldOutPhotos

router = APIRouter(prefix="/testset", tags=["testset"])


def _testset(request: Request) -> HeldOutPhotos:
    """Return the held-out photos the app loaded when it started."""
    testset: HeldOutPhotos = request.app.state.testset
    return testset


HeldOutDep = Annotated[HeldOutPhotos, Depends(_testset)]

_UNKNOWN: Final[dict[int | str, dict[str, Any]]] = {
    404: {"model": Problem, "description": "No held-out photo has this id"}
}


@router.get("")
def list_review_photos(testset: HeldOutDep) -> list[ReviewPhoto]:
    """Return the held-out review photos, each with the card the buyer received."""
    return testset.photos()


@router.get(
    "/summary",
    responses={404: {"model": Problem, "description": "The evaluation never ran"}},
)
def read_summary(testset: HeldOutDep) -> EvaluationSummary:
    """Return how the search did on the held-out photos."""
    summary = testset.summary
    if summary is None:
        raise HTTPException(404, "no evaluation results: run `asdama-test evaluate`")
    return summary


@router.get(
    "/{photo_id}/image",
    response_class=FileResponse,
    responses={200: {"content": {"image/webp": {}}}, **_UNKNOWN},
)
def read_review_photo(photo_id: str, testset: HeldOutDep) -> FileResponse:
    """Return a held-out review photo."""
    image = testset.image(photo_id)
    if image is None:
        raise HTTPException(404, f"no held-out photo {photo_id}")
    return FileResponse(image, headers=PHOTO_HEADERS)


@router.post("/{photo_id}/search", responses=_UNKNOWN)
def search_review_photo(photo_id: str, testset: HeldOutDep) -> CheckedAnswer:
    """Search for the toy in a held-out photo and judge the answer."""
    checked = testset.check(photo_id)
    if checked is None:
        raise HTTPException(404, f"no held-out photo {photo_id}")
    return checked
