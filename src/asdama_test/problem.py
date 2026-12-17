"""The error body of every refused request, as FastAPI's HTTPException writes it."""

from pydantic import BaseModel


class Problem(BaseModel):
    """Why the request was refused."""

    detail: str
