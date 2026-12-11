# FastAPI app factory: routers mounted, RFC 7807 problem+json errors, SSE stream.
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.api import apps, claude, gamification, prefs, projects, search, tags, tasks, todo, tokens
from backend.core.config import Settings, get_settings
from backend.core import models
from backend.core.database import get_engine, init_db, session_scope
from backend.services import events_ticker, notifications

PROBLEM_JSON = "application/problem+json"
FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
SPA_DIR = FRONTEND_DIR / "dist"  # Vite build output (ADR-003), served under /app/


def problem(status: int, title: str, detail: str | None = None, **extra) -> JSONResponse:
    body: dict = {"type": "about:blank", "title": title, "status": status}
    if detail is not None:
        body["detail"] = detail
    body.update(extra)
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Atlas", version="0.1.0")
    app.state.settings = settings

    for module in (projects, tasks, tags, todo, search, claude, tokens, gamification, apps, prefs):
        app.include_router(module.router)

    @app.get("/api/events/stream", tags=["events"])
    async def stream_events() -> StreamingResponse:
        return StreamingResponse(
            notifications.frames(notifications.BROKER), media_type="text/event-stream"
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        from http import HTTPStatus

        try:
            title = HTTPStatus(exc.status_code).phrase
        except ValueError:
            title = "Error"
        return problem(exc.status_code, title, str(exc.detail), instance=request.url.path)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return problem(
            422,
            "Unprocessable Entity",
            "Request failed validation.",
            instance=request.url.path,
            errors=exc.errors(),
        )

    @app.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception):
        return problem(500, "Internal Server Error", instance=request.url.path)

    @app.get("/", include_in_schema=False)
    def landing() -> RedirectResponse:
        # The SPA (ADR-003) is the front door; the legacy pages stay reachable at their
        # own URLs (/apps.html, /index.html) and are the fallback when dist/ is not built.
        return RedirectResponse("/app/" if SPA_DIR.is_dir() else "/apps.html")

    # Mounted at startup so it is the last route: /api routes (including any added
    # after create_app) keep precedence, and index.html stays reachable.
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # Create tables on first start (the production volume starts empty). Two
        # declarative bases exist: core.models and core.database (events log).
        models.Base.metadata.create_all(get_engine())
        init_db()
        if SPA_DIR.is_dir():  # must precede the "/" mount
            app.mount("/app", StaticFiles(directory=SPA_DIR, html=True), name="spa")
        if FRONTEND_DIR.is_dir():
            app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
        ticker = asyncio.create_task(events_ticker.run(session_scope))
        try:
            yield
        finally:
            ticker.cancel()

    app.router.lifespan_context = lifespan

    return app


app = create_app()
