# API router: /api/todo/scan — discovery, parse, sync. See contracts/openapi.yaml.
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from backend.core.database import session_scope
from backend.services import todo_sync

router = APIRouter(prefix="/api/todo", tags=["todo"])


@router.post("/scan", summary="Discover and sync TODO.md files (or a single path)")
def scan_todo(request: Request, path: Optional[str] = None) -> dict:
    roots = request.app.state.settings.todo_scan_roots_list
    with session_scope() as session:
        try:
            return todo_sync.scan(session, roots, path)
        except FileNotFoundError:
            raise HTTPException(404, f"TODO file {path} not found.")
        except LookupError as e:
            raise HTTPException(404, str(e))
