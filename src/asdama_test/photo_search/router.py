"""HTTP route of the photo search: an uploaded photo in, the answer out."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile

from asdama_test.photo_search.schemas import SearchAnswer
from asdama_test.photo_search.service import (
    PhotoFinder,
    PhotoTooLargeError,
    UnreadablePhotoError,
)
from asdama_test.problem import Problem

router = APIRouter(prefix="/search", tags=["search"])


def _finder(request: Request) -> PhotoFinder:
    """Return the search the app loaded when it started."""
    finder: PhotoFinder = request.app.state.finder
    return finder


@router.post(
    "",
    responses={
        413: {"model": Problem, "description": "The file or its image is too large"},
        415: {"model": Problem, "description": "The file is not an image"},
    },
)
def search_photo(
    photo: UploadFile, finder: Annotated[PhotoFinder, Depends(_finder)]
) -> SearchAnswer:
    """Find the toy in an uploaded photo among the cards of the test base."""
    try:
        return finder.find_upload(photo.file)
    except UnreadablePhotoError as error:
        raise HTTPException(415, "the file is not an image that can be read") from error
    except PhotoTooLargeError as error:
        raise HTTPException(413, "the photo is too large to search") from error
