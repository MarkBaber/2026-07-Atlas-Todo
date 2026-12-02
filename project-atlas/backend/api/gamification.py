# API router: /api/gamification — badges, streaks, XP, achievement feed.
from fastapi import APIRouter
from sqlalchemy import select

from backend.core.database import session_scope
from backend.core.models import Achievement
from backend.services import gamification as gm

router = APIRouter(prefix="/api/gamification", tags=["gamification"])


@router.get("/state", summary="XP, level and streaks")
def state() -> dict:
    with session_scope() as session:
        r = gm.refresh(session)
        s = r["streaks"]
        return {
            "total_xp": r["xp"],
            "level": r["level"],
            "current_streak": s["current"],
            "longest_streak": s["longest"],
            "last_active_date": s["last_active_date"],
        }


@router.get("/achievements", summary="Achievement feed")
def achievements() -> list[dict]:
    with session_scope() as session:
        gm.refresh(session)
        rows = session.scalars(select(Achievement).order_by(Achievement.id))
        return [
            {
                "id": a.id,
                "key": a.key,
                "unlocked_at": a.unlocked_at.isoformat(),
                "event_id": a.event_id,
            }
            for a in rows
        ]
