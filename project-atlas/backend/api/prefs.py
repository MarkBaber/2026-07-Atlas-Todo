# API router: /api/prefs — singleton UserPrefs JSON (read by services/notifications.py).
from typing import Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.core.database import session_scope
from backend.core.models import UserPrefs

router = APIRouter(prefix="/api/prefs", tags=["prefs"])

TOGGLES = ("streak_at_risk", "reset", "run_finished", "badge")


class NotificationsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    streak_at_risk: Optional[bool] = None
    reset: Optional[bool] = None
    run_finished: Optional[bool] = None
    badge: Optional[bool] = None


class PrefsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scan_roots: Optional[list[str]] = None
    token_budget: Optional[int] = Field(default=None, ge=1)
    gamification_enabled: Optional[bool] = None
    notifications: Optional[NotificationsIn] = None


def _view(data: dict, settings) -> dict:
    notes = data.get("notifications") or {}
    return {
        "scan_roots": data.get("scan_roots", settings.todo_scan_roots_list),
        "token_budget": data.get("token_budget", settings.TOKEN_WINDOW_BUDGET),
        "gamification_enabled": data.get("gamification_enabled", True),
        "notifications": {k: bool(notes.get(k, True)) for k in TOGGLES},
    }


@router.get("", summary="User preferences (defaults filled in)")
def get_prefs(request: Request) -> dict:
    with session_scope() as session:
        row = session.get(UserPrefs, 1)
        return _view(dict(row.data or {}) if row else {}, request.app.state.settings)


@router.patch("", summary="Partially update preferences")
def update_prefs(body: PrefsUpdate, request: Request) -> dict:
    patch = body.model_dump(exclude_unset=True, exclude_none=True)
    if not patch:
        from fastapi import HTTPException

        raise HTTPException(422, "At least one preference is required.")
    with session_scope() as session:
        row = session.get(UserPrefs, 1)
        if row is None:
            row = UserPrefs(id=1, data={})
            session.add(row)
        data = dict(row.data or {})
        notes = patch.pop("notifications", None)
        data.update(patch)
        if notes:
            data["notifications"] = {**(data.get("notifications") or {}), **notes}
        row.data = data  # reassigned dict so the JSON column registers the change
        session.flush()
        return _view(data, request.app.state.settings)
