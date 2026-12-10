# API router: /api/todo/scan — discovery, parse, sync. See contracts/openapi.yaml.
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from backend.core.database import session_scope
from backend.services import todo_sync

router = APIRouter(prefix="/api/todo", tags=["todo"])


class Resolution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keep: Literal["file", "local"]


def _conflict(c) -> dict:
    return {
        "id": c.id,
        "task_id": c.task_id,
        "file_text": c.file_text,
        "local_text": c.local_text,
        "detected_at": c.detected_at.isoformat(),
        "resolved": c.resolved,
    }


@router.get("/conflicts", summary="List TODO.md sync conflicts")
def list_conflicts() -> list[dict]:
    with session_scope() as session:
        return [_conflict(c) for c in todo_sync.list_conflicts(session)]


@router.post("/conflicts/{id}/resolve", summary="Resolve a conflict")
def resolve_conflict(id: int, body: Resolution) -> dict:
    with session_scope() as session:
        try:
            return _conflict(todo_sync.resolve_conflict(session, id, body.keep))
        except LookupError as e:
            raise HTTPException(404, str(e))


@router.post("/scan", summary="Discover and sync TODO.md files (or a single path)")
def scan_todo(request: Request, path: Optional[str] = None) -> dict:
    roots = request.app.state.settings.todo_scan_roots_list
    with session_scope() as session:
        try:
            result = todo_sync.scan(session, roots, path)
        except FileNotFoundError:
            raise HTTPException(404, f"TODO file {path} not found.")
        except LookupError as e:
            raise HTTPException(404, str(e))
    # Conflict rows are committed by now; report them as 409 outside the transaction.
    if result.get("conflict_ids"):
        from backend.main import problem

        return problem(
            409,
            "Conflict",
            "Sync surfaced conflicts; nothing was silently overwritten.",
            instance="/api/todo/scan",
            conflict_ids=result["conflict_ids"],
        )
    return result
