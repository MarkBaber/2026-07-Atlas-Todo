# API router: /api/search — full-text + tag-filtered search across projects/tasks.
from typing import Literal, Optional

from fastapi import APIRouter

from backend.api.projects import _out as _project_out
from backend.api.tasks import _out as _task_out
from backend.core.database import session_scope
from backend.services import search as search_service

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", summary="Full-text and tag search")
def search(
    q: Optional[str] = None,
    tags: Optional[str] = None,
    scope: Literal["projects", "tasks", "all"] = "all",
) -> dict:
    names = [t.strip() for t in (tags or "").split(",") if t.strip()]
    with session_scope() as session:
        found = search_service.search(session, q, names, scope)
        return {
            "projects": [_project_out(p) for p in found["projects"]],
            "tasks": [_task_out(t) for t in found["tasks"]],
        }
