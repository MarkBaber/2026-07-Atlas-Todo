# API router: /api/claude — task execution submit/status/result. Gated by SIM_MODE.
from fastapi import APIRouter, HTTPException, Request

from backend.core.database import session_scope
from backend.core.models import Project
from backend.services import suggestions

router = APIRouter(prefix="/api/claude", tags=["claude"])


@router.get("/suggestions", summary="Backlog-ordering suggestions")
def list_suggestions(request: Request, project: int | None = None) -> list[dict]:
    client = getattr(request.app.state, "claude_client", None)
    if client is None:
        from backend.sim.sim_claude_client import SimClaudeClient

        client = request.app.state.claude_client = SimClaudeClient()
    with session_scope() as session:
        if project is not None and session.get(Project, project) is None:
            raise HTTPException(404, f"Project {project} not found.")
        return suggestions.suggest(session, client, project)


# --- /api/claude/runs (CL-04) -------------------------------------------------
from datetime import timezone  # noqa: E402
from typing import Literal  # noqa: E402

from fastapi import BackgroundTasks  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from pydantic import BaseModel, ConfigDict, Field  # noqa: E402

from backend.core.models import ClaudeRun  # noqa: E402
from backend.services.claude_client import RunMode  # noqa: E402
from backend.services.run_orchestrator import (  # noqa: E402
    InvalidTransition, OverBudget, QueueFull, RunOrchestrator,
)


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: int
    mode: Literal["plan", "execute"]


class RunInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1)


def _problem(status: int, title: str, detail: str, request: Request, **extra) -> JSONResponse:
    body = {"type": "about:blank", "title": title, "status": status,
            "detail": detail, "instance": request.url.path, **extra}
    return JSONResponse(body, status_code=status, media_type="application/problem+json")


def _client(request: Request):
    client = getattr(request.app.state, "claude_client", None)
    if client is None:
        from backend.sim.sim_claude_client import SimClaudeClient

        client = request.app.state.claude_client = SimClaudeClient()
    return client


def _orch(request: Request) -> RunOrchestrator:
    return RunOrchestrator(_client(request), getattr(request.app.state, "settings", None))


def _iso(dt) -> str | None:
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _run_out(r: ClaudeRun) -> dict:
    return {"id": r.id, "task_id": r.task_id, "status": r.status,
            "prompt_context": r.prompt_context, "result": r.result, "error": r.error,
            "started_at": _iso(r.started_at), "finished_at": _iso(r.finished_at)}


def _process(orch: RunOrchestrator) -> None:
    with session_scope() as session:
        orch.process_next(session)


@router.post("/runs", status_code=202, summary="Submit a task to Claude")
def create_run(body: RunCreate, request: Request, background: BackgroundTasks):
    orch = _orch(request)
    try:
        with session_scope() as session:
            run_id = orch.submit(session, body.task_id, RunMode(body.mode)).id
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    except OverBudget as exc:
        return _problem(429, "Too Many Requests", str(exc), request,
                        reset_eta=_iso(exc.reset_eta))
    except QueueFull as exc:
        return _problem(409, "Conflict", str(exc), request)
    background.add_task(_process, orch)
    return {"run_id": run_id}


@router.get("/runs/{id}", summary="Get a run")
def get_run(id: int) -> dict:
    with session_scope() as session:
        run = session.get(ClaudeRun, id)
        if run is None:
            raise HTTPException(404, f"Run {id} not found.")
        return _run_out(run)


@router.post("/runs/{id}/input", summary="Answer a clarifying question and resume")
def answer_run(id: int, body: RunInput, request: Request):
    orch = _orch(request)
    try:
        with session_scope() as session:
            run = session.get(ClaudeRun, id)
            if run is None:
                raise HTTPException(404, f"Run {id} not found.")
            # The orchestrator keys answers by question; the contract carries one answer.
            return _run_out(orch.resume(session, id, {"answer": body.answer}))
    except InvalidTransition as exc:
        return _problem(409, "Conflict", str(exc), request)


@router.post("/runs/{id}/cancel", summary="Cancel a run")
def cancel_run(id: int, request: Request):
    orch = _orch(request)
    try:
        with session_scope() as session:
            return _run_out(orch.cancel(session, id))
    except LookupError:
        raise HTTPException(404, f"Run {id} not found.")
    except InvalidTransition as exc:
        return _problem(409, "Conflict", str(exc), request)
