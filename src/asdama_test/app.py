"""The FastAPI application: the test base, the photo search and the held-out photos."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute

from asdama_test import PROJECT_NAME, __version__
from asdama_test.catalog.router import router as catalog_router
from asdama_test.context import AppContext, load_context
from asdama_test.health.router import router as health_router
from asdama_test.logging import get_logger, setup_logging
from asdama_test.photo_search.router import router as search_router
from asdama_test.settings import Settings
from asdama_test.testset.router import router as testset_router

log = get_logger(__name__)

# What `bun run --cwd web build` writes, in the repository the API runs from.
WEB_DIST: Final = Path(__file__).resolve().parents[2] / "web" / "dist"


def _operation_id(route: APIRoute) -> str:
    """Name each operation after its route function.

    A generated API client names its functions after these. FastAPI's default adds
    the path and method, so `read_health` would become `read_health_api_health_get`.
    """
    return route.name


def load_from_settings() -> AppContext:
    """Load the data and the models the settings name, which takes seconds."""
    # torch takes seconds to import, and building the app for its schema needs none.
    from asdama_test.vision import encoder_from_settings

    settings = Settings()
    log.info("loading models", embedder=settings.model.embedder)
    context = load_context(settings, encoder_from_settings(settings.model))
    context.finder.warm_up()
    log.info("ready", cards=len(context.catalog.base))
    return context


def create_app(
    context: AppContext | None = None, web_dist: Path | None = WEB_DIST
) -> FastAPI:
    """Build the application, with every route under `/api`.

    A factory rather than a module-level app, so each test and each CLI command gets
    a fresh instance instead of sharing state through an import.

    Args:
        context: What the routes serve. Without one it is loaded from the settings
            when the app starts, so building the app for its schema loads no model.
        web_dist: The built web app, served on every path outside `/api` when the
            folder exists; None serves the API alone.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        loaded = context if context is not None else load_from_settings()
        # Each router reads only its own service from the state, so no feature has
        # to import the context, which imports every feature.
        app.state.catalog = loaded.catalog
        app.state.finder = loaded.finder
        app.state.testset = loaded.testset
        yield

    api = APIRouter(prefix="/api")
    for router in (health_router, catalog_router, search_router, testset_router):
        api.include_router(router)
    # The interactive docs move under /api too: the web app served from the same
    # origin owns every other path, /docs included.
    app = FastAPI(
        title=PROJECT_NAME,
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        generate_unique_id_function=_operation_id,
        lifespan=lifespan,
    )
    app.include_router(api)
    if web_dist is not None and web_dist.is_dir():
        _serve_web(app, web_dist)
    return app


def _serve_web(app: FastAPI, dist: Path) -> None:
    """Serve the built web app's files, and its page for any path it routes itself.

    Added after the API's routes, so it only answers what none of them matched.
    """
    root = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def web(path: str) -> FileResponse:
        # An unknown API path is an error to its caller, not a page of the app.
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not Found")
        asset = (root / path).resolve()
        if asset.is_file() and asset.is_relative_to(root):
            return FileResponse(asset)
        # The router of the app reads the address, so every page is its index.html.
        return FileResponse(root / "index.html")


def create_serving_app() -> FastAPI:
    """Configure logging from the environment, then build the application.

    This is what uvicorn calls, in the process that serves. With reload that is a
    fresh child process, which inherits the environment but not the parent's logging
    setup, so it is redone here.
    """
    setup_logging(Settings().logging)
    return create_app()
