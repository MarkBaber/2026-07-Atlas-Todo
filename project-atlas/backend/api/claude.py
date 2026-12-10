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
